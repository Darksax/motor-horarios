"""El motor sobre problemas ficticios."""
import pytest

from motor_horarios import DIAS, EJEMPLO, Jornada, resolver, revisar


def _problema(**k):
    ofertas = [{"id": 1, "curso_id": 1, "docente_id": 10, "horas": 6, "nombre": "Lenguaje 1A"}, {"id": 2, "curso_id": 1, "docente_id": 11, "horas": 4, "nombre": "Historia 1A"},
               {"id": 3, "curso_id": 2, "docente_id": 10, "horas": 6, "nombre": "Lenguaje 1B"}, {"id": 4, "curso_id": 2, "docente_id": 11, "horas": 4, "nombre": "Historia 1B"}]
    return dict({"ofertas": ofertas, "nombres": {10: "Ana", 11: "Beto"}}, **k)


def _liceo(cursos=12):
    """Pasa por el camino de establecimiento grande: arranque y mejora por partes."""
    plan = [("Lengua", 6, 3), ("Matemática", 6, 3), ("Historia", 4, 4), ("Inglés", 4, 4), ("Ciencias", 6, 3)]
    ofertas = []
    for c in range(cursos):
        for i, (nombre, horas, por_docente) in enumerate(plan):
            ofertas.append({"id": len(ofertas) + 1, "curso_id": c, "docente_id": 100 * (i + 1) + c // por_docente, "horas": horas, "nombre": f"{nombre} {c}"})
    return {"ofertas": ofertas}


def _valida(r, p, jornada=EJEMPLO):
    """Todas las horas puestas, a lo mas dos por dia y sin choques segun `revisar`, que no comparte codigo con el motor."""
    o = {x["id"]: x for x in p["ofertas"]}
    assert all(len(r["asignacion"][i]) == x["horas"] for i, x in o.items())
    assert all(sum(d == dia for d, _ in r["asignacion"][i]) <= o[i].get("max_dia", 2) for i in o for dia in DIAS)
    clases = [{"id": (i, d, h), "dia": d, "hora": h, "oferta_id": i, "curso_id": o[i]["curso_id"], "docente_id": o[i]["docente_id"], "grupo": o[i].get("grupo")}
              for i, ss in r["asignacion"].items() for d, h in ss]
    assert revisar(clases, jornada=jornada) == {}


def test_resuelve_sin_choques():
    p = _problema()
    r = resolver(p, tiempo=10)
    assert r["estado"] in ("optimo", "factible") and r["medidas"]["huecos_curso"] == 0 and r["medidas"]["sueltas"] == 0
    _valida(r, p)


def test_bloqueos_y_peticiones_duras():
    p = _problema(bloqueos_docente={10: {(1, 4)}},
                  peticiones=[{"docente_id": 11, "tipo": "dia_libre", "p": {"dia": 5}, "peso": 5, "dura": True},
                              {"docente_id": 10, "tipo": "no_antes_de", "p": {"hora": 3}, "peso": 5, "dura": True}])
    r = resolver(p, tiempo=10)
    _valida(r, p)
    a = r["asignacion"]
    assert not any(d == 5 for i in (2, 4) for d, _ in a[i])
    assert not any(h < 3 or (d, h) == (1, 4) for i in (1, 3) for d, h in a[i])


def test_continuidad_conserva_un_horario_que_ya_sirve():
    r = resolver(_problema(), tiempo=10)
    actual = {(i, s) for i, ss in r["asignacion"].items() for s in ss}
    r2 = resolver(_problema(actual=actual), tiempo=10, peso_continuidad=50)
    assert {(i, s) for i, ss in r2["asignacion"].items() for s in ss} == actual


def test_lo_que_no_cabe_se_explica():
    r = resolver({"ofertas": [{"id": 1, "curso_id": 1, "docente_id": 10, "horas": 12, "nombre": "Matemática 1A"}], "nombres": {10: "Ana"}}, tiempo=10)
    assert r["estado"] == "parcial" and r["faltan"] == 2 and len(r["asignacion"][1]) == 10
    assert "Ana: sus 12 horas no caben en la semana." in r["conflictos"] and "Matemática 1A: faltan 2 de 12 horas (Ana)." in r["conflictos"]


def test_tope_de_aula_se_avisa_antes_de_resolver():
    r = resolver({"ofertas": [{"id": 1, "curso_id": 1, "docente_id": 10, "horas": 6, "nombre": "X"}], "aula_max": {10: 4}, "nombres": {10: "Ana"}})
    assert r["estado"] == "infactible" and "Ana tiene 6 horas de aula" in r["conflictos"][0]


def test_peticion_dura_imposible_se_nombra():
    p = _problema(peticiones=[{"docente_id": 10, "tipo": "no_despues_de", "p": {"hora": 1}, "peso": 5, "dura": True, "texto": "Salir a primera hora"}])
    r = resolver(p, tiempo=10)
    assert r["estado"] == "parcial" and any("Ana" in c and "Salir a primera hora" in c for c in r["conflictos"])


def test_ofertas_de_un_grupo_van_a_la_misma_hora():
    p = {"ofertas": [{"id": 1, "curso_id": 1, "docente_id": 10, "horas": 2, "nombre": "Artes", "grupo": "arte"}, {"id": 2, "curso_id": 1, "docente_id": 11, "horas": 2, "nombre": "Música", "grupo": "arte"}]}
    r = resolver(p, tiempo=10)
    assert r["asignacion"][1] == r["asignacion"][2]
    _valida(r, p)


def test_otra_jornada():
    corta = Jornada(horas={1: ("08:00", "08:45"), 2: ("08:45", "09:30"), 3: ("09:45", "10:30"), 4: ("10:30", "11:15")}, ultima_hora={1: 4, 2: 4, 3: 4, 4: 4, 5: 2}, pausas_tras=frozenset({2}))
    p = _problema()
    r = resolver(p, corta, tiempo=10)
    assert r["estado"] in ("optimo", "factible")
    _valida(r, p, corta)


@pytest.mark.parametrize("malo", [dict(horas={2: ("a", "b")}, ultima_hora={1: 1}), dict(horas={1: ("a", "b")}, ultima_hora={1: 3}), dict(horas={1: ("a", "b")}, ultima_hora={7: 1})])
def test_jornada_mal_armada(malo):
    with pytest.raises(ValueError):
        Jornada(**malo)


def test_establecimiento_grande_por_partes():
    p = _liceo()
    r = resolver(p, tiempo=12)
    assert r["estado"] == "factible" and r["medidas"]["huecos_curso"] == 0
    _valida(r, p)


def test_establecimiento_grande_con_un_docente_sobrepasado_entrega_lo_que_cabe():
    p = _liceo()
    for o in p["ofertas"]:
        if o["nombre"].startswith("Lengua"):
            o["docente_id"] = 100
    r = resolver(dict(p, nombres={100: "Ana"}), tiempo=16)
    assert r["estado"] == "parcial" and 0 < r["faltan"] < 72 and r["conflictos"][0] == "Ana: sus 72 horas no caben en la semana."
