"""
Arma la lista de incisos que vale la pena que la IA revise cuando la profe YA corrigió la sección.

    python exportar_mis_notas.py          → primero: baja las notas actuales de eMarking (calibracion.csv por sección)
    python pendientes_profe.py            → todas las secciones de config.json
    python pendientes_profe.py --seccion SG3

Escribe secciones/<S>/pendientes.csv con SOLO "prueba;inciso" (sin notas: así la IA que evalúa no ve la nota
de la profe). Entra un inciso si está en incisos_a_corregir y su nota actual es menor que el máximo (6) o está
"sin corregir". Los incisos con 6 no se evalúan (no se pueden mejorar).
"""
import argparse
import csv
import os

from comun.inicio import iniciar
from comun.reglas import RAIZ, cargar_json, config, incisos_pedidos, leer_puntaje, lista_secciones, titulo_seccion


def main():
    iniciar()
    ap = argparse.ArgumentParser()
    ap.add_argument("--seccion", help="SG1, SG1,SG3 o todas (por defecto: todas las de config.json)")
    args = ap.parse_args()
    cfg = config()
    pauta = cargar_json(os.path.join(RAIZ, cfg["pauta"]))
    incisos = incisos_pedidos(cfg, pauta)
    maximo = {i: max(n["puntaje"] for n in pauta["incisos"][i]["niveles"]) for i in incisos}
    for nombre, base, _ in lista_secciones(cfg, args.seccion):
        print(titulo_seccion(nombre))
        ruta = os.path.join(base, "calibracion.csv")
        if not os.path.exists(ruta):
            print(f"❌ Falta {os.path.relpath(ruta, RAIZ)}. Corre primero: python exportar_mis_notas.py --seccion {nombre}")
            continue
        with open(ruta, encoding="utf-8-sig") as f:
            filas = [x for x in csv.DictReader(f, delimiter=";") if x.get("prueba", "").strip().isdigit()]
        pendientes, con_maximo, sin_nota = [], 0, 0
        for x in filas:
            inciso = x["inciso"].strip().lower()
            if inciso not in incisos:
                continue
            nota = x["puntaje_humano"].strip()
            p = leer_puntaje(nota)
            if nota == "sin corregir" or p is None:
                sin_nota += 1
                pendientes.append((int(x["prueba"]), inciso))
            elif sum(p) < maximo[inciso] - 1e-6:
                pendientes.append((int(x["prueba"]), inciso))
            else:
                con_maximo += 1
        salida = os.path.join(base, "pendientes.csv")
        with open(salida, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["prueba", "inciso"])
            w.writerows(sorted(pendientes))
        pruebas = len({p for p, _ in pendientes})
        print(f"✅ {os.path.relpath(salida, RAIZ)}: {len(pendientes)} incisos a revisar en {pruebas} pruebas "
              f"({con_maximo} con nota máxima se saltan; {sin_nota} sin corregir).")


if __name__ == "__main__":
    main()
