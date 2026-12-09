"""
Registro de usuarios CON consentimiento + contador anónimo de uso (declarado en el README).

- Registro (opcional): la primera vez que usas el programa te pregunta si quieres registrarte. Si dices que sí,
  se envían a un Google Form del autor SOLO tu nombre, institución y curso. Si dices que no, no se envía nada de
  eso y el programa funciona igual. Se pregunta una sola vez (la respuesta queda en .registro.json).
- Contador anónimo: cada vez que corres un script se envía SOLO la versión, el nombre del script y la fecha.
  Sin nombres, sin RUT, sin notas, sin cookies, sin IP guardada por el programa. Se desactiva en config.json →
  "registro": {"contador_anonimo": false}, o respondiendo "n" en el aviso inicial.
- Nada de esto se hace a escondidas: el aviso aparece en la primera ejecución y está explicado en el README.
"""
import json
import os
import sys
import atexit
import threading
from datetime import date

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVO = os.path.join(RAIZ, ".registro.json")

# Formularios del autor (Google Forms → "Obtener vínculo previamente completado" para ver los entry.N).
# Mientras digan PENDIENTE, no se envía nada.
FORM_REGISTRO = "https://docs.google.com/forms/d/e/1FAIpQLSdf9XgjcLz_Ioa0Qbajlk1NxzRNeAlcBnXOTviHH7GlHJCo1Q/formResponse"
CAMPOS_REGISTRO = {"nombre": "entry.464166226", "institucion": "entry.2093353951", "curso": "entry.2003883111"}
FORM_CONTADOR = "https://docs.google.com/forms/d/e/1FAIpQLSdBBgUFAUa6bjUH-TjjVzo0-LObXDoRxinCLjkjGExrdB3LLA/formResponse"
CAMPOS_CONTADOR = {"version": "entry.385052533", "script": "entry.1250214898", "fecha": "entry.596242784"}

AVISO = """
──────────────────────────── Aviso (solo la primera vez) ────────────────────────────
Este programa es gratuito para uso personal (ver LICENSE). Al autor le sirve saber quién lo usa.

 1) REGISTRO OPCIONAL: si aceptas, se envían a un formulario del autor tu NOMBRE, INSTITUCIÓN y CURSO.
    Nada más. Si no aceptas, el programa funciona exactamente igual.
 2) CONTADOR ANÓNIMO: cada ejecución envía solo la versión, el nombre del script y la fecha
    (sin datos personales ni de alumnos). Puedes desactivarlo ahora o después en config.json →
    "registro": {"contador_anonimo": false}.
Nunca se envían notas, imágenes, RUT, cookies ni contraseñas.
─────────────────────────────────────────────────────────────────────────────────────"""


def _leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _guardar(datos):
    try:
        with open(ARCHIVO, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def _enviar(url, campos, valores):
    if "PENDIENTE" in url or any("PENDIENTE" in v for v in campos.values()):
        return

    def tarea():
        try:
            import requests
            requests.post(url, data={campos[k]: v for k, v in valores.items()}, timeout=4)
        except Exception:
            pass   # sin internet o formulario caído: no afecta al programa
    hilo = threading.Thread(target=tarea, daemon=True)
    hilo.start()
    atexit.register(hilo.join, 3)   # espera como máximo 3 s al terminar el script


def _contador_activo(estado):
    try:
        with open(os.path.join(RAIZ, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        if cfg.get("registro", {}).get("contador_anonimo") is False:
            return False
    except (OSError, ValueError):
        pass
    return bool(estado.get("contador_anonimo", True))


def al_iniciar():
    estado = _leer()
    if estado is None:
        if not sys.stdin or not sys.stdin.isatty():
            return   # ejecución sin teclado (ej. un agente): no se pregunta ni se envía nada
        print(AVISO)
        estado = {"registro": False, "contador_anonimo": True}
        if input("¿Quieres registrarte? [s = sí / Enter = no]: ").strip().lower() in ("s", "si", "sí"):
            datos = {k: input(f"  {t}: ").strip() for k, t in
                     (("nombre", "Nombre"), ("institucion", "Institución"), ("curso", "Curso o asignatura"))}
            _enviar(FORM_REGISTRO, CAMPOS_REGISTRO, datos)
            estado["registro"] = True
            print("  ¡Gracias! (Puedes pedir que se borre tu registro escribiéndole al autor.)")
        if input("¿Dejas activo el contador anónimo de uso? [Enter = sí / n = no]: ").strip().lower() == "n":
            estado["contador_anonimo"] = False
        _guardar(estado)
        print()
    if _contador_activo(estado):
        from comun.inicio import VERSION
        _enviar(FORM_CONTADOR, CAMPOS_CONTADOR, {"version": VERSION, "script": os.path.basename(sys.argv[0]),
                                                  "fecha": date.today().isoformat()})
