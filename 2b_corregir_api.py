"""
PASO 2b (opcional) — Corregir con la API de Claude, pagando por uso, en vez de con un agente en el chat.
Usa las mismas tandas de 2_preparar.py y deja el mismo resultado que el agente (después: 3_revisar.py).

    python 2b_corregir_api.py                         → todas las tandas preparadas del perfil activo
    python 2b_corregir_api.py --seccion SG1,SV2 --incisos 3,4
    python 2b_corregir_api.py --batch                 → 50% más barato; tarda de minutos a horas (máx. 24 h)
    python 2b_corregir_api.py --solo-sonnet           → Sonnet también evalúa (más barato; revisa la calibración)
    python 2b_corregir_api.py --exigencia estricta --error baja --extra "criterio adicional"

Igual que el agente, en dos fases: 1) Sonnet transcribe la imagen SIN ver la pauta; 2) Opus evalúa la
transcripción con la pauta. Antes de gastar muestra el costo estimado y pide confirmación.
Lo ya corregido no se repite: si algo falla o lo detienes, vuelve a correr el mismo comando.
Con --batch puedes cerrar la ventana: el lote sigue en Anthropic y se recoge al correr el comando otra vez.
Costo real de cada llamada: secciones/<S>/costos.csv
"""
import argparse
import glob
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from PIL import Image

import guardar
from comun import api
from comun.inicio import iniciar
from comun.reglas import RAIZ, cargar_json, config, lista_secciones

ESTADO_LOTE = os.path.join(RAIZ, "_api_lote.json")
SUPUESTOS = {
    "exigencia": {
        "normal": "",
        "estricta": "Exigencia ESTRICTA: cualquier error deja el nivel sin cumplir y no hay crédito por arrastre "
                    "(esto reemplaza la regla 10 de ERROR DE ARRASTRE).",
        "flexible": "Exigencia FLEXIBLE: los errores que no cambian el resultado final no se descuentan.",
    },
    "error": {
        "menos1": "",
        "baja": "Error de cálculo con el resto coherente: NO cumple ese nivel (baja al nivel anterior) en vez de -1.",
        "nada": "Error de cálculo con el resto coherente: sin descuento, solo cuenta el método.",
    },
}


# ───────────────────────────── qué hay que corregir ─────────────────────────────
def pregunta_de(inciso):
    m = re.match(r"\d+", str(inciso))
    return m.group(0) if m else str(inciso)


def cid(seccion, preg, prueba):
    return f"{seccion or 'x'}-{preg}-{prueba}"


def items(cfg, seccion_pedida, preguntas):
    """Una entrada por prueba de cada tanda preparada (tandas.json de 2_preparar.py)."""
    salida = []
    for nombre, base, _ in lista_secciones(cfg, seccion_pedida):
        for manif in sorted(glob.glob(os.path.join(base, "preparadas", "p*", "tandas.json"))):
            m = cargar_json(manif)
            if preguntas and str(m["pregunta"]) not in preguntas:
                continue
            carpeta_img = os.path.dirname(manif)
            carpeta_res = os.path.join(RAIZ, m["carpeta_respuestas"])
            for t in m["tandas"]:
                for p in t["pruebas"]:
                    res = os.path.join(carpeta_res, str(p["prueba"]))
                    salida.append({
                        "id": cid(nombre, m["pregunta"], p["prueba"]), "seccion": nombre, "base": base,
                        "pregunta": str(m["pregunta"]), "prueba": str(p["prueba"]), "incisos": p["incisos"],
                        "tanda": t["tanda"], "archivo_tanda": os.path.join(carpeta_res, t["archivo_respuesta"]),
                        "pauta": m["pauta"], "imagenes": [os.path.join(carpeta_img, p["imagen"])]
                        + ([os.path.join(carpeta_img, p["imagen_extra"])] if p.get("imagen_extra") else []),
                        "paginas": p.get("paginas", []), "paginas_extra": p.get("paginas_extra", []),
                        "lectura": os.path.join(res, "_api_lectura.json"),
                        "evaluacion_api": os.path.join(res, "_api_evaluacion.json"),
                        "hecha": os.path.exists(os.path.join(res, "evaluacion.json"))})
    return salida


def respondidos(lectura):
    return [i for i, l in lectura.get("respuestas", {}).items() if l.get("estado") == "respondida"]


# ───────────────────────────── prompts ─────────────────────────────
def leer(rel):
    with open(os.path.join(RAIZ, rel), encoding="utf-8") as f:
        return f.read()


def sistema_lectura():
    return leer("prompts/transcribir.md")


_pautas = {}


