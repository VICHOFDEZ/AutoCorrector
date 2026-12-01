"""
PASO 1b — Apartar las páginas que probablemente están vacías (antes de Mathpix / la IA).

    python 1b_filtrar.py              → filtra todas las pruebas descargadas
    python 1b_filtrar.py --deshacer   → devuelve todas las páginas apartadas a su lugar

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

from comun.reglas import RAIZ, config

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
        carpeta = os.path.join(RAIZ, "pruebas", p, CARPETA_VACIAS)
        if os.path.isdir(carpeta):
            for f in os.listdir(carpeta):
                shutil.move(os.path.join(carpeta, f), os.path.join(RAIZ, "pruebas", p, f))
                n += 1
            os.rmdir(carpeta)
    print(f"↩️  {n} páginas devueltas a su lugar.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deshacer", action="store_true")
    args = ap.parse_args()
    cfg = config().get("filtro", {})
    umbral = float(cfg.get("umbral_tinta", 0.5))
    sensibilidad = float(cfg.get("sensibilidad", 10))
    saltar = set(config()["ia"].get("saltar_paginas", [1]))

    pruebas = sorted(d for d in os.listdir(os.path.join(RAIZ, "pruebas")) if d.isdigit())
    if args.deshacer:
        deshacer(pruebas)
        return
    if len(pruebas) < MIN_PRUEBAS:
        print(f"❌ Se necesitan al menos {MIN_PRUEBAS} pruebas descargadas para armar la plantilla (hay {len(pruebas)}).")
        return
    deshacer(pruebas)  # partir siempre desde todas las páginas (por si se corre dos veces)

    paginas = sorted({int(f[4:6]) for p in pruebas for f in os.listdir(os.path.join(RAIZ, "pruebas", p))
                      if f.startswith("pag_") and f.endswith(".jpg")})
    filas, apartadas = [], 0
    for num in paginas:
        if num in saltar:
            continue
        rutas = {p: os.path.join(RAIZ, "pruebas", p, f"pag_{num:02d}.jpg") for p in pruebas}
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
                destino = os.path.join(RAIZ, "pruebas", p, CARPETA_VACIAS)
                os.makedirs(destino, exist_ok=True)
                shutil.move(rutas[p], os.path.join(destino, os.path.basename(rutas[p])))
                apartadas += 1
        print(f"  Página {num:02d}: {sum(1 for f in filas if f[1] == num and f[3] == 'APARTADA')} de {len(imgs)} apartadas")

    with open(os.path.join(RAIZ, "filtro.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["prueba", "pagina", "tinta", "decision"])
        w.writerows(sorted(filas, key=lambda x: (x[0], x[1])))
    total = len(filas)
    print(f"\n✅ {apartadas} de {total} páginas apartadas en '{CARPETA_VACIAS}/' ({apartadas / total * 100:.0f}%). "
          f"Detalle en filtro.csv. Para revertir: python 1b_filtrar.py --deshacer")


if __name__ == "__main__":
    main()
