# AutoCorrector v2 — Corrección de pruebas de eMarking (WebC) con IA

El programa descarga las pruebas de eMarking, las corrige con IA y arma un Excel para que tú revises.
Después sube a eMarking solo lo que aprobaste, con el puntaje y un comentario corto en cada pregunta.
**No usa el mouse ni capturas de pantalla.**

```
 1_descargar.py     2_corregir.py           3_revisar.py          4_subir.py
 ┌───────────┐    ┌──────────────────┐    ┌───────────────┐    ┌──────────────┐
 │ WebC →    │ →  │ IA lee y evalúa  │ →  │ Excel para    │ →  │ Excel →      │
 │ páginas   │    │ (Gemini/Claude)  │    │ que TÚ revises│    │ eMarking     │
 │ JPG       │    │ o modo agente    │    │               │    │              │
 └───────────┘    └──────────────────┘    └───────────────┘    └──────────────┘
```

---

## 0. Instalar (una sola vez)

1. En esta página de GitHub: botón verde **Code → Download ZIP**. Descomprímelo, por ejemplo en `Documentos\AutoCorrector`.
2. Abre esa carpeta en **VS Code** (Archivo → Abrir carpeta).
3. Abre la terminal de VS Code (menú Terminal → Nuevo terminal) y escribe:
   ```
   pip install -r requirements.txt
   ```
   (Ya no se necesitan Tesseract, PyAutoGUI ni Ollama.)

## 1. Configurar

### 1.1 La clave de la IA (una sola vez)
1. Copia el archivo `claves_ejemplo.json` y renombra la copia a **`claves.json`**.
2. Pega dentro tu API key:
   - **Gemini:** entra a https://aistudio.google.com → *Get API key* → *Create API key*.
     ⚠️ En el plan gratis de la API, Google usa lo que envías para mejorar sus productos y puede revisarlo una persona.
     Para pruebas de alumnos, **activa la facturación (billing) en AI Studio** y ponle un límite de gasto (ej. US$10).
   - **Claude:** https://console.anthropic.com → *API Keys*. Es pagado por uso (aparte de la suscripción de Claude).
3. `claves.json` **nunca se sube a GitHub** (está en `.gitignore`). No lo compartas.

### 1.2 La prueba que vas a corregir (`config.json`)
| Campo | Qué poner |
|---|---|
| `pauta` | El archivo de pauta en la carpeta `pautas/`. Ya viene `MAT109_P3.json` (Prueba 3 de Álgebra). |
| `incisos_a_corregir` | Ej. `["3a", "3b", "4a", "4b"]`, o `["todos"]`. |
| `ia.proveedor` | `"gemini"` o `"claude"` (igual el programa te pregunta al iniciar). |
| `ia.modelos` | El nombre exacto del modelo. Cópialo desde AI Studio o desde la consola de Anthropic: los nombres cambian seguido. |
| `ia.regla_niveles` | `"mas_alto"`: nivel más alto con evidencia más descuento (como "6-2"). `"consecutivos"`: solo cuenta niveles seguidos desde abajo. |
| `emarking.url_lista` | La URL de la página donde está la lista de pruebas (la de "Estudiante anónimo … Corregir"). |

**Para otra prueba:** crea su archivo en `pautas/` con el mismo formato que `MAT109_P3.json`. Le puedes pasar el PDF de la pauta a Claude y pedirle que lo convierta.

### 1.3 La sesión de WebC (cada vez que descargas o subes)
El programa te pide tu cookie `MoodleSession`:
Chrome con WebC abierto → **F12** → pestaña **Aplicación** → **Cookies** → `https://webc.uai.cl` → fila **MoodleSession** → copia el **Valor**.
No se guarda en ningún archivo. Al terminar, cierra sesión en WebC.

---

## 2. Usar (cada vez que corriges)

### Paso 1 — Descargar
```
python 1_descargar.py todas
```
(o `python 1_descargar.py 351428 351429` para algunas). Queda una carpeta por prueba en `pruebas/`.

### Paso 1b — Apartar páginas vacías (opcional, ahorra costo)
```
python 1b_filtrar.py
```
Compara cada página con la misma página de los demás alumnos (para descontar lo impreso) y mueve las que no tienen escritura a `pruebas/<n>/posibles_vacias/`. No borra nada: `python 1b_filtrar.py --deshacer` las devuelve. Necesita al menos 5 pruebas. El detalle queda en `filtro.csv`.
**Revisa `filtro_revision.pdf`** antes de corregir: muestra en miniatura todas las páginas que no se enviarán a la IA (portada incluida). Si alguna tiene escritura: `python 1b_filtrar.py --devolver <prueba> <página>`.
Ojo: NO usa el peso del archivo; en estos escaneos una hoja vacía puede pesar más que una escrita.

