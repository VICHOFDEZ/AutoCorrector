# Instrucciones para el agente (corrección sin API)

> ¿Prefieres pagar por uso y no usar el chat? `python 2b_corregir_api.py` hace lo mismo con la API (ver README → Corregir con la API).

La corrección la hace un **agente de IA** (Claude, Antigravity u otro) que lee las imágenes que deja `2_preparar.py`.
La persona solo escribe en el chat del agente, con la carpeta del proyecto abierta o conectada:

> Lee INSTRUCCIONES_AGENTE.md y corrige todas las tandas de secciones/SG1/preparadas/p3/tandas.json

(`2_preparar.py` imprime ese mensaje exacto al terminar.)

---

## ¿Qué modelo elijo? (según tu herramienta)

| Trabajo | **Claude** (claude.ai / Claude Code) | **Antigravity** | **Otra herramienta** |
|---|---|---|---|
| Leer y transcribir (Fase 1) | **Sonnet 5.5** | **Claude Sonnet 5.5 (thinking)** si tu plan lo tiene (Google AI Pro pagado/Ultra); si no, **Gemini 4 Hydrogen** en *High* | Un modelo **intermedio** con visión |
| Evaluar con la pauta (Fase 2) | **Opus 5.5** | **Claude Opus 5.5 (thinking)** si tu plan lo tiene; si no, **Gemini 4 Neon** (o **Gemini 4 Carbon**) en *High* | El modelo **más capaz** que tengas |
| Tareas simples (verificar la pauta, dudas de "¿está en blanco?") | **Haiku 5.5** | **Gemini 4 Hydrogen** en *Low* | Cualquiera barato |

- En Antigravity el modelo se elige en el selector bajo la caja de texto y **se mantiene en toda la conversación**:
  usa **un chat para la Fase 1 y otro para la Fase 2** si quieres modelos distintos. En planes Free/Plus solo está
  Gemini 4 Hydrogen (sirve, pero revisa más filas del Excel). Los modelos disponibles cambian: si no ves uno de estos,
  elige el más parecido (thinking/razonamiento alto para evaluar).
- **Otra herramienta** — requisitos mínimos: (1) leer imágenes JPG de una carpeta local, (2) leer archivos de texto
  y JSON, (3) escribir un archivo JSON. Si además puede correr comandos (`python guardar.py ...`), mejor; si no,
  la persona corre ese comando a mano.
- **Ahorro de uso**: desactiva en el chat de corrección las herramientas que no se usan (búsqueda web, conectores,
  generación de imágenes, etc.); basta con leer/escribir archivos. Chat nuevo por pregunta.

---

## Para el agente

Vas a corregir pruebas manuscritas por **tandas**. Cada tanda está descrita en el `tandas.json` que te indicaron.

### Datos
- `tandas.json` → `pregunta`, `incisos`, `pauta` (ruta del archivo de pauta), `carpeta_respuestas` y la lista de
  `tandas`. Cada tanda tiene `archivo_respuesta` y sus `pruebas` (número, incisos, `imagen`, `paginas`; a veces
  `imagen_extra` = hoja extra).
- Las imágenes están en la MISMA carpeta que `tandas.json`. Cada imagen trae la hoja y su reverso lado a lado
  (página completa, en gris y con más contraste).
- Las respuestas en blanco ya las detectó el PC y **no** vienen en las tandas: no las busques.

### Paso 0 — Verificar la pauta (una vez por pregunta, rápido; si puedes, con un modelo liviano)
Abre la pauta y, para los incisos de esta pregunta: recalcula el resultado de la `solucion`, revisa que los
niveles vayan de menor a mayor y que cada descriptor sea coherente con la solución. Si encuentras un error,
**detente y avísale a la persona** (no corrijas con una pauta mala). Si está bien, dilo en una línea y sigue.

### Fase 1 — Transcribir (SIN mirar la pauta)
Para cada prueba de la tanda, mira su `imagen` (y `imagen_extra` si existe) y sigue exactamente
`prompts/transcribir.md`: copia literal, conserva errores, `[ilegible]` si dudas, no completes pasos.
Si una respuesta parece vacía, usa `"estado": "en_blanco"`; si no la encuentras, `"no_encontrada"`.
Las imágenes tienen más contraste y pueden mostrar **lápiz borrado** (trazos fantasma muy tenues): eso NO es
respuesta. No lo transcribas; menciónalo solo en `notas_lectura`.

### Fase 2 — Evaluar (ahora sí con la pauta)
Usa SOLO tu transcripción (no vuelvas a mirar la imagen) y sigue exactamente `prompts/evaluar.md` con la pauta
del inciso, incluidos sus `casos_frecuentes`, y los criterios de la carpeta `criterios/` (`generales.md` y, si
existe, `propios.md`; léelos una vez al empezar la Fase 2). La `evidencia` de cada nivel debe ser una copia exacta de un trozo
de tu transcripción. Marca `"confianza"` honestamente: la persona revisa las de confianza baja.

### Guardar: UN archivo por tanda
Escribe `<carpeta_respuestas>/<archivo_respuesta>` (ej. `secciones/SG1/resultados/agente_p3/tanda_01.json`):
```json
{
  "tanda": 1,
  "pruebas": {
    "100004": {
      "lectura": {
        "3": {"estado": "respondida", "paginas": [8, 9], "transcripcion": "...", "partes_ilegibles": 0, "notas_lectura": ""}
      },
      "evaluacion": {
        "3": {"niveles": [{"puntaje": 2, "cumplido": true, "evidencia": "...", "razon": "..."}],
              "solo_resultado": false, "metodo_distinto": false, "descuento": 0, "motivo_descuento": "",
              "arrastre": false, "motivo_arrastre": "", "confianza": "alta", "comentario": ""}
      }
    }
  }
}
```
Si ningún inciso de una prueba fue respondido, su `"evaluacion"` es `{}`.
Luego corre (o pídele a la persona que corra): `python guardar.py <ruta del archivo de la tanda>`.
Si `guardar.py` muestra ❌, corrige solo esas pruebas y vuelve a guardar la tanda. Sigue con la tanda siguiente.

### No hagas
- No calcules puntajes finales ni notas: eso lo hace `3_revisar.py`.
- No escribas fuera de `carpeta_respuestas`. No abras `calibracion.csv` ni `pendientes.csv` (son notas humanas).
- No te conectes a WebC ni subas notas.

Al terminar todas las tandas, dile a la persona: "Listo. Corre: `python 3_revisar.py --ia agente_pN`" (con el número de la pregunta).
