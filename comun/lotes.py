"""API de lotes de Anthropic (Message Batches): 50% más barato, resultados normalmente en < 1 hora (máx. 24 h)."""
import csv
import json
import os
from datetime import datetime

import requests

from comun.ia import ANTHROPIC, CABECERA_VERSION, clave_de

# Precio en USD por millón de tokens, tarifa NORMAL (el lote cuesta la mitad). Revisa platform.claude.com si cambian.
PRECIOS = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
MAX_BYTES_LOTE = 150 * 1024 * 1024   # la API acepta hasta 256 MB por lote: dejamos margen


def costo(modelo, entrada, salida, lote=True):
    p_in, p_out = PRECIOS.get(modelo, (4.0, 20.0))
    factor = 0.5 if lote else 1.0
    return (entrada * p_in + salida * p_out) / 1e6 * factor


def registrar_costos(raiz, filas):
    """filas: (prueba, paso, modelo, entrada, salida, lote)"""
    ruta = os.path.join(raiz, "costos.csv")
    nuevo = not os.path.exists(ruta)
    total = 0.0
    with open(ruta, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if nuevo:
            w.writerow(["fecha", "prueba", "paso", "modelo", "tokens_entrada", "tokens_salida", "modo", "costo_usd"])
        for prueba, paso, modelo, ent, sal, lote in filas:
            c = costo(modelo, ent, sal, lote)
            total += c
            w.writerow([datetime.now().isoformat(timespec="seconds"), prueba, paso, modelo, ent, sal,
                        "lote" if lote else "rápido", f"{c:.4f}"])
    return total


class Lotes:
    def __init__(self):
        self.http = requests.Session()
        self.http.headers.update({"x-api-key": clave_de("claude"), "anthropic-version": CABECERA_VERSION,
                                  "content-type": "application/json"})

    def enviar(self, solicitudes):
        """solicitudes: lista de (custom_id, cuerpo). Divide en varios lotes si pesan mucho. Devuelve los ids."""
        ids, grupo, peso = [], [], 0
        for cid, cuerpo in solicitudes:
            tam = len(json.dumps(cuerpo))
            if grupo and peso + tam > MAX_BYTES_LOTE:
                ids.append(self._crear(grupo))
                grupo, peso = [], 0
            grupo.append({"custom_id": cid, "params": cuerpo})
            peso += tam
        if grupo:
            ids.append(self._crear(grupo))
        return ids

    def _crear(self, grupo):
        r = self.http.post(f"{ANTHROPIC}/v1/messages/batches", json={"requests": grupo}, timeout=900)
        if r.status_code >= 400:
            raise RuntimeError(f"No se pudo crear el lote ({r.status_code}): {r.text[:300]}")
        return r.json()["id"]

    def estado(self, lote_id):
        r = self.http.get(f"{ANTHROPIC}/v1/messages/batches/{lote_id}", timeout=60)
        r.raise_for_status()
        return r.json()

    def resultados(self, lote_id):
        """Itera (custom_id, tipo, mensaje_o_error) del archivo de resultados."""
        info = self.estado(lote_id)
        url = info.get("results_url") or f"{ANTHROPIC}/v1/messages/batches/{lote_id}/results"
        r = self.http.get(url, timeout=900)
        r.raise_for_status()
        for linea in r.text.splitlines():
            if not linea.strip():
                continue
            d = json.loads(linea)
            res = d.get("result", {})
            yield d["custom_id"], res.get("type"), res.get("message") or res.get("error")
