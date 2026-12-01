"""Conexión con eMarking (WebC): las mismas peticiones que hace la página al corregir."""
import getpass
import json
import os
import re
import time
from urllib.parse import urljoin

import requests

BASE = "https://webc.uai.cl"
AJAX = "/mod/emarking/ajax/a.php"
PAUSA = 0.5  # segundos entre peticiones, para no saturar el servidor


def pedir_sesion():
    """Pide la cookie MoodleSession (no se guarda en ningún archivo)."""
    valor = os.environ.get("MOODLE_SESSION")
    if not valor:
        print("Necesito tu sesión de WebC. En Chrome, con WebC abierto:")
        print("  F12 → pestaña 'Aplicación' → Cookies → https://webc.uai.cl → fila 'MoodleSession' → copia el 'Valor'.")
        valor = getpass.getpass("Pega aquí el valor (no se verá mientras pegas) y presiona Enter: ")
    return EMarking(valor.strip())


class EMarking:
    def __init__(self, moodle_session, base=BASE):
        self.base = base
        self.http = requests.Session()
        self.http.headers.update({
            "Accept": "application/json, text/plain, */*",
            "Origin": base,
            "User-Agent": "Mozilla/5.0 (AutoCorrector)",
            "Cookie": f"MoodleSession={moodle_session}",
        })

    # ---------------------------------------------------------------- bajo nivel
    def _ajax(self, prueba, action, metodo="GET", **params):
        r = self.http.request(
            metodo, self.base + AJAX, params={"action": action, "ids": prueba, **params},
            headers={"Referer": f"{self.base}/mod/emarking/marking/index.php?id={prueba}"}, timeout=60)
        time.sleep(PAUSA)
        r.raise_for_status()
        try:
            datos = r.json()
        except ValueError:
            raise RuntimeError("WebC no respondió como se esperaba. ¿Expiró la sesión? Vuelve a copiar MoodleSession.")
        if datos.get("error"):
            raise RuntimeError(f"eMarking respondió error en '{action}': {datos['error']}")
        return datos.get("values", datos)

    # ---------------------------------------------------------------- lectura
    def lista_de_pruebas(self, url_lista):
        """Números de prueba que aparecen en la página con la lista (links 'Corregir')."""
        html = self.http.get(urljoin(self.base, url_lista), timeout=60).text
        numeros = sorted({int(n) for n in re.findall(r"marking/index\.php\?id=(\d+)", html)})
        if not numeros:
            raise RuntimeError("No encontré links 'Corregir' en esa página. Revisa 'url_lista' en config.json "
                               "o que la sesión esté activa.")
        return numeros

    def info(self, prueba):
        """Rúbrica (criterios y niveles con sus IDs) y nota actual de la prueba."""
        return self._ajax(prueba, "getsubmission")

    def urls_paginas(self, prueba):
        datos = self._ajax(prueba, "getalltabs")
        texto = json.dumps(datos).replace("\\/", "/")
        vistas, urls = set(), []
        for u in re.findall(r'"((?:https?://|/)[^"]+?\.(?:jpe?g|png)(?:\?[^"]*)?)"', texto, re.I):
            u = urljoin(self.base, u)
            if u.split("?")[0] not in vistas:
                vistas.add(u.split("?")[0])
                urls.append(u)

        def numero(u):
            m = re.search(r"-(\d+)_[a-z]\.(?:jpe?g|png)", u.split("?")[0], re.I)
            return int(m.group(1)) if m else 0
        if urls and all(numero(u) for u in urls):
            urls.sort(key=numero)
        return urls, datos

    def bajar(self, url):
        r = self.http.get(url, timeout=120)
        r.raise_for_status()
        if not r.headers.get("Content-Type", "").startswith("image"):
            raise RuntimeError("no es una imagen (¿sesión expirada?)")
        return r.content

    # ---------------------------------------------------------------- escritura
    def poner_nivel(self, prueba, nivel_id, pagina, posx, posy, comentario="", bonus=0):
        """Lo mismo que hace la página al elegir una tarjeta de puntaje y presionar Guardar."""
        return self._ajax(prueba, "addmark", metodo="POST", level=nivel_id, posx=posx, posy=posy,
                          pageno=pagina, bonus=bonus, comment=comentario, feedback="")


# -------------------------------------------------------------------- rúbrica

def clave_criterio(texto):
    """'Pregunta 1a+A1:G7' → '1a' ; 'Pregunta 3b' → '3b' ; '3a' → '3a'."""
    t = re.sub(r"<[^>]+>", "", str(texto)).lower()
    m = re.search(r"(?:pregunta|item|ítem)?\s*(\d+)\s*([a-z]?)(?![a-z])", t)
    return (m.group(1) + m.group(2)) if m else t.strip()


def criterios(info):
    """{clave: {id, nombre, niveles: [{id, puntaje, descripcion, marcado}]}} desde la respuesta de eMarking."""
    rubrica = info.get("rubric") or {}
    lista = rubrica.values() if isinstance(rubrica, dict) else rubrica
    salida = {}
    for c in lista:
        niveles = sorted(({
            "id": int(n["id"]),
            "puntaje": float(n["score"]),
            "descripcion": re.sub(r"<[^>]+>", " ", str(n.get("description", ""))).strip(),
            "marcado": int(n.get("commentid") or 0) > 0,
        } for n in c.get("levels", [])), key=lambda n: n["puntaje"])
        salida[clave_criterio(c.get("description", ""))] = {
            "id": int(c["id"]), "nombre": c.get("description", ""), "niveles": niveles}
    return salida