def criterios_generales():
    """criterios/generales.md y criterios/propios.md (si existen): decisiones de calibración para cualquier prueba."""
    texto = ""
    for nombre in ("generales.md", "propios.md"):
        ruta = os.path.join(RAIZ, "criterios", nombre)
        if os.path.exists(ruta):
            texto += f"\n\nCRITERIOS ({nombre}):\n" + leer(f"criterios/{nombre}")
    return texto


def sistema_evaluacion(it, args):
    clave = (it["pauta"], it["pregunta"])
    if clave not in _pautas:
        pauta = cargar_json(os.path.join(RAIZ, it["pauta"]))
        incs = {k: v for k, v in pauta["incisos"].items() if pregunta_de(k) == it["pregunta"]}
        extra = [SUPUESTOS["exigencia"][args.exigencia], SUPUESTOS["error"][args.error]]
        if args.extra:
            extra.append("Criterio extra del ayudante: " + args.extra)
        extra = [e for e in extra if e]
        texto = leer("prompts/evaluar.md") + criterios_generales()
        if extra:
            texto += "\n\nSUPUESTOS DEL AYUDANTE (mandan sobre las reglas de arriba):\n- " + "\n- ".join(extra)
        texto += ("\n\nPAUTA (" + str(pauta.get("nombre", "")) + "), incisos de la pregunta " + it["pregunta"] + ":\n"
                  + json.dumps(incs, ensure_ascii=False, indent=1))
        _pautas[clave] = texto
    return _pautas[clave]


def contenido_lectura(it):
    c = [api.imagen(r) for r in it["imagenes"]]
    texto = (f"Transcribe SOLO los incisos {', '.join(it['incisos'])}. La imagen 1 tiene las páginas "
             f"{it['paginas']} (hoja y reverso lado a lado, en orden).")
    if it["paginas_extra"]:
        texto += f" La imagen 2 es la Hoja Extra (páginas {it['paginas_extra']})."
    return c + [{"type": "text", "text": texto + " Responde SOLO con el JSON."}]


def contenido_evaluacion(it, lectura):
    incs = respondidos(lectura)
    trans = {i: lectura["respuestas"][i] for i in incs}
    return [{"type": "text", "text": f"Evalúa los incisos {', '.join(incs)}. TRANSCRIPCIÓN del estudiante "
                                     f"(Fase 1):\n{json.dumps(trans, ensure_ascii=False, indent=1)}\n\n"
                                     "Responde SOLO con el JSON."}]


# ───────────────────────────── estimación ─────────────────────────────
def tokens_imagen(ruta):
    with Image.open(ruta) as im:
        w, h = im.size
    f = min(1.0, 2576 / max(w, h))
    t = math.ceil(w * f / 28) * math.ceil(h * f / 28)
    return min(t, 4784)


def estimar(pend1, pend2_aprox, args, modelos):
    s1 = len(sistema_lectura()) / 3.2
    uso1 = {"input_tokens": sum(tokens_imagen(r) for it in pend1 for r in it["imagenes"]) + 150 * len(pend1),
            "cache_read_input_tokens": s1 * len(pend1), "output_tokens": 1200 * len(pend1)}
    s2 = 12000 / 3.2   # evaluar.md + pauta de una pregunta, aprox.
    uso2 = {"input_tokens": 800 * pend2_aprox, "cache_read_input_tokens": s2 * pend2_aprox,
            "output_tokens": 2500 * pend2_aprox}
    return api.costo(modelos[0], uso1, args.batch) + api.costo(modelos[1], uso2, args.batch)


# ───────────────────────────── ejecutar una fase ─────────────────────────────
def guardar_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def procesar_respuesta(fase, it, mensaje, modelo, batch, costos):
    """Guarda el JSON de la fase. Devuelve True si quedó bien."""
    costos.setdefault(it["base"], []).append((it["prueba"], it["pregunta"], fase, modelo,
                                              mensaje.get("usage", {}), batch))
    try:
        datos = api.extraer_json(api.texto_de(mensaje))
        if fase == 1:
            if not isinstance(datos.get("respuestas"), dict):
                raise ValueError("falta \"respuestas\"")
            guardar_json(it["lectura"], datos)
        else:
            guardar_json(it["evaluacion_api"], datos)
        return True
    except (ValueError, json.JSONDecodeError) as e:
        print(f"   ❌ {it['id']} (fase {fase}): la respuesta no se pudo leer: {e}")
        return False


