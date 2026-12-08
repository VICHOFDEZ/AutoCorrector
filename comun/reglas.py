"""Reglas que decide el CÓDIGO (no la IA): puntaje, verificación de evidencia y alertas."""
import json
import os
import re
from collections import Counter
from difflib import SequenceMatcher

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALERTAS = {
    "NO_ENCONTRADA": "No se encontró la respuesta en las páginas enviadas (revisa la prueba completa en eMarking y la carpeta posibles_vacias)",
    "EN_BLANCO": "Respuesta en blanco",
    "ILEGIBLE": "Hay partes ilegibles",
    "LECTURAS_DIFIEREN": "Las dos lecturas del manuscrito no coinciden",
    "EVIDENCIA_FALSA": "La IA citó algo que no está en la transcripción",
    "NIVELES_SALTADOS": "Cumple un nivel alto sin cumplir uno anterior",
    "SIN_DESARROLLO": "Resultado sin desarrollo",
    "METODO_DISTINTO": "Usa un método distinto a la pauta",
    "DESCUENTO": "La IA propone descuento",
    "ARRASTRE": "Se da +1 por error de arrastre (desarrollo correcto con un dato equivocado de antes)",
    "CONFIANZA_BAJA": "La IA no está segura",
    "ERROR_IA": "La IA falló",
}


def cargar_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def _mezclar(base, encima):
    salida = dict(base)
    for k, v in encima.items():
        salida[k] = _mezclar(salida[k], v) if isinstance(v, dict) and isinstance(salida.get(k), dict) else v
    return salida


def config():
    """config.json + el perfil activo (perfiles/<perfil>.json), que manda sobre lo general.
    Un perfil guarda lo propio de UNA evaluación: pauta, incisos_a_corregir, paginas y emarking.secciones."""
    cfg = cargar_json(os.path.join(RAIZ, "config.json"))
    perfil = os.environ.get("AUTOCORRECTOR_PERFIL") or cfg.get("perfil")
    if perfil:
        ruta = os.path.join(RAIZ, "perfiles", f"{perfil}.json")
        if not os.path.exists(ruta):
            disponibles = sorted(f[:-5] for f in os.listdir(os.path.join(RAIZ, "perfiles")) if f.endswith(".json")) \
                if os.path.isdir(os.path.join(RAIZ, "perfiles")) else []
            raise SystemExit(f"❌ config.json dice \"perfil\": \"{perfil}\", pero no existe perfiles/{perfil}.json. "
                             f"Perfiles disponibles: {', '.join(disponibles) or '(ninguno)'}")
        cfg = _mezclar(cfg, {k: v for k, v in cargar_json(ruta).items() if not k.startswith("_")})
        cfg["perfil"] = perfil
    return cfg


def lista_secciones(cfg, pedido=None):
    """[(nombre, carpeta_base, url_lista)].
    Con config.json → emarking → secciones: cada sección vive en secciones/<nombre>/ (pruebas, resultados, Excel...).
    pedido: None o "todas" = todas · "S1" · "S1,S3". Sin secciones configuradas: [(None, RAIZ, url_lista)]."""
    em = cfg.get("emarking", {})
    tabla = {k: v for k, v in (em.get("secciones") or {}).items() if not str(k).startswith("_")}
    if not tabla:
        if pedido and pedido != "todas":
            raise SystemExit("❌ config.json → emarking → secciones está vacío: no uses --seccion "
                             "(o agrega las secciones con sus URL).")
        return [(None, RAIZ, em.get("url_lista", ""))]
    nombres = list(tabla) if not pedido or pedido == "todas" else [x.strip() for x in pedido.split(",") if x.strip()]
    faltan = [x for x in nombres if x not in tabla]
    if faltan:
        raise SystemExit(f"❌ Estas secciones no están en config.json → emarking → secciones: {faltan}. "
                         f"Las que hay: {list(tabla)}")
    return [(x, os.path.join(RAIZ, "secciones", x), tabla[x]) for x in nombres]


def saltar_paginas(cfg):
    """Páginas que nunca se miran (portada). Van en el perfil; antes estaban en config.json → ia."""
    return set(cfg.get("saltar_paginas", cfg.get("ia", {}).get("saltar_paginas", [1])))


def incisos_pedidos(cfg, pauta=None):
    incisos = [str(i).lower() for i in cfg["incisos_a_corregir"]]
    if incisos == ["todos"]:
        pauta = pauta or cargar_json(os.path.join(RAIZ, cfg["pauta"]))
        incisos = list(pauta["incisos"])
    return incisos


def numeros_en(base):
    carpeta = os.path.join(base, "pruebas")
    return sorted(int(d) for d in os.listdir(carpeta) if d.isdigit()) if os.path.isdir(carpeta) else []


def titulo_seccion(nombre):
    return f"\n══════════ Sección {nombre} ══════════" if nombre else ""


def _rango(texto):
    """'6-9' → {6,7,8,9} ; '12' → {12} ; '6-9, 21' → {6,7,8,9,21}."""
    salida = set()
    for parte in str(texto).replace(" ", "").split(","):
        if not parte:
            continue
        a, _, b = parte.partition("-")
        salida.update(range(int(a), int(b or a) + 1))
    return salida


