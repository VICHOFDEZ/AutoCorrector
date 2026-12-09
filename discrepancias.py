"""
Excel de discrepancias IA vs. nota final (después de las recorrecciones), para decidir si calibrar.

    python exportar_mis_notas.py --seccion SG1     → primero: baja las notas ACTUALES de eMarking (calibracion.csv)
    python discrepancias.py                        → todas las secciones del perfil
    python discrepancias.py --seccion SG1,SG2

Compara, por prueba e inciso: la nota de antes (la copia más antigua calibracion_<fecha>.csv, si existe), lo que
propuso la IA (Puntaje IA), lo que tú subiste (PUNTAJE FINAL) y la nota que hay hoy en eMarking (tras las
recorrecciones). Deja discrepancias.xlsx con:
  - Resumen: por inciso, cuántas veces coincide la IA y si tiende a dar más o menos.
  - Patrones: las combinaciones (inciso, IA → nota final) más frecuentes: si un patrón se repite, conviene
    agregarlo como caso frecuente en la pauta.
  - Casos: cada discrepancia, con los comentarios. La recorrección NO siempre es correcta: en la columna
    "¿Calibrar?" decides tú (SI / NO).
"""
import argparse
import csv
import os
from collections import Counter

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from comun.emarking import BASE as URL_WEBC
from comun.inicio import iniciar
from comun.reglas import RAIZ, config, leer_puntaje, lista_secciones

ROJO = PatternFill("solid", fgColor="F8CBAD")
AZUL = PatternFill("solid", fgColor="DDEBF7")


def total(texto):
    p = leer_puntaje(texto) if texto not in (None, "") else None
    return None if p is None else sum(p)


def leer_revisiones(base):
    """{(prueba, inciso): (puntaje_ia, comentario_ia, puntaje_subido)} de todos los revision_*.xlsx de la sección."""
    salida = {}
    for f in sorted(os.listdir(base)):
        if not (f.startswith("revision") and f.endswith(".xlsx")):
            continue
        ws = load_workbook(os.path.join(base, f), read_only=True)["Revisión"]
        filas = ws.iter_rows(values_only=True)
        cab = [str(c or "") for c in next(filas)]
        col = {k: next(i for i, c in enumerate(cab) if c.startswith(k)) for k in
               ("Prueba", "Inciso", "Puntaje IA", "Comentario IA", "PUNTAJE FINAL", "SUBIR")}
        for x in filas:
            if x[col["Prueba"]] is None:
                continue
            subido = x[col["PUNTAJE FINAL"]] if str(x[col["SUBIR"]] or "").upper() in ("SI", "SÍ") else None
            salida[(int(x[col["Prueba"]]), str(x[col["Inciso"]]).lower())] = (
                str(x[col["Puntaje IA"]] or ""), str(x[col["Comentario IA"]] or ""), "" if subido is None else str(subido))
    return salida


def leer_notas(base, archivo="calibracion.csv"):
    ruta = os.path.join(base, archivo)
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8-sig") as f:
        return {(int(x["prueba"]), x["inciso"].strip().lower()): (x["puntaje_humano"].strip(), (x.get("comentario_humano") or "").strip())
                for x in csv.DictReader(f, delimiter=";") if x.get("prueba", "").strip().isdigit()}


def notas_antes(base):
    """La copia más antigua (calibracion_<fecha>.csv): las notas antes de la IA y de las recorrecciones."""
    copias = sorted(f for f in os.listdir(base) if f.startswith("calibracion_") and f.endswith(".csv"))
    return (leer_notas(base, copias[0]) or {}) if copias else {}


