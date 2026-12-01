"""
PASO 1 — Descargar las pruebas desde WebC.

    python 1_descargar.py todas                 → todas las pruebas de la lista (usa url_lista de config.json)
    python 1_descargar.py 351428 351429         → solo esas pruebas

Resultado: una carpeta por prueba en pruebas/<numero>/ con pag_01.jpg, pag_02.jpg, ...
Las pruebas que ya están descargadas no se vuelven a bajar.
"""
import json
import os
import sys

from comun.emarking import pedir_sesion
from comun.reglas import RAIZ, config


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    em = pedir_sesion()

    if args[0].lower() == "todas":
        url = config()["emarking"]["url_lista"]
        if url.startswith("PEGA_AQUI"):
            print("❌ Primero pega en config.json → emarking → url_lista la URL de la página con la lista de pruebas.")
            return
        numeros = em.lista_de_pruebas(url)
        print(f"📋 Encontré {len(numeros)} pruebas en la lista.")
    else:
        numeros = [int(a) for a in args if a.isdigit()]

    for i, n in enumerate(numeros, 1):
        carpeta = os.path.join(RAIZ, "pruebas", str(n))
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
                print(f"[{i}/{len(numeros)}] Prueba {n}: ⚠️ no encontré imágenes. Revisa pruebas/{n}/_paginas_crudo.json")
                continue
            for p, url in enumerate(urls, 1):
                with open(os.path.join(carpeta, f"pag_{p:02d}.jpg"), "wb") as f:
                    f.write(em.bajar(url))
            open(os.path.join(carpeta, "_listo"), "w").close()
            print(f"[{i}/{len(numeros)}] Prueba {n}: ✅ {len(urls)} páginas")
        except Exception as e:
            print(f"[{i}/{len(numeros)}] Prueba {n}: ❌ {e}")

    print("\nListo. Recuerda cerrar sesión en WebC si ya no la usas.")


if __name__ == "__main__":
    main()