def paginas_utiles(cfg, incisos):
    """Páginas a enviar según config.json → "paginas" (ej. {"3": "10-13", "4": "14-17", "extra": "21-24"}).
    Una clave puede ser una pregunta ("3" = 3a, 3b, ...) o un inciso ("3a"). Siempre suma "extra".
    Devuelve None (= todas las páginas) si no está configurado o falta alguna de las preguntas pedidas."""
    tabla = {str(k).strip().lower(): v for k, v in (cfg.get("paginas") or {}).items() if not str(k).startswith("_")}
    if not tabla:
        return None
    pags = set()
    for inciso in incisos:
        i = inciso.lower()
        clave = i if i in tabla else re.match(r"\d+", i).group(0) if re.match(r"\d+", i) else None
        if clave not in tabla:
            return None
        pags |= _rango(tabla[clave])
    return pags | _rango(tabla.get("extra", ""))


def _norm(texto):
    t = str(texto).lower()
    t = re.sub(r"\\(left|right|displaystyle|mathrm|text|quad|,|;|!)", "", t)
    t = t.replace("\\cdot", "*").replace("\\times", "x")
    return re.sub(r"[^0-9a-záéíóúñ=+\-*/^().,<>|]", "", t)


# Saltos de línea que la IA escribe como texto "\\n" (y no como salto real) al copiar la evidencia.
# No toca comandos LaTeX que empiezan con \\n (\\neg, \\neq, \\notin, \\nabla...).
_SALTO_LITERAL = re.compile(r"\\n(?!(?:eg|eq|e\b|otin|ot\b|abla|u\b|i\b|exists|ewline|mid|parallel|subseteq)(?![a-z]))")


def _cita_en(c, t):
    if not c:
        return False
    if c in t:
        return True
    m = SequenceMatcher(None, c, t, autojunk=False).find_longest_match(0, len(c), 0, len(t))
    return m.size >= 0.8 * len(c)


def evidencia_existe(cita, transcripcion):
    """True si la cita (o al menos el 80% de ella, contiguo) aparece en la transcripción.
    Si la cita trae saltos de línea escritos como texto ("\\n"), también prueba quitándolos."""
    t = _norm(transcripcion)
    if _cita_en(_norm(cita), t):
        return True
    limpia = _SALTO_LITERAL.sub("\n", str(cita))
    if limpia != str(cita) and _cita_en(_norm(limpia), t):
        return True
    # Cita de varias líneas: vale si cada línea aparece en la transcripción.
    lineas = [l for l in re.split(r"\n", limpia) if _norm(l)]
    return len(lineas) > 1 and all(_cita_en(_norm(l), t) for l in lineas)


def similitud(a, b):
    return SequenceMatcher(None, _norm(a), _norm(b), autojunk=False).ratio()


_COMANDOS = {"rightarrow": "⇒", "longrightarrow": "⇒", "implies": "⇒", "leftrightarrow": "⇔", "iff": "⇔", "land": "∧", "wedge": "∧",
             "lor": "∨", "vee": "∨", "neg": "¬", "lnot": "¬", "cdot": "*", "le": "≤", "leq": "≤", "ge": "≥",
             "geq": "≥", "in": "∈", "notin": "∉", "forall": "∀", "exists": "∃", "to": "⇒", "neq": "≠", "ne": "≠",
             "sqrt": "√", "pi": "π", "theta": "θ", "sum": "Σ", "checkmark": "✓", "infty": "∞", "alpha": "α", "beta": "β"}
_TEXTO = [("<=>", "⇔"), ("<->", "⇔"), ("=>", "⇒"), ("->", "⇒"), ("→", "⇒"), ("~", "¬"), ("[check]", "✓"), ("≤", "≤"), ("<=", "≤"), (">=", "≥")]


def _tokens(texto):
    """Tokens matemáticos de una transcripción, ignorando formato (LaTeX/Unicode/ASCII), descripciones y orden."""
    t = re.sub(r"\[(dibujo|anotaci|al margen|margen|nota|en el margen|en la esquina|sobre|bajo)[^\]]*\]", " ", str(texto), flags=re.I)
    t = re.sub(r"\[tachado:[^\]]*\]", " ", t)
    t = re.sub(r"\\([a-zA-Z]+)", lambda m: f" {_COMANDOS.get(m.group(1).lower(), ' ')} ", t)
    for a, b in _TEXTO:
        t = t.replace(a, f" {b} ")
    return re.findall(r"\d+|[a-záéíóúñ]+|[^\s\w{}\\$]", t.lower())


def similitud_lecturas(a, b):
    """0..1: cuánto coinciden dos lecturas del mismo manuscrito (contenido, no formato ni orden de líneas)."""
    ca, cb = Counter(_tokens(a)), Counter(_tokens(b))
    if not ca and not cb:
        return 1.0
    return 2 * sum((ca & cb).values()) / (sum(ca.values()) + sum(cb.values()))


def formato_puntaje(nivel, descuento):
    n = f"{nivel:g}"
    return f"{n}{descuento:+g}" if descuento else n