def encabezado(ws, anchos):
    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="305496")
        celda.alignment = Alignment(wrap_text=True, vertical="center")
    for col, ancho in anchos.items():
        ws.column_dimensions[col].width = ancho
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def main():
    iniciar()
    ap = argparse.ArgumentParser()
    ap.add_argument("--seccion")
    args = ap.parse_args()
    casos, resumen = [], {}
    for nombre, base, _ in lista_secciones(config(), args.seccion):
        notas = leer_notas(base)
        if notas is None:
            print(f"⚠️ {nombre}: falta calibracion.csv → python exportar_mis_notas.py --seccion {nombre}")
            continue
        antes = notas_antes(base)
        for (prueba, inciso), (ia, com_ia, subido) in leer_revisiones(base).items():
            hoy, com_h = notas.get((prueba, inciso), ("sin corregir", ""))
            previa = antes.get((prueba, inciso), ("", ""))[0]
            t_ia, t_hoy = total(ia), total(hoy)
            if t_hoy is None or t_ia is None:
                continue
            r = resumen.setdefault(inciso, {"n": 0, "ok": 0, "mas": 0, "menos": 0, "recorr": 0})
            r["n"] += 1
            cambio_recorreccion = subido != "" and total(subido) is not None and abs(total(subido) - t_hoy) > 1e-6
            r["recorr"] += cambio_recorreccion
            if abs(t_ia - t_hoy) < 1e-6:
                r["ok"] += 1
                continue
            r["mas" if t_ia > t_hoy else "menos"] += 1
            casos.append([nombre, prueba, inciso, previa, ia, subido, hoy, round(t_ia - t_hoy, 2),
                          "Sí" if cambio_recorreccion else "", com_ia, com_h, ""])
    if not resumen:
        raise SystemExit("❌ No hay nada que comparar (faltan revision_*.xlsx o calibracion.csv).")

    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    ws.append(["Inciso", "Comparadas", "IA coincide", "%", "IA da más", "IA da menos", "Cambiaron en recorrección"])
    for i in sorted(resumen, key=lambda k: (len(k), k)):
        r = resumen[i]
        ws.append([i, r["n"], r["ok"], f"{r['ok'] / r['n'] * 100:.0f}%", r["mas"], r["menos"], r["recorr"]])
    encabezado(ws, {"A": 8, "B": 12, "C": 12, "D": 8, "E": 10, "F": 11, "G": 14})

    ws = wb.create_sheet("Patrones")
    ws.append(["Inciso", "IA", "Nota final (eMarking)", "Veces", "Pruebas (ej.)",
               "¿Dónde lo guardo? (pauta = solo esta prueba · criterios = cualquier prueba)"])
    patrones = Counter((c[2], c[4], c[6]) for c in casos)
    for (inc, ia, hoy), n in patrones.most_common():
        ej = [str(c[1]) for c in casos if (c[2], c[4], c[6]) == (inc, ia, hoy)][:5]
        ws.append([inc, ia, hoy, n, ", ".join(ej)])
        if n >= 3:
            for c in ws[ws.max_row]:
                c.fill = ROJO
    encabezado(ws, {"A": 8, "B": 8, "C": 12, "D": 8, "E": 40})

    ws = wb.create_sheet("Casos")
    ws.append(["Sección", "Prueba", "Inciso", "Nota antes (1.ª corrección)", "IA", "Subiste", "Nota final (eMarking)",
               "Diferencia (IA − final)", "¿Cambió en recorrección?", "Comentario IA", "Comentario final",
               "¿Calibrar? (SI/NO)"])
    for c in sorted(casos, key=lambda c: (c[2], c[7])):
        ws.append(c)
        f = ws.max_row
        ws.cell(f, 2).hyperlink = f"{URL_WEBC}/mod/emarking/marking/index.php?id={c[1]}"
        ws.cell(f, 2).font = Font(color="0563C1", underline="single")
        ws.cell(f, 12).fill = AZUL
        for k in (10, 11):
            ws.cell(f, k).alignment = Alignment(wrap_text=True, vertical="top")
    encabezado(ws, {"A": 8, "B": 10, "C": 7, "D": 11, "E": 7, "F": 8, "G": 11, "H": 11, "I": 12, "J": 45, "K": 45,
                    "L": 11})
    ruta = os.path.join(RAIZ, "discrepancias.xlsx")
    wb.save(ruta)
    print(f"✅ discrepancias.xlsx: {len(casos)} discrepancias en {sum(r['n'] for r in resumen.values())} incisos comparados.")
    print("   Mira la hoja Patrones: los que se repiten 3+ veces (en rojo) son candidatos a caso frecuente.")
    print("   Si depende de esta prueba → casos_frecuentes de la pauta; si sirve para cualquiera → criterios/generales.md")


if __name__ == "__main__":
    main()
