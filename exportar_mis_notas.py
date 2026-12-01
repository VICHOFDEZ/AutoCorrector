"""
Lee desde eMarking las notas que TÚ pusiste a mano y arma calibracion.csv automáticamente.
Sirve para comparar tu corrección con la de la IA (hoja "Calibración" del Excel de 3_revisar.py).

    python exportar_mis_notas.py              → todas las pruebas que hay en la carpeta pruebas/
    python exportar_mis_notas.py 351434 ...   → solo esas

Por cada pregunta guarda: tu puntaje (ej. 6-2) y tu comentario.
Las preguntas que no tienen nota en eMarking quedan como "sin corregir" y no se comparan.
"""
import csv
import os
import sys

from comun.emarking import clave_criterio, pedir_sesion
from comun.reglas import RAIZ, formato_puntaje


def notas_de_prueba(info):
    rubrica = info.get("rubric") or {}
    filas = []
    for c in (rubrica.values() if isinstance(rubrica, dict) else rubrica):
        marcados = [n for n in c.get("levels", []) if int(n.get("commentid") or 0) > 0]
        if marcados:
            n = marcados[0]
            puntaje = formato_puntaje(float(n["score"]), float(c.get("bonus") or 0))
            comentario = (n.get("commenttext") or "").strip()
        else:
            puntaje, comentario = "sin corregir", ""
        filas.append((clave_criterio(c.get("description", "")), puntaje, comentario))
    return sorted(filas)


def main():
    numeros = [int(a) for a in sys.argv[1:] if a.isdigit()]
    if not numeros:
        numeros = sorted(int(d) for d in os.listdir(os.path.join(RAIZ, "pruebas")) if d.isdigit())
    em = pedir_sesion()
    total = corregidas = 0
    with open(os.path.join(RAIZ, "calibracion.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["prueba", "inciso", "puntaje_humano", "comentario_humano"])
        for i, n in enumerate(numeros, 1):
            try:
                filas = notas_de_prueba(em.info(n))
            except Exception as e:
                print(f"[{i}/{len(numeros)}] Prueba {n}: ❌ {e}")
                continue
            for inciso, puntaje, comentario in filas:
                w.writerow([n, inciso, puntaje, comentario])
                total += 1
                corregidas += puntaje != "sin corregir"
            print(f"[{i}/{len(numeros)}] Prueba {n}: " + "  ".join(f"{a}={b}" for a, b, _ in filas))
    print(f"\n✅ calibracion.csv listo: {corregidas} preguntas con tu nota (de {total}).")


if __name__ == "__main__":
    main()
