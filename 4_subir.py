"""
PASO 4 — Subir a eMarking lo que aprobaste en el Excel.

    python 4_subir.py secciones/SG1/revision_agente_p3.xlsx → SIMULACIÓN: muestra qué haría, no escribe nada
    python 4_subir.py secciones/SG1/revision_agente_p3.xlsx --ejecutar → escribe en eMarking (pide confirmación por prueba)
    Opciones: --sin-confirmar (no pregunta)  --sobrescribir (reemplaza incisos que ya tenían nota)

Solo sube filas con SUBIR = SI. El PUNTAJE FINAL se escribe así:
    4      → la tarjeta de 4 pts
    6-2    → la tarjeta de 6 pts con ajuste de -2 (igual que hacerlo a mano)
    0+1    → la tarjeta de 0 pts con ajuste de +1 (ej. error de arrastre)
Si Excel transforma lo que escribes (0+1 → 1, 2-1 → fecha), escríbelo con un apóstrofo delante: '0+1
El puntaje base debe ser una tarjeta que exista en la rúbrica de ese inciso; si no, la fila se salta y queda en el registro.
"""
import argparse
import csv
import os
from datetime import datetime

from openpyxl import load_workbook

from comun.emarking import criterios, pedir_sesion
from comun.inicio import iniciar, recordar_cerrar_sesion
from comun.reglas import RAIZ, config, leer_puntaje

_PLANTILLAS = {}


