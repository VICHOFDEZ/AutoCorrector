"""
Chequeo antes de subir a GitHub: que no se suban claves, cookies ni datos de alumnos.

    python revisar_antes_de_subir.py             → revisa los archivos que git subiría (los ya agregados + los cambios)
    python revisar_antes_de_subir.py --instalar  → lo deja automático: corre solo antes de cada "git push"

Si encuentra algo, lo muestra y (como gancho de git) BLOQUEA el push. Revisa:
  - archivos que nunca deben subirse (Excel, CSV de notas, imágenes de pruebas, secciones/, resultados/, ...)
  - textos que parecen secretos: claves de API, cookies MoodleSession, tokens
  - textos que parecen datos de alumnos: RUT chilenos, correos de alumnos
  - rutas personales (C:\\Users\\<nombre>\\...)
"""
import os
import re
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))

PROHIBIDOS = [
    (r"(^|/)(secciones|archivo|respaldos)/", "carpeta con datos de alumnos"),
    (r"(^|/)(pruebas|resultados)/(?!\.gitkeep$)", "carpeta con datos de alumnos"),
    (r"\.(xlsx|xls|jpg|jpeg|png|pdf|zip)$", "archivo de datos (Excel, imagen, PDF o zip)"),
    (r"(^|/)(calibracion|pendientes|filtro|costos)\.csv$|log_subida_.*\.csv$", "CSV con notas o datos de pruebas"),
    (r"(^|/)(claves\.json|\.registro\.json|_lista_crudo\.html|_api_lote\.json)$", "archivo privado"),
    (r"(^|/)perfiles/(?!ejemplo\.json$)", "perfil personal (URLs de tus secciones)"),
    (r"(^|/)(entregas/|empaquetar\.py$)", "entregas marcadas (privado del autor)"),
    (r"(^|/)pautas/(?!ejemplo\.json$)", "pauta real (soluciones de una evaluación)"),
    (r"(^|/)calibracion(?!_ejemplo)[^/]*\.csv$", "notas humanas"),
]
PERMITIDOS = {"pruebas/.gitkeep", "resultados/.gitkeep"}

PATRONES = [
    (r"sk-ant-[A-Za-z0-9_\-]{20,}", "clave de API de Anthropic"),
    (r"AIza[0-9A-Za-z_\-]{30,}", "clave de API de Google"),
    (r"MoodleSession\s*[=:]\s*['\"]?[a-z0-9]{20,}", "cookie MoodleSession"),
    (r"(?i)(api[_-]?key|token|password|contraseña)\s*[=:]\s*['\"][^'\"\s]{12,}['\"]", "posible secreto"),
    (r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b", "posible RUT"),
    (r"[A-Za-z0-9._%+-]+@(alumnos\.)?uai\.cl", "correo institucional"),
    (r"(?i)[A-Z]:\\\\?Users\\\\?[A-Za-z0-9._-]+", "ruta personal de Windows"),
]
EXTENSIONES_TEXTO = (".py", ".md", ".json", ".txt", ".csv", ".html", ".cfg", ".toml", ".yml", ".yaml", "")


def git(*args):
    return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8").stdout


def archivos_a_revisar():
    rastreados = set(git("ls-files").splitlines())
    nuevos = set(git("ls-files", "--others", "--exclude-standard").splitlines())
    return sorted(rastreados | nuevos)


def revisar():
    problemas = []
    for rel in archivos_a_revisar():
        if rel in PERMITIDOS or not os.path.exists(os.path.join(RAIZ, rel)):
            continue
        for patron, motivo in PROHIBIDOS:
            if re.search(patron, rel.replace("\\", "/")):
                problemas.append(f"{rel}: {motivo}")
                break
        else:
            if not rel.endswith(EXTENSIONES_TEXTO) or rel == os.path.basename(__file__):
                continue
            try:
                with open(os.path.join(RAIZ, rel), encoding="utf-8", errors="ignore") as f:
                    for n, linea in enumerate(f, 1):
                        for patron, motivo in PATRONES:
                            if re.search(patron, linea):
                                problemas.append(f"{rel}, línea {n}: {motivo}")
            except OSError:
                pass
    return problemas


def instalar():
    hooks = os.path.join(RAIZ, ".git", "hooks")
    if not os.path.isdir(hooks):
        sys.exit("❌ Esta carpeta no es un repositorio git (falta .git).")
    ruta = os.path.join(hooks, "pre-push")
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write('#!/bin/sh\npython revisar_antes_de_subir.py || python3 revisar_antes_de_subir.py\n')
    os.chmod(ruta, 0o755)
    print("✅ Listo: antes de cada git push se revisará que no subas claves ni datos de alumnos.")


def main():
    if "--instalar" in sys.argv:
        instalar()
        return
    problemas = revisar()
    if problemas:
        print("❌ NO SUBAS TODAVÍA. Encontré esto:")
        for p in problemas:
            print("   • " + p)
        print("Sácalo del repositorio (git rm --cached <archivo>) o bórralo, y agrega su patrón a .gitignore.")
        sys.exit(1)
    print("✅ Chequeo pre-push OK: sin claves, cookies ni datos de alumnos.")


if __name__ == "__main__":
    main()
