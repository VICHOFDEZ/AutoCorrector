"""
Instalador: crea la carpeta "IA Corrector" donde tú elijas, copia el programa e instala lo necesario.

    python instalar.py

Córrelo desde la carpeta que descargaste de GitHub (Code → Download ZIP → descomprimir).
Si la carpeta "IA Corrector" ya existe, ACTUALIZA solo el código: no toca tu config.json, tus perfiles,
tus pautas ni tus secciones (pruebas, resultados, Excel).
"""
import os
import shutil
import subprocess
import sys

ORIGEN = os.path.dirname(os.path.abspath(__file__))
NOMBRE = "IA Corrector"
# Nunca se copian: datos de alumnos, secretos, cosas de git y del usuario que instala
NO_COPIAR = {".git", ".github", "secciones", "archivo", "respaldos", "__pycache__", ".registro.json", "claves.json",
             "_lista_crudo.html", "discrepancias.xlsx", "entregas", "empaquetar.py", "_api_lote.json"}
# Si ya existen en el destino, no se reemplazan (son del usuario)
DEL_USUARIO = {"config.json", "perfiles", "pautas"}


def sugerida():
    casa = os.path.expanduser("~")
    for sub in ("Documents", "Documentos", "OneDrive/Documents", "OneDrive/Documentos"):
        if os.path.isdir(os.path.join(casa, sub)):
            return os.path.join(casa, sub)
    return casa


def copiar(destino, actualizar):
    copiados = 0
    for nombre in sorted(os.listdir(ORIGEN)):
        if nombre in NO_COPIAR or nombre.startswith("mosaico_") or nombre.startswith("revision"):
            continue
        src, dst = os.path.join(ORIGEN, nombre), os.path.join(destino, nombre)
        if actualizar and nombre in DEL_USUARIO and os.path.exists(dst):
            if nombre in ("perfiles", "pautas"):   # agrega archivos nuevos (ej. ejemplo.json) sin pisar los tuyos
                os.makedirs(dst, exist_ok=True)
                for f in os.listdir(src):
                    if not os.path.exists(os.path.join(dst, f)):
                        shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
            continue
        if os.path.isdir(src):
            if nombre in ("pruebas", "resultados"):
                os.makedirs(dst, exist_ok=True)
                continue
            shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, dst)
        copiados += 1
    return copiados


def main():
    print("AutoCorrector — © 2026 Vicente Fernández Fonseca · Instalador\n")
    base = sugerida()
    r = input(f"¿Dónde creo la carpeta \"{NOMBRE}\"?\n  Enter = {base}\n  o pega otra ruta: ").strip().strip('"')
    base = os.path.abspath(os.path.expanduser(r or base))
    if not os.path.isdir(base):
        sys.exit(f"❌ No existe la carpeta {base}. Revisa la ruta y vuelve a correr python instalar.py")
    destino = os.path.join(base, NOMBRE)
    if os.path.abspath(destino) == ORIGEN:
        sys.exit("❌ Ya estás dentro de la carpeta instalada. Corre el instalador desde la carpeta descargada de GitHub.")
    actualizar = os.path.isdir(destino)
    if actualizar:
        print(f"\nYa existe {destino}: se ACTUALIZA el código (tu config.json, perfiles, pautas y secciones no se tocan).")
        if input("¿Continuar? [s = sí / Enter = cancelar]: ").strip().lower() != "s":
            sys.exit("Cancelado.")
    os.makedirs(destino, exist_ok=True)
    n = copiar(destino, actualizar)
    print(f"✅ {n} elementos copiados a {destino}")

    print("\nInstalando paquetes (requests, pillow, openpyxl, numpy)...")
    res = subprocess.run([sys.executable, "-m", "pip", "install", "-r", os.path.join(destino, "requirements.txt")])
    if res.returncode != 0:
        print("⚠️ No se pudieron instalar los paquetes. Abre una terminal en la carpeta y corre: pip install -r requirements.txt")
    else:
        print("✅ Paquetes instalados.")
    print(f"\nListo. Abre la carpeta \"{NOMBRE}\" en VS Code / Antigravity (o en la terminal):")
    print(f'   cd "{destino}"')
    print("Luego sigue el README (sección \"Primeros pasos\"). Ya puedes borrar la carpeta descargada.")


if __name__ == "__main__":
    main()
