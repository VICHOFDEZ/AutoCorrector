"""
PASO 2 — Corregir con IA por API.

CLAUDE (recomendado) — en lote, 50% más barato:
    python 2_corregir.py --ia claude             → envía lo pendiente o revisa cómo va (córrelo de nuevo cuando quieras)
    python 2_corregir.py --ia claude --esperar   → envía y se queda esperando hasta terminar todo (deja el PC prendido)
    python 2_corregir.py --ia claude --rapido    → sin lote: ~20-30 min para todo el curso, cuesta el doble
GEMINI (directo, una prueba a la vez):
    python 2_corregir.py --ia gemini

Otras opciones:  351428 351429 (solo esas pruebas) · --incisos 3a,3b ("todos" = todos) · --rehacer (borra y vuelve a corregir)
                 --solo-evaluar (rehace SOLO la evaluación, reusando las lecturas: sirve para calibrar reglas barato)

Qué hace, por prueba (las páginas apartadas por 1b_filtrar.py y la portada NO se envían):
  A) Lectura 1 (Claude Opus, esfuerzo medio): transcribe el manuscrito SIN ver la pauta.
  B) Lectura 2 de control (Claude Sonnet): otra transcripción independiente; si no coinciden → REVISAR.
  C) Evaluación (Claude Opus): compara SOLO el texto transcrito con la pauta; dice qué niveles cumple y con qué evidencia.
Con Claude en lote, A y B van en un primer lote y C en un segundo lote (automático).
Todo queda en resultados/<ia>/<prueba>/ y el costo de cada paso en costos.csv. El puntaje lo calcula 3_revisar.py.
"""
import argparse
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from comun.ia import IA, cuerpo_claude, extraer_json, imagen_b64, texto_de_mensaje
from comun.reglas import RAIZ, cargar_json, config

CLAUDE_POR_DEFECTO = {
    "lectura": {"modelo": "claude-opus-5-5", "esfuerzo": "medium"},
    "control": {"modelo": "claude-sonnet-5-5", "esfuerzo": "medium"},
    "evaluacion": {"modelo": "claude-opus-5-5", "esfuerzo": "medium"},
}


# --------------------------------------------------------------------------- utilidades

def leer_prompt(nombre):
    with open(os.path.join(RAIZ, "prompts", nombre), encoding="utf-8") as f:
        return f.read()


