"""Revision de choques, peticiones y contrato: calculo puro, sin OR-Tools."""
import pytest

from motor_horarios import contrato as C
from motor_horarios import peticiones as P
from motor_horarios import revisar


def _c(i, dia, hora, oferta=1, curso=1, docente=7, **k):
    return dict({"id": i, "dia": dia, "hora": hora, "oferta_id": oferta, "curso_id": curso, "docente_id": docente}, **k)


def test_choques_de_docente_curso_y_sala():
    assert revisar([_c(1, 1, 3, 10, 1), _c(2, 1, 3, 11, 2), _c(3, 1, 4, 12, 2)]) == {1: ["docente"], 2: ["docente"]}
    assert revisar([_c(1, 2, 1, 10, 1, 7), _c(2, 2, 1, 11, 1, 8)]) == {1: ["curso"], 2: ["curso"]}
    assert revisar([_c(1, 2, 1, 10, 1, 7, grupo="arte"), _c(2, 2, 1, 11, 1, 8, grupo="arte")]) == {}
    assert revisar([_c(1, 2, 1, 10, 1, 7, sala="Gimnasio", sala_unica=True), _c(2, 2, 1, 11, 2, 8, sala="Gimnasio", sala_unica=True)]) == {1: ["sala"], 2: ["sala"]}


def test_pausa_franja_y_fuera_de_jornada():
    assert revisar([_c(1, 1, 2), _c(2, 1, 3)]) == {1: ["pausa"], 2: ["pausa"]} and revisar([_c(1, 1, 3), _c(2, 1, 4)]) == {}
    assert revisar([_c(1, 2, 9), _c(2, 5, 7)], [{"dia": 2, "hora_ini": 9, "hora_fin": 9, "bloquea": True}]) == {1: ["franja"], 2: ["fuera"]}


def test_peticiones():
    clases = [_c(1, 1, 1), _c(2, 1, 2), _c(3, 1, 5), _c(4, 2, 4)]
    assert P.evaluar("no_antes_de", {"hora": 2}, clases)[0] is False and P.evaluar("no_despues_de", {"hora": 5}, clases)[0] is True
    assert P.evaluar("dia_libre", {"dia": 3}, clases)[0] is True and P.evaluar("bloque_no", {"dia": 2, "hora": 4}, clases)[0] is False
    assert P.evaluar("concentrar_en_dias", {"max_dias": 1}, clases)[0] is False
    ok, detalle = P.evaluar("sin_ventanas", {}, clases)
    assert ok is False and "2 horas libres" in detalle
    assert P.validar("bloque_no", {"dia": "2", "hora": "3"}) == {"dia": 2, "hora": 3}
    assert P.describir("bloque_no", {"dia": 2, "hora": 3}) == "No en este bloque: Martes, hora 3 (10:15)"
    for tipo, malo in (("bloque_no", {"dia": "7", "hora": "3"}), ("bloque_no", {"dia": "2"}), ("no_antes_de", {"hora": "10"}), ("inventado", {})):
        with pytest.raises(ValueError):
            P.validar(tipo, malo)


def test_contrato():
    assert [C.aula_maxima(h) for h in (44, 33, 30)] == [38, 28, 25]
    r = C.calcular(44, 38)
    assert r["no_lectivo_hp"] == 14 and r["libre_min"] == 28 and r["cumple_clases"]
    assert C.calcular(33, 29)["cumple_clases"] is False
    assert C.calcular(30, 25, jefe_depto=True, colaborativo=3)["cumple_prep"] is False
    assert C.calcular(33, 24)["prep_hp"] - C.calcular(33, 24, jefe_depto=True)["prep_hp"] == 2
