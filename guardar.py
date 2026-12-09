"""
Guarda la respuesta de UNA tanda del agente (un solo archivo por tanda = menos escrituras y menos uso).

    python guardar.py secciones/SG1/resultados/agente_p3/tanda_01.json
    python guardar.py secciones/SG1/resultados/agente_p3            → todas las tandas de esa carpeta

Formato que escribe el agente (ver INSTRUCCIONES_AGENTE.md):
{
  "tanda": 1,
  "pruebas": {
    "100004": {
      "lectura":    {"3": {"estado": "respondida", "paginas": [8, 9], "transcripcion": "...", "partes_ilegibles": 0, "notas_lectura": ""}},
      "evaluacion": {"3": {"niveles": [...], "descuento": 0, "confianza": "alta", "comentario": "", ...}}
    }
  }
}
Revisa el formato, avisa si falta alguna prueba de la tanda o si una cita (evidencia) no está en la transcripción,
y deja cada prueba en <carpeta>/<prueba>/lectura1.json y evaluacion.json (lo que lee 3_revisar.py).
Si algo está mal, muestra el error completo y no guarda esa prueba.
"""
import glob
import json
import os
import sys

from comun.inicio import iniciar
from comun.reglas import RAIZ, evidencia_existe

ESTADOS = {"respondida", "en_blanco", "no_encontrada"}


def errores_prueba(prueba, datos, incisos_esperados):
    errores, avisos = [], []
    lect, ev = datos.get("lectura"), datos.get("evaluacion")
    if not isinstance(lect, dict):
        return [f"falta \"lectura\" (un objeto con un inciso por clave)"], avisos
    if not isinstance(ev, dict):
        errores.append("falta \"evaluacion\" (usa {} si no respondió nada)")
        ev = {}
    for inciso, l in lect.items():
        if l.get("estado") not in ESTADOS:
            errores.append(f"inciso {inciso}: \"estado\" debe ser uno de {sorted(ESTADOS)} (dice {l.get('estado')!r})")
            continue
        if l["estado"] != "respondida":
            continue
        if not str(l.get("transcripcion", "")).strip():
            errores.append(f"inciso {inciso}: está \"respondida\" pero la transcripción está vacía")
        e = ev.get(inciso)
        if not e:
            errores.append(f"inciso {inciso}: está respondida pero no tiene evaluación")
            continue
        if not isinstance(e.get("niveles"), list):
            errores.append(f"inciso {inciso}: la evaluación no tiene la lista \"niveles\"")
            continue
        for n in e["niveles"]:
            if n.get("cumplido") and not evidencia_existe(n.get("evidencia", ""), l.get("transcripcion", "")):
                avisos.append(f"inciso {inciso}, nivel {n.get('puntaje')}: la cita no está en la transcripción "
                              f"(quedará como EVIDENCIA_FALSA en el Excel)")
        if e.get("descuento") not in (0, -1, -2, None):
            errores.append(f"inciso {inciso}: \"descuento\" debe ser 0, -1 o -2 (dice {e.get('descuento')!r})")
    faltan = [i for i in incisos_esperados if i not in lect]
    if faltan:
        errores.append(f"faltan los incisos {faltan} en \"lectura\" (si no los encontró usa \"estado\": \"no_encontrada\")")
    return errores, avisos


def esperado_en_tanda(carpeta, numero):
    """Pruebas e incisos que el manifiesto (tandas.json) dice que van en esa tanda."""
    preg = os.path.basename(carpeta).replace("agente_p", "")
    manif = os.path.join(os.path.dirname(os.path.dirname(carpeta)), "preparadas", f"p{preg}", "tandas.json")
    if not os.path.exists(manif):
        return None
    with open(manif, encoding="utf-8") as f:
        for t in json.load(f)["tandas"]:
            if t["tanda"] == numero:
                return {str(x["prueba"]): x["incisos"] for x in t["pruebas"]}
    return None


def guardar_tanda(ruta):
    carpeta = os.path.dirname(os.path.abspath(ruta))
    with open(ruta, encoding="utf-8") as f:
        tanda = json.load(f)   # si el JSON está mal escrito, el error dice la línea y columna
    pruebas = tanda.get("pruebas")
    if not isinstance(pruebas, dict) or not pruebas:
        raise SystemExit(f"❌ {ruta}: falta \"pruebas\" (un objeto con una entrada por número de prueba).")
    esperado = esperado_en_tanda(carpeta, tanda.get("tanda")) or {}
    ok = mal = 0
    print(f"📄 {os.path.relpath(ruta, RAIZ)} — tanda {tanda.get('tanda', '?')}: {len(pruebas)} pruebas")
    for prueba, datos in pruebas.items():
        if not str(prueba).isdigit():
            print(f"   ❌ \"{prueba}\" no es un número de prueba")
            mal += 1
            continue
        errores, avisos = errores_prueba(prueba, datos, esperado.get(str(prueba), []))
        for a in avisos:
            print(f"   ⚠️ {prueba}: {a}")
        if errores:
            mal += 1
            for e in errores:
                print(f"   ❌ {prueba}: {e}")
            continue
        destino = os.path.join(carpeta, str(prueba))
        os.makedirs(destino, exist_ok=True)
        with open(os.path.join(destino, "lectura1.json"), "w", encoding="utf-8") as f:
            json.dump({"respuestas": datos["lectura"]}, f, ensure_ascii=False, indent=1)
        with open(os.path.join(destino, "evaluacion.json"), "w", encoding="utf-8") as f:
            json.dump(datos["evaluacion"], f, ensure_ascii=False, indent=1)
        ok += 1
    faltan = sorted(set(esperado) - set(map(str, pruebas)), key=int)
    if faltan:
        print(f"   ⚠️ Faltan estas pruebas de la tanda: {', '.join(faltan)} (pídele al agente que las corrija, o vuelve a correr 2b_corregir_api.py si usas la API)")
    print(f"   ✅ {ok} guardadas" + (f" · ❌ {mal} con errores (no se guardaron)" if mal else ""))
    return mal == 0 and not faltan


def main():
    iniciar()
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    ruta = sys.argv[1] if os.path.isabs(sys.argv[1]) else os.path.join(RAIZ, sys.argv[1])
    archivos = sorted(glob.glob(os.path.join(ruta, "tanda_*.json"))) if os.path.isdir(ruta) else [ruta]
    if not archivos:
        raise SystemExit(f"❌ No hay archivos tanda_*.json en {ruta}")
    todo_ok = all([guardar_tanda(a) for a in archivos])
    carpeta = os.path.basename(os.path.dirname(os.path.abspath(archivos[0])))
    print(f"\n{'✅ Listo.' if todo_ok else '⚠️ Revisa lo marcado arriba.'} Arma el Excel con: python 3_revisar.py --ia {carpeta}")


if __name__ == "__main__":
    main()
