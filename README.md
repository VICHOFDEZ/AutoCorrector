# AutoCorrector v2 — Corrección de pruebas de eMarking (WebC) con IA

Descarga las pruebas de eMarking, aparta las páginas vacías, las corrige con Claude por API (en lote) y arma un Excel
para que **tú revises**. Después sube a eMarking solo lo que aprobaste: puntaje por pregunta y un comentario corto.
**No usa mouse ni capturas de pantalla.**

📋 **Todos los comandos con sus opciones: [COMANDOS.md](COMANDOS.md)**

```
1_descargar → 1b_filtrar → (revisas filtro_revision.pdf) → 2_corregir → 3_revisar → (revisas el Excel) → 4_subir
```

---

## A. Preparación (una vez por evaluación)

| # | Qué | Cómo |
|---|---|---|
| A1 | **Pauta** en `pautas/` | Pásale el PDF de la pauta a Claude y que la convierta al formato de `MAT109_P3.json`. |
| A2 | **`config.json`** | `pauta` (archivo de A1) · `incisos_a_corregir` (ej. `["todos"]` o `["3a","3b"]`) · `emarking.url_lista` (URL de la página con la lista de pruebas) · `paginas` (opcional, ver abajo). |
| A3 | **API de Claude** | platform.claude.com → cargar crédito → crear API key → copiar `claves_ejemplo.json` como `claves.json` y pegarla en `"claude"`. Poner un **límite de gasto**. `claves.json` nunca se sube a GitHub. |
| A4 | **Calibración** (recomendado con cada pauta nueva) | Corrige a mano 5 pruebas en eMarking, corre `python exportar_mis_notas.py` y luego los pasos B con esas 5. La hoja "Calibración" del Excel te dice cuánto coincide la IA contigo. Ajusta la pauta/reglas si hace falta y repite solo la evaluación con `--solo-evaluar`. |

**Varias secciones:** en `config.json` → `emarking` → `secciones` pon una línea por sección con la URL de su lista de pruebas
(`"S1": "https://..."`). Cada sección queda en su carpeta `secciones/<nombre>/` (pruebas, resultados, filtro, Excel, calibración) y
todos los comandos trabajan con todas las secciones; `--seccion S1` para una sola. `2_corregir.py` envía todas las secciones en el mismo lote.

**Corregir solo algunas preguntas (más barato):** en `config.json` → `paginas`, anota en qué páginas está cada pregunta y la hoja extra, por ejemplo
`"paginas": {"1": "2-5", "2": "6-9", "3": "10-13", "4": "14-17", "5": "18-20", "extra": "21-24"}` (también sirve por inciso: `"4a": "14-15"`).
Con `incisos_a_corregir: ["3a","3b"]` solo se filtran y se envían las páginas 10–13 + 21–24. Mira el formato en una prueba descargada (`pruebas/<n>/`)
y deja **una página de margen** si los alumnos suelen seguir en la página siguiente. Si una pregunta pedida no está en la tabla, se envían todas las páginas.
Si la IA no encuentra una respuesta en esas páginas, queda en REVISAR ("No se encontró la respuesta en las páginas enviadas").

Instalación (una sola vez): descargar el proyecto, abrir la carpeta en VS Code / Antigravity y en la terminal:
```
pip install -r requirements.txt
```

## B. Corrección (cada vez)

Siempre en la terminal, **dentro de la carpeta del proyecto** (`cd "ruta\de\la\carpeta"`).

| # | Paso | Comando | Tiempo |
|---|---|---|---|
| B1 | Descargar desde WebC (pide tu cookie `MoodleSession`) | `python 1_descargar.py todas` | ~5–10 min |
| B2 | Apartar páginas vacías | `python 1b_filtrar.py` | 1–2 min |
| B3 | **Revisar `filtro_revision.pdf`** (miniaturas de todo lo que NO se envía, portada incluida). Si una tiene escritura: `python 1b_filtrar.py --devolver <prueba> <página>` | — | ~5 min |
| B4 | Corregir con Claude en lote | `python 2_corregir.py --esperar` (deja el PC prendido) o `python 2_corregir.py` y lo vuelves a correr más tarde | normalmente < 1–2 h |
| B5 | Armar el Excel | `python 3_revisar.py` | segundos |
| B6 | **Revisar el Excel**: filas amarillas/rojas + una muestra de las verdes. Ajusta `PUNTAJE FINAL` (ej. `4` o `6-2`), `COMENTARIO FINAL` y pon `SUBIR = SI` | — | lo que más tiempo toma |
| B7 | Subir a eMarking: primero simula, luego ejecuta | `python 4_subir.py revision_claude.xlsx` → `... --ejecutar` | ~10 min |

### Qué hace el paso B4 (por cada prueba) — "cascada"
| Paso | Modelo (en `config.json` → `ia.claude`) | Cuándo | Qué hace |
|---|---|---|---|
| Lectura principal | Claude **Sonnet 5.5** | siempre | Transcribe el manuscrito **sin ver la pauta** (no puede "arreglar" hacia la respuesta correcta). |
| Lectura de control | Claude **Haiku 5.5** | siempre | Otra transcripción independiente y muy barata, solo para detectar diferencias. |
| Árbitro | Claude **Opus 5.5** | solo en preguntas donde las dos lecturas no coinciden o hay `[ilegible]` | Relee **solo las páginas de esas preguntas**. Si coincide con Sonnet → se usa Sonnet. Si Sonnet no pudo leer y Opus sí → se usa Opus (y se compara con Haiku). Si no coinciden → REVISAR. |
| Evaluación | Claude **Opus 5.5** | siempre | Compara **solo el texto transcrito** con la pauta: qué niveles cumple y con qué cita exacta. |