def guardar(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def bloques_pauta(pauta, incisos):
    partes = []
    for i in incisos:
        p = pauta["incisos"][i]
        niveles = "\n".join(f"- {n['puntaje']} pts: {n['descriptor']}" for n in p["niveles"])
        partes.append(f"### Inciso {i}\nEnunciado: {p['enunciado']}\nSolución de la pauta: {p['solucion']}\n"
                      f"Respuestas equivalentes aceptadas: {p.get('respuestas_equivalentes') or '-'}\n"
                      f"Niveles (acumulativos):\n{niveles}")
    return "\n\n".join(partes)


def paginas_de(numero, cfg):
    """Páginas que SÍ se envían: las que están en la carpeta (no las de posibles_vacias) menos saltar_paginas."""
    carpeta = os.path.join(RAIZ, "pruebas", str(numero))
    saltar = set(cfg["ia"].get("saltar_paginas", [1]))
    pags = sorted(f for f in os.listdir(carpeta) if f.startswith("pag_") and f.endswith(".jpg"))
    return [(int(f[4:6]), os.path.join(carpeta, f)) for f in pags if int(f[4:6]) not in saltar]


def entrada_lectura(numero, cfg, incisos):
    pags = paginas_de(numero, cfg)
    texto = "\n".join(f"Imagen {k}: Página {num}" for k, (num, _) in enumerate(pags, 1))
    imgs = [imagen_b64(r, cfg["ia"].get("lado_max_imagen", 1600)) for _, r in pags]
    sistema = leer_prompt("transcribir.md").format(incisos=", ".join(incisos))
    return sistema, texto, imgs


def entrada_evaluacion(lectura1, pauta, incisos):
    """None si no hay nada que evaluar."""
    respondidas = [i for i in incisos if (lectura1.get("respuestas", {}).get(i) or {}).get("estado") == "respondida"]
    if not respondidas:
        return None
    texto = "\n\n".join(f"### Inciso {i} — transcripción del estudiante\n{lectura1['respuestas'][i]['transcripcion']}"
                        for i in respondidas)
    sistema = leer_prompt("evaluar.md").format(curso=pauta["nombre"], bloques=bloques_pauta(pauta, respondidas))
    return sistema, texto


def ruta(salida, numero, archivo):
    return os.path.join(salida, str(numero), archivo)


# --------------------------------------------------------------------------- Claude en lote

def claude_lote(numeros, cfg, pauta, incisos, salida, esperar, solo_evaluar):
    from comun.lotes import Lotes, registrar_costos
    cc = {**CLAUDE_POR_DEFECTO, **cfg["ia"].get("claude", {})}
    doble = cfg["ia"].get("doble_lectura", True)
    api = Lotes()
    ruta_estado = os.path.join(salida, "_lotes_en_curso.json")

    while True:
        # 1) ¿Hay lotes enviados? → revisar / descargar
        if os.path.exists(ruta_estado):
            estado = cargar_json(ruta_estado)
            infos = [api.estado(i) for i in estado["ids"]]
            pendientes = [x for x in infos if x.get("processing_status") != "ended"]
            if pendientes:
                c = {"processing": 0, "succeeded": 0, "errored": 0}
                for x in infos:
                    for k in c:
                        c[k] += x.get("request_counts", {}).get(k, 0)
                print(f"⏳ Lote de {estado['fase']} en proceso: {c['succeeded']} listas, {c['processing']} procesando, "
                      f"{c['errored']} con error. (Normalmente < 1 hora.)")
                if not esperar:
                    print("   Vuelve a correr este mismo comando más tarde para descargar los resultados.")
                    return
                time.sleep(60)
                continue
            filas_costo, fallas = [], 0
            for lote_id in estado["ids"]:
                for cid, tipo, msg in api.resultados(lote_id):
                    numero, paso = cid.split("__")
                    if tipo != "succeeded":
                        fallas += 1
                        print(f"   ❌ {numero} {paso}: {tipo} {str(msg)[:120]}")
                        continue
                    u = msg.get("usage", {})
                    filas_costo.append((numero, paso, msg.get("model", ""), u.get("input_tokens", 0),
                                        u.get("output_tokens", 0), True))
                    try:
                        datos = extraer_json(texto_de_mensaje(msg))
                    except ValueError as e:
                        fallas += 1
                        print(f"   ❌ {numero} {paso}: respuesta no es JSON ({e})")
                        continue
                    archivo = {"l1": "lectura1.json", "l2": "lectura2.json", "ev": "evaluacion.json"}[paso]
                    guardar(ruta(salida, numero, archivo), datos)
            gasto = registrar_costos(RAIZ, filas_costo)
            os.remove(ruta_estado)
            print(f"✅ Lote de {estado['fase']} descargado. Costo de este lote: US${gasto:.2f}"
                  + (f" · {fallas} solicitudes fallaron (se reintentan en la próxima corrida)" if fallas else ""))

        # 2) ¿Qué falta? Primero lecturas, después evaluaciones
        solicitudes, fase = [], None
        if not solo_evaluar:
            for n in numeros:
                faltan = []
                if not os.path.exists(ruta(salida, n, "lectura1.json")):
                    faltan.append(("l1", cc["lectura"]))
                if doble and not os.path.exists(ruta(salida, n, "lectura2.json")):
                    faltan.append(("l2", cc["control"]))
                if faltan:
                    sistema, texto, imgs = entrada_lectura(n, cfg, incisos)
                    for paso, m in faltan:
                        solicitudes.append((f"{n}__{paso}", cuerpo_claude(m["modelo"], sistema, texto, imgs, m.get("esfuerzo"))))
            fase = "lectura" if solicitudes else None
        if not solicitudes:
            for n in numeros:
                if not os.path.exists(ruta(salida, n, "lectura1.json")) or os.path.exists(ruta(salida, n, "evaluacion.json")):
                    continue
                ent = entrada_evaluacion(cargar_json(ruta(salida, n, "lectura1.json")), pauta, incisos)
                if ent is None:
                    guardar(ruta(salida, n, "evaluacion.json"), {})
                    continue
                m = cc["evaluacion"]
                solicitudes.append((f"{n}__ev", cuerpo_claude(m["modelo"], ent[0], ent[1], (), m.get("esfuerzo"))))
            fase = "evaluación" if solicitudes else None

        if not solicitudes:
            print("🎉 Todo corregido. Ahora corre: python 3_revisar.py --ia claude   (el gasto total está en costos.csv)")
            return

        ids = api.enviar(solicitudes)
        guardar(ruta_estado, {"fase": fase, "ids": ids, "enviado": time.strftime("%Y-%m-%d %H:%M")})
        print(f"📤 Enviado lote de {fase}: {len(solicitudes)} solicitudes en {len(ids)} lote(s).")
        if not esperar:
            print("   Normalmente termina en menos de 1 hora (máximo 24 h). Vuelve a correr este comando para continuar.")
            return
        time.sleep(60)


# --------------------------------------------------------------------------- directo (Gemini, o Claude --rapido)

def una_prueba(n, ia_l1, ia_l2, ia_ev, cfg, pauta, incisos, salida, solo_evaluar):
    if not solo_evaluar:
        if not os.path.exists(ruta(salida, n, "lectura1.json")) or (ia_l2 and not os.path.exists(ruta(salida, n, "lectura2.json"))):
            sistema, texto, imgs = entrada_lectura(n, cfg, incisos)
            if not os.path.exists(ruta(salida, n, "lectura1.json")):
                guardar(ruta(salida, n, "lectura1.json"), ia_l1.preguntar(sistema, texto, imgs))
            if ia_l2 and not os.path.exists(ruta(salida, n, "lectura2.json")):
                guardar(ruta(salida, n, "lectura2.json"), ia_l2.preguntar(sistema, texto, imgs))
    if os.path.exists(ruta(salida, n, "lectura1.json")) and not os.path.exists(ruta(salida, n, "evaluacion.json")):
        ent = entrada_evaluacion(cargar_json(ruta(salida, n, "lectura1.json")), pauta, incisos)
        guardar(ruta(salida, n, "evaluacion.json"), ia_ev.preguntar(*ent) if ent else {})


def directo(numeros, cfg, pauta, incisos, salida, proveedor, solo_evaluar):
    doble = cfg["ia"].get("doble_lectura", True)
    if proveedor == "claude":
        cc = {**CLAUDE_POR_DEFECTO, **cfg["ia"].get("claude", {})}
        ia_l1 = IA("claude", cc["lectura"]["modelo"], esfuerzo=cc["lectura"].get("esfuerzo"))
        ia_l2 = IA("claude", cc["control"]["modelo"], esfuerzo=cc["control"].get("esfuerzo")) if doble else None
        ia_ev = IA("claude", cc["evaluacion"]["modelo"], esfuerzo=cc["evaluacion"].get("esfuerzo"))
        hilos = 8
    else:
        modelo = cfg["ia"]["modelos"]["gemini"]
        ia_l1, ia_ev = IA("gemini", modelo), IA("gemini", modelo)
        ia_l2 = IA("gemini", modelo, temperatura=0.7) if doble else None
        hilos = 1
    inicio = time.time()
    with ThreadPoolExecutor(max_workers=hilos) as ex:
        tareas = {ex.submit(una_prueba, n, ia_l1, ia_l2, ia_ev, cfg, pauta, incisos, salida, solo_evaluar): n
                  for n in numeros}
        for k, t in enumerate(as_completed(tareas), 1):
            try:
                t.result()
                print(f"[{k}/{len(numeros)}] Prueba {tareas[t]} ✅")
            except Exception as e:
                print(f"[{k}/{len(numeros)}] Prueba {tareas[t]} ❌ {e}")
    if proveedor == "claude":
        from comun.lotes import registrar_costos
        filas = [("?", "directo", m, i, o, False) for ia in (ia_l1, ia_l2, ia_ev) if ia for (m, i, o) in ia.uso]
        print(f"💵 Costo: US${registrar_costos(RAIZ, filas):.2f} (detalle en costos.csv)")
    print(f"✅ Terminado en {(time.time() - inicio) / 60:.1f} min. Ahora corre: python 3_revisar.py --ia {proveedor}")


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pruebas", nargs="*", type=int)
    ap.add_argument("--ia", choices=["gemini", "claude"])
    ap.add_argument("--incisos")
    ap.add_argument("--rehacer", action="store_true")
    ap.add_argument("--solo-evaluar", action="store_true")
    ap.add_argument("--esperar", action="store_true")
    ap.add_argument("--rapido", action="store_true")
    args = ap.parse_args()

    cfg = config()
    pauta = cargar_json(os.path.join(RAIZ, cfg["pauta"]))
    incisos = (args.incisos or ",".join(cfg["incisos_a_corregir"])).replace(" ", "").split(",")
    if incisos == ["todos"]:
        incisos = list(pauta["incisos"])
    faltan = [i for i in incisos if i not in pauta["incisos"]]
    if faltan:
        print(f"❌ Estos incisos no están en la pauta: {faltan}")
        return

    proveedor = args.ia or cfg["ia"]["proveedor"]
    salida = os.path.join(RAIZ, "resultados", proveedor)
    numeros = args.pruebas or sorted(int(d) for d in os.listdir(os.path.join(RAIZ, "pruebas")) if d.isdigit())

    if os.path.exists(os.path.join(salida, "_lotes_en_curso.json")) and (args.rehacer or args.solo_evaluar):
        print("❌ Hay un lote en curso: espera a que termine (corre el comando sin --rehacer / --solo-evaluar).")
        return
    for n in numeros:
        if args.rehacer:
            shutil.rmtree(os.path.join(salida, str(n)), ignore_errors=True)
        elif args.solo_evaluar and os.path.exists(ruta(salida, n, "evaluacion.json")):
            os.remove(ruta(salida, n, "evaluacion.json"))

    print(f"🤖 IA: {proveedor} | Incisos: {', '.join(incisos)} | Pruebas: {len(numeros)}"
          + (" | solo evaluación" if args.solo_evaluar else ""))
    if proveedor == "claude" and not args.rapido:
        claude_lote(numeros, cfg, pauta, incisos, salida, args.esperar, args.solo_evaluar)
    else:
        directo(numeros, cfg, pauta, incisos, salida, proveedor, args.solo_evaluar)


if __name__ == "__main__":
    main()
