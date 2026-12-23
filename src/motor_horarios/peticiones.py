"""Peticiones de horario de un docente: un vocabulario cerrado.

Cada tipo declara sus campos, el efecto que tiene y como se comprueba sobre un horario. En el motor las duras son restricciones y las blandas suman
penalizacion segun su peso."""
from .jornada import DIAS, EJEMPLO


def _horas_por_dia(clases):
    out = {}
    for c in clases:
        out.setdefault(c["dia"], set()).add(c["hora"])
    return out


def _no_antes_de(p, clases):
    malas = [c for c in clases if not c.get("no_lectiva") and c["hora"] < p["hora"]]
    return not malas, (f"{len(malas)} clases antes de la hora {p['hora']}." if malas else "")


def _no_despues_de(p, clases):
    malas = [c for c in clases if not c.get("no_lectiva") and c["hora"] > p["hora"]]
    return not malas, (f"{len(malas)} clases después de la hora {p['hora']}." if malas else "")


def _dia_libre(p, clases):
    n = sum(1 for c in clases if c["dia"] == p["dia"])
    return n == 0, (f"Tiene {n} horas el {DIAS[p['dia']].lower()}." if n else "")


def _bloque_no(p, clases):
    hay = any(c["dia"] == p["dia"] and c["hora"] == p["hora"] for c in clases)
    return not hay, (f"Tiene clase el {DIAS[p['dia']].lower()} en la hora {p['hora']}." if hay else "")


def _sin_ventanas(p, clases):
    huecos = 0
    for horas in _horas_por_dia(clases).values():
        huecos += sum(1 for h in range(min(horas), max(horas) + 1) if h not in horas)
    return huecos == 0, (f"{huecos} horas libres entre clases." if huecos else "")


def _concentrar(p, clases):
    dias = len({c["dia"] for c in clases if not c.get("no_lectiva")})
    return dias <= p["max_dias"], (f"Va {dias} días." if dias > p["max_dias"] else "")


# campos: nombre -> (etiqueta, minimo, maximo). Todos enteros.
CAMPOS = {"hora": ("Hora", 1, None), "dia": ("Día", 1, 5), "max_dias": ("Días como máximo", 1, 5)}
TIPOS = {
    "no_antes_de": {"nombre": "No empezar antes de", "campos": ["hora"], "evaluar": _no_antes_de,
                    "efecto": "Ninguna clase antes de esa hora, todos los días."},
    "no_despues_de": {"nombre": "No terminar después de", "campos": ["hora"], "evaluar": _no_despues_de,
                      "efecto": "Ninguna clase después de esa hora, todos los días."},
    "dia_libre": {"nombre": "Día libre", "campos": ["dia"], "evaluar": _dia_libre,
                  "efecto": "Sin clases ni horas no lectivas ese día."},
    "sin_ventanas": {"nombre": "Sin horas libres entre clases", "campos": [], "evaluar": _sin_ventanas,
                     "efecto": "Las horas de cada día van seguidas, sin huecos."},
    "concentrar_en_dias": {"nombre": "Concentrar en pocos días", "campos": ["max_dias"], "evaluar": _concentrar,
                           "efecto": "Sus clases caben en ese número de días como máximo."},
    "bloque_no": {"nombre": "No en este bloque", "campos": ["dia", "hora"], "evaluar": _bloque_no,
                  "efecto": "Esa hora de ese día queda sin clase."},
}


def validar(tipo, crudo, jornada=EJEMPLO):
    """Parametros limpios del tipo, o ValueError con un texto para la persona."""
    if tipo not in TIPOS:
        raise ValueError("Selecciona un tipo de petición.")
    out = {}
    for campo in TIPOS[tipo]["campos"]:
        etiqueta, lo, hi = CAMPOS[campo]
        hi = hi or max(jornada.horas)
        try:
            v = int(str(crudo.get(campo, "")).strip())
        except ValueError:
            raise ValueError(f"Falta «{etiqueta}».")
        if not lo <= v <= hi:
            raise ValueError(f"«{etiqueta}» va de {lo} a {hi}.")
        out[campo] = v
    return out


def describir(tipo, p, jornada=EJEMPLO):
    t = TIPOS[tipo]["nombre"]
    partes = []
    if "dia" in p:
        partes.append(DIAS[p["dia"]])
    if "hora" in p:
        partes.append(f"hora {p['hora']} ({jornada.horas[p['hora']][0]})")
    if "max_dias" in p:
        partes.append(f"{p['max_dias']} días")
    return f"{t}: {', '.join(partes)}" if partes else t


def evaluar(tipo, p, clases):
    """(cumplida, detalle): cumplida es True o False. `clases`: dicts con dia, hora y no_lectiva del docente."""
    return TIPOS[tipo]["evaluar"](p, clases)
