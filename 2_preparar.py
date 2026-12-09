"""
PASO 2 — Preparar las tandas para el agente (Claude, Antigravity u otra IA). No usa API ni internet.

    python 2_preparar.py                         → todas las secciones y preguntas del perfil
    python 2_preparar.py --seccion SG1           → solo esa sección
    python 2_preparar.py --incisos 3             → solo la pregunta 3 (sin tocar el perfil)
    python 2_preparar.py --pendientes            → solo lo de pendientes.csv (la profe ya corrigió; ver pendientes_profe.py)
    python 2_preparar.py 100004 100005 --seccion SG1   → solo esas pruebas

Por cada pregunta P deja, en secciones/<S>/:
  preparadas/p<P>/<prueba>.jpg   → la página completa en gris y con más contraste; hoja y reverso en UNA imagen
  preparadas/p<P>/tandas.json    → qué pruebas van en cada tanda (config.json → ia → tamano_tanda)
  resultados/agente_p<P>/        → aquí el agente guarda una respuesta por tanda (tanda_01.json, ...)
Las respuestas en blanco las detecta el PC (todas sus páginas quedaron apartadas por 1b_filtrar.py):
se anotan solas como "en_blanco" y no se le mandan al agente (no gastan uso).
Al final muestra el mensaje exacto que hay que pegarle al agente.
"""
import argparse
import csv
import json
import os
import re

from comun.imagenes import guardar, juntar, procesar
from comun.inicio import iniciar
from comun.reglas import (RAIZ, _rango, cargar_json, config, incisos_pedidos, lista_secciones, numeros_en,
                          saltar_paginas, titulo_seccion)

VACIAS = "posibles_vacias"


def pregunta_de(inciso):
    m = re.match(r"\d+", inciso)
    return m.group(0) if m else inciso


def paginas_de(cfg, pregunta, incisos):
    """Páginas de una pregunta según el perfil (por pregunta o por inciso). None = no está en la tabla."""
    tabla = {str(k).lower(): v for k, v in (cfg.get("paginas") or {}).items() if not str(k).startswith("_")}
    if pregunta in tabla:
        return sorted(_rango(tabla[pregunta]))
    if all(i in tabla for i in incisos):
        return sorted(set().union(*(_rango(tabla[i]) for i in incisos)))
    return None


def ruta_pagina(carpeta, n):
    for sub in ("", VACIAS):
        r = os.path.join(carpeta, sub, f"pag_{n:02d}.jpg")
        if os.path.exists(r):
            return r, bool(sub)
    return None, False


def leer_pendientes(base):
    ruta = os.path.join(base, "pendientes.csv")
    if not os.path.exists(ruta):
        raise SystemExit(f"❌ Falta {os.path.relpath(ruta, RAIZ)}. Corre primero: python exportar_mis_notas.py "
                         f"y luego python pendientes_profe.py")
    with open(ruta, encoding="utf-8-sig") as f:
        return {(int(x["prueba"]), x["inciso"].strip().lower()) for x in csv.DictReader(f, delimiter=";")}


def imagen_de(paginas, procesar_img, lado):
    imgs = []
    for r in paginas:
        if procesar_img:
            imgs.append(procesar(r, lado))
        else:
            from PIL import Image
            im = Image.open(r).convert("L")
            im.thumbnail((lado, lado))
            imgs.append(im)
    # de a dos por fila (hoja | reverso); si hay más páginas, filas hacia abajo
    filas = [juntar(imgs[i:i + 2]) for i in range(0, len(imgs), 2)]
    if len(filas) == 1:
        return filas[0]
    from PIL import Image
    lienzo = Image.new("L", (max(f.width for f in filas), sum(f.height for f in filas) + 12 * (len(filas) - 1)), 255)
    y = 0
    for f in filas:
        lienzo.paste(f, (0, y))
        y += f.height + 12
    return lienzo


def anotar_en_blanco(carpeta_res, prueba, incisos, paginas):
    destino = os.path.join(carpeta_res, str(prueba))
    os.makedirs(destino, exist_ok=True)
    lectura = {"respuestas": {i: {"estado": "en_blanco", "paginas": paginas, "transcripcion": "",
                                  "partes_ilegibles": 0, "fuente": "PC (páginas sin escritura)"} for i in incisos}}
    with open(os.path.join(destino, "lectura1.json"), "w", encoding="utf-8") as f:
        json.dump(lectura, f, ensure_ascii=False, indent=1)
    with open(os.path.join(destino, "evaluacion.json"), "w", encoding="utf-8") as f:
        json.dump({}, f)


