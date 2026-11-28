"""Llamadas a la IA (Gemini o Claude) con imágenes y respuesta en JSON."""
import base64
import io
import json
import os
import re
import time

import requests
from PIL import Image

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cargar_claves():
    ruta = os.path.join(RAIZ, "claves.json")
    if not os.path.exists(ruta):
        return {}
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def imagen_b64(ruta, lado_max=1600):
    """Reduce la imagen (manteniendo legibilidad) y la devuelve en base64 JPEG."""
    with Image.open(ruta) as img:
        img = img.convert("RGB")
        escala = min(1.0, lado_max / max(img.size))
        if escala < 1.0:
            img = img.resize((int(img.width * escala), int(img.height * escala)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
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


class IA:
    def __init__(self, proveedor, modelo, clave=None, temperatura=0.0):
        if proveedor not in ("gemini", "claude"):
            raise ValueError("proveedor debe ser 'gemini' o 'claude'")
        self.proveedor, self.modelo, self.temperatura = proveedor, modelo, temperatura
        self.clave = clave or cargar_claves().get(proveedor) or os.environ.get(
            "GEMINI_API_KEY" if proveedor == "gemini" else "ANTHROPIC_API_KEY")
        if not self.clave or self.clave.startswith("PEGA_AQUI"):
            raise RuntimeError(f"Falta la API key de {proveedor}. Ponla en claves.json (copia claves_ejemplo.json).")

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
        contenido = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b}}
                     for b in imagenes] + [{"type": "text", "text": texto + "\n\nResponde SOLO con el JSON."}]
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.clave, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": self.modelo, "max_tokens": 16000, "temperature": self.temperatura,
                  "system": sistema, "messages": [{"role": "user", "content": contenido}]},
            timeout=600)
        if r.status_code >= 400:
            raise requests.HTTPError(f"{r.status_code}: {r.text[:300]}")
        return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")
