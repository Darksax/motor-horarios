"""La semana del establecimiento: dias, horas de clase y pausas. Cada uno arma la suya con `Jornada`."""
from dataclasses import dataclass, field

DIAS = {1: "Lunes", 2: "Martes", 3: "Miércoles", 4: "Jueves", 5: "Viernes"}


@dataclass(frozen=True)
class Jornada:
    horas: dict                 # numero de hora -> (inicio, fin), partiendo de 1
    ultima_hora: dict           # dia (1 a 5) -> ultima hora con clases
    pausas_tras: frozenset = frozenset()                # horas despues de las cuales hay recreo o colacion: una clase doble no las cruza
    costo_tarde: dict = field(default_factory=dict)     # hora -> costo de poner una clase ahi; vacio si da lo mismo
    maximo_dia: int = 8         # horas de clase de un docente en un dia; pasarse se evita si se puede

    def __post_init__(self):
        if sorted(self.horas) != list(range(1, len(self.horas) + 1)):
            raise ValueError("Las horas se numeran 1, 2, 3... sin saltos.")
        if not self.ultima_hora or not set(self.ultima_hora) <= set(DIAS):
            raise ValueError("Los días van de 1 (lunes) a 5 (viernes).")
        if not all(1 <= h <= len(self.horas) for h in self.ultima_hora.values()):
            raise ValueError("La última hora de cada día tiene que existir en `horas`.")


# Jornada inventada, solo para probar: nueve horas de lunes a jueves y seis el viernes.
EJEMPLO = Jornada(
    horas={1: ("08:30", "09:15"), 2: ("09:15", "10:00"), 3: ("10:15", "11:00"), 4: ("11:00", "11:45"), 5: ("12:00", "12:45"), 6: ("12:45", "13:30"),
           7: ("14:15", "15:00"), 8: ("15:00", "15:45"), 9: ("16:00", "16:45")},
    ultima_hora={1: 9, 2: 9, 3: 9, 4: 9, 5: 6},
    pausas_tras=frozenset({2, 4, 6, 8}),
    costo_tarde={9: 4},
)
