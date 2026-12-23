"""Motor de horarios escolares con OR-Tools CP-SAT.

`resolver` es una funcion pura: recibe un problema como diccionarios y devuelve la asignacion. Un solo modelo para todo el establecimiento.

Restricciones duras: un docente y un curso por hora, una sola aparicion por dia de cada asignatura (una hora o un par seguido sin pausa en medio), la jornada
de cada dia, las horas bloqueadas, las horas de cada asignatura, las clases simultaneas (`grupo`) y las peticiones marcadas como duras.
Preferencias con peso: que el curso no quede con horas libres entre clases, pares antes que horas sueltas, seguir como estaba (continuidad), horas libres del
docente, terminar temprano, repartir las salas escasas y las peticiones no duras.
Si no cabe todo, devuelve la mejor propuesta parcial y dice en palabras que horas faltaron y de quien.

Con un establecimiento grande, un solo modelo con todas las preferencias no converge en minutos. Por eso va en dos pasos: primero un horario valido sin
preferencias y despues mejoras por partes: se sueltan pocos cursos o docentes, se resuelven con el resto fijo y se repite."""
import random
import time

from ortools.sat.python import cp_model

from .jornada import EJEMPLO

FALTA = 1000            # costo de dejar una hora sin lugar: mas que cualquier preferencia
HILOS = 4               # hilos de CP-SAT si no se pide otra cosa


def _slots(ultima):
    return [(d, h) for d in sorted(ultima) for h in range(1, ultima[d] + 1)]


def _prohibidos(tipo, p, slots):
    """Casillas que una peticion de prohibicion deja fuera para el docente (vacio si el tipo no es de ese estilo)."""
    if tipo == "no_antes_de":
        return {s for s in slots if s[1] < p["hora"]}
    if tipo == "no_despues_de":
        return {s for s in slots if s[1] > p["hora"]}
    if tipo == "dia_libre":
        return {s for s in slots if s[0] == p["dia"]}
    if tipo == "bloque_no":
        return {(p["dia"], p["hora"])}
    return set()


def _mensajes_previos(ofertas, fijas, aula_max, nombre):
    """El tope de aula es una cuenta fija: si un docente lo pasa, ningun horario lo arregla y se avisa antes de resolver."""
    horas = {}
    for o in ofertas:
        if o.get("docente_id") is not None:
            horas[o["docente_id"]] = horas.get(o["docente_id"], 0) + o["horas"]
    for f in fijas:
        if f.get("docente_id") is not None and f.get("lectiva", True):
            horas[f["docente_id"]] = horas.get(f["docente_id"], 0) + 1
    return [f"{nombre.get(d, d)} tiene {horas[d]} horas de aula y su contrato admite {tope}." for d, tope in aula_max.items() if horas.get(d, 0) > tope]


def _patrones(o, libres, ultima, cortes):
    """Formas de poner una asignatura en un dia: [(dia, (horas seguidas))]. Hasta dos horas no cruzan una pausa; un modulo largo (max_dia mayor que 2) si puede."""
    largo = o.get("max_dia", 2)
    out = []
    for d in ultima:
        for h in range(1, ultima[d] + 1):
            for n in range(1, min(largo, o["horas"]) + 1):
                hs = tuple(range(h, h + n))
                if hs[-1] > ultima[d] or any((d, k) not in libres for k in hs):
                    break
                if n == 2 and h in cortes:
                    continue
                out.append((d, hs))
    return out


def _juntas(ofertas):
    """{oferta_id: [ofertas que van a su misma hora, la primera manda]}. Una oferta sin `grupo` va sola."""
    por_grupo = {}
    for o in ofertas:
        por_grupo.setdefault((o["grupo"], o["horas"]) if o.get("grupo") else ("", o["id"]), []).append(o)
    return {o["id"]: grupo for grupo in por_grupo.values() for o in grupo}