def _filtro():
    import importlib.util
    spec = importlib.util.spec_from_file_location("filtro", os.path.join(RAIZ, "1b_filtrar.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ruta_pagina(base, prueba, pagina):
    for sub in ("", "posibles_vacias"):
        r = os.path.join(base, "pruebas", str(prueba), sub, f"pag_{pagina:02d}.jpg")
        if os.path.exists(r):
            return r
    return None


def ubicar_respuesta(base, prueba, pagina):
    """(posx, posy) entre 0 y 1: dónde empieza lo que escribió el alumno en esa página (comparando con lo
    impreso, que es igual para todos). None si no se puede (menos de 5 pruebas descargadas o página vacía)."""
    import numpy as np
    F = _filtro()
    clave = (base, pagina)
    if clave not in _PLANTILLAS:
        carpeta = os.path.join(base, "pruebas")
        rutas = [r for r in (_ruta_pagina(base, d, pagina) for d in sorted(os.listdir(carpeta)) if d.isdigit()) if r] \
            if os.path.isdir(carpeta) else []
        _PLANTILLAS[clave] = F.plantilla([F.cargar(r) for r in rutas[:60]]) if len(rutas) >= 5 else None
    plant, ruta = _PLANTILLAS[clave], _ruta_pagina(base, prueba, pagina)
    if plant is None or not ruta:
        return None
    img = F.cargar(ruta)
    m = (plant - img) > config().get("filtro", {}).get("sensibilidad", 10)
    m[:, m.mean(0) > 0.15] = False
    m[m.mean(1) > 0.15, :] = False
    vecinos = m[1:-1, 1:-1].astype(int) + m[:-2, 1:-1] + m[2:, 1:-1] + m[1:-1, :-2] + m[1:-1, 2:]
    limpio = np.zeros_like(m)
    limpio[1:-1, 1:-1] = m[1:-1, 1:-1] & (vecinos >= 3)
    alto, ancho = img.shape
    limpio[: int(alto * 0.06)] = False          # bordes del escaneo
    limpio[int(alto * 0.94):] = False
    limpio[: int(alto * 0.16), int(ancho * 0.72):] = False   # QR de arriba a la derecha (distinto en cada prueba)
    limpio[int(alto * 0.84):, : int(ancho * 0.28)] = False   # QR de abajo a la izquierda
    if limpio.sum() < 80:
        return None
    filas = np.convolve(limpio.sum(1), np.ones(15) / 15, mode="same")   # cuánta escritura hay en cada altura
    y0 = int(np.argmax(filas > 0.25 * filas.max()))                    # primera zona con escritura de verdad
    ys, xs = np.nonzero(limpio[y0:y0 + 60])
    x0 = np.percentile(xs, 5) if len(xs) else ancho * 0.1
    return 0.025 + 0.95 * x0 / ancho, 0.025 + 0.95 * y0 / alto


def leer_excel(ruta):
    ws = load_workbook(ruta)["Revisión"]
    cab = [c.value for c in ws[1]]
    cab = ["PUNTAJE FINAL" if str(c or "").startswith("PUNTAJE FINAL") else c for c in cab]
    idx = {nombre: cab.index(nombre) for nombre in
           ("Prueba", "Inciso", "Páginas", "PUNTAJE FINAL", "COMENTARIO FINAL", "SUBIR")}
    filas = []
    for fila in ws.iter_rows(min_row=2, values_only=True):
        if not fila or fila[idx["Prueba"]] is None:
            continue
        if str(fila[idx["SUBIR"]] or "").strip().upper() not in ("SI", "SÍ"):
            continue
        paginas = str(fila[idx["Páginas"]] or "").split(",")
        valor = fila[idx["PUNTAJE FINAL"]]
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        filas.append({"prueba": int(fila[idx["Prueba"]]), "inciso": str(fila[idx["Inciso"]]).strip().lower(),
                      "puntaje": "" if valor is None else str(valor).strip(),
                      "excel_numero": isinstance(valor, (int, float)) or hasattr(valor, "year"),
                      "comentario": str(fila[idx["COMENTARIO FINAL"]] or "").strip(),
                      "pagina": int(paginas[0]) if paginas[0].strip().isdigit() else 1})
    return filas


def main():
    iniciar()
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

    desfase = int(config().get("emarking", {}).get("desfase_pagina", 1))
    base = os.path.dirname(ruta_excel)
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
                if "not logged in" in str(e).lower() or "iniciar sesión" in str(e).lower():
                    print("❌ La MoodleSession no sirve: la sesión de WebC está cerrada o venció.\n"
                          "   Entra de nuevo a WebC en el navegador, copia la MoodleSession NUEVA y vuelve a correr el comando.")
                    break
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
                    print(f"   ⚠️ {f['inciso']}: PUNTAJE FINAL '{f['puntaje']}' no se entiende (usa 4, 6-2 o 0+1)"
                          + (" — Excel lo cambió (¿fecha?): escríbelo con un apóstrofo delante, ej. '2-1" if f.get("excel_numero") else ""))
                    anotar(f, "SALTADO", "puntaje no válido")
                    continue
                nivel = next((n for n in c["niveles"] if abs(n["puntaje"] - p[0]) < 1e-6), None)
                if not nivel:
                    tarjetas = ", ".join(f"{n['puntaje']:g}" for n in c["niveles"])
                    print(f"   ⚠️ {f['inciso']}: no hay tarjeta de {p[0]:g} pts (hay: {tarjetas})")
                    if f.get("excel_numero"):
                        print("      Excel convirtió lo que escribiste en un número. Escribe nivel y ajuste con un apóstrofo"
                              " delante, ej. '0+1 o '2-1, guarda y vuelve a correr.")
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
            en_pagina = {}
            for f, nivel, bonus, k in plan:
                try:
                    j = en_pagina.setdefault(f["pagina"], [0])
                    pos = ubicar_respuesta(base, prueba, f["pagina"])
                    if pos:   # al inicio de la respuesta del alumno (y más abajo si hay otro inciso en la misma página)
                        posx, posy = max(0.02, pos[0] - 0.03), min(0.95, pos[1] + 0.06 * j[0])
                    else:     # sin plantilla: margen izquierdo
                        posx, posy = 0.04, min(0.9, 0.1 + 0.08 * k)
                    j[0] += 1
                    res = em.poner_nivel(prueba, nivel["id"], f["pagina"] + desfase, posx, posy,
                                         f["comentario"], bonus)
                    nota = res.get("grade", "?") if isinstance(res, dict) else "?"
                    print(f"   ✅ {f['inciso']} guardado (nota del alumno ahora: {nota})")
                    anotar(f, "OK", f"nota alumno {nota}")
                except Exception as e:
                    print(f"   ❌ {f['inciso']}: {e}")
                    anotar(f, "ERROR", str(e))
    print(f"\nRegistro en {os.path.basename(ruta_log)}")
    recordar_cerrar_sesion()
    if not args.ejecutar:
        print("Era una simulación. Si todo se ve bien, repite con --ejecutar")


if __name__ == "__main__":
    main()
