"""
PASO 4 — Subir a eMarking lo que aprobaste en el Excel.

    python 4_subir.py revision_gemini.xlsx              → SIMULACIÓN: muestra qué haría, no escribe nada
    python 4_subir.py revision_gemini.xlsx --ejecutar   → escribe en eMarking (pide confirmación por prueba)
    Opciones: --sin-confirmar (no pregunta)  --sobrescribir (reemplaza incisos que ya tenían nota)

Solo sube filas con SUBIR = SI. El PUNTAJE FINAL se escribe así:
    4      → la tarjeta de 4 pts
    6-2    → la tarjeta de 6 pts con ajuste de -2 (igual que hacerlo a mano)
El puntaje base debe ser una tarjeta que exista en la rúbrica de ese inciso; si no, la fila se salta y queda en el registro.
"""
import argparse
import csv
import os
from datetime import datetime

from openpyxl import load_workbook

from comun.emarking import criterios, pedir_sesion
from comun.reglas import RAIZ, leer_puntaje


def leer_excel(ruta):
    ws = load_workbook(ruta)["Revisión"]
    cab = [c.value for c in ws[1]]
    idx = {nombre: cab.index(nombre) for nombre in
           ("Prueba", "Inciso", "Páginas", "PUNTAJE FINAL", "COMENTARIO FINAL", "SUBIR")}
    filas = []
    for fila in ws.iter_rows(min_row=2, values_only=True):
        if not fila or fila[idx["Prueba"]] is None:
            continue
        if str(fila[idx["SUBIR"]] or "").strip().upper() not in ("SI", "SÍ"):
            continue
        paginas = str(fila[idx["Páginas"]] or "").split(",")
        filas.append({"prueba": int(fila[idx["Prueba"]]), "inciso": str(fila[idx["Inciso"]]).strip().lower(),
                      "puntaje": str(fila[idx["PUNTAJE FINAL"]] or "").strip(),
                      "comentario": str(fila[idx["COMENTARIO FINAL"]] or "").strip(),
                      "pagina": int(paginas[0]) if paginas[0].strip().isdigit() else 1})
    return filas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("excel")
    ap.add_argument("--ejecutar", action="store_true")
    ap.add_argument("--sin-confirmar", action="store_true")
    ap.add_argument("--sobrescribir", action="store_true")
    args = ap.parse_args()

    ruta_excel = os.path.join(RAIZ, args.excel) if not os.path.isabs(args.excel) else args.excel
    filas = leer_excel(ruta_excel)
    if not filas:
        print("No hay filas con SUBIR = SI.")
        return
    por_prueba = {}
    for f in filas:
        por_prueba.setdefault(f["prueba"], []).append(f)

    em = pedir_sesion()
    print(f"\n=== {'EJECUCIÓN' if args.ejecutar else 'SIMULACIÓN (no se escribe nada)'}: "
          f"{len(filas)} incisos en {len(por_prueba)} pruebas ===\n")
    ruta_log = os.path.join(os.path.dirname(ruta_excel), f"log_subida_{datetime.now():%Y%m%d_%H%M%S}.csv")
    with open(ruta_log, "w", newline="", encoding="utf-8-sig") as flog:
        log = csv.writer(flog, delimiter=";")
        log.writerow(["fecha", "prueba", "inciso", "puntaje", "estado", "detalle"])

        def anotar(f, estado, detalle=""):
            log.writerow([datetime.now().isoformat(timespec="seconds"), f["prueba"], f["inciso"], f["puntaje"],
                          estado, detalle])
            flog.flush()

        for prueba, lista in por_prueba.items():
            try:
                info = em.info(prueba)
            except Exception as e:
                print(f"❌ Prueba {prueba}: {e}")
                for f in lista:
                    anotar(f, "ERROR", str(e))
                continue
            crits = criterios(info)
            print(f"📄 Prueba {prueba} — nota actual en eMarking: {info.get('finalgrade', '?')}")
            plan = []
            for k, f in enumerate(lista):
                c = crits.get(f["inciso"])
                p = leer_puntaje(f["puntaje"])
                if not c:
                    print(f"   ⚠️ {f['inciso']}: no existe en la rúbrica de eMarking")
                    anotar(f, "SALTADO", "inciso no existe en la rúbrica")
                    continue
                if p is None:
                    print(f"   ⚠️ {f['inciso']}: PUNTAJE FINAL '{f['puntaje']}' no se entiende (usa 4 o 6-2)")
                    anotar(f, "SALTADO", "puntaje no válido")
                    continue
                nivel = next((n for n in c["niveles"] if abs(n["puntaje"] - p[0]) < 1e-6), None)
                if not nivel:
                    tarjetas = ", ".join(f"{n['puntaje']:g}" for n in c["niveles"])
                    print(f"   ⚠️ {f['inciso']}: no hay tarjeta de {p[0]:g} pts (hay: {tarjetas})")
                    anotar(f, "SALTADO", f"no hay tarjeta de {p[0]:g}")
                    continue
                if any(n["marcado"] for n in c["niveles"]) and not args.sobrescribir:
                    print(f"   ⏭️ {f['inciso']}: ya tenía nota en eMarking, no se toca")
                    anotar(f, "OMITIDO", "ya tenía nota")
                    continue
                print(f"   → {f['inciso']}: {f['puntaje']} pts  «{f['comentario'][:70]}»")
                plan.append((f, nivel, p[1], k))

            if not plan:
                continue
            if not args.ejecutar:
                for f, *_ in plan:
                    anotar(f, "SIMULADO")
                continue
            if not args.sin_confirmar:
                r = input("   ¿Guardar esta prueba? [s = sí / Enter = saltar / q = terminar]: ").strip().lower()
                if r == "q":
                    break
                if r != "s":
                    for f, *_ in plan:
                        anotar(f, "SALTADO", "no confirmado")
                    continue
            for f, nivel, bonus, k in plan:
                try:
                    res = em.poner_nivel(prueba, nivel["id"], f["pagina"], 0.04, min(0.9, 0.1 + 0.08 * k),
                                         f["comentario"], bonus)
                    nota = res.get("grade", "?") if isinstance(res, dict) else "?"
                    print(f"   ✅ {f['inciso']} guardado (nota del alumno ahora: {nota})")
                    anotar(f, "OK", f"nota alumno {nota}")
                except Exception as e:
                    print(f"   ❌ {f['inciso']}: {e}")
                    anotar(f, "ERROR", str(e))
    print(f"\nRegistro en {os.path.basename(ruta_log)}")
    if not args.ejecutar:
        print("Era una simulación. Si todo se ve bien, repite con --ejecutar")


if __name__ == "__main__":
    main()
