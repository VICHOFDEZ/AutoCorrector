"""
Lee desde eMarking las notas que TÚ pusiste a mano y arma calibracion.csv automáticamente.
Sirve para comparar tu corrección con la de la IA (hoja "Calibración" del Excel de 3_revisar.py).

    python exportar_mis_notas.py              → todas las pruebas que hay en la carpeta pruebas/
    python exportar_mis_notas.py 100006 ...   → solo esas (cada una queda en la calibracion.csv de su sección)

Por cada pregunta guarda: tu puntaje (ej. 6-2) y tu comentario.
Las preguntas que no tienen nota en eMarking quedan como "sin corregir" y no se comparan.
Si ya había un calibracion.csv, antes de reemplazarlo lo guarda como calibracion_<fecha>.csv (ej. las notas de la
profe antes de la IA): discrepancias.py lo usa como "nota antes".
"""
import csv
import argparse
import os
from datetime import datetime

from comun.emarking import clave_criterio, pedir_sesion
from comun.inicio import iniciar, recordar_cerrar_sesion
from comun.reglas import RAIZ, config, formato_puntaje, lista_secciones, numeros_en, titulo_seccion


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


def exportar(em, numeros, base):
    total = corregidas = 0
    ruta = os.path.join(base, "calibracion.csv")
    if os.path.exists(ruta):   # nunca se pierden las notas anteriores (ej. las de la profe antes de la IA)
        copia = os.path.join(base, f"calibracion_{datetime.fromtimestamp(os.path.getmtime(ruta)):%Y%m%d_%H%M}.csv")
        if not os.path.exists(copia):
            os.replace(ruta, copia)
            print(f"   Las notas anteriores quedan en {os.path.relpath(copia, RAIZ)}")
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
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
    print(f"✅ {os.path.relpath(ruta, RAIZ)} listo: {corregidas} preguntas con tu nota (de {total}).")


def main():
    iniciar()
    ap = argparse.ArgumentParser()
    ap.add_argument("pruebas", nargs="*", type=int)
    ap.add_argument("--seccion", help="S1, S1,S2 o todas (por defecto: todas las de config.json)")
    args = ap.parse_args()
    secciones = lista_secciones(config(), args.seccion)
    trabajo = []
    for nombre, base, _ in secciones:
        en_seccion = numeros_en(base)
        numeros = [n for n in args.pruebas if n in en_seccion] if args.pruebas else en_seccion
        if numeros:
            trabajo.append((nombre, base, numeros))
    faltan = [n for n in args.pruebas if not any(n in t[2] for t in trabajo)]
    if faltan:
        print(f"❌ Estas pruebas no están descargadas en ninguna sección: {faltan}. Descárgalas primero (1_descargar.py).")
        return
    em = pedir_sesion()
    for nombre, base, numeros in trabajo:
        print(titulo_seccion(nombre))
        exportar(em, numeros, base)
    recordar_cerrar_sesion()


if __name__ == "__main__":
    main()
