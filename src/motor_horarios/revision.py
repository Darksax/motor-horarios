"""Revision de choques de un horario ya armado, a mano o por el motor. No necesita OR-Tools."""
from .jornada import EJEMPLO

MOTIVOS = {
    "docente": "El docente tiene dos clases a la vez.",
    "curso": "El curso tiene dos clases a la vez.",
    "franja": "Cae en un bloque protegido que ocupa a todos.",
    "pausa": "La clase doble cruza una pausa.",
    "fuera": "Está fuera de la jornada de ese día.",
    "sala": "La sala está ocupada por otra clase a esa hora.",
}


def revisar(clases, franjas=(), jornada=EJEMPLO):
    """Motivos de choque por clase. `clases`: dicts con id, dia, hora, oferta_id, curso_id (o None), docente_id (o None), `grupo` (clases que van
    juntas a la misma hora, o None) y `no_lectiva`
    (True para actividades del docente, que tambien ocupan su hora). `franjas`: dicts con dia, hora_ini, hora_fin y bloquea.
    Con `sala` y `sala_unica` tambien revisa que dos clases no usen la misma sala.
    Devuelve {id: [codigo, ...]} solo con las clases que tienen algun motivo; los codigos estan en MOTIVOS."""
    ultima_hora = jornada.ultima_hora
    motivos = {}

    def marca(c, codigo):
        lista = motivos.setdefault(c["id"], [])
        if codigo not in lista:
            lista.append(codigo)

    por_docente, por_curso = {}, {}
    for c in clases:
        if c["dia"] in ultima_hora and c["hora"] > ultima_hora[c["dia"]]:
            marca(c, "fuera")
        if c.get("docente_id") is not None:
            por_docente.setdefault((c["docente_id"], c["dia"], c["hora"]), []).append(c)
        if c.get("curso_id") is not None and not c.get("no_lectiva"):
            por_curso.setdefault((c["curso_id"], c["dia"], c["hora"]), []).append(c)
        if c.get("docente_id") is not None:
            for f in franjas:
                if f.get("bloquea") and f["dia"] == c["dia"] and f["hora_ini"] <= c["hora"] <= f["hora_fin"]:
                    marca(c, "franja")
    for grupo in por_docente.values():
        if len(grupo) > 1:
            for c in grupo:
                marca(c, "docente")
    for grupo in por_curso.values():
        juntas = {c.get("grupo") for c in grupo}
        if len({c["oferta_id"] for c in grupo}) > 1 and (len(juntas) > 1 or None in juntas):       # un curso dividido (Artes y Música) no choca consigo mismo
            for c in grupo:
                marca(c, "curso")
    por_sala = {}
    for c in clases:
        if c.get("sala_unica") and not c.get("no_lectiva"):
            por_sala.setdefault((c["sala"], c["dia"], c["hora"]), []).append(c)
    for grupo in por_sala.values():
        if len({(c["oferta_id"], c.get("docente_id")) for c in grupo}) > 1:
            for c in grupo:
                marca(c, "sala")
    # dobles: dos horas seguidas de la misma oferta en el mismo dia no pueden tener una pausa en medio
    cortes = jornada.pausas_tras
    por_oferta = {}
    for c in clases:
        if not c.get("no_lectiva") and c.get("oferta_id") is not None:
            por_oferta.setdefault((c["oferta_id"], c["dia"]), {}).setdefault(c["hora"], []).append(c)
    for horas in por_oferta.values():
        for h in horas:
            if h in cortes and h + 1 in horas:
                for c in horas[h] + horas[h + 1]:
                    marca(c, "pausa")
    return motivos
