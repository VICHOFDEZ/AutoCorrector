"""
PASO 1 — Descargar las pruebas desde WebC.

    python 1_descargar.py todas                 → todas las pruebas de la lista (usa url_lista de config.json)
    python 1_descargar.py 100001 100001         → solo esas pruebas
Con secciones en config.json: --seccion S1 (solo esa) · sin --seccion = todas, cada una en secciones/<nombre>/

Resultado: una carpeta por prueba en pruebas/<numero>/ con pag_01.jpg, pag_02.jpg, ...
Las pruebas que ya están descargadas no se vuelven a bajar.
"""
import argparse
import json
import os

from comun.emarking import pedir_sesion
from comun.inicio import iniciar, recordar_cerrar_sesion
from comun.reglas import config, lista_secciones, titulo_seccion


def descargar(em, numeros, base):
    for i, n in enumerate(numeros, 1):
        carpeta = os.path.join(base, "pruebas", str(n))
        if os.path.exists(os.path.join(carpeta, "_listo")):
            print(f"[{i}/{len(numeros)}] Prueba {n}: ya estaba descargada.")
            continue
        os.makedirs(carpeta, exist_ok=True)
        try:
            with open(os.path.join(carpeta, "_rubrica.json"), "w", encoding="utf-8") as f:
                json.dump(em.info(n), f, ensure_ascii=False, indent=1)
            urls, crudo = em.urls_paginas(n)
            if not urls:
                with open(os.path.join(carpeta, "_paginas_crudo.json"), "w", encoding="utf-8") as f:
                    json.dump(crudo, f, ensure_ascii=False, indent=1)
                print(f"[{i}/{len(numeros)}] Prueba {n}: ⚠️ no encontré imágenes. Revisa {carpeta}/_paginas_crudo.json")
                continue
            for p, url in enumerate(urls, 1):
                with open(os.path.join(carpeta, f"pag_{p:02d}.jpg"), "wb") as f:
                    f.write(em.bajar(url))
            open(os.path.join(carpeta, "_listo"), "w").close()
            print(f"[{i}/{len(numeros)}] Prueba {n}: ✅ {len(urls)} páginas")
        except Exception as e:
            print(f"[{i}/{len(numeros)}] Prueba {n}: ❌ {e}")


def main():
    iniciar()
    ap = argparse.ArgumentParser(description="Descargar pruebas desde WebC")
    ap.add_argument("que", nargs="+", help='"todas" o números de prueba')
    ap.add_argument("--seccion", help="S1, S1,S2 o todas (por defecto: todas las de config.json)")
    args = ap.parse_args()
    secciones = lista_secciones(config(), args.seccion)
    todas = args.que[0].lower() == "todas"
    if not todas and len(secciones) > 1:
        print("❌ Para bajar pruebas sueltas indica la sección, ej: python 1_descargar.py 100001 --seccion S1")
        return
    for nombre, _, url in secciones:
        if todas and (not url or url.startswith("PEGA_AQUI")):
            print(f"❌ Falta la URL de la lista{' de la sección ' + nombre if nombre else ''} en config.json → emarking.")
            return
    em = pedir_sesion()
    for nombre, base, url in secciones:
        print(titulo_seccion(nombre))
        if todas:
            numeros = em.lista_de_pruebas(url)
            print(f"📋 Encontré {len(numeros)} pruebas en la lista.")
        else:
            numeros = [int(a) for a in args.que if a.isdigit()]
        descargar(em, numeros, base)
    print("\nListo.")
    recordar_cerrar_sesion()


if __name__ == "__main__":
    main()