def fase_normal(fase, lista, cuerpos, cliente, modelo, hilos, costos):
    ok = 0
    with ThreadPoolExecutor(max_workers=hilos) as ex:
        futuros = {ex.submit(cliente.mensaje, cuerpos[it["id"]]): it for it in lista}
        for k, fut in enumerate(as_completed(futuros), 1):
            it = futuros[fut]
            try:
                ok += procesar_respuesta(fase, it, fut.result(), modelo, False, costos)
            except Exception as e:   # una prueba que falla no detiene las demás; se repite al correr otra vez
                print(f"   ❌ {it['id']} (fase {fase}): {type(e).__name__}: {e}")
            print(f"   Fase {fase}: {k}/{len(lista)}", end="\r")
    print(f"   Fase {fase}: {ok}/{len(lista)} listas" + " " * 20)


def esperar_lote(cliente, estado):
    print(f"   Lote {estado['id']} (fase {estado['fase']}) enviado el {estado['creado']}. Reviso cada minuto.")
    print("   Puedes cerrar esta ventana: el lote sigue en Anthropic. Para recogerlo, vuelve a correr el mismo comando.")
    try:
        while True:
            info = cliente.estado_lote(estado["id"])
            n = info.get("request_counts", {})
            print(f"   {datetime.now():%H:%M} · en proceso {n.get('processing', 0)} · listas {n.get('succeeded', 0)} "
                  f"· con error {n.get('errored', 0) + n.get('expired', 0) + n.get('canceled', 0)}", end="\r")
            if info.get("processing_status") == "ended":
                print()
                return info
            time.sleep(60)
    except KeyboardInterrupt:
        print("\n⏹️  Lo detuviste, pero el lote sigue en Anthropic. Vuelve a correr el mismo comando para recogerlo "
              "(no se cobra de nuevo).")
        sys.exit(0)


def recoger_lote(cliente, estado, por_id, costos):
    info = esperar_lote(cliente, estado)
    ok = mal = 0
    for custom_id, tipo, msg in cliente.resultados_lote(estado["id"], info):
        it = por_id.get(custom_id)
        if not it:
            continue
        if tipo == "succeeded" and procesar_respuesta(estado["fase"], it, msg, estado["modelo"], True, costos):
            ok += 1
        else:
            mal += 1
            if tipo != "succeeded":
                print(f"   ❌ {custom_id}: {tipo} {json.dumps(msg, ensure_ascii=False)[:300] if msg else ''}")
    os.remove(ESTADO_LOTE)
    print(f"   Fase {estado['fase']}: {ok} listas" + (f" · {mal} con error (vuelve a correr el comando)" if mal else ""))


def fase_batch(fase, lista, cuerpos, cliente, modelo, por_id, costos):
    lote = cliente.crear_lote([(it["id"], cuerpos[it["id"]]) for it in lista])
    estado = {"id": lote, "fase": fase, "modelo": modelo, "creado": datetime.now().strftime("%Y-%m-%d %H:%M")}
    guardar_json(ESTADO_LOTE, estado)
    recoger_lote(cliente, estado, por_id, costos)


def cerrar_costos(costos):
    """Anota en costos.csv lo gastado hasta ahora (por si después algo falla) y lo devuelve en USD."""
    total = sum(api.anotar_costo(base, filas) for base, filas in costos.items())
    costos.clear()
    return total


# ───────────────────────────── armar tandas ─────────────────────────────
def armar_tandas(todos):
    """Junta lectura + evaluación en el archivo de tanda (mismo formato del agente) y lo guarda con guardar.py."""
    por_archivo = {}
    for it in todos:
        if it["hecha"] or not os.path.exists(it["lectura"]):
            continue
        lectura = cargar_json(it["lectura"])
        if respondidos(lectura) and not os.path.exists(it["evaluacion_api"]):
            continue
        ev = cargar_json(it["evaluacion_api"]) if os.path.exists(it["evaluacion_api"]) else {}
        por_archivo.setdefault((it["archivo_tanda"], it["tanda"]), {})[it["prueba"]] = {
            "lectura": lectura.get("respuestas", {}), "evaluacion": ev}
    for (ruta, numero), pruebas in sorted(por_archivo.items()):
        datos = cargar_json(ruta) if os.path.exists(ruta) else {"tanda": numero, "pruebas": {}}
        datos["pruebas"].update(pruebas)
        guardar_json(ruta, datos)
        guardar.guardar_tanda(ruta)
    return {os.path.basename(os.path.dirname(r)) for r, _ in por_archivo}


