"""
PASO 2 — Corregir con IA por API.

CLAUDE (recomendado) — en lote, 50% más barato:
    python 2_corregir.py                 → envía lo pendiente o revisa cómo va (córrelo de nuevo cuando quieras)
    python 2_corregir.py --esperar       → envía y se queda esperando hasta terminar todo (deja el PC prendido)
    python 2_corregir.py --rapido        → sin lote: ~20-30 min para todo el curso, cuesta el doble
GEMINI (directo, una prueba a la vez):
    python 2_corregir.py --ia gemini

Otras opciones:  100001 100001 (solo esas pruebas) · --incisos 3a,3b ("todos" = todos) · --rehacer (borra y vuelve a corregir)
                 --solo-evaluar (rehace SOLO la evaluación, reusando las lecturas: sirve para calibrar barato)
                 --evaluador sonnet (evalúa con otro modelo solo esta vez; úsalo junto a --solo-evaluar para comparar)

Qué hace con Claude, por prueba (la portada y las páginas apartadas por 1b_filtrar.py NO se envían):
  1) Lectura principal (Sonnet) y lectura de control (Haiku): transcriben el manuscrito SIN ver la pauta.
  2) Árbitro (Opus): SOLO para las preguntas donde las dos lecturas no coinciden o hay [ilegible],
     Opus relee SOLO las páginas de esas preguntas. Si Opus coincide con Sonnet → se usa Sonnet;
     si Sonnet no pudo leer y Opus sí → se usa Opus (y se compara con Haiku); si no coinciden → REVISAR.
  3) Evaluación (Opus): compara SOLO el texto transcrito con la pauta.
Los pasos van en lotes sucesivos (automático). Todo queda en resultados/<ia>/<prueba>/ (o secciones/<sección>/resultados/...)
y el costo en costos.csv. Con secciones, todas van juntas en el mismo lote (o --seccion S1 para una sola).
Los modelos se eligen en config.json → ia → claude.
"""
import argparse
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from comun.ia import IA, cuerpo_claude, extraer_json, imagen_b64, texto_de_mensaje
from comun.reglas import RAIZ, cargar_json, config, lista_secciones, numeros_en, paginas_utiles, similitud_lecturas

UBIC = {}  # número de prueba → carpeta de su sección (RAIZ si no hay secciones)

CLAUDE_POR_DEFECTO = {
    "lectura": {"modelo": "claude-sonnet-5-5", "esfuerzo": "medium"},
    "control": {"modelo": "claude-haiku-5-5", "esfuerzo": "medium"},
    "arbitro": {"modelo": "claude-opus-5-5", "esfuerzo": "medium"},
    "evaluacion": {"modelo": "claude-opus-5-5", "esfuerzo": "medium"},
    "umbral_coincidencia": 0.85,
}
ARCHIVO = {"l1": "lectura1.json", "l2": "lectura2.json", "l3": "lectura_arbitro.json", "ev": "evaluacion.json"}


# --------------------------------------------------------------------------- utilidades

def leer_prompt(nombre):
    with open(os.path.join(RAIZ, "prompts", nombre), encoding="utf-8") as f:
        return f.read()


