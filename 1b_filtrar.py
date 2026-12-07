"""
PASO 1b — Apartar las páginas que probablemente están vacías (antes de Mathpix / la IA).

    python 1b_filtrar.py              → filtra todas las pruebas descargadas
    python 1b_filtrar.py --deshacer   → devuelve todas las páginas apartadas a su lugar
    python 1b_filtrar.py --devolver 100001 16   → devuelve UNA página que no debió apartarse

Después de filtrar crea filtro_revision.pdf: miniaturas de TODAS las páginas que no se enviarán
(portada incluida), una hoja por prueba. Revísalo antes de corregir: si ves escritura en alguna,
devuélvela con --devolver.

Cómo decide (no usa el peso del archivo: en estos escaneos una hoja vacía puede pesar MÁS que una escrita,
por el "grano" del escáner):
  1. Para cada número de página arma una "plantilla" con la mediana de todos los alumnos:
     eso es lo impreso (enunciado, QR, líneas), que es igual para todos.
  2. Cuenta los trazos que son más oscuros que la plantilla (lo que escribió el alumno),
     ignorando rayas verticales/horizontales del escáner y puntitos sueltos.
  3. Si casi no hay trazos, mueve la página a pruebas/<n>/posibles_vacias/ (NO la borra).
Necesita al menos 5 pruebas de la misma evaluación descargadas.
Deja el detalle en filtro.csv (prueba, página, tinta, decisión).
"""
import argparse
import csv
import os
import shutil

import numpy as np
from PIL import Image, ImageFilter

from comun.reglas import RAIZ, cargar_json, config, lista_secciones, paginas_utiles, titulo_seccion

BASE = RAIZ  # carpeta de la sección que se está filtrando

CARPETA_VACIAS = "posibles_vacias"
MIN_PRUEBAS = 5


def cargar(ruta, margen=0.025):
    im = Image.open(ruta).convert("L")
    w, h = im.size
    im = im.crop((int(w * margen), int(h * margen), int(w * (1 - margen)), int(h * (1 - margen)))).resize((480, 620))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2))).astype(float)
    fondo = np.asarray(Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(30))).astype(float)
    return a - fondo  # 0 = fondo del papel; negativo = más oscuro


def plantilla(imagenes):
    p = np.median(np.stack(imagenes), axis=0)
    # lo más oscuro de lo impreso en una vecindad: tolera escaneos un poco corridos
    return np.asarray(Image.fromarray(np.clip(p + 128, 0, 255).astype(np.uint8))
                      .filter(ImageFilter.MinFilter(9))).astype(float) - 128


def tinta(img, plant, sensibilidad):
    m = (plant - img) > sensibilidad
    m[:, m.mean(0) > 0.15] = False   # rayas verticales del escáner
    m[m.mean(1) > 0.15, :] = False   # rayas horizontales / borde del papel
    vecinos = (m[1:-1, 1:-1].astype(int) + m[:-2, 1:-1] + m[2:, 1:-1] + m[1:-1, :-2] + m[1:-1, 2:])
    limpio = m[1:-1, 1:-1] & (vecinos >= 3)  # descarta puntitos sueltos
    return float(limpio.mean() * 1000)       # trazos por cada mil píxeles


def deshacer(pruebas):
    n = 0
    for p in pruebas:
        carpeta = os.path.join(BASE, "pruebas", p, CARPETA_VACIAS)
        if os.path.isdir(carpeta):
            for f in os.listdir(carpeta):
                shutil.move(os.path.join(carpeta, f), os.path.join(BASE, "pruebas", p, f))
                n += 1
            os.rmdir(carpeta)
    print(f"↩️  {n} páginas devueltas a su lugar.")