def preparar_seccion(nombre, base, cfg, pauta, incisos, args):
    pruebas = numeros_en(base)
    if args.pruebas:
        pruebas = [p for p in pruebas if p in args.pruebas]
    if not pruebas:
        print("   (sin pruebas descargadas: corre 1_descargar.py)")
        return []
    pendientes = leer_pendientes(base) if args.pendientes else None
    saltar = saltar_paginas(cfg)
    im_cfg = cfg.get("imagenes", {})
    procesar_img, lado = im_cfg.get("procesar", True), int(im_cfg.get("lado", 1400))
    tam = max(1, int(cfg["ia"].get("tamano_tanda", 10)))
    extra = sorted(_rango((cfg.get("paginas") or {}).get("extra", "")))
    mensajes = []

    por_pregunta = {}
    for i in incisos:
        por_pregunta.setdefault(pregunta_de(i), []).append(i)

    for preg, incs in por_pregunta.items():
        pags = paginas_de(cfg, preg, incs)
        carpeta_img = os.path.join(base, "preparadas", f"p{preg}")
        carpeta_res = os.path.join(base, "resultados", f"agente_p{preg}")
        os.makedirs(carpeta_img, exist_ok=True)
        os.makedirs(carpeta_res, exist_ok=True)
        a_enviar, blancos, ya = [], 0, 0
        for p in pruebas:
            incs_p = [i for i in incs if pendientes is None or (p, i) in pendientes]
            if not incs_p:
                continue
            if os.path.exists(os.path.join(carpeta_res, str(p), "evaluacion.json")):
                ya += 1
                continue
            carpeta = os.path.join(base, "pruebas", str(p))
            lista = pags if pags is not None else sorted(
                int(f[4:6]) for sub in ("", VACIAS) if os.path.isdir(os.path.join(carpeta, sub))
                for f in os.listdir(os.path.join(carpeta, sub)) if re.fullmatch(r"pag_\d\d\.jpg", f))
            lista = [n for n in lista if n not in saltar]
            rutas = [ruta_pagina(carpeta, n) for n in lista]
            con_escritura = [(n, r) for n, (r, vacia) in zip(lista, rutas) if r and not vacia]
            extra_escrita = [(n, r) for n in extra for r, vacia in [ruta_pagina(carpeta, n)] if r and not vacia]
            if pags is not None and not con_escritura and not extra_escrita:
                anotar_en_blanco(carpeta_res, p, incs_p, lista)   # punto 3: lo decide el PC, sin gastar IA
                blancos += 1
                continue
            usadas = con_escritura or [(n, r) for n, (r, _) in zip(lista, rutas) if r]
            img = imagen_de([r for _, r in usadas], procesar_img, lado)
            guardar(img, os.path.join(carpeta_img, f"{p}.jpg"))
            item = {"prueba": p, "incisos": incs_p, "imagen": f"{p}.jpg", "paginas": [n for n, _ in usadas]}
            if extra_escrita:
                guardar(imagen_de([r for _, r in extra_escrita], procesar_img, lado),
                        os.path.join(carpeta_img, f"{p}_extra.jpg"))
                item.update(imagen_extra=f"{p}_extra.jpg", paginas_extra=[n for n, _ in extra_escrita])
            a_enviar.append(item)

        tandas = [{"tanda": k + 1, "archivo_respuesta": f"tanda_{k + 1:02d}.json", "pruebas": a_enviar[i:i + tam]}
                  for k, i in enumerate(range(0, len(a_enviar), tam))]
        manifiesto = {"seccion": nombre, "pregunta": preg, "incisos": incs, "pauta": cfg["pauta"],
                      "carpeta_respuestas": os.path.relpath(carpeta_res, RAIZ).replace("\\", "/"), "tandas": tandas}
        with open(os.path.join(carpeta_img, "tandas.json"), "w", encoding="utf-8") as f:
            json.dump(manifiesto, f, ensure_ascii=False, indent=1)
        print(f"  Pregunta {preg}: {len(a_enviar)} pruebas para el agente en {len(tandas)} tanda(s) · "
              f"{blancos} en blanco (detectadas por el PC) · {ya} ya corregidas")
        if pags is None:
            print(f"    ⚠️ La pregunta {preg} no está en \"paginas\" del perfil: se mandan todas las páginas "
                  f"(más uso). Arma el mapa con: python mosaico.py")
        if tandas:
            mensajes.append(os.path.relpath(os.path.join(carpeta_img, "tandas.json"), RAIZ).replace("\\", "/"))
    return mensajes


def main():
    iniciar()
    ap = argparse.ArgumentParser(description="Prepara imágenes y tandas para el agente")
    ap.add_argument("pruebas", nargs="*", type=int)
    ap.add_argument("--seccion", help="SG1, SG1,SV2 o todas (por defecto: todas las del perfil)")
    ap.add_argument("--incisos", help="ej. 3 o 3a,3b (por defecto: incisos_a_corregir del perfil)")
    ap.add_argument("--pendientes", action="store_true", help="solo lo de pendientes.csv (profe ya corrigió)")
    args = ap.parse_args()
    cfg = config()
    pauta = cargar_json(os.path.join(RAIZ, cfg["pauta"]))
    incisos = [x.strip().lower() for x in args.incisos.split(",")] if args.incisos else incisos_pedidos(cfg, pauta)
    faltan = [i for i in incisos if i not in pauta["incisos"]]
    if faltan:
        raise SystemExit(f"❌ Estos incisos no están en la pauta {cfg['pauta']}: {faltan}. Los que hay: {list(pauta['incisos'])}")
    secciones = lista_secciones(cfg, args.seccion)
    if args.pruebas and len(secciones) > 1:
        raise SystemExit("❌ Para pruebas sueltas indica la sección, ej: python 2_preparar.py 100004 --seccion SG1")
    manifiestos = []
    for nombre, base, _ in secciones:
        print(titulo_seccion(nombre))
        manifiestos += preparar_seccion(nombre, base, cfg, pauta, incisos, args)
    if not manifiestos:
        print("\n✅ No hay nada pendiente para el agente. Arma el Excel con: python 3_revisar.py --ia agente_p<N>")
        return
    herramienta = cfg["ia"].get("herramienta", "claude")
    print("\n📋 Pégale esto al agente (un chat nuevo por pregunta ahorra uso):\n")
    for m in manifiestos:
        print(f"   Lee INSTRUCCIONES_AGENTE.md y corrige todas las tandas de {m}")
    print(f"\n   Herramienta configurada: {herramienta} → modelos recomendados en INSTRUCCIONES_AGENTE.md")
    print(f"\n💳 O, sin chat y pagando por uso: python 2b_corregir_api.py"
          + (f" --seccion {args.seccion}" if args.seccion else "") + (f" --incisos {args.incisos}" if args.incisos else "")
          + "   (--batch = 50% más barato)")


if __name__ == "__main__":
    main()