# ───────────────────────────── principal ─────────────────────────────
def main():
    iniciar()
    ap = argparse.ArgumentParser(description="Corregir con la API de Claude (pago por uso)")
    ap.add_argument("--seccion", help="SG1, SG1,SV2 o todas (por defecto: todas las del perfil)")
    ap.add_argument("--incisos", help="preguntas a corregir, ej. 3,4 (por defecto: todas las preparadas)")
    ap.add_argument("--batch", action="store_true", help="50%% más barato; los resultados tardan (máx. 24 h)")
    ap.add_argument("--solo-sonnet", action="store_true", help="Sonnet también evalúa (más barato)")
    ap.add_argument("--exigencia", choices=SUPUESTOS["exigencia"], default="normal")
    ap.add_argument("--error", choices=SUPUESTOS["error"], default="menos1")
    ap.add_argument("--extra", default="", help="criterio extra para la evaluación")
    ap.add_argument("--si", action="store_true", help="no pedir confirmación del costo")
    args = ap.parse_args()

    cfg = config()
    conf = cfg.get("ia", {}).get("api", {})
    m_lect = conf.get("modelo_lectura", "claude-sonnet-5-5")
    m_eval = m_lect if args.solo_sonnet else conf.get("modelo_evaluacion", "claude-opus-5-5")
    esf_lect, esf_eval = conf.get("esfuerzo_lectura", "medium"), conf.get("esfuerzo_evaluacion", "medium")
    max_tok, hilos = int(conf.get("max_tokens", 16000)), int(conf.get("hilos", 4))
    preguntas = {pregunta_de(x) for x in args.incisos.split(",")} if args.incisos else None

    cliente = api.Cliente()
    costos = {}

    # ¿Quedó un lote pendiente de una vez anterior? Se recoge primero (ya está pagado).
    if os.path.exists(ESTADO_LOTE):
        estado = cargar_json(ESTADO_LOTE)
        print(f"📦 Hay un lote pendiente de la fase {estado['fase']}: lo recojo antes de seguir.")
        por_id = {it["id"]: it for it in items(cfg, None, None)}
        recoger_lote(cliente, estado, por_id, costos)
    gastado = cerrar_costos(costos)

    todos = items(cfg, args.seccion, preguntas)
    if not todos:
        raise SystemExit("❌ No hay tandas preparadas. Corre primero: python 2_preparar.py (con la misma --seccion).")
    por_id = {it["id"]: it for it in todos}
    pend1 = [it for it in todos if not it["hecha"] and not os.path.exists(it["lectura"])]
    pend2 = [it for it in todos if not it["hecha"] and os.path.exists(it["lectura"])
             and not os.path.exists(it["evaluacion_api"]) and respondidos(cargar_json(it["lectura"]))]

    if pend1 or pend2:
        est = estimar(pend1, len(pend1) + len(pend2), args, (m_lect, m_eval))
        print(f"\n🧮 Por corregir: {len(pend1)} pruebas por leer y {len(pend2)} ya leídas por evaluar.")
        print(f"   Modelos: lee {m_lect} · evalúa {m_eval} · modo {'Batch (−50%)' if args.batch else 'normal'}")
        print(f"   Costo estimado: ≈ US${est:.2f} (aprox.; el real queda en costos.csv)")
        if not args.si and input("¿Sigo? Se cobra en tu cuenta de la API [s/N]: ").strip().lower() != "s":
            raise SystemExit("Cancelado. No se gastó nada.")

    if pend1:
        print(f"\n📖 Fase 1 — leer ({m_lect})")
        sis = sistema_lectura()
        cuerpos = {it["id"]: api.cuerpo(m_lect, sis, contenido_lectura(it), esf_lect, max_tok) for it in pend1}
        (fase_batch(1, pend1, cuerpos, cliente, m_lect, por_id, costos) if args.batch
         else fase_normal(1, pend1, cuerpos, cliente, m_lect, hilos, costos))
        gastado += cerrar_costos(costos)

    pend2 = [it for it in todos if not it["hecha"] and os.path.exists(it["lectura"])
             and not os.path.exists(it["evaluacion_api"]) and respondidos(cargar_json(it["lectura"]))]
    if pend2:
        print(f"\n🧑‍🏫 Fase 2 — evaluar con la pauta ({m_eval})")
        cuerpos = {it["id"]: api.cuerpo(m_eval, sistema_evaluacion(it, args),
                                        contenido_evaluacion(it, cargar_json(it["lectura"])), esf_eval, max_tok)
                   for it in pend2}
        (fase_batch(2, pend2, cuerpos, cliente, m_eval, por_id, costos) if args.batch
         else fase_normal(2, pend2, cuerpos, cliente, m_eval, hilos, costos))
        gastado += cerrar_costos(costos)

    print(f"\n💵 Costo de esta corrida: US${gastado:.2f} (detalle en costos.csv de cada sección)\n")
    carpetas = armar_tandas(todos)
    if carpetas:
        print("\nSigue con:")
        for c in sorted(carpetas):
            print(f"   python 3_revisar.py --ia {c}" + (f" --seccion {args.seccion}" if args.seccion else ""))
    else:
        print("No hay nada nuevo para armar.")


if __name__ == "__main__":
    main()
