"""
Pautas: crearla desde la rúbrica de eMarking y verificarla antes de corregir.

    python verificar_pauta.py --crear MAT109_Control2       → arma pautas/MAT109_Control2.json con los niveles y
                                                              descriptores de la rúbrica de eMarking (de una prueba ya
                                                              descargada). Tú (o Claude) completas "enunciado" y
                                                              "solucion" desde la pauta oficial (PDF).
    python verificar_pauta.py                                → revisa la pauta del perfil activo

La verificación del CÓDIGO revisa la forma: niveles ordenados, que exista el nivel 0, puntajes repetidos, campos
vacíos, que los incisos a corregir existan y que coincidan con las tarjetas de eMarking.
La verificación de CONTENIDO (recalcular la solución y ver que los niveles sean coherentes) la hace el agente en
el Paso 0 de INSTRUCCIONES_AGENTE.md, con un modelo liviano.
"""
import argparse
import json
import os
import re

from comun.emarking import criterios
from comun.inicio import iniciar
from comun.reglas import RAIZ, cargar_json, config, incisos_pedidos, lista_secciones, numeros_en

PENDIENTE = "COMPLETAR desde la pauta oficial"


def rubrica_descargada(cfg):
    """La rúbrica de eMarking (_rubrica.json) de la primera prueba descargada que encuentre."""
    for _, base, _ in lista_secciones(cfg):
        for n in numeros_en(base):
            ruta = os.path.join(base, "pruebas", str(n), "_rubrica.json")
            if os.path.exists(ruta):
                return criterios(cargar_json(ruta)), ruta
    return None, None


def crear(nombre, cfg):
    crits, ruta = rubrica_descargada(cfg)
    if not crits:
        raise SystemExit("❌ No hay ninguna prueba descargada para leer la rúbrica. Corre primero: python 1_descargar.py <una prueba> --seccion <S>")
    destino = os.path.join(RAIZ, "pautas", f"{nombre}.json")
    if os.path.exists(destino):
        raise SystemExit(f"❌ Ya existe {os.path.relpath(destino, RAIZ)}. Elige otro nombre o bórrala primero.")
    def orden(k):
        m = re.match(r"(\d+)(.*)", k)
        return (int(m.group(1)), m.group(2)) if m else (999, k)
    pauta = {"nombre": nombre, "notas_generales": PENDIENTE, "incisos": {}}
    for clave in sorted(crits, key=orden):
        c = crits[clave]
        pauta["incisos"][clave] = {
            "criterio_emarking": re.sub(r"<[^>]+>", "", c["nombre"]).strip(),
            "enunciado": PENDIENTE,
            "solucion": PENDIENTE,
            "niveles": [{"puntaje": n["puntaje"], "descriptor": n["descripcion"] or PENDIENTE} for n in c["niveles"]],
            "respuestas_equivalentes": "",
            "casos_frecuentes": [],
        }
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(pauta, f, ensure_ascii=False, indent=1)
    print(f"✅ {os.path.relpath(destino, RAIZ)} creada con {len(crits)} criterios de la rúbrica de eMarking.")
    print("   Ahora pásale a Claude el PDF de la pauta oficial y pídele que complete \"enunciado\" y \"solucion\"\n"
          "   (y \"notas_generales\") SIN cambiar los niveles. Luego: python verificar_pauta.py")


def verificar(cfg):
    pauta = cargar_json(os.path.join(RAIZ, cfg["pauta"]))
    incisos = incisos_pedidos(cfg, pauta)
    errores, avisos = [], []
    for i in incisos:
        if i not in pauta["incisos"]:
            errores.append(f"el inciso {i} está en incisos_a_corregir pero no en la pauta")
    crits, _ = rubrica_descargada(cfg)
    for i in incisos:
        p = pauta["incisos"].get(i)
        if not p:
            continue
        pts = [n["puntaje"] for n in p.get("niveles", [])]
        if not pts:
            errores.append(f"{i}: no tiene niveles")
            continue
        if pts != sorted(pts):
            errores.append(f"{i}: los niveles no van de menor a mayor ({pts})")
        if len(set(pts)) != len(pts):
            errores.append(f"{i}: hay puntajes repetidos ({pts})")
        if 0 not in pts:
            avisos.append(f"{i}: no tiene nivel 0")
        for campo in ("enunciado", "solucion"):
            if not str(p.get(campo, "")).strip() or PENDIENTE in str(p.get(campo)):
                errores.append(f"{i}: falta completar \"{campo}\"")
        for n in p.get("niveles", []):
            if PENDIENTE in str(n.get("descriptor")) or not str(n.get("descriptor", "")).strip():
                errores.append(f"{i}: el nivel {n['puntaje']} no tiene descriptor")
        if not p.get("casos_frecuentes"):
            avisos.append(f"{i}: sin \"casos_frecuentes\" (se agregan a medida que aparecen en la revisión)")
        if crits:
            c = crits.get(i)
            if not c:
                errores.append(f"{i}: no hay un criterio de eMarking con ese número (no se podrá subir)")
            else:
                tarjetas = [n["puntaje"] for n in c["niveles"]]
                if sorted(tarjetas) != sorted(pts):
                    errores.append(f"{i}: los puntajes de la pauta {pts} no coinciden con las tarjetas de eMarking {tarjetas}")
    print(f"📘 Pauta: {cfg['pauta']} — incisos a corregir: {', '.join(incisos)}")
    if not crits:
        avisos.append("no encontré la rúbrica de eMarking (_rubrica.json de una prueba descargada): no se comparó con las tarjetas")
    for a in avisos:
        print(f"   ⚠️ {a}")
    for e in errores:
        print(f"   ❌ {e}")
    if errores:
        raise SystemExit(f"\n❌ La pauta tiene {len(errores)} problema(s). Corrígelos antes de corregir pruebas.")
    print("✅ Forma de la pauta OK. El agente revisa el contenido (Paso 0 de INSTRUCCIONES_AGENTE.md).")


def main():
    iniciar()
    ap = argparse.ArgumentParser()
    ap.add_argument("--crear", metavar="NOMBRE", help="crear pautas/NOMBRE.json desde la rúbrica de eMarking")
    args = ap.parse_args()
    cfg = config()
    if args.crear:
        crear(args.crear, cfg)
    else:
        verificar(cfg)


if __name__ == "__main__":
    main()
