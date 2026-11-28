"""
PASO 2 — Corregir con IA (modo API: Gemini o Claude).

    python 2_corregir.py                      → corrige todas las pruebas descargadas
    python 2_corregir.py 351428 351429        → solo esas
    python 2_corregir.py --ia claude          → elige la IA sin preguntar
    python 2_corregir.py --incisos 3a,3b      → otros incisos que los de config.json ("todos" = todos)
    python 2_corregir.py --rehacer            → vuelve a corregir aunque ya exista el resultado

Por cada prueba hace, en este orden:
  A) Lectura 1: transcribe el manuscrito SIN ver la pauta.
  B) Lectura 2 (si doble_lectura = true): otra transcripción independiente, para detectar errores de lectura.
  C) Evaluación: compara la transcripción (texto) con la pauta. La IA dice qué niveles cumple y con qué evidencia.
Guarda todo en resultados/<ia>/<prueba>/. El puntaje lo calcula después 3_revisar.py.
(Si prefieres no usar API, mira INSTRUCCIONES_AGENTE.md: modo agente con Antigravity o Claude.)
"""
import argparse
import json
import os
import time

from comun.ia import IA, imagen_b64
from comun.reglas import RAIZ, cargar_json, config


def leer_prompt(nombre):
    with open(os.path.join(RAIZ, "prompts", nombre), encoding="utf-8") as f:
        return f.read()


def elegir_ia(cfg, forzada):
    if forzada:
        return forzada
    por_defecto = cfg["ia"]["proveedor"]
    r = input(f"¿Qué IA usar? 1) gemini  2) claude  [Enter = {por_defecto}]: ").strip()
    return {"1": "gemini", "2": "claude"}.get(r, por_defecto)


def bloques_pauta(pauta, incisos):
    partes = []
    for i in incisos:
        p = pauta["incisos"][i]
        niveles = "\n".join(f"- {n['puntaje']} pts: {n['descriptor']}" for n in p["niveles"])
        partes.append(f"### Inciso {i}\nEnunciado: {p['enunciado']}\nSolución de la pauta: {p['solucion']}\n"
                      f"Respuestas equivalentes aceptadas: {p.get('respuestas_equivalentes') or '-'}\n"
                      f"Niveles (acumulativos):\n{niveles}")
    return "\n\n".join(partes)


def guardar(ruta, datos):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def corregir_prueba(numero, ia, ia2, pauta, incisos, cfg, carpeta_salida, rehacer):
    carpeta = os.path.join(RAIZ, "pruebas", str(numero))
    salida = os.path.join(carpeta_salida, str(numero))
    os.makedirs(salida, exist_ok=True)
    saltar = set(cfg["ia"].get("saltar_paginas", []))
    paginas = sorted(f for f in os.listdir(carpeta) if f.startswith("pag_") and f.endswith(".jpg"))
    paginas = [(int(f[4:6]), f) for f in paginas if int(f[4:6]) not in saltar]
    if not paginas:
        print("   ⚠️ No hay páginas descargadas.")
        return

    texto_imgs = "\n".join(f"Imagen {k}: Página {num}" for k, (num, _) in enumerate(paginas, 1))
    imagenes = [imagen_b64(os.path.join(carpeta, f), cfg["ia"].get("lado_max_imagen", 1600)) for _, f in paginas]
    sistema_t = leer_prompt("transcribir.md").format(incisos=", ".join(incisos))

    ruta1 = os.path.join(salida, "lectura1.json")
    if rehacer or not os.path.exists(ruta1):
        print(f"   📖 Lectura 1 ({len(imagenes)} páginas)...")
        guardar(ruta1, ia.preguntar(sistema_t, texto_imgs, imagenes))
    lectura1 = cargar_json(ruta1)

    if cfg["ia"].get("doble_lectura"):
        ruta2 = os.path.join(salida, "lectura2.json")
        if rehacer or not os.path.exists(ruta2):
            print("   📖 Lectura 2 (independiente)...")
            guardar(ruta2, ia2.preguntar(sistema_t, texto_imgs, imagenes))

    respondidas = [i for i in incisos
                   if (lectura1.get("respuestas", {}).get(i) or {}).get("estado") == "respondida"]
    ruta_e = os.path.join(salida, "evaluacion.json")
    if respondidas and (rehacer or not os.path.exists(ruta_e)):
        print(f"   🧮 Evaluando {', '.join(respondidas)}...")
        transcripciones = "\n\n".join(
            f"### Inciso {i} — transcripción del estudiante\n{lectura1['respuestas'][i]['transcripcion']}"
            for i in respondidas)
        sistema_e = leer_prompt("evaluar.md").format(curso=pauta["nombre"], bloques=bloques_pauta(pauta, respondidas))
        guardar(ruta_e, ia.preguntar(sistema_e, transcripciones))
    elif not respondidas:
        guardar(ruta_e, {})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pruebas", nargs="*", type=int)
    ap.add_argument("--ia", choices=["gemini", "claude"])
    ap.add_argument("--incisos")
    ap.add_argument("--rehacer", action="store_true")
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

    proveedor = elegir_ia(cfg, args.ia)
    modelo = cfg["ia"]["modelos"][proveedor]
    ia = IA(proveedor, modelo, temperatura=0.0)
    ia2 = IA(proveedor, modelo, temperatura=0.7)  # segunda lectura con otra "mirada"
    carpeta_salida = os.path.join(RAIZ, "resultados", proveedor)

    numeros = args.pruebas or sorted(int(d) for d in os.listdir(os.path.join(RAIZ, "pruebas")) if d.isdigit())
    print(f"🤖 IA: {proveedor} ({modelo}) | Incisos: {', '.join(incisos)} | Pruebas: {len(numeros)}\n")
    inicio = time.time()
    for k, n in enumerate(numeros, 1):
        print(f"[{k}/{len(numeros)}] Prueba {n}")
        try:
            corregir_prueba(n, ia, ia2, pauta, incisos, cfg, carpeta_salida, args.rehacer)
        except KeyboardInterrupt:
            print("\n🛑 Detenido. Lo ya corregido quedó guardado; al volver a correr sigue donde quedó.")
            return
        except Exception as e:
            print(f"   ❌ {e}")
    print(f"\n✅ Terminado en {(time.time() - inicio) / 60:.1f} min. Ahora corre: python 3_revisar.py --ia {proveedor}")


if __name__ == "__main__":
    main()