def leer_puntaje(texto):
    """'6-2' → (6, -2) ; '4' → (4, 0) ; 'ilegible' → None."""
    t = str(texto).strip().replace(",", ".").replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)?", t)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2) or 0)


def decidir(inciso, pauta_inciso, lectura, lectura2, evaluacion, revisar_en_blanco=True,
            regla_niveles="mas_alto"):
    """Combina transcripción + evaluación de la IA y devuelve el resultado final del inciso."""
    niveles_pauta = sorted(pauta_inciso["niveles"], key=lambda n: n["puntaje"])
    maximo = niveles_pauta[-1]["puntaje"]
    alertas, detalle = [], []
    res = {"inciso": inciso, "nivel": None, "descuento": 0, "puntaje": None, "comentario": "",
           "paginas": (lectura or {}).get("paginas", []), "transcripcion": (lectura or {}).get("transcripcion", ""),
           "detalle": detalle, "alertas": alertas}

    estado = (lectura or {}).get("estado", "no_encontrada")
    if estado == "no_encontrada":
        alertas.append("NO_ENCONTRADA")
        return _cerrar(res)
    if estado == "en_blanco":
        res.update(nivel=0, puntaje=0, comentario="No responde.")
        if revisar_en_blanco:
            alertas.append("EN_BLANCO")
        return _cerrar(res)

    if (lectura.get("partes_ilegibles") or 0) > 0 or "[ilegible]" in res["transcripcion"]:
        alertas.append("ILEGIBLE")
    if lectura2 is not None:
        if lectura2.get("estado") != estado or similitud_lecturas(res["transcripcion"], lectura2.get("transcripcion", "")) < 0.85:
            alertas.append("LECTURAS_DIFIEREN")

    if not evaluacion:
        alertas.append("ERROR_IA")
        return _cerrar(res)

    # 1) Validar cada nivel: cumplido + evidencia que EXISTE en la transcripción
    por_puntaje = {float(n.get("puntaje", -1)): n for n in evaluacion.get("niveles", [])}
    validos = []
    for nivel in niveles_pauta:
        if nivel["puntaje"] == 0:
            continue
        ev = por_puntaje.get(float(nivel["puntaje"]), {})
        cumplido = bool(ev.get("cumplido"))
        evidencia = ev.get("evidencia", "")
        ok = cumplido and evidencia_existe(evidencia, res["transcripcion"])
        if cumplido and not ok:
            alertas.append("EVIDENCIA_FALSA")
        if ok:
            validos.append(nivel["puntaje"])
        detalle.append({"puntaje": nivel["puntaje"], "descriptor": nivel["descriptor"], "cumplido_ia": cumplido,
                        "aceptado": ok, "evidencia": evidencia, "razon": ev.get("razon", "")})

    # 2) El nivel lo calcula el código.
    #    "consecutivos": cuenta niveles desde abajo mientras estén todos cumplidos.
    #    "mas_alto": el nivel más alto con evidencia válida (lo que falte se refleja en el descuento).
    #    Si es solo resultado sin desarrollo, siempre se usa "consecutivos" (no se regalan niveles).
    consecutivo = 0
    for n in niveles_pauta:
        if n["puntaje"] == 0:
            continue
        if n["puntaje"] not in validos:
            break
        consecutivo = n["puntaje"]
    mas_alto = max(validos) if validos else 0
    if mas_alto != consecutivo:
        alertas.append("NIVELES_SALTADOS")
    usar_consecutivos = regla_niveles == "consecutivos" or evaluacion.get("solo_resultado")
    nivel = consecutivo if usar_consecutivos else mas_alto

    descuento = float(evaluacion.get("descuento") or 0)
    descuento = max(-2.0, min(0.0, descuento))
    if descuento and nivel > 0:
        alertas.append("DESCUENTO")
    else:
        descuento = 0.0
    if evaluacion.get("arrastre") and nivel < maximo:   # error de arrastre: +1 sobre el nivel alcanzado
        alertas.append("ARRASTRE")
        descuento = min(descuento + 1.0, maximo - nivel)

    if evaluacion.get("solo_resultado"):
        alertas.append("SIN_DESARROLLO")
    if evaluacion.get("metodo_distinto"):
        alertas.append("METODO_DISTINTO")
    if evaluacion.get("confianza", "alta") != "alta":
        alertas.append("CONFIANZA_BAJA")

    comentario = (evaluacion.get("comentario") or "").strip()
    if descuento and not comentario:
        comentario = (evaluacion.get("motivo_descuento") or evaluacion.get("motivo_arrastre") or "").strip()
    if not comentario and nivel < maximo:
        faltante = next((d["descriptor"] for d in detalle if not d["aceptado"]), "")
        comentario = f"No logra: {faltante}" if faltante else ""

    res.update(nivel=nivel, descuento=descuento, puntaje=nivel + descuento, comentario=comentario)
    return _cerrar(res)


def _cerrar(res):
    res["alertas"] = sorted(set(res["alertas"]), key=list(ALERTAS).index)
    res["estado"] = "REVISAR" if res["alertas"] else "OK"
    return res
