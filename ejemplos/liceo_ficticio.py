"""Un liceo inventado de ocho cursos. Uso: python ejemplos/liceo_ficticio.py [segundos]"""
import sys

from motor_horarios import DIAS, EJEMPLO, resolver, revisar

# asignatura, horas por semana, cursos que atiende cada docente
PLAN = [("Lengua", 6, 4), ("Matemática", 6, 4), ("Historia", 4, 4), ("Inglés", 4, 4), ("Ciencias", 6, 4), ("Ed. Física", 2, 8), ("Artes", 2, 8), ("Tecnología", 2, 8)]
CURSOS = ["1° A", "1° B", "2° A", "2° B", "3° A", "3° B", "4° A", "4° B"]


def problema():
    ofertas, nombres = [], {}
    for c, curso in enumerate(CURSOS):
        for a, (asignatura, horas, por_docente) in enumerate(PLAN):
            docente = 100 * (a + 1) + c // por_docente
            nombres[docente] = f"Docente {docente}"
            ofertas.append({"id": len(ofertas) + 1, "curso_id": c, "curso": curso, "docente_id": docente, "horas": horas, "nombre": f"{asignatura} {curso}"})
    return {"ofertas": ofertas, "nombres": nombres,
            "peticiones": [{"docente_id": 300, "tipo": "dia_libre", "p": {"dia": 5}, "peso": 5, "dura": True, "texto": "Viernes libre"}]}


def main():
    p = problema()
    r = resolver(p, tiempo=int(sys.argv[1]) if len(sys.argv) > 1 else 15)
    oferta = {o["id"]: o for o in p["ofertas"]}
    clases = [{"id": (i, d, h), "dia": d, "hora": h, "oferta_id": i, "curso_id": oferta[i]["curso_id"], "docente_id": oferta[i]["docente_id"]}
              for i, casillas in r["asignacion"].items() for d, h in casillas]
    print(f"Estado: {r['estado']}. Horas sin lugar: {r['faltan']}. Choques: {len(revisar(clases))}. Medidas: {r['medidas']}")
    for texto in r["conflictos"]:
        print(" ", texto)
    print(f"\n{CURSOS[0]}\n" + " " * 7 + "".join(f"{n:<13}" for n in DIAS.values()))
    en = {(c["dia"], c["hora"]): oferta[c["oferta_id"]]["nombre"].removesuffix(" " + CURSOS[0]) for c in clases if c["curso_id"] == 0}
    for h, (inicio, _) in EJEMPLO.horas.items():
        print(f"{inicio:<7}" + "".join(f"{en.get((d, h), '.'):<13}" for d in DIAS))


if __name__ == "__main__":
    main()