### Paso 2 — Corregir (elige UNA de las dos formas)

**A) Modo API (automático):**
```
python 2_corregir.py
```
Te pregunta qué IA usar y corrige todas las pruebas. Si se corta, vuelve a correrlo y sigue donde quedó.

**B) Modo agente (sin API, con tu suscripción):** abre esta carpeta en **Antigravity** (o en un agente de Claude) y escríbele:
> Lee INSTRUCCIONES_AGENTE.md y síguelo al pie de la letra para las pruebas de la carpeta `pruebas/`.

Es más lento, tiene límites semanales de uso y separa menos la lectura de la evaluación, pero no usa API.

### Paso 3 — Revisar
```
python 3_revisar.py            (o --ia claude / --ia agente)
```
Abre `revision_gemini.xlsx`:
- 🟩 **Verde (OK):** sin alertas. Viene con `SUBIR = SI`. Igual revisa algunas al azar.
- 🟨 **Amarillo (REVISAR):** la columna *Alertas* dice por qué. Abre la prueba con el link de la columna *Prueba*.
- 🟥 **Rojo:** no hay puntaje (no se encontró la respuesta o falló la IA).
- Las columnas **azules** son las tuyas: `PUNTAJE FINAL` (ej. `4` o `6-2`), `COMENTARIO FINAL` y `SUBIR` (SI/NO).

### Paso 4 — Subir a eMarking
```
python 4_subir.py revision_gemini.xlsx              ← primero simula (no escribe nada)
python 4_subir.py revision_gemini.xlsx --ejecutar   ← escribe, pidiendo confirmación por prueba
```
No toca preguntas que ya tenían nota (salvo con `--sobrescribir`). Todo queda registrado en `log_subida_*.csv`.

---

## Calibración (antes de usarlo con el curso)
1. Corrige a mano en eMarking algunas pruebas (sin mirar lo que hizo la IA) y corre `python exportar_mis_notas.py`: lee tus notas y comentarios desde eMarking y crea `calibracion.csv` solo. (También puedes escribirlo a mano como `calibracion_ejemplo.csv`.)
2. Corre los pasos 1, 2 y 3 con esas pruebas. El Excel trae una hoja **Calibración** que compara la IA contigo: total, por pregunta, si la IA da más o menos puntos, y tus comentarios al lado de los de la IA.
3. Puedes correr el paso 2 con Gemini y con Claude y comparar cuál coincide más.

---

## Cómo evita que la IA "invente"
| Riesgo | Defensa |
|---|---|
| La IA "arregla" lo que escribió el alumno | Transcribe **sin ver la pauta ni la respuesta correcta**. Se lee dos veces y, si las lecturas no coinciden → REVISAR. |
| No se entiende la letra | La IA debe poner `[ilegible]` en vez de adivinar → REVISAR. |
| Da todo el puntaje por la respuesta final | Evalúa **solo el texto transcrito**. Cada nivel exige una **cita exacta** del alumno; el código verifica que la cita exista. Si solo hay resultado → no se regalan niveles. |
| La IA elige el puntaje a su gusto | La IA solo dice qué niveles se cumplen; **el puntaje lo calcula el código** (`comun/reglas.py`). |
| Método distinto válido | Se acepta, pero queda marcado para que lo revises. |
| Se sube algo sin revisar | Solo sube filas con `SUBIR = SI`, primero simula y pide confirmación. |

## Carpetas
| Carpeta / archivo | Qué es | ¿Lo editas? |
|---|---|---|
| `config.json` | Qué prueba, qué incisos, qué IA | Sí |
| `claves.json` | Tus API keys (privado) | Sí, una vez |
| `pautas/` | Pautas en formato JSON | Al cambiar de prueba |
| `prompts/` | Instrucciones que recibe la IA | Solo si quieres ajustarlas |
| `pruebas/` | Páginas descargadas (privado, no se sube a GitHub) | No |
| `resultados/` | Lo que respondió la IA, por prueba (privado) | No |
| `comun/` | Código compartido | No |
| `revision_*.xlsx` | El Excel de revisión | Sí: es donde revisas |

## Problemas frecuentes
- **"¿Expiró la sesión?"** → vuelve a copiar `MoodleSession` desde Chrome.
- **"Falta la API key"** → revisa que el archivo se llame exactamente `claves.json`.
- **Error 404 de la IA** → el nombre del modelo en `config.json` no existe. Cópialo de nuevo desde AI Studio o desde la consola de Anthropic.
- **Error 429** → límite de uso de la IA. El programa reintenta; si sigue, espera o activa la facturación.
- **"no encontré imágenes"** al descargar → envía el archivo `pruebas/<n>/_paginas_crudo.json` para ajustar el programa.
