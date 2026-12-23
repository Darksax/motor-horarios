# Motor de horarios

Arma el horario semanal de un establecimiento escolar chileno: qué curso tiene qué asignatura, con qué docente, en qué día y hora. Es una biblioteca de Python que usa [OR-Tools CP-SAT](https://developers.google.com/optimization). No trae pantallas ni base de datos.

*A school timetabling engine for Chilean schools, built on OR-Tools CP-SAT. It checks teaching-hour limits set by Chilean law, stays close to an existing timetable, and explains in Spanish which hours did not fit and why.*

Estado: versión inicial (0.1.0). El formato de los datos puede cambiar.

## Qué hace

- Ningún docente ni curso queda con dos clases a la vez, y ninguna clase doble cruza un recreo.
- Avisa antes de resolver si un docente supera el tope de horas de aula que le indiques.
- Parte de un horario existente y trata de moverlo poco.
- Recibe peticiones de los docentes, como un día libre, obligatorias o preferidas.
- Si no cabe todo, entrega la mejor propuesta parcial y dice qué horas faltaron y de quién.

Generar horarios no es una idea nueva. [FET](https://lalescu.ro/liviu/fet/) es un programa libre, maduro y con muchas más restricciones; si buscas una aplicación de escritorio completa, parte por ahí. Este motor sirve para integrar horarios en otro sistema.

## Instalar y probar

    pip install .
    python ejemplos/liceo_ficticio.py

Pruebas: `pip install ".[pruebas]"` y luego `pytest`.

## Uso

    from motor_horarios import Jornada, resolver

    jornada = Jornada(
        horas={1: ("08:00", "08:45"), 2: ("08:45", "09:30"), 3: ("09:50", "10:35"), 4: ("10:35", "11:20")},
        ultima_hora={1: 4, 2: 4, 3: 4, 4: 4, 5: 2},   # día 1 es lunes
        pausas_tras=frozenset({2}),                    # recreo después de la hora 2
    )
    problema = {
        "ofertas": [
            {"id": 1, "curso_id": 1, "docente_id": 10, "horas": 4, "nombre": "Historia 1° A"},
            {"id": 2, "curso_id": 1, "docente_id": 11, "horas": 6, "nombre": "Lengua 1° A"},
        ],
        "nombres": {10: "Ana", 11: "Beto"},
    }
    resultado = resolver(problema, jornada, tiempo=10)
    resultado["asignacion"]    # {1: [(día, hora), ...], 2: [...]}

`tiempo` son los segundos que tiene para buscar. Con más de cinco cursos puede usarlo completo en mejorar.

### Datos del problema

Solo `ofertas` es obligatorio. Cada oferta es una asignatura de un curso.

| Clave | Contenido |
| --- | --- |
| `ofertas` | `id`, `curso_id`, `docente_id` (o `None`), `horas`, `nombre`. Opcionales: `curso` (su nombre), `max_dia` (horas por día, 2 si no se indica), `grupo` (las del mismo grupo y con las mismas horas van a la misma hora) y `sala` (tipo de sala) |
| `nombres` | `{docente_id: nombre}`, para los mensajes |
| `aula_max` | `{docente_id: horas}`, el tope de cada uno |
| `fijas` | Clases que no se mueven: `docente_id`, `curso_id`, `dia`, `hora` |
| `bloqueos_docente`, `bloqueos_curso` | `{id: {(día, hora)}}`, horas en que no puede tener clase |
| `protegidas` | `{(día, hora)}` que no cuentan como hora libre del curso. No bloquea por sí sola |
| `actual` | `{(oferta_id, (día, hora))}`, el horario del que se parte |
| `peticiones` | `docente_id`, `tipo`, `p` (sus campos), `peso`, `dura` y, opcional, `texto`. Los tipos están en `peticiones.py` |
| `salas` | `{tipo: cantidad}`, por ejemplo `{"gimnasio": 1}`. Es una preferencia, no una garantía |

### Respuesta

| Clave | Contenido |
| --- | --- |
| `estado` | `optimo`, `factible`, `parcial` (faltan horas), `infactible` o `sin_solucion` |
| `asignacion` | `{oferta_id: [(día, hora), ...]}` |
| `conflictos` | Textos que explican lo que no cupo |
| `faltan` | Cantidad de horas sin lugar |
| `medidas` | Horas libres de cursos y docentes, y horas sueltas que podrían ir en pares |

`revisar(clases)` busca choques en un horario ya armado, también si se hizo a mano.

## Horas de contrato

`contrato.py` calcula el tope de aula y reparte el tiempo no lectivo según el [artículo 69 del Estatuto Docente](https://iura.cl/dfl-1-mineduc/69): con 44 horas de contrato, hasta 28 horas 30 minutos de aula (38 horas de 45 minutos), en proporción si el contrato es menor.

    from motor_horarios.contrato import aula_maxima
    aula_maxima(33)    # 28

Los minutos de recreo y colación y las horas de atención y reunión son valores de partida que cada establecimiento debe revisar. El cálculo no reemplaza una revisión legal.

## Límites

- Semana de lunes a viernes, igual todas las semanas.
- No asigna salas una por una; solo evita pedir más de las que hay de un tipo.
- Probado con 24 cursos ficticios (768 horas): horario completo y sin choques en 16 segundos, con un límite de 30. Con datos reales, el resultado depende de las restricciones.

## Licencia

[MIT](LICENSE). OR-Tools se instala aparte y usa la licencia Apache 2.0.