def _modelo(problema, ultima, cortes, slots, pesos, con_faltas=False, pares=False):
    """Arma el modelo. `pares`: exige el minimo de bloques por asignatura (6 horas son tres dobles). Devuelve (modelo, bloques por oferta [(var, dia, horas)], faltas por oferta)."""
    ofertas, fijas = problema["ofertas"], problema.get("fijas", [])
    actual = set(problema.get("actual", ()))
    ocupado_doc = {d: set(s) for d, s in problema.get("bloqueos_docente", {}).items()}
    ocupado_cur = {c: set(s) for c, s in problema.get("bloqueos_curso", {}).items()}
    con_clase_doc, con_clase_cur = {}, {c: set(s) for c, s in ocupado_cur.items()}     # lo fijo cuenta como hora con clase al medir horas libres
    for f in fijas:
        s = (f["dia"], f["hora"])
        if f.get("docente_id") is not None:
            ocupado_doc.setdefault(f["docente_id"], set()).add(s)
            con_clase_doc.setdefault(f["docente_id"], set()).add(s)
        if f.get("curso_id") is not None:
            ocupado_cur.setdefault(f["curso_id"], set()).add(s)
            con_clase_cur.setdefault(f["curso_id"], set()).add(s)
    duras, blandas = {}, []
    for pt in problema.get("peticiones", []):
        proh = _prohibidos(pt["tipo"], pt["p"], slots)
        if proh and pt["dura"]:
            duras.setdefault(pt["docente_id"], set()).update(proh)
        else:
            blandas.append((pt, proh))

    costo_tarde, maximo_dia = problema["tarde"], problema["maximo_dia"]
    m = cp_model.CpModel()
    penal, x, faltas, puestos = [], {}, {}, {}
    juntas = _juntas(ofertas)
    for o in ofertas:
        lider, *resto = juntas[o["id"]]
        if o is not lider:
            continue                    # va a la misma hora que otra: usa sus mismas variables
        libres = {s for s in slots if not any(s in ocupado_doc.get(g.get("docente_id"), ()) or s in ocupado_cur.get(g["curso_id"], ()) or s in duras.get(g.get("docente_id"), ())
                                              for g in juntas[o["id"]])}
        por_dia, por_casilla, horas, bloques = {}, {}, [], []
        for d, hs in _patrones(o, libres, ultima, cortes):
            v = m.NewBoolVar("")
            por_dia.setdefault(d, []).append(v)
            horas.append(len(hs) * v)
            bloques.append(v)
            puestos.setdefault(o["id"], []).append((v, d, hs))
            for h in hs:
                por_casilla.setdefault((d, h), []).append(v)
            nuevas = sum((o["id"], (d, h)) not in actual for h in hs) if actual else 0
            tarde = sum(costo_tarde.get(h, 0) for h in hs)
            costo = pesos["continuidad"] * nuevas + pesos["tarde"] * tarde
            if costo:
                penal.append(costo * v)
        for vs in por_dia.values():
            m.AddAtMostOne(vs)
        for s, vs in por_casilla.items():
            x[o["id"], s] = sum(vs) if len(vs) > 1 else vs[0]
        if con_faltas:
            f = m.NewIntVar(0, o["horas"], "")
            m.Add(sum(horas) + f == o["horas"])
            faltas[o["id"]] = f
            penal.append(FALTA * (1 + len(resto)) * f)
        else:
            m.Add(sum(horas) == o["horas"])
        if o["horas"] > 1 and bloques:
            minimo = -(-o["horas"] // o.get("max_dia", 2))
            if pares:
                m.Add(sum(bloques) <= minimo)
            else:
                extra = m.NewIntVar(0, len(ultima), "")
                m.Add(extra >= sum(bloques) - minimo)
                penal.append(pesos["suelta"] * extra)
        for g in resto:
            if o["id"] in puestos:
                puestos[g["id"]] = puestos[o["id"]]
            if con_faltas:
                faltas[g["id"]] = faltas[o["id"]]
            x.update({(g["id"], s): x[o["id"], s] for s in por_casilla})

    def presencia(ids_ofertas, fijo):
        """0, 1 o una variable por casilla: hay clase a esa hora."""
        uso = {}
        for s in slots:
            vs = [x[i, s] for i in ids_ofertas if (i, s) in x]
            if s in fijo:
                uso[s] = 1
            elif vs:
                u = m.NewBoolVar("")
                m.Add(sum(vs) == u)          # al ser 0 o 1, tambien prohibe dos clases a la vez
                uso[s] = u
            else:
                uso[s] = 0
        return uso

    de_curso, de_docente = {}, {}
    for o in ofertas:
        de_curso.setdefault(o["curso_id"], []).append(o["id"])
        if o.get("docente_id") is not None:
            de_docente.setdefault(o["docente_id"], []).append(o["id"])
    # curso: que no queden horas libres entre clases, partiendo de la primera hora. Las horas protegidas para todos no cuentan como libres.
    protegidas = set(problema.get("protegidas", ()))
    for c, ids in de_curso.items():
        uso = presencia(sorted({juntas[i][0]["id"] for i in ids}), con_clase_cur.get(c, set()))      # un curso dividido tiene una sola hora de clase
        for d in ultima:
            prev = 1
            for h in range(1, ultima[d] + 1):
                if (d, h) in protegidas:
                    continue
                u = uso[d, h]
                if not isinstance(prev, int) or prev == 0:
                    g = m.NewBoolVar("")
                    m.Add(g >= u - prev)
                    penal.append(pesos["ventana_curso"] * g)
                prev = u
    # docente: cada grupo de horas seguidas en un dia cuesta una vez (menos grupos, menos horas libres)
    comienzos, dias_uso = {}, {}
    for d_id, ids in de_docente.items():
        uso = presencia(ids, con_clase_doc.get(d_id, set()))
        for d in ultima:
            prev, lista = 0, []
            for h in range(1, ultima[d] + 1):
                u = uso[d, h]
                if isinstance(u, int):
                    if u and not (isinstance(prev, int) and prev):
                        lista.append(1 - prev)
                elif isinstance(prev, int) and prev == 0:
                    lista.append(u)
                elif not isinstance(prev, int):
                    g = m.NewBoolVar("")
                    m.Add(g >= u - prev)
                    lista.append(g)
                prev = u
            comienzos[d_id, d] = lista
            du = m.NewBoolVar("")
            for h in range(1, ultima[d] + 1):
                m.Add(du >= uso[d, h])
            m.Add(du <= sum(uso[d, h] for h in range(1, ultima[d] + 1)))
            dias_uso[d_id, d] = du
            if sum(not isinstance(uso[d, h], int) or uso[d, h] for h in range(1, ultima[d] + 1)) > maximo_dia:
                de_mas = m.NewIntVar(0, ultima[d], "")
                m.Add(de_mas >= sum(uso[d, h] for h in range(1, ultima[d] + 1)) - maximo_dia)
                penal.append(pesos["dia_largo"] * de_mas)
            if lista:
                penal.append(pesos["ventana"] * sum(lista))
    # peticiones
    for pt, proh in blandas:
        d_id, tipo, peso = pt["docente_id"], pt["tipo"], pt["peso"]
        if proh:
            penal.extend(peso * x[i, s] for i in de_docente.get(d_id, []) for s in proh if (i, s) in x)
        elif tipo == "sin_ventanas":
            for d in ultima:
                if (d_id, d) in comienzos:
                    extra = sum(comienzos[d_id, d]) - dias_uso[d_id, d]
                    if pt["dura"]:
                        m.Add(extra <= 0)
                    else:
                        penal.append(peso * pesos["ventana"] * extra)
        elif tipo == "concentrar_en_dias":
            dias = sum(dias_uso[d_id, d] for d in ultima if (d_id, d) in dias_uso)
            if pt["dura"]:
                m.Add(dias <= pt["p"]["max_dias"])
            else:
                ex = m.NewIntVar(0, len(ultima), "")
                m.Add(ex >= dias - pt["p"]["max_dias"])
                penal.append(peso * pesos["ventana"] * ex)
    # salas que se reparten: a una misma hora no conviene pedir mas gimnasios o laboratorios de los que hay
    pide = {}
    for o in ofertas:
        if problema.get("salas", {}).get(o.get("sala")):
            pide.setdefault(o["sala"], []).append(o["id"])
    for tipo, ids in pide.items():
        for s in slots:
            vs = [x[i, s] for i in ids if (i, s) in x]
            libres = problema["salas"][tipo] - problema.get("salas_uso", {}).get((tipo, s), 0)
            if len(vs) > libres:
                de_mas = m.NewIntVar(0, len(vs) + problema.get("salas_uso", {}).get((tipo, s), 0), "")
                m.Add(de_mas >= sum(vs) - libres)
                penal.append(pesos["sala"] * de_mas)
    m.Minimize(sum(penal))
    return m, puestos, faltas


def _correr(m, tiempo, semilla, trabajadores):
    sv = cp_model.CpSolver()
    sv.parameters.max_time_in_seconds = max(1, tiempo)
    sv.parameters.num_workers = trabajadores
    sv.parameters.random_seed = semilla
    r = sv.Solve(m)
    return sv, r, r in (cp_model.OPTIMAL, cp_model.FEASIBLE)


def _leer(sv, puestos):
    return {oid: {(d, h) for v, d, hs in filas if sv.Value(v) for h in hs} for oid, filas in puestos.items()}


def _sugerir(m, puestos, asign):
    """Parte la busqueda desde una asignacion conocida."""
    vistas = set()
    for oid, filas in puestos.items():
        tiene = asign.get(oid, set())
        if id(filas) in vistas:
            continue                    # comparte variables con otra de su grupo: una sugerencia por variable
        vistas.add(id(filas))
        for v, d, hs in filas:
            m.AddHint(v, {h for dd, h in tiene if dd == d} == set(hs))


def _huecos(problema, asign, ultima):
    """({curso: horas libres entre clases, desde la primera hora}, {docente: horas libres entre clases})."""
    cur, doc = {c: set(s) for c, s in problema.get("bloqueos_curso", {}).items()}, {}
    for o in problema["ofertas"]:
        cur.setdefault(o["curso_id"], set()).update(asign.get(o["id"], ()))
        if o.get("docente_id") is not None:
            doc.setdefault(o["docente_id"], set()).update(asign.get(o["id"], ()))
    for f in problema.get("fijas", []):
        for grupo, clave in ((cur, f.get("curso_id")), (doc, f.get("docente_id"))):
            if clave in grupo:
                grupo[clave].add((f["dia"], f["hora"]))
    protegidas = set(problema.get("protegidas", ()))

    def cuenta(ocupadas, desde_la_primera):
        n = 0
        for d in ultima:
            hs = [h for dd, h in ocupadas if dd == d]
            if hs:
                n += sum((d, h) not in ocupadas and (d, h) not in protegidas for h in range(1 if desde_la_primera else min(hs), max(hs)))
        return n
    return {c: cuenta(v, True) for c, v in cur.items()}, {d: cuenta(v, False) for d, v in doc.items()}


def _sueltas(problema, asign):
    """Horas sueltas de mas: bloques sobre el minimo de cada asignatura."""
    return sum(max(0, len({d for d, _ in asign.get(o["id"], ())}) - -(-o["horas"] // o.get("max_dia", 2))) for o in problema["ofertas"])


def _mejorar(problema, asign, hasta, args, con_faltas, pares, semilla, trabajadores):
    """Mejora por partes: suelta unos pocos cursos o docentes (de preferencia los que tienen horas libres entre clases), resuelve eso con lo demas fijo y repite."""
    azar = random.Random(semilla)
    ultima = args[0]
    tope = max(ultima.values())
    ofertas, juntas = {o["id"]: o for o in problema["ofertas"]}, _juntas(problema["ofertas"])
    cursos = sorted({o["curso_id"] for o in ofertas.values()})
    docentes = sorted({o["docente_id"] for o in ofertas.values() if o.get("docente_id") is not None})
    con_peticion = {p["docente_id"] for p in problema.get("peticiones", [])}
    vuelta, sin_cambio, antes = 0, 0, None
    while time.monotonic() < hasta and sin_cambio < 60:
        vuelta += 1
        h_cur, h_doc = _huecos(problema, asign, ultima)
        faltan = {i: o["horas"] - len(asign.get(i, ())) for i, o in ofertas.items()} if con_faltas else {}
        ultimas = {}                    # clases en la ultima hora de la jornada, por curso
        for i, ss in asign.items():
            ultimas[ofertas[i]["curso_id"]] = ultimas.get(ofertas[i]["curso_id"], 0) + sum(h == tope for _, h in ss)
        ahora = (sum(faltan.values()), sum(h_cur.values()), sum(h_doc.values()), _sueltas(problema, asign), sum(ultimas.values()))
        sin_cambio = sin_cambio + 1 if ahora == antes else 0
        antes = ahora
        por_curso = vuelta % 3 and (ahora[0] or ahora[1]) or vuelta % 2 and ahora[4]
        clave, grupo, huecos = ("curso_id", cursos, h_cur) if por_curso or not docentes else ("docente_id", docentes, h_doc)
        peso = {g: 1 + 4 * huecos.get(g, 0) + (3 if clave == "docente_id" and g in con_peticion else 0) + (4 * ultimas.get(g, 0) if clave == "curso_id" else 0) for g in grupo}
        for i, n in faltan.items():
            if n and ofertas[i].get(clave) in peso:
                peso[ofertas[i][clave]] += 10 * n
        sueltos = set()
        while len(sueltos) < min(5, len(grupo)):
            sueltos.add(azar.choices(grupo, [peso[g] for g in grupo])[0])
        ids = {g["id"] for o in problema["ofertas"] if o.get(clave) in sueltos for g in juntas[o["id"]]}
        libres = [o for o in problema["ofertas"] if o["id"] in ids]
        fijas, uso = list(problema.get("fijas", [])), {}
        for i, ss in asign.items():
            if i not in ids:
                o = ofertas[i]
                fijas += [{"docente_id": o.get("docente_id"), "curso_id": o["curso_id"], "dia": d, "hora": h} for d, h in ss]
                for s in ss:
                    uso[o.get("sala"), s] = uso.get((o.get("sala"), s), 0) + 1
        quienes = {o.get("docente_id") for o in libres}
        parte = dict(problema, ofertas=libres, fijas=fijas, salas_uso=uso, peticiones=[p for p in problema.get("peticiones", []) if p["docente_id"] in quienes])
        m, puestos, _ = _modelo(parte, *args, con_faltas=con_faltas, pares=pares)
        _sugerir(m, puestos, asign)
        sv, _, hay = _correr(m, min(3, hasta - time.monotonic()), vuelta, trabajadores)
        if hay:
            asign.update({i: set() for i in ids})
            asign.update(_leer(sv, puestos))
    return asign


def _quien_no_cabe(problema, args, nombre):
    """Cuando no hay horario posible: docentes y cursos que ni solos caben en la semana."""
    textos = []
    for clave, que in (("docente_id", "docente"), ("curso_id", "curso")):
        for g in sorted({o[clave] for o in problema["ofertas"] if o.get(clave) is not None}):
            suyas = [o for o in problema["ofertas"] if o.get(clave) == g]
            parte = dict(problema, ofertas=suyas)
            m, _, _ = _modelo(parte, *args)
            m.ClearObjective()
            if _correr(m, 5, 1, 1)[1] == cp_model.INFEASIBLE:
                horas = sum(o["horas"] for o in suyas)
                duras = [p.get("texto", p["tipo"]) for p in problema.get("peticiones", []) if p["dura"] and p["docente_id"] == g] if que == "docente" else []
                quien = nombre.get(g, g) if que == "docente" else (suyas[0].get("curso") or suyas[0].get("nombre", g))
                textos.append(f"{quien}: sus {horas} horas no caben en la semana" + (f" con la petición dura {'; '.join(duras)}." if duras else "."))
    return textos


def _por_que_falta(o, n, nombre):
    quien = nombre.get(o.get("docente_id"))
    return f"{o.get('nombre', o['id'])}: {'falta' if n == 1 else 'faltan'} {n} de {o['horas']} horas" + (f" ({quien})." if quien else ".")


def resolver(problema, jornada=EJEMPLO, tiempo=30, peso_continuidad=1, peso_ventana=3, semilla=1, trabajadores=None):
    """Arma el horario. El formato de `problema` esta en el README.

    Devuelve {"estado", "asignacion": {oferta_id: [(dia, hora)]}, "conflictos": [texto], "faltan": horas sin lugar, "medidas"}.
    estado: "optimo", "factible" (la mejor en el tiempo dado), "parcial" (no cabe todo: propuesta con horas sin lugar), "infactible" o "sin_solucion".
    medidas: horas libres entre clases de cursos y de docentes, y horas sueltas que podrian ir en pares."""
    fin = time.monotonic() + tiempo
    ultima, cortes = dict(jornada.ultima_hora), set(jornada.pausas_tras)
    problema = dict(problema, tarde=dict(jornada.costo_tarde), maximo_dia=jornada.maximo_dia)
    nombre = problema.get("nombres", {})
    vacio = {"asignacion": {}, "faltan": 0, "medidas": None}
    if not problema["ofertas"]:
        return dict(vacio, estado="infactible", conflictos=["No hay asignaturas con horas para ubicar."])
    previos = _mensajes_previos(problema["ofertas"], problema.get("fijas", []), problema.get("aula_max", {}), nombre)
    if previos:
        return dict(vacio, estado="infactible", conflictos=previos)
    trabajadores = trabajadores or HILOS
    pesos = {"continuidad": peso_continuidad, "ventana": peso_ventana, "ventana_curso": 25, "suelta": 4, "tarde": 1, "sala": 12, "dia_largo": 3}
    args = (ultima, cortes, _slots(ultima), pesos)
    actual = {}
    for oid, s in problema.get("actual", ()):
        actual.setdefault(oid, set()).add(s)
    pocos = len({o["curso_id"] for o in problema["ofertas"]}) <= 5
    optimo, conflictos, con_faltas = False, [], False

    # paso 1: un horario valido. Primero con todas las asignaturas en pares; si asi no sale, sin exigirlo
    for pares in ((False,) if pocos else (True, False)):
        m, puestos, _ = _modelo(problema, *args, pares=pares)
        if actual:
            _sugerir(m, puestos, actual)
        if not pocos:
            m.ClearObjective()
        sv, r, hay = _correr(m, (fin - time.monotonic()) * (1 if pocos else 0.4), semilla, trabajadores)
        if hay:
            optimo = pocos and r == cp_model.OPTIMAL
            break
    if not hay:
        # no cabe todo (o no se hallo en el tiempo): la propuesta que deja menos horas fuera
        con_faltas = True
        if r == cp_model.INFEASIBLE:
            conflictos = _quien_no_cabe(problema, args, nombre)
        m, puestos, faltas = _modelo(problema, *args, con_faltas=True)
        if not pocos:
            m.Minimize(sum(faltas.values()))
        sv, r, hay = _correr(m, max((fin - time.monotonic()) * 0.6, tiempo / 4), semilla, trabajadores)
        if r == cp_model.INFEASIBLE:
            return dict(vacio, estado="infactible", conflictos=["Las peticiones duras se contradicen entre sí o con los bloques protegidos."])
        if not hay:
            return dict(vacio, estado="sin_solucion", conflictos=["No se encontró un horario en el tiempo dado."])
    asign = _leer(sv, puestos)
    # paso 2: mejorar por partes
    if not pocos:
        asign = _mejorar(problema, asign, fin, args, con_faltas, pares and not con_faltas, semilla, trabajadores)
    por_id = {o["id"]: o for o in problema["ofertas"]}
    sin_lugar = {i: o["horas"] - len(asign.get(i, ())) for i, o in por_id.items() if len(asign.get(i, ())) < o["horas"]}
    conflictos += [_por_que_falta(por_id[i], n, nombre) for i, n in sorted(sin_lugar.items(), key=lambda t: (-t[1], t[0]))]
    h_cur, h_doc = _huecos(problema, asign, ultima)
    return {"estado": "parcial" if sin_lugar else "optimo" if optimo else "factible", "asignacion": {k: sorted(v) for k, v in asign.items() if v},
            "conflictos": conflictos if sin_lugar else [], "faltan": sum(sin_lugar.values()),
            "medidas": {"huecos_curso": sum(h_cur.values()), "huecos_docente": sum(h_doc.values()), "sueltas": _sueltas(problema, asign)}}