Los pasos van en lotes sucesivos (automático; normalmente 2–3 lotes de < 1 hora). El costo de cada paso queda en `costos.csv`.
Opciones: `--rapido` (sin lote, ~20–30 min, el doble de precio) · `--solo-evaluar` (rehace solo la evaluación, para calibrar barato) · `--evaluador sonnet` (otro evaluador solo esta vez, para comparar) · `--incisos 3a,3b` · `--rehacer` · `100001 100001` (solo esas pruebas).

### Colores del Excel
- 🟩 **OK**: sin alertas, viene con `SUBIR = SI`. Revisa igual algunas al azar.
- 🟨 **REVISAR**: la columna *Alertas* dice por qué. El link de *Prueba* abre la prueba en eMarking.
- 🟥 **Sin puntaje**: no se encontró la respuesta o la IA falló.
- Si algo es **ilegible**, `PUNTAJE FINAL` queda **vacío** (nunca 0): tienes que ponerlo tú.

---

## Cómo evita que la IA "invente"
| Riesgo | Defensa |
|---|---|
| "Arregla" lo que escribió el alumno | Transcribe sin ver la pauta. Doble lectura con otro modelo: si difieren → REVISAR. |
| Letra que no se entiende | Debe poner `[ilegible]` en vez de adivinar → REVISAR y sin nota precargada. |
| Puntaje completo por la respuesta final | Cada nivel exige una **cita exacta** del alumno y el código verifica que exista. Solo resultado → no se regalan niveles. |
| La IA elige el puntaje a su gusto | La IA dice qué niveles se cumplen; **el puntaje lo calcula el código** (`comun/reglas.py`). |
| Método distinto válido | Se acepta pero queda en REVISAR. |
| Página con respuesta descartada | El filtro no borra nada y genera `filtro_revision.pdf` para que lo verifiques. |
| Se sube algo sin revisar | Solo sube `SUBIR = SI`, primero simula, pide confirmación y no toca preguntas que ya tenían nota. |

Reglas de corrección (calibradas con un ayudante): copiar el enunciado o los datos no es avance (salvo si el nivel pide identificarlos) · si el nivel pide "plantear", plantear bien = nivel completo y plantear con error = nivel −1 · crédito parcial = nivel con descuento −1/−2 · si el nivel pide varios resultados y obtiene solo parte (con desarrollo, no "mágicamente"): falta 1 → −1, faltan 2 o más → −2 · nunca descontar por notación. Están en `prompts/evaluar.md`.

## Carpetas y archivos
| | Qué es | ¿Lo editas? |
|---|---|---|
| `config.json` | Evaluación, incisos, modelos, filtro | Sí |
| `claves.json` | API keys (privado) | Una vez |
| `pautas/` | Pautas en JSON | Por evaluación |
| `prompts/` | Instrucciones de la IA (transcribir / evaluar) | Solo para ajustar reglas |
| `pruebas/` | Páginas descargadas; `posibles_vacias/` = apartadas (privado) | No |
| `resultados/` | Lecturas y evaluaciones por prueba (privado) | No |
| `filtro_revision.pdf` | Lo que no se envía a la IA | Lo revisas |
| `revision_*.xlsx` | Excel de revisión | Sí |
| `costos.csv` | Gasto por prueba y paso | No |

## Otros
- **Modo agente** (sin API, con Antigravity): ver `INSTRUCCIONES_AGENTE.md`. Es mucho más lento.
- **Gemini por API**: `python 2_corregir.py --ia gemini` (una prueba a la vez).
- Problemas frecuentes: "¿Expiró la sesión?" → vuelve a copiar `MoodleSession` · "Falta la API key" → el archivo debe llamarse `claves.json` · error 404 de modelo → revisa el nombre en `config.json` · lote "en proceso" → espera y vuelve a correr el comando.

## Licencia y uso

© 2026 Vicente Fernández Fonseca — **Todos los derechos reservados.** Desarrollado con apoyo de Claude (Anthropic).

Este repositorio usa una licencia propia, **Custom Non-Commercial & Responsible Use License** (ver [`LICENSE`](LICENSE)). En resumen:

- ✅ **Puedes** verlo, descargarlo, estudiarlo y modificarlo para uso personal, aprendizaje o portafolio, manteniendo el aviso de autoría.
- ❌ **No puedes** venderlo, sublicenciarlo ni usarlo en productos o servicios con fines de lucro.
- 🏫 **Instituciones** (universidades, colegios, facultades, empresas u organismos públicos), y quienes corrijan en su nombre, necesitan **autorización previa y por escrito** del autor, aunque no tengan fines de lucro.
- 🧑‍🏫 **Uso responsable:** está prohibido usarlo para corregir evaluaciones a escala institucional o para reemplazar a ayudantes y docentes sin que una persona revise y apruebe cada nota antes de publicarla.
- ⚠️ Se entrega **"tal cual"**, sin garantías. Quien publica una nota es responsable de revisarla.

Para pedir autorización, escribe al autor a través de GitHub ([VICHOFDEZ](https://github.com/VICHOFDEZ)).
