"""Llamadas a la IA (Gemini o Claude) con imágenes y respuesta en JSON."""
import base64
import io
import json
import os
import re
import threading
import time

import requests
from PIL import Image

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANTHROPIC = os.environ.get("ANTHROPIC_BASE", "https://api.anthropic.com")
CABECERA_VERSION = "2023-06-01"


def cargar_claves():
    ruta = os.path.join(RAIZ, "claves.json")
    if not os.path.exists(ruta):
        return {}
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def clave_de(proveedor):
    clave = cargar_claves().get(proveedor) or os.environ.get(
        "GEMINI_API_KEY" if proveedor == "gemini" else "ANTHROPIC_API_KEY")
    if not clave or clave.startswith("PEGA_AQUI"):
        raise RuntimeError(f"Falta la API key de {proveedor}. Ponla en claves.json (copia claves_ejemplo.json).")
    return clave


def imagen_b64(ruta, lado_max=1600, gris=True):
    """Reduce la imagen (manteniendo legibilidad) y la devuelve en base64 JPEG.
    En gris: los escaneos son en blanco y negro y así cada página pesa ~20% menos."""
    with Image.open(ruta) as img:
        img = img.convert("L" if gris else "RGB")
        escala = min(1.0, lado_max / max(img.size))
        if escala < 1.0:
            img = img.resize((int(img.width * escala), int(img.height * escala)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def extraer_json(texto):
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", texto, re.S)
        if not m:
            raise ValueError(f"la IA no devolvió JSON: {texto[:200]}")
        return json.loads(m.group(0))


def cuerpo_claude(modelo, sistema, texto, imagenes=(), esfuerzo="medium", max_tokens=32000):
    """Cuerpo de una solicitud a Claude (sirve igual para llamada directa y para lote)."""
    contenido = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b}}
                 for b in imagenes] + [{"type": "text", "text": texto + "\n\nResponde SOLO con el JSON."}]
    cuerpo = {"model": modelo, "max_tokens": max_tokens, "system": sistema,
              "messages": [{"role": "user", "content": contenido}]}
    if esfuerzo:
        cuerpo["output_config"] = {"effort": esfuerzo}
    return cuerpo


def texto_de_mensaje(mensaje):
    """Solo los bloques de texto (se ignoran los de razonamiento)."""
    return "".join(b.get("text", "") for b in mensaje.get("content", []) if b.get("type") == "text")


class IA:
    def __init__(self, proveedor, modelo, clave=None, temperatura=0.0, esfuerzo="medium"):
        if proveedor not in ("gemini", "claude"):
            raise ValueError("proveedor debe ser 'gemini' o 'claude'")
        self.proveedor, self.modelo, self.temperatura, self.esfuerzo = proveedor, modelo, temperatura, esfuerzo
        self.clave = clave or clave_de(proveedor)
        self.uso = []  # (modelo, tokens_entrada, tokens_salida) por llamada
        self._candado = threading.Lock()

    def preguntar(self, sistema, texto, imagenes_b64=(), reintentos=4):
        """Devuelve el JSON que respondió la IA."""
        for intento in range(1, reintentos + 1):
            try:
                if self.proveedor == "gemini":
                    respuesta = self._gemini(sistema, texto, imagenes_b64)
                else:
                    respuesta = self._claude(sistema, texto, imagenes_b64)
                return extraer_json(respuesta)
            except (requests.RequestException, ValueError, KeyError) as e:
                espera = 10 * intento
                print(f"      ⚠️ La IA falló (intento {intento}/{reintentos}): {str(e)[:150]}. Reintento en {espera}s")
                time.sleep(espera)
        raise RuntimeError("la IA falló en todos los intentos")

    def _gemini(self, sistema, texto, imagenes):
        partes = [{"inline_data": {"mime_type": "image/jpeg", "data": b}} for b in imagenes] + [{"text": texto}]
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.modelo}:generateContent",
            headers={"x-goog-api-key": self.clave, "Content-Type": "application/json"},
            json={"systemInstruction": {"parts": [{"text": sistema}]},
                  "contents": [{"role": "user", "parts": partes}],
                  "generationConfig": {"temperature": self.temperatura, "responseMimeType": "application/json"}},
            timeout=600)
        if r.status_code >= 400:
            raise requests.HTTPError(f"{r.status_code}: {r.text[:300]}")
        partes = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in partes if not p.get("thought"))

    def _claude(self, sistema, texto, imagenes):
        r = requests.post(
            f"{ANTHROPIC}/v1/messages",
            headers={"x-api-key": self.clave, "anthropic-version": CABECERA_VERSION, "content-type": "application/json"},
            json=cuerpo_claude(self.modelo, sistema, texto, imagenes, self.esfuerzo),
            timeout=900)
        if r.status_code >= 400:
            raise requests.HTTPError(f"{r.status_code}: {r.text[:300]}")
        mensaje = r.json()
        u = mensaje.get("usage", {})
        with self._candado:
            self.uso.append((self.modelo, u.get("input_tokens", 0), u.get("output_tokens", 0)))
        return texto_de_mensaje(mensaje)