def guardar(ruta_archivo, datos):
    os.makedirs(os.path.dirname(ruta_archivo), exist_ok=True)
    with open(ruta_archivo, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def ruta(salida, numero, archivo):
    """salida = nombre de la IA ("claude"/"gemini"); queda en <sección>/resultados/<ia>/<prueba>/<archivo>."""
    return os.path.join(UBIC.get(int(numero), RAIZ), "resultados", salida, str(numero), archivo)


def existe(salida, n, paso):
    return os.path.exists(ruta(salida, n, ARCHIVO.get(paso, paso)))


def leer(salida, n, paso):
    p = ruta(salida, n, ARCHIVO.get(paso, paso))
    return cargar_json(p) if os.path.exists(p) else None


def bloques_pauta(pauta, incisos):
    partes = []
    for i in incisos:
        p = pauta["incisos"][i]
        niveles = "\n".join(f"- {n['puntaje']} pts: {n['descriptor']}" for n in p["niveles"])
        partes.append(f"### Inciso {i}\nEnunciado: {p['enunciado']}\nSolución de la pauta: {p['solucion']}\n"
                      f"Respuestas equivalentes aceptadas: {p.get('respuestas_equivalentes') or '-'}\n"
                      f"Niveles (acumulativos):\n{niveles}")
    return "\n\n".join(partes)


def paginas_de(numero, cfg, incisos, solo=None):
    """Páginas que SÍ se envían: las de la carpeta (no las de posibles_vacias) menos saltar_paginas,
    y si config.json tiene "paginas", solo las de las preguntas a corregir + la hoja extra.
    Con `solo`, únicamente esos números de página."""
    carpeta = os.path.join(UBIC.get(int(numero), RAIZ), "pruebas", str(numero))
    saltar = set(cfg["ia"].get("saltar_paginas", [1]))
    utiles = paginas_utiles(cfg, incisos)
    pags = sorted(f for f in os.listdir(carpeta) if f.startswith("pag_") and f.endswith(".jpg"))
    pags = [(int(f[4:6]), os.path.join(carpeta, f)) for f in pags
            if int(f[4:6]) not in saltar and (utiles is None or int(f[4:6]) in utiles)]
    if solo:
        pags = [p for p in pags if p[0] in solo] or pags
    return pags


def entrada_lectura(numero, cfg, incisos, solo_paginas=None):
    pags = paginas_de(numero, cfg, incisos, solo_paginas)
    texto = "\n".join(f"Imagen {k}: Página {num}" for k, (num, _) in enumerate(pags, 1))
    imgs = [imagen_b64(r, cfg["ia"].get("lado_max_imagen", 1700)) for _, r in pags]
    sistema = leer_prompt("transcribir.md").format(incisos=", ".join(incisos))
    return sistema, texto, imgs


def entrada_evaluacion(lectura, pauta, incisos):
    """None si no hay nada que evaluar."""
    respondidas = [i for i in incisos if (lectura.get("respuestas", {}).get(i) or {}).get("estado") == "respondida"]
    if not respondidas:
        return None
    texto = "\n\n".join(f"### Inciso {i} — transcripción del estudiante\n{lectura['respuestas'][i]['transcripcion']}"
                        for i in respondidas)
    sistema = leer_prompt("evaluar.md").format(curso=pauta["nombre"], bloques=bloques_pauta(pauta, respondidas))
    return sistema, texto


def _texto_rango(pags):
    pags, partes, i = sorted(pags), [], 0
    while i < len(pags):
        j = i
        while j + 1 < len(pags) and pags[j + 1] == pags[j] + 1:
            j += 1
        partes.append(f"{pags[i]}" if i == j else f"{pags[i]}-{pags[j]}")
        i = j + 1
    return ", ".join(partes)


# --------------------------------------------------------------------------- cascada de lecturas

def _r(lectura, inciso):
    return ((lectura or {}).get("respuestas") or {}).get(inciso) or {}


def _ilegible(r):
    return (r.get("partes_ilegibles") or 0) > 0 or "[ilegible]" in (r.get("transcripcion") or "")


def _coinciden(a, b, umbral):
    if a.get("estado") != b.get("estado"):
        return False
    if a.get("estado") != "respondida":
        return True
    return similitud_lecturas(a.get("transcripcion", ""), b.get("transcripcion", "")) >= umbral


def dudosos(l1, l2, incisos, umbral):
    """Incisos que necesitan árbitro: lecturas distintas o con partes ilegibles."""
    salida = []
    for i in incisos:
        r1, r2 = _r(l1, i), _r(l2, i)
        if _ilegible(r1) or (l2 is not None and not _coinciden(r1, r2, umbral)):
            salida.append(i)
    return salida


def paginas_de_incisos(lecturas, incisos):
    pags = set()
    for lec in lecturas:
        for i in incisos:
            pags.update(int(p) for p in _r(lec, i).get("paginas", []) if str(p).isdigit())
    return pags


def armar_lectura_final(l1, l2, l3, incisos, umbral):
    """Elige, por inciso, qué transcripción se evalúa y contra cuál se compara (para la alerta de lecturas)."""
    final = {"respuestas": {}}
    for i in incisos:
        r1, r2, r3 = _r(l1, i), _r(l2, i), _r(l3, i)
        if r3 and _ilegible(r1) and not _ilegible(r3):
            elegida, fuente, control, fuente_c = r3, "árbitro", r2, "control"   # Opus leyó lo que Sonnet no pudo
        elif r3:
            elegida, fuente, control, fuente_c = r1, "principal", r3, "árbitro"  # Opus arbitra a Sonnet
        else:
            elegida, fuente, control, fuente_c = r1, "principal", (r2 if l2 is not None else None), "control"
        entrada = dict(elegida)
        entrada["fuente"] = fuente
        if control:
            entrada["control"] = {"fuente": fuente_c, "estado": control.get("estado"),
                                  "transcripcion": control.get("transcripcion", "")}
        final["respuestas"][i] = entrada
    return final


def siguiente_paso(n, cfg, cc, pauta, incisos, salida, doble, solo_evaluar):
    """Lo que falta para la prueba n: devuelve [(custom_id, modelo_cfg, sistema, texto, imagenes)].
    Los pasos locales (armar lectura final, evaluación vacía) los hace aquí mismo."""
    umbral = cc.get("umbral_coincidencia", 0.85)
    if not solo_evaluar:
        faltan = [p for p in ("l1", "l2") if not existe(salida, n, p) and (p == "l1" or doble)]
        if faltan:
            sistema, texto, imgs = entrada_lectura(n, cfg, incisos)
            return [(f"{n}__{p}", cc["lectura" if p == "l1" else "control"], sistema, texto, imgs) for p in faltan]
        if not existe(salida, n, "lectura_final.json"):
            l1, l2, l3 = leer(salida, n, "l1"), (leer(salida, n, "l2") if doble else None), leer(salida, n, "l3")
            duda = dudosos(l1, l2, incisos, umbral)
            if duda and l3 is None and cc.get("arbitro"):
                sistema, texto, imgs = entrada_lectura(n, cfg, duda, paginas_de_incisos([l1, l2], duda))
                return [(f"{n}__l3", cc["arbitro"], sistema, texto, imgs)]
            guardar(ruta(salida, n, "lectura_final.json"), armar_lectura_final(l1, l2, l3, incisos, umbral))
    if not existe(salida, n, "ev"):
        lectura = leer(salida, n, "lectura_final.json") or leer(salida, n, "l1")
        if lectura is None:
            return []
        ent = entrada_evaluacion(lectura, pauta, incisos)
        if ent is None:
            guardar(ruta(salida, n, "ev"), {})
            return []
        return [(f"{n}__ev", cc["evaluacion"], ent[0], ent[1], ())]
    return []


# --------------------------------------------------------------------------- Claude en lote

def claude_lote(numeros, cfg, pauta, incisos, salida, esperar, solo_evaluar):
    from comun.lotes import Lotes, registrar_costos
    cc = {**CLAUDE_POR_DEFECTO, **cfg["ia"].get("claude", {})}
    doble = cfg["ia"].get("doble_lectura", True)
    api = Lotes()
    ruta_estado = os.path.join(RAIZ, "resultados", salida, "_lotes_en_curso.json")
    nombres = {"l1": "lectura principal", "l2": "lectura de control", "l3": "árbitro (Opus)", "ev": "evaluación"}

    while True:
        # 1) ¿Hay lotes enviados? → revisar / descargar
        if os.path.exists(ruta_estado):
            estado = cargar_json(ruta_estado)
            infos = [api.estado(i) for i in estado["ids"]]
            if any(x.get("processing_status") != "ended" for x in infos):
                c = {"processing": 0, "succeeded": 0, "errored": 0}
                for x in infos:
                    for k in c:
                        c[k] += x.get("request_counts", {}).get(k, 0)
                print(f"⏳ Lote en proceso ({estado['resumen']}): {c['succeeded']} listas, {c['processing']} procesando, "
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
                        print(f"   ❌ {numero} {nombres[paso]}: {tipo} {str(msg)[:120]}")
                        continue
                    u = msg.get("usage", {})
                    filas_costo.append((numero, paso, msg.get("model", ""), u.get("input_tokens", 0),
                                        u.get("output_tokens", 0), True))
                    try:
                        guardar(ruta(salida, numero, ARCHIVO[paso]), extraer_json(texto_de_mensaje(msg)))
                    except ValueError as e:
                        fallas += 1
                        print(f"   ❌ {numero} {nombres[paso]}: respuesta no es JSON ({e})")
            gasto = registrar_costos(RAIZ, filas_costo)
            os.remove(ruta_estado)
            print(f"✅ Lote descargado ({estado['resumen']}). Costo: US${gasto:.2f}"
                  + (f" · {fallas} solicitudes fallaron (se reintentan solas)" if fallas else ""))

        # 2) ¿Qué falta en cada prueba?
        solicitudes, conteo = [], {}
        for n in numeros:
            for cid, m, sistema, texto, imgs in siguiente_paso(n, cfg, cc, pauta, incisos, salida, doble, solo_evaluar):
                solicitudes.append((cid, cuerpo_claude(m["modelo"], sistema, texto, imgs, m.get("esfuerzo"))))
                paso = cid.split("__")[1]
                conteo[paso] = conteo.get(paso, 0) + 1
        if not solicitudes:
            print("🎉 Todo corregido. Ahora corre: python 3_revisar.py   (el gasto total está en costos.csv)")
            return
        resumen = ", ".join(f"{v} {nombres[k]}" for k, v in conteo.items())
        ids = api.enviar(solicitudes)
        guardar(ruta_estado, {"resumen": resumen, "ids": ids, "enviado": time.strftime("%Y-%m-%d %H:%M")})
        print(f"📤 Enviado: {resumen} ({len(ids)} lote(s)).")
        if not esperar:
            print("   Normalmente termina en menos de 1 hora (máximo 24 h). Vuelve a correr este comando para continuar.")
            return
        time.sleep(60)


# --------------------------------------------------------------------------- directo (Claude --rapido, o Gemini)

def claude_directo(numeros, cfg, pauta, incisos, salida, solo_evaluar):
    from comun.lotes import registrar_costos
    cc = {**CLAUDE_POR_DEFECTO, **cfg["ia"].get("claude", {})}
    doble = cfg["ia"].get("doble_lectura", True)
    clientes = {}

    def cliente(m):
        clave = (m["modelo"], m.get("esfuerzo"))
        if clave not in clientes:
            clientes[clave] = IA("claude", m["modelo"], esfuerzo=m.get("esfuerzo"))
        return clientes[clave]

    def procesar(n):
        while True:
            pasos = siguiente_paso(n, cfg, cc, pauta, incisos, salida, doble, solo_evaluar)
            if not pasos:
                return
            for cid, m, sistema, texto, imgs in pasos:
                guardar(ruta(salida, n, ARCHIVO[cid.split("__")[1]]), cliente(m).preguntar(sistema, texto, imgs))

    inicio = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        tareas = {ex.submit(procesar, n): n for n in numeros}
        for k, t in enumerate(as_completed(tareas), 1):
            try:
                t.result()
                print(f"[{k}/{len(numeros)}] Prueba {tareas[t]} ✅")
            except Exception as e:
                print(f"[{k}/{len(numeros)}] Prueba {tareas[t]} ❌ {e}")
    filas = [("?", "directo", m, i, o, False) for c in clientes.values() for (m, i, o) in c.uso]
    print(f"💵 Costo: US${registrar_costos(RAIZ, filas):.2f} (detalle en costos.csv)")
    print(f"✅ Terminado en {(time.time() - inicio) / 60:.1f} min. Ahora corre: python 3_revisar.py")


def gemini_directo(numeros, cfg, pauta, incisos, salida, solo_evaluar):
    modelo = cfg["ia"]["modelos"]["gemini"]
    doble = cfg["ia"].get("doble_lectura", True)
    ia, ia2 = IA("gemini", modelo), (IA("gemini", modelo, temperatura=0.7) if doble else None)
    for k, n in enumerate(numeros, 1):
        print(f"[{k}/{len(numeros)}] Prueba {n}")
        try:
            if not solo_evaluar and (not existe(salida, n, "l1") or (ia2 and not existe(salida, n, "l2"))):
                sistema, texto, imgs = entrada_lectura(n, cfg, incisos)
                if not existe(salida, n, "l1"):
                    guardar(ruta(salida, n, ARCHIVO["l1"]), ia.preguntar(sistema, texto, imgs))
                if ia2 and not existe(salida, n, "l2"):
                    guardar(ruta(salida, n, ARCHIVO["l2"]), ia2.preguntar(sistema, texto, imgs))
            if existe(salida, n, "l1") and not existe(salida, n, "ev"):
                ent = entrada_evaluacion(leer(salida, n, "l1"), pauta, incisos)
                guardar(ruta(salida, n, ARCHIVO["ev"]), ia.preguntar(*ent) if ent else {})
        except Exception as e:
            print(f"   ❌ {e}")
    print("✅ Terminado. Ahora corre: python 3_revisar.py --ia gemini")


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
    ap.add_argument("--seccion", help="S1, S1,S2 o todas (por defecto: todas las de config.json)")
    ap.add_argument("--evaluador", choices=["opus", "sonnet", "haiku"],
                    help="cambia SOLO por esta vez el modelo que evalúa (para comparar en la calibración)")
    args = ap.parse_args()

    cfg = config()
    if args.evaluador:
        cfg["ia"].setdefault("claude", {})["evaluacion"] = {"modelo": f"claude-{args.evaluador}-5-5", "esfuerzo": "medium"}
        print(f"🔁 Evaluación con claude-{args.evaluador}-5-5 (solo esta vez).")
    pauta = cargar_json(os.path.join(RAIZ, cfg["pauta"]))
    incisos = (args.incisos or ",".join(cfg["incisos_a_corregir"])).replace(" ", "").split(",")
    if incisos == ["todos"]:
        incisos = list(pauta["incisos"])
    faltan = [i for i in incisos if i not in pauta["incisos"]]
    if faltan:
        print(f"❌ Estos incisos no están en la pauta: {faltan}")
        return

    proveedor = args.ia or cfg["ia"]["proveedor"]
    salida = proveedor
    for _, base, _ in lista_secciones(cfg):          # dónde está cada prueba (todas las secciones)
        for n in numeros_en(base):
            if n in UBIC:
                print(f"⚠️  La prueba {n} está en dos secciones; se usa {UBIC[n]}")
            UBIC.setdefault(n, base)
    elegidas = lista_secciones(cfg, args.seccion)
    if args.pruebas:
        no_estan = [n for n in args.pruebas if n not in UBIC]
        if no_estan:
            print(f"❌ Estas pruebas no están descargadas: {no_estan}")
            return
        numeros = args.pruebas
    else:
        numeros = [n for _, base, _ in elegidas for n in numeros_en(base)]
    if not numeros:
        print("❌ No hay pruebas descargadas. Corre primero: python 1_descargar.py todas")
        return

    if os.path.exists(os.path.join(RAIZ, "resultados", salida, "_lotes_en_curso.json")) and (args.rehacer or args.solo_evaluar):
        print("❌ Hay un lote en curso: espera a que termine (corre el comando sin --rehacer / --solo-evaluar).")
        return
    for n in numeros:
        if args.rehacer:
            shutil.rmtree(os.path.dirname(ruta(salida, n, "x")), ignore_errors=True)
        elif args.solo_evaluar and existe(salida, n, "ev"):
            os.remove(ruta(salida, n, ARCHIVO["ev"]))

    nombres = [x for x, _, _ in elegidas if x]
    if nombres and not args.pruebas:
        print(f"📂 Secciones: {', '.join(nombres)}" + (" (todas van en el mismo lote)" if len(nombres) > 1 else ""))
    print(f"🤖 IA: {proveedor} | Incisos: {', '.join(incisos)} | Pruebas: {len(numeros)}"
          + (" | solo evaluación" if args.solo_evaluar else ""))
    if proveedor == "claude":
        if args.rapido:
            claude_directo(numeros, cfg, pauta, incisos, salida, args.solo_evaluar)
        else:
            claude_lote(numeros, cfg, pauta, incisos, salida, args.esperar, args.solo_evaluar)
    else:
        gemini_directo(numeros, cfg, pauta, incisos, salida, args.solo_evaluar)


if __name__ == "__main__":
    main()