def hoja_revision(pruebas, saltar, filas, fuera=()):
    """PDF con miniaturas de todo lo que NO se enviará a la IA, para revisión humana."""
    from PIL import ImageDraw, ImageFont
    def cargar_fuente(tam):
        for nombre in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):  # Windows primero; con tildes
            try:
                return ImageFont.truetype(nombre, tam)
            except OSError:
                pass
        try:
            return ImageFont.load_default(size=tam)
        except TypeError:
            return ImageFont.load_default()
    fuente, fuente_t = cargar_fuente(22), cargar_fuente(30)
    tinta_de = {(f[0], f[1]): f[2] for f in filas}
    hojas = []
    for p in pruebas:
        base = os.path.join(BASE, "pruebas", p)
        items = []
        for f in sorted(os.listdir(base)):
            if f.startswith("pag_") and f.endswith(".jpg") and int(f[4:6]) in saltar:
                items.append((int(f[4:6]), os.path.join(base, f), "siempre se salta"))
        vac = os.path.join(base, CARPETA_VACIAS)
        if os.path.isdir(vac):
            for f in sorted(os.listdir(vac)):
                n = int(f[4:6])
                items.append((n, os.path.join(vac, f), f"tinta {tinta_de.get((p, n), '?')}"))
        items.sort()
        col, fil, tw, th, m = 5, 3, 320, 414, 20
        for i in range(0, max(1, len(items)), col * fil):
            hoja = Image.new("RGB", (col * (tw + m) + m, fil * (th + 50) + 90), "white")
            d = ImageDraw.Draw(hoja)
            d.text((m, 12), f"Prueba {p} — páginas que NO se envían a la IA ({len(items)})", fill="black", font=fuente_t)
            if fuera:
                d.text((m, 50), f"Tampoco se envían (son de otras preguntas, no se muestran): págs. {', '.join(map(str, fuera))}",
                       fill="gray", font=fuente)
            for k, (n, ruta, nota) in enumerate(items[i:i + col * fil]):
                x, y = m + (k % col) * (tw + m), 80 + (k // col) * (th + 50)
                im = Image.open(ruta).convert("RGB")
                im.thumbnail((tw, th))
                hoja.paste(im, (x, y))
                d.rectangle([x, y, x + im.width, y + im.height], outline="gray")
                d.text((x, y + th + 5), f"pág. {n:02d} · {nota}", fill="black", font=fuente)
            hojas.append(hoja)
    if hojas:
        ruta = os.path.join(BASE, "filtro_revision.pdf")
        hojas[0].save(ruta, save_all=True, append_images=hojas[1:], resolution=100)
        return ruta


def devolver(prueba, pagina):
    origen = os.path.join(BASE, "pruebas", prueba, CARPETA_VACIAS, f"pag_{int(pagina):02d}.jpg")
    if not os.path.exists(origen):
        print(f"❌ No existe {origen}")
        return
    shutil.move(origen, os.path.join(BASE, "pruebas", prueba, os.path.basename(origen)))
    print(f"↩️  Prueba {prueba}, página {int(pagina):02d} devuelta: se enviará a la IA.")


def main():
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--deshacer", action="store_true")
    ap.add_argument("--devolver", nargs=2, metavar=("PRUEBA", "PAGINA"))
    ap.add_argument("--seccion", help="S1, S1,S2 o todas (por defecto: todas las de config.json)")
    args = ap.parse_args()
    for nombre, base, _ in lista_secciones(config(), args.seccion):
        BASE = base
        if args.devolver:
            if os.path.isdir(os.path.join(base, "pruebas", args.devolver[0])):
                devolver(*args.devolver)
                return
            continue
        print(titulo_seccion(nombre))
        filtrar(args)
    if args.devolver:
        print(f"❌ No encontré la prueba {args.devolver[0]} en ninguna sección.")


def filtrar(args):
    cfg = config().get("filtro", {})
    umbral = float(cfg.get("umbral_tinta", 0.5))
    sensibilidad = float(cfg.get("sensibilidad", 10))
    saltar = set(config()["ia"].get("saltar_paginas", [1]))
    cfg_total = config()
    incisos = cfg_total["incisos_a_corregir"]
    if incisos == ["todos"]:
        incisos = list(cargar_json(os.path.join(RAIZ, cfg_total["pauta"]))["incisos"])
    utiles = paginas_utiles(cfg_total, incisos)

    if not os.path.isdir(os.path.join(BASE, "pruebas")):
        print("   (sin pruebas descargadas)")
        return
    pruebas = sorted(d for d in os.listdir(os.path.join(BASE, "pruebas")) if d.isdigit())
    if args.deshacer:
        deshacer(pruebas)
        return
    if len(pruebas) < MIN_PRUEBAS:
        print(f"❌ Se necesitan al menos {MIN_PRUEBAS} pruebas descargadas para armar la plantilla (hay {len(pruebas)}).")
        return
    deshacer(pruebas)  # partir siempre desde todas las páginas (por si se corre dos veces)

    paginas = sorted({int(f[4:6]) for p in pruebas for f in os.listdir(os.path.join(BASE, "pruebas", p))
                      if f.startswith("pag_") and f.endswith(".jpg")})
    filas, apartadas = [], 0
    fuera = [n for n in paginas if n not in saltar and utiles is not None and n not in utiles]
    if fuera:
        print(f"📄 Preguntas a corregir: {', '.join(incisos)} → solo se revisan/envían las páginas "
              f"{sorted(set(utiles) & set(paginas))}. Las demás ({len(fuera)} por prueba) quedan en su lugar y NO se envían.")
    for num in paginas:
        if num in saltar or num in fuera:
            continue
        rutas = {p: os.path.join(BASE, "pruebas", p, f"pag_{num:02d}.jpg") for p in pruebas}
        rutas = {p: r for p, r in rutas.items() if os.path.exists(r)}
        if len(rutas) < MIN_PRUEBAS:
            continue
        imgs = {p: cargar(r) for p, r in rutas.items()}
        plant = plantilla(list(imgs.values()))
        for p, img in imgs.items():
            t = tinta(img, plant, sensibilidad)
            vacia = t < umbral
            filas.append([p, num, round(t, 2), "APARTADA" if vacia else "se envía"])
            if vacia:
                destino = os.path.join(BASE, "pruebas", p, CARPETA_VACIAS)
                os.makedirs(destino, exist_ok=True)
                shutil.move(rutas[p], os.path.join(destino, os.path.basename(rutas[p])))
                apartadas += 1
        print(f"  Página {num:02d}: {sum(1 for f in filas if f[1] == num and f[3] == 'APARTADA')} de {len(imgs)} apartadas")

    with open(os.path.join(BASE, "filtro.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["prueba", "pagina", "tinta", "decision"])
        w.writerows(sorted(filas, key=lambda x: (x[0], x[1])))
    total = len(filas)
    pdf = hoja_revision(pruebas, saltar, filas, fuera)
    print(f"\n✅ {apartadas} de {total} páginas apartadas en '{CARPETA_VACIAS}/' ({apartadas / total * 100:.0f}%). "
          f"Detalle en filtro.csv. Para revertir: python 1b_filtrar.py --deshacer")
    if pdf:
        print(f"👀 REVISA {os.path.relpath(pdf, RAIZ)}: ahí están todas las páginas que no se enviarán (portada incluida).\n"
              f"   Si ves escritura en alguna: python 1b_filtrar.py --devolver <prueba> <página>")


if __name__ == "__main__":
    main()
