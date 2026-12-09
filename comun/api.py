"""Modo API (opcional): llamadas a Claude con pago por uso, normales o en Batch (50% más barato).

La clave va en claves.json ({"anthropic": "sk-ant-..."}) o en la variable ANTHROPIC_API_KEY.
claves.json nunca se sube a GitHub (.gitignore + revisar_antes_de_subir.py).
"""
import base64
import csv
import getpass
import json
import os
import re
import threading
import time
from datetime import datetime

import requests

from comun.reglas import RAIZ

URL = os.environ.get("ANTHROPIC_BASE", "https://api.anthropic.com")
VERSION_API = "2023-06-01"
CLAVES = os.path.join(RAIZ, "claves.json")

# USD por millón de tokens, tarifa normal (Batch = la mitad). Revisa platform.claude.com/docs/en/about-claude/pricing
# entrada, salida, lectura de caché. Escribir en caché cuesta 1,25 × entrada.
PRECIOS = {
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
PRECIO_DESCONOCIDO = (4.0, 20.0, 0.20)


# ───────────────────────────── clave ─────────────────────────────
def clave():
    if os.path.exists(CLAVES):
        with open(CLAVES, encoding="utf-8") as f:
            c = json.load(f).get("anthropic", "")
        if c and not c.startswith("PEGA_AQUI"):
            return c
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    print("\n🔑 Falta tu API key de Anthropic (se crea en platform.claude.com → API Keys).")
    print("  ⚠️  Al pegar NO se verá nada en pantalla, pero SÍ se está escribiendo. Pega una sola vez y presiona Enter.")
    c = getpass.getpass("Pega aquí tu API key: ").strip()
    if not c:
        raise SystemExit("❌ No pegaste nada. Vuelve a correr el comando y pega tu API key.")
    if input("¿La guardo en claves.json para no pedírtela de nuevo? (nunca se sube a GitHub) [s/N]: ").strip().lower() == "s":
        datos = {}
        if os.path.exists(CLAVES):
            with open(CLAVES, encoding="utf-8") as f:
                datos = json.load(f)
        datos["anthropic"] = c
        with open(CLAVES, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=1)
        print("   Guardada en claves.json. Si alguna vez la compartes por error, bórrala en platform.claude.com.")
    return c


# ───────────────────────────── costos ─────────────────────────────
def costo(modelo, uso, batch):
    p_in, p_out, p_cache = PRECIOS.get(modelo, PRECIO_DESCONOCIDO)
    usd = (uso.get("input_tokens", 0) * p_in + uso.get("output_tokens", 0) * p_out
           + uso.get("cache_read_input_tokens", 0) * p_cache
           + uso.get("cache_creation_input_tokens", 0) * p_in * 1.25) / 1e6
    return usd * (0.5 if batch else 1.0)


def anotar_costo(base, filas):
    """filas: (prueba, pregunta, fase, modelo, uso, batch). Devuelve el total en USD."""
    ruta = os.path.join(base, "costos.csv")
    nuevo = not os.path.exists(ruta)
    total = 0.0
    with open(ruta, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if nuevo:
            w.writerow(["fecha", "prueba", "pregunta", "fase", "modelo", "entrada", "cache_escritura", "cache_lectura",
                        "salida", "modo", "costo_usd"])
        for prueba, preg, fase, modelo, uso, batch in filas:
            c = costo(modelo, uso, batch)
            total += c
            w.writerow([datetime.now().isoformat(timespec="seconds"), prueba, preg, fase, modelo,
                        uso.get("input_tokens", 0), uso.get("cache_creation_input_tokens", 0),
                        uso.get("cache_read_input_tokens", 0), uso.get("output_tokens", 0),
                        "batch" if batch else "normal", f"{c:.4f}"])
    return total


# ───────────────────────────── mensajes ─────────────────────────────
def imagen(ruta):
    with open(ruta, "rb") as f:
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                            "data": base64.b64encode(f.read()).decode()}}


def cuerpo(modelo, sistema, contenido, esfuerzo, max_tokens):
    """El sistema (instrucciones + pauta) va con caché: se repite igual en todas las pruebas."""
    c = {"model": modelo, "max_tokens": max_tokens,
         "system": [{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
         "messages": [{"role": "user", "content": contenido}]}
    if esfuerzo:
        c["output_config"] = {"effort": esfuerzo}
    return c


def texto_de(mensaje):
    return "".join(b.get("text", "") for b in mensaje.get("content", []) if b.get("type") == "text")


def extraer_json(texto):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise ValueError(f"la respuesta no trae JSON: {texto[:300]!r}")
        return json.loads(m.group(0))


class Cliente:
    def __init__(self):
        self.http = requests.Session()
        self.http.headers.update({"x-api-key": clave(), "anthropic-version": VERSION_API,
                                  "content-type": "application/json"})
        self._candado = threading.Lock()

    def _error(self, r, que):
        if r.status_code == 401:
            raise SystemExit("❌ La API key no es válida (401). Revísala en claves.json o créala de nuevo en platform.claude.com.")
        if r.status_code == 400 and "credit" in r.text.lower():
            raise SystemExit("❌ Tu cuenta de la API no tiene saldo. Carga créditos en platform.claude.com → Billing.")
        raise requests.HTTPError(f"{que}: error {r.status_code}: {r.text[:500]}")

    # ── llamada normal (con reintentos) ──
    def mensaje(self, cuerpo_, reintentos=5):
        for intento in range(1, reintentos + 1):
            try:
                r = self.http.post(f"{URL}/v1/messages", json=cuerpo_, timeout=900)
                if r.status_code in (429, 500, 502, 503, 529):
                    espera = int(r.headers.get("retry-after", 0) or 0) or 15 * intento
                    print(f"      ⏳ La API está ocupada ({r.status_code}). Reintento en {espera}s ({intento}/{reintentos})")
                    time.sleep(espera)
                    continue
                if r.status_code >= 400:
                    self._error(r, "Mensaje")
                return r.json()
            except (requests.ConnectionError, requests.Timeout) as e:
                if intento == reintentos:
                    raise
                print(f"      ⏳ Sin conexión con la API ({type(e).__name__}). Reintento en {15 * intento}s")
                time.sleep(15 * intento)
        raise RuntimeError("La API no respondió después de varios intentos. Vuelve a correr el comando más tarde "
                           "(lo ya corregido no se repite).")

    # ── Batch ──
    def crear_lote(self, solicitudes):
        """solicitudes: [(custom_id, cuerpo)]. Devuelve el id del lote."""
        r = self.http.post(f"{URL}/v1/messages/batches", timeout=900,
                           json={"requests": [{"custom_id": c, "params": b} for c, b in solicitudes]})
        if r.status_code >= 400:
            self._error(r, "Crear el lote")
        return r.json()["id"]

    def estado_lote(self, lote_id):
        r = self.http.get(f"{URL}/v1/messages/batches/{lote_id}", timeout=120)
        if r.status_code >= 400:
            self._error(r, "Consultar el lote")
        return r.json()

    def resultados_lote(self, lote_id, info):
        url = info.get("results_url") or f"{URL}/v1/messages/batches/{lote_id}/results"
        r = self.http.get(url, timeout=900)
        if r.status_code >= 400:
            self._error(r, "Bajar los resultados del lote")
        for linea in r.text.splitlines():
            if linea.strip():
                d = json.loads(linea)
                res = d.get("result", {})
                yield d["custom_id"], res.get("type"), res.get("message") or res.get("error")
