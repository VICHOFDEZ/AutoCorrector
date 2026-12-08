"""
PASO 3 — Armar el Excel de revisión.

    python 3_revisar.py                   → un Excel por cada carpeta de resultados (agente_p3, agente_p4, ...)
    python 3_revisar.py --ia agente_p3    → solo los resultados de la pregunta 3
    python 3_revisar.py --ia agente_p3 --solo-mejoras
        → cuando la profe YA corrigió: usa calibracion.csv (notas actuales de eMarking) y deja SUBIR = SI
          solo donde la IA da MÁS puntos que la nota actual. Agrega la columna NOTA ACTUAL.

Crea revision_<ia>.xlsx con:
  - Hoja "Revisión": una fila por prueba e inciso. Revisas, corriges si hace falta y marcas SUBIR = SI.
  - Hoja "Detalle": qué niveles dio por cumplidos la IA y con qué evidencia.
  - Hoja "Calibración": si existe calibracion.csv, compara la IA con tus puntajes.
El puntaje lo calcula el código (comun/reglas.py), no la IA.

Si el Excel ya existe, antes de reescribirlo guarda una copia en respaldos/. Si además lo editaste
(PUNTAJE FINAL, COMENTARIO FINAL o SUBIR), pide confirmación: reescribirlo borra tu revisión del archivo nuevo.
"""
import argparse
import csv
import hashlib
import os
import shutil
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from comun.emarking import BASE as URL_WEBC
from comun.inicio import iniciar
from comun.reglas import ALERTAS, RAIZ, cargar_json, config, decidir, formato_puntaje, leer_puntaje
from comun.reglas import lista_secciones, titulo_seccion

BASE = RAIZ  # carpeta de la sección

AMARILLO = PatternFill("solid", fgColor="FFF2CC")
VERDE = PatternFill("solid", fgColor="E2EFDA")
ROJO = PatternFill("solid", fgColor="F8CBAD")
GRIS = PatternFill("solid", fgColor="D9D9D9")
EDITABLE = PatternFill("solid", fgColor="DDEBF7")


def anexar(ws, fila):
    """Agrega una fila escribiendo todo como texto: así '= 2(2,-1,0)' no se toma como fórmula de Excel."""
    ws.append(fila)
    for celda in ws[ws.max_row]:
        if isinstance(celda.value, str) and celda.value.startswith("="):
            celda.data_type = "s"


def leer(ruta):
    return cargar_json(ruta) if os.path.exists(ruta) else None


def resultados(carpeta, pauta, revisar_en_blanco, regla_niveles):
    filas = []
    for d in sorted((d for d in os.listdir(carpeta) if d.isdigit()), key=int):
        base = os.path.join(carpeta, d)
        l1, l2, ev, final = (leer(os.path.join(base, f)) for f in
                             ("lectura1.json", "lectura2.json", "evaluacion.json", "lectura_final.json"))
        principal = final or l1
        if not principal:
            continue
        for inciso in pauta["incisos"]:
            if inciso not in principal.get("respuestas", {}):
                continue
            lectura = principal["respuestas"][inciso]
            if final:   # cascada: compara la lectura elegida con la que corresponde (control o árbitro)
                control = lectura.get("control")
            else:
                control = (l2 or {}).get("respuestas", {}).get(inciso) if l2 else None
            r = decidir(inciso, pauta["incisos"][inciso], lectura, control,
                        (ev or {}).get(inciso), revisar_en_blanco, regla_niveles)
            r["prueba"] = int(d)
            r["fuente"] = lectura.get("fuente", "")
            filas.append(r)
    return filas


def ajustar(ws, anchos):
    for col, ancho in anchos.items():
        ws.column_dimensions[col].width = ancho
    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="305496")
        celda.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions


def notas_actuales(base):
    """{(prueba, inciso): nota} desde calibracion.csv (incluye 'sin corregir')."""
    ruta = os.path.join(base, "calibracion.csv")
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8-sig") as f:
        return {(int(x["prueba"]), x["inciso"].strip().lower()): x["puntaje_humano"].strip()
                for x in csv.DictReader(f, delimiter=";") if x.get("prueba", "").strip().isdigit()}


def es_mejora(puntaje_ia, nota):
    """True si la IA da más que la nota actual (o la nota está sin corregir)."""
    ip = leer_puntaje(puntaje_ia)
    if ip is None:
        return False
    hp = leer_puntaje(nota) if nota else None
    return hp is None or sum(ip) > sum(hp) + 1e-6


