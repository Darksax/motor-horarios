"""Contrato docente en Chile: tope de horas de aula y reparto del tiempo no lectivo. Funciones puras.

Base: Estatuto Docente, art. 69 (para 44 horas de contrato, hasta 28 horas 30 minutos cronologicos de aula, que son 38 horas de 45 minutos, proporcional si el
contrato es menor; al menos la mitad del tiempo no lectivo va a preparacion y evaluacion, Ley 21.625). Los minutos de recreo y colacion y las horas de
atencion, reunion y departamento son valores de partida: cada establecimiento pone los suyos en `Parametros`. No reemplaza la revision de la norma vigente."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Parametros:
    minutos_bloque: int = 45            # hora pedagogica
    aula_max_44: int = 38               # horas pedagogicas de aula para 44 h de contrato
    recreo_min_por_hora: int = 4        # minutos de recreo por hora de aula (criterio usado, confirmar)
    colacion_imputada_diaria: int = 30  # minutos diarios de colacion que se imputan a la jornada
    dias_con_colacion: int = 4          # dias en que hay colacion
    atencion_hp: int = 2                # apoderados 45 min + estudiantes 45 min
    reunion_hp: int = 1                 # consejo de profesores
    depto_hp: int = 2                   # jefe de departamento: 1 de reunion y 1 de trabajo
    minimo_prep: int = 50               # % minimo del no lectivo para preparar y evaluar

    @property
    def pct_clases(self):
        """Porcentaje del contrato que admite clases: 38 horas de 45 min en 44 h son 65%."""
        return round(self.aula_max_44 * self.minutos_bloque / (44 * 60) * 100)


def aula_maxima(contrato_h, p=Parametros()):
    """Horas pedagogicas de aula que admite un contrato (en horas cronologicas semanales)."""
    return int(contrato_h * p.aula_max_44 // 44)


def calcular(contrato_h, aula_hp, p=Parametros(), jefe_depto=False, colaborativo=0):
    """Reparte la semana de un docente. `aula_hp` incluye jefatura de curso y electivos."""
    total = contrato_h * 60
    recreo = aula_hp * p.recreo_min_por_hora
    colacion = p.colacion_imputada_diaria * p.dias_con_colacion
    sobrante = total - aula_hp * p.minutos_bloque - recreo - colacion
    no_lectivo = max(0, sobrante // p.minutos_bloque)
    depto = p.depto_hp if jefe_depto else 0
    prep = no_lectivo - p.atencion_hp - p.reunion_hp - depto - colaborativo
    pct_clases = round(aula_hp * p.minutos_bloque / total * 100) if total else 0
    maximo = aula_maxima(contrato_h, p)
    cumple_clases = aula_hp <= maximo
    cumple_prep = prep >= 0 and no_lectivo > 0 and prep * 100 >= no_lectivo * p.minimo_prep
    return {
        "contrato_h": contrato_h, "aula_hp": aula_hp, "aula_max_hp": maximo,
        "recreo_min": recreo, "colacion_min": colacion,
        "no_lectivo_hp": no_lectivo, "atencion_hp": p.atencion_hp, "reunion_hp": p.reunion_hp,
        "depto_hp": depto, "colaborativo_hp": colaborativo, "prep_hp": prep,
        "libre_min": sobrante - no_lectivo * p.minutos_bloque if sobrante > 0 else 0,
        "pct_clases": pct_clases, "pct_no_lectivo": 100 - pct_clases,
        "pct_prep": round(max(0, prep) / no_lectivo * 100) if no_lectivo else 0,
        "cumple_clases": cumple_clases, "cumple_prep": cumple_prep,
    }
