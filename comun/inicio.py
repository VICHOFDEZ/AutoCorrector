"""Lo que hace cada script al partir: banner de autor y errores explicados en español (sin esconder el detalle)."""
import json
import sys
import traceback

VERSION = "2.0"
BANNER = f"AutoCorrector v{VERSION} — © 2026 Vicente Fernández Fonseca"


def _pista(e):
    """Explicación en español para los errores más comunes. None si no hay una conocida."""
    nombre = type(e).__name__
    texto = str(e)
    if isinstance(e, KeyboardInterrupt):
        return "Lo detuviste con Ctrl+C. No pasa nada: puedes volver a correr el mismo comando."
    if isinstance(e, FileNotFoundError):
        if "config.json" in texto:
            return ("No encuentro config.json. ¿Estás en la carpeta del proyecto? Escribe cd \"ruta\\de\\IA Corrector\" "
                    "y vuelve a correr el comando.")
        return f"No existe el archivo o carpeta: {getattr(e, 'filename', texto)}. Revisa el nombre o la ruta."
    if isinstance(e, PermissionError):
        return ("Windows no deja escribir el archivo. Casi siempre es porque está ABIERTO en Excel u otro programa: "
                "ciérralo y vuelve a correr el comando.")
    if isinstance(e, json.JSONDecodeError):
        return (f"Un archivo JSON (config.json, una pauta o un perfil) tiene un error de formato en la línea {e.lineno}, "
                f"columna {e.colno}. Suele ser una coma de más o de menos, o comillas sin cerrar.")
    if isinstance(e, ModuleNotFoundError):
        return f"Falta instalar un paquete ({e.name}). Corre: pip install -r requirements.txt"
    if isinstance(e, EOFError):
        return "El programa esperaba que escribieras una respuesta y no recibió nada. Córrelo en una terminal normal."
    if nombre in ("ConnectionError", "Timeout", "ReadTimeout", "ConnectTimeout"):
        return "No hay conexión con WebC o con la API (o tardó demasiado). Revisa tu internet y vuelve a intentar."
    if isinstance(e, KeyError):
        return (f"Falta el campo {texto} en config.json, en el perfil o en la pauta. Compáralo con el ejemplo del README.")
    return None


def _manejar(tipo, e, tb):
    if issubclass(tipo, KeyboardInterrupt):
        print("\n⏹️  " + _pista(e))
        return
    sys.stdout.flush()
    err = sys.stderr
    print("\n" + "─" * 70, file=err)
    print("❌ El programa se detuvo por un error.", file=err)
    pista = _pista(e)
    if pista:
        print("👉 " + pista, file=err)
    print("Detalle completo (cópialo si necesitas ayuda; no contiene tu cookie):", file=err)
    print("─" * 70, file=err)
    traceback.print_exception(tipo, e, tb)


def iniciar(registrar=True):
    """Llamar al comienzo de cada script."""
    try:   # que los emojis y tildes no fallen en consolas antiguas de Windows
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(BANNER)
    sys.excepthook = _manejar
    if registrar:
        from comun import registro
        registro.al_iniciar()


def recordar_cerrar_sesion():
    print("\n🔒 Recuerda CERRAR SESIÓN en WebC (así la cookie que pegaste deja de servir).")