def hoja_revision(wb, filas, actuales=None):
    ws = wb.active
    ws.title = "Revisión"
    anexar(ws, ["Prueba", "Inciso", "Estado", "Alertas", "Puntaje IA", "Comentario IA", "Páginas",
               "Transcripción", "PUNTAJE FINAL (nivel±ajuste, ej. 4, 6-1, 0+1)", "COMENTARIO FINAL", "SUBIR"]
           + (["NOTA ACTUAL (eMarking)"] if actuales is not None else []))
    for r in filas:
        puntaje_ia = formato_puntaje(r["nivel"], r["descuento"]) if r["puntaje"] is not None else ""
        subir = "SI" if r["estado"] == "OK" else "NO"
        extra = []
        if actuales is not None:
            nota = actuales.get((r["prueba"], r["inciso"]), "sin corregir")
            # mejora con alertas: no se sube sola, queda marcada para que la revises
            subir = ("SI" if r["estado"] == "OK" else "REVISAR") if es_mejora(puntaje_ia, nota) else "NO"
            extra = [nota]
        anexar(ws, [r["prueba"], r["inciso"], r["estado"], "\n".join(ALERTAS[a] for a in r["alertas"]),
                   puntaje_ia, r["comentario"], ", ".join(map(str, r["paginas"])), r["transcripcion"],
                   "" if "ILEGIBLE" in r["alertas"] else puntaje_ia,  # ilegible: nunca se precarga nota
                   r["comentario"], subir] + extra)
        fila = ws.max_row
        ws.cell(fila, 1).hyperlink = f"{URL_WEBC}/mod/emarking/marking/index.php?id={r['prueba']}"
        ws.cell(fila, 1).font = Font(color="0563C1", underline="single")
        color = VERDE if r["estado"] == "OK" else (ROJO if r["puntaje"] is None else AMARILLO)
        for c in range(1, 8):
            ws.cell(fila, c).fill = color
        for c in (9, 10, 11):
            ws.cell(fila, c).fill = EDITABLE
        ws.cell(fila, 9).number_format = "@"   # texto: así Excel no convierte "0+1" en 1 ni "2-1" en fecha
        for c in range(1, 12):
            ws.cell(fila, c).alignment = Alignment(wrap_text=True, vertical="top")
    dv = DataValidation(type="list", formula1='"SI,NO"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(f"K2:K{max(2, ws.max_row)}")
    ajustar(ws, {"A": 10, "B": 7, "C": 10, "D": 28, "E": 9, "F": 40, "G": 9, "H": 60, "I": 11, "J": 40, "K": 8, "L": 12})


COLUMNAS_EDITABLES = ("PUNTAJE FINAL", "COMENTARIO FINAL", "SUBIR")


def huella(ws):
    """Resumen de las columnas que edita la persona: si cambia, el Excel fue revisado a mano."""
    cab = [str(c.value or "") for c in ws[1]]
    cols = [i for i, c in enumerate(cab) if c.startswith(COLUMNAS_EDITABLES)]
    h = hashlib.sha1()
    for fila in ws.iter_rows(min_row=2, values_only=True):
        h.update("|".join("" if i >= len(fila) or fila[i] in (None, "") else str(fila[i]) for i in cols).encode("utf-8"))
    return h.hexdigest()


def marcar_control(wb):
    ws = wb.create_sheet("_control")
    ws["A1"] = "No borres esta hoja: sirve para saber si el Excel fue editado."
    ws["A2"] = huella(wb["Revisión"])
    ws.sheet_state = "hidden"


def respaldar(ruta):
    """Copia el Excel actual a respaldos/. True si se puede reescribir (no editado, o la persona confirmó)."""
    if not os.path.exists(ruta):
        return True
    wb = load_workbook(ruta)
    editado = "_control" not in wb.sheetnames or wb["_control"]["A2"].value != huella(wb["Revisión"])
    carpeta = os.path.join(os.path.dirname(ruta), "respaldos")
    os.makedirs(carpeta, exist_ok=True)
    nombre, ext = os.path.splitext(os.path.basename(ruta))
    copia = os.path.join(carpeta, f"{nombre}_{datetime.now():%Y%m%d_%H%M%S}{ext}")
    shutil.copy2(ruta, copia)
    print(f"💾 Respaldo: {os.path.relpath(copia, RAIZ)}")
    if editado:
        print(f"⚠️  {os.path.relpath(ruta, RAIZ)} YA FUE EDITADO (PUNTAJE FINAL / COMENTARIO FINAL / SUBIR).\n"
              f"   Si lo reescribes, el archivo nuevo vuelve a lo que dice la IA (tu revisión queda solo en el respaldo).")
        if input("   Escribe REESCRIBIR para continuar (Enter = no tocarlo): ").strip().upper() != "REESCRIBIR":
            print("   No se tocó el Excel.")
            return False
    return True


def hoja_detalle(wb, filas):
    ws = wb.create_sheet("Detalle")
    anexar(ws, ["Prueba", "Inciso", "Nivel (pts)", "Descriptor", "IA dice cumplido", "Aceptado por el código",
               "Evidencia citada por la IA", "Razón de la IA"])
    for r in filas:
        for d in r["detalle"]:
            anexar(ws, [r["prueba"], r["inciso"], d["puntaje"], d["descriptor"], "Sí" if d["cumplido_ia"] else "No",
                       "Sí" if d["aceptado"] else "No", d["evidencia"], d["razon"]])
            if d["cumplido_ia"] and not d["aceptado"]:
                for c in range(1, 9):
                    ws.cell(ws.max_row, c).fill = ROJO
            for c in range(1, 9):
                ws.cell(ws.max_row, c).alignment = Alignment(wrap_text=True, vertical="top")
    ajustar(ws, {"A": 10, "B": 7, "C": 8, "D": 40, "E": 10, "F": 11, "G": 45, "H": 50})


def hoja_calibracion(wb, filas):
    ruta = os.path.join(BASE, "calibracion.csv")
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8-sig") as f:
        humanos = {(int(x["prueba"]), x["inciso"].strip().lower()):
                   (x["puntaje_humano"].strip(), (x.get("comentario_humano") or "").strip())
                   for x in csv.DictReader(f, delimiter=";")
                   if x.get("prueba", "").strip().isdigit() and x["puntaje_humano"].strip() != "sin corregir"}
    ws = wb.create_sheet("Calibración")
    anexar(ws, ["Prueba", "Inciso", "Tú", "IA", "Diferencia (IA − tú)", "¿Coinciden?", "Estado IA", "Alertas",
               "Tu comentario", "Comentario IA"])
    total = iguales = 0
    por_inciso = {}
    for r in filas:
        clave = (r["prueba"], r["inciso"])
        if clave not in humanos:
            continue
        h, h_com = humanos[clave]
        ia = formato_puntaje(r["nivel"], r["descuento"]) if r["puntaje"] is not None else "sin puntaje"
        hp, ip = leer_puntaje(h), leer_puntaje(ia)
        dif = ""
        if hp is None:
            ok = ip is None or r["estado"] == "REVISAR"
            coincide = "✓ (IA no puso nota)" if ok else "✗ (IA puso nota)"
        else:
            ok = ip is not None and abs(sum(hp) - sum(ip)) < 1e-6
            coincide = "✓" if ok else "✗"
            dif = (sum(ip) - sum(hp)) if ip is not None else ""
        total += 1
        iguales += ok
        est = por_inciso.setdefault(r["inciso"], {"n": 0, "ok": 0, "difs": []})
        est["n"] += 1
        est["ok"] += ok
        if dif != "":
            est["difs"].append(dif)
        anexar(ws, [r["prueba"], r["inciso"], h, ia, dif, coincide, r["estado"], ", ".join(r["alertas"]),
                   h_com, r["comentario"]])
        ws.cell(ws.max_row, 6).fill = VERDE if ok else ROJO
        for c in (8, 9, 10):
            ws.cell(ws.max_row, c).alignment = Alignment(wrap_text=True, vertical="top")
    anexar(ws, [])
    anexar(ws, ["TOTAL", f"{iguales}/{total}", f"{(iguales / total * 100) if total else 0:.0f}%"])
    anexar(ws, [])
    anexar(ws, ["Inciso", "Coinciden", "%", "Diferencia promedio", "IA da más puntos (veces)", "IA da menos (veces)"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for inciso in sorted(por_inciso):
        e = por_inciso[inciso]
        d = e["difs"]
        anexar(ws, [inciso, f"{e['ok']}/{e['n']}", f"{e['ok'] / e['n'] * 100:.0f}%",
                   round(sum(d) / len(d), 2) if d else "", sum(x > 0 for x in d), sum(x < 0 for x in d)])
    ajustar(ws, {"A": 10, "B": 9, "C": 9, "D": 11, "E": 12, "F": 14, "G": 10, "H": 40, "I": 40, "J": 40})
    return iguales, total


def hoja_filtro(wb):
    ruta = os.path.join(BASE, "filtro.csv")
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8-sig") as f:
        filas = list(csv.DictReader(f, delimiter=";"))
    ws = wb.create_sheet("Filtro")
    anexar(ws, ["Prueba", "Páginas apartadas (posibles_vacias)", "Cantidad"])
    por_prueba = {}
    for x in filas:
        if x["decision"] == "APARTADA":
            por_prueba.setdefault(x["prueba"], []).append(x["pagina"])
    for prueba in sorted({x["prueba"] for x in filas}):
        lista = por_prueba.get(prueba, [])
        anexar(ws, [int(prueba), ", ".join(lista), len(lista)])
    ajustar(ws, {"A": 10, "B": 50, "C": 10})


def main():
    global BASE
    iniciar()
    ap = argparse.ArgumentParser()
    ap.add_argument("--ia", help="carpeta de resultados, ej. agente_p3 (por defecto: todas las que haya)")
    ap.add_argument("--solo-mejoras", action="store_true",
                    help="la profe ya corrigió: SUBIR = SI solo donde la IA da más que la nota actual")
    ap.add_argument("--seccion", help="S1, S1,S2 o todas (por defecto: todas las de config.json); un Excel por sección")
    args = ap.parse_args()
    cfg = config()
    pauta = cargar_json(os.path.join(RAIZ, cfg["pauta"]))
    for nombre, base, _ in lista_secciones(cfg, args.seccion):
        BASE = base
        print(titulo_seccion(nombre))
        raiz_res = os.path.join(base, "resultados")
        fuentes = [args.ia] if args.ia else sorted(
            d for d in (os.listdir(raiz_res) if os.path.isdir(raiz_res) else []) if os.path.isdir(os.path.join(raiz_res, d)))
        if not fuentes:
            print("❌ No hay resultados todavía. Corre 2_preparar.py, corrige con el agente y guarda con guardar.py.")
            continue
        for ia in fuentes:
            revisar(cfg, pauta, nombre, base, ia, args)
    print("\nEn cada Excel: revisa las filas amarillas/rojas, ajusta PUNTAJE FINAL / COMENTARIO FINAL y pon SUBIR = SI.")


def revisar(cfg, pauta, nombre, base, ia, args):
    carpeta = os.path.join(base, "resultados", ia)
    if not os.path.isdir(carpeta):
        print(f"❌ No hay resultados en {os.path.relpath(carpeta, RAIZ)}.")
        return
    filas = resultados(carpeta, pauta, cfg["ia"].get("revisar_en_blanco", True),
                       cfg["ia"].get("regla_niveles", "mas_alto"))
    if not filas:
        print(f"   {ia}: todavía sin resultados guardados (corre guardar.py después de cada tanda).")
        return
    actuales = None
    if args.solo_mejoras:
        actuales = notas_actuales(base)
        if actuales is None:
            print(f"❌ --solo-mejoras necesita calibracion.csv. Corre: python exportar_mis_notas.py --seccion {nombre}")
            return
    wb = Workbook()
    hoja_revision(wb, filas, actuales)
    hoja_detalle(wb, filas)
    calib = hoja_calibracion(wb, filas)
    hoja_filtro(wb)
    ruta = os.path.join(base, f"revision_{ia}.xlsx")
    marcar_control(wb)
    if not respaldar(ruta):
        return
    wb.save(ruta)
    rel = os.path.relpath(ruta, RAIZ)
    ok = sum(r["estado"] == "OK" for r in filas)
    print(f"✅ {rel}: {len(filas)} filas — {ok} OK, {len(filas) - ok} para REVISAR.")
    if actuales is not None:
        mejoras = [r for r in filas if es_mejora(
            formato_puntaje(r["nivel"], r["descuento"]) if r["puntaje"] is not None else "",
            actuales.get((r["prueba"], r["inciso"]), "sin corregir"))]
        sube = sum(r["estado"] == "OK" for r in mejoras)
        print(f"⬆️  Solo mejoras: {sube} filas con SUBIR = SI y {len(mejoras) - sube} con SUBIR = REVISAR "
              f"(mejoras con alertas: revísalas y cámbialas a SI o NO). Para subirlas usa --sobrescribir.")
    if calib:
        print(f"🎯 Calibración: la IA coincide contigo en {calib[0]} de {calib[1]} incisos.")
    print(f"   Revísalo y luego: python 4_subir.py {rel}")


if __name__ == "__main__":
    main()
