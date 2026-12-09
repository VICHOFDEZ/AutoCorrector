"""
Limpieza de archivos de pruebas (datos de alumnos y temporales).

    python limpiar.py                          → SIMULA la limpieza segura (no borra nada)
    python limpiar.py --ejecutar               → borra lo seguro: __pycache__, filtro_revision.pdf, preparadas/ y _lista_crudo.html
    python limpiar.py --final                  → SIMULA la limpieza final (tras recorrecciones y calibración)
    python limpiar.py --final --ejecutar       → guarda un .zip liviano en archivo/ y borra las carpetas de sección
    python limpiar.py --final --seccion SG1,SG2 --ejecutar   → solo esas secciones

Limpieza final:
  - Guarda en archivo/<fecha>_<secciones>.zip lo liviano y útil para calibrar a futuro:
    resultados (JSON), calibracion.csv, revision_*.xlsx, log_subida_*.csv, pendientes.csv, filtro.csv y _rubrica.json.
  - Borra secciones/<S>/ completa (imágenes de las pruebas incluidas: son lo pesado y se pueden volver a bajar con 1_descargar.py).
  - No toca el código, config.json, perfiles/, pautas/ ni prompts/.
"""
import argparse
import glob
import os
import shutil
import stat
import sys
import zipfile
from datetime import datetime

from comun.inicio import iniciar

RAIZ = os.path.dirname(os.path.abspath(__file__))
SECCIONES = os.path.join(RAIZ, "secciones")
LIVIANOS = ("calibracion.csv", "pendientes.csv", "filtro.csv")
# Datos personales que también se borran en la limpieza segura (cookie nunca se guarda; esto es lo que queda)
PERSONALES = ("_lista_crudo.html", "mosaico_*.jpg")


def mb(n):
    return f"{n / 1e6:,.1f} MB"


def peso(ruta):
    if os.path.isfile(ruta):
        return os.path.getsize(ruta)
    total = 0
    for base, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(base, a))
            except OSError:
                pass
    return total


def borrar(ruta):
    def forzar(func, p, _):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if os.path.isdir(ruta):
        shutil.rmtree(ruta, onerror=forzar)
    elif os.path.exists(ruta):
        os.remove(ruta)


def secciones_elegidas(filtro):
    if not os.path.isdir(SECCIONES):
        return []
    todas = sorted(d for d in os.listdir(SECCIONES) if os.path.isdir(os.path.join(SECCIONES, d)))
    if not filtro or filtro.lower() == "todas":
        return todas
    pedidas = [s.strip() for s in filtro.split(",") if s.strip()]
    faltan = [s for s in pedidas if s not in todas]
    if faltan:
        sys.exit(f"❌ No existen en secciones/: {', '.join(faltan)}. Hay: {', '.join(todas) or '(ninguna)'}")
    return pedidas


def objetivos_seguros(secs):
    lista = []
    for base, dirs, _ in os.walk(RAIZ):
        if "__pycache__" in dirs:
            lista.append(os.path.join(base, "__pycache__"))
    for s in secs:
        for nombre in ("filtro_revision.pdf", "preparadas"):   # se vuelven a generar con 1b_filtrar / 2_preparar
            ruta = os.path.join(SECCIONES, s, nombre)
            if os.path.exists(ruta):
                lista.append(ruta)
    for patron in PERSONALES:
        lista += glob.glob(os.path.join(RAIZ, patron))
    return lista


def es_liviano(rel):
    nombre = os.path.basename(rel)
    partes = rel.replace("\\", "/").split("/")
    if len(partes) == 1:
        return (nombre in LIVIANOS or nombre.startswith("log_subida_")
                or (nombre.startswith("calibracion_") and nombre.endswith(".csv"))
                or (nombre.startswith("revision") and nombre.endswith(".xlsx")))
    if partes[0] == "resultados" and nombre.endswith(".json"):
        return True
    return partes[0] == "pruebas" and nombre == "_rubrica.json"


def archivar(secs):
    destino = os.path.join(RAIZ, "archivo")
    os.makedirs(destino, exist_ok=True)
    zip_ruta = os.path.join(destino, f"{datetime.now():%Y%m%d_%H%M}_{'_'.join(secs)}.zip")
    n = 0
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for s in secs:
            base_s = os.path.join(SECCIONES, s)
            for base, _, archivos in os.walk(base_s):
                for a in archivos:
                    completo = os.path.join(base, a)
                    rel = os.path.relpath(completo, base_s)
                    if es_liviano(rel):
                        z.write(completo, os.path.join(s, rel))
                        n += 1
    return zip_ruta, n


def main():
    iniciar()
    ap = argparse.ArgumentParser(description="Limpia archivos temporales y datos de pruebas.")
    ap.add_argument("--final", action="store_true", help="limpieza final: archiva lo liviano y borra las secciones")
    ap.add_argument("--seccion", help="SG1, SG1,SV2 o todas (por defecto: todas)")
    ap.add_argument("--ejecutar", action="store_true", help="borra de verdad (sin esto solo simula)")
    args = ap.parse_args()

    secs = secciones_elegidas(args.seccion)
    objetivos = objetivos_seguros(secs)
    if args.final:
        objetivos = [o for o in objetivos if not o.startswith(SECCIONES + os.sep)]
        objetivos += [os.path.join(SECCIONES, s) for s in secs]

    if not objetivos:
        print("✅ No hay nada que limpiar.")
        return

    total = 0
    print("Se borraría:" if not args.ejecutar else "Se va a borrar:")
    for o in objetivos:
        p = peso(o)
        total += p
        print(f"  {os.path.relpath(o, RAIZ):55s} {mb(p):>12s}")
    print(f"  {'TOTAL':55s} {mb(total):>12s}")
    if args.final:
        print("\nAntes de borrar se guarda un .zip liviano en archivo/ (resultados, calibración, Excel y logs).")
        print("⚠️  Haz la limpieza final SOLO cuando ya terminaron las recorrecciones y revisaste la calibración.")

    if not args.ejecutar:
        print("\n(Simulación: no se borró nada. Agrega --ejecutar para hacerlo.)")
        return

    if args.final:
        if input("\nEscribe BORRAR para confirmar: ").strip() != "BORRAR":
            print("Cancelado. No se borró nada.")
            return
        zip_ruta, n = archivar(secs)
        print(f"📦 Archivo guardado: {os.path.relpath(zip_ruta, RAIZ)} ({n} archivos, {mb(os.path.getsize(zip_ruta))})")

    errores = 0
    for o in objetivos:
        try:
            borrar(o)
        except Exception as e:
            errores += 1
            print(f"  ❌ No se pudo borrar {os.path.relpath(o, RAIZ)}: {e} (¿está abierto en Excel o en otro programa?)")
    print(f"✅ Listo: se liberaron ~{mb(total)}." if not errores else f"⚠️ Terminó con {errores} errores (ver arriba).")
    if args.final:
        print("Recuerda: en config.json cambia las URL de 'secciones' antes de la próxima prueba.")


if __name__ == "__main__":
    main()
