# Comandos — AutoCorrector (machete)

Todos se escriben en la terminal de VS Code / Antigravity (PowerShell), **dentro de la carpeta del proyecto**:

```powershell
cd "C:\Users\vicef\Downloads\UAI\AutoCorrector"      # ← cambia por la ruta de TU carpeta
```

> `351428 351429` en los ejemplos = números de prueba. Si no pones números, el comando usa **todas** las pruebas.

### Secciones
Si en `config.json` → `emarking` → `secciones` pusiste varias secciones, **cada comando trabaja con todas** y deja cada una en su carpeta:
```
secciones/S1/pruebas/...   secciones/S1/resultados/...   secciones/S1/filtro_revision.pdf   secciones/S1/revision_claude.xlsx
secciones/S2/...
```
Para trabajar con una sola, agrega `--seccion S1` (o varias: `--seccion S1,S3`) a cualquier comando.
`2_corregir.py` manda **todas las secciones en el mismo lote** (no hay que esperar sección por sección).

---

## 0. Una sola vez

| Qué | Comando / acción |
|---|---|
| Instalar lo necesario | `pip install -r requirements.txt` |
| API key de Claude | Copia `claves_ejemplo.json` como `claves.json` y pega la key en `"claude"`. **Nunca la compartas ni la subas.** |
| Límite de gasto | En platform.claude.com, en la configuración de la cuenta: límite de gasto (ej. US$40). |

## 1. Configurar la evaluación (`config.json`)

| Campo | Para qué | Ejemplo |
|---|---|---|
| `pauta` | Archivo de la pauta en `pautas/` | `"pautas/MAT109_P4.json"` |
| `incisos_a_corregir` | Qué preguntas corregir | `["todos"]` · `["3a","3b"]` |
| `paginas` | (Opcional) páginas de cada pregunta + hoja extra → solo se envían esas | `{"1":"2-5","2":"6-9","3":"10-13","extra":"21-24"}` · `{}` = todas |
| `emarking.secciones` | Una línea por sección con la URL de su lista de pruebas. Cada sección queda en su carpeta `secciones/<nombre>/` | `{"S1": "https://...", "S2": "https://..."}` |
| `emarking.url_lista` | Solo si NO usas secciones: la URL de la lista de pruebas | la URL que ves en el navegador en esa página |
| `ia.proveedor` | IA por defecto | `"claude"` · `"gemini"` |
| `ia.claude.lectura` | Quién transcribe | `claude-sonnet-5-5` |
| `ia.claude.control` | Segunda lectura (comparar) | `claude-haiku-5-5` |
| `ia.claude.arbitro` | Relee solo preguntas dudosas | `claude-opus-5-5` |
| `ia.claude.evaluacion` | Quién evalúa con la pauta | `claude-opus-5-5` |
| `ia.claude.*.esfuerzo` | Cuánto "piensa" | `low` · `medium` · `high` |
| `ia.claude.umbral_coincidencia` | Qué tan parecidas deben ser las lecturas | `0.85` |
| `ia.doble_lectura` | Hacer lectura de control | `true` · `false` |
| `ia.saltar_paginas` | Páginas que nunca se envían | `[1]` (portada) |
| `filtro.umbral_tinta` / `sensibilidad` | Filtro de hojas vacías | `0.5` / `10` |

## 2. Descargar desde WebC

```powershell
python 1_descargar.py todas                # todas las pruebas de todas las secciones (pide tu MoodleSession una vez)
python 1_descargar.py todas --seccion S2   # solo la sección S2
python 1_descargar.py 351428 351429 --seccion S1   # solo esas pruebas (con secciones, di de cuál)
```
👉 Al terminar: **cierra sesión en WebC** (la cookie deja de servir).

## 3. Filtrar páginas vacías

```powershell
python 1b_filtrar.py                       # aparta las vacías → revisa filtro_revision.pdf
python 1b_filtrar.py --devolver 351399 16  # devuelve UNA página que tenía escritura (la busca en todas las secciones)
python 1b_filtrar.py --deshacer            # devuelve TODAS las páginas apartadas
```
Si cambias `incisos_a_corregir` o `paginas`, vuelve a correr `python 1b_filtrar.py`.

## 4. Calibración (tus notas)

```powershell
python exportar_mis_notas.py 351428 351429 351430 351431 351432   # lee tus notas de eMarking → calibracion.csv de su sección
```

## 5. Corregir con IA

**Claude en lote (recomendado, 50% más barato):**
```powershell
python 2_corregir.py                       # envía lo pendiente o muestra cómo va (córrelo de nuevo más tarde)
python 2_corregir.py --esperar             # envía y espera hasta terminar (deja el PC prendido)
python 2_corregir.py 351428 351429 --esperar   # solo esas pruebas (ej. piloto)
```

**Opciones (se pueden combinar):**
```powershell
python 2_corregir.py --incisos 3a,3b       # solo esos incisos (sin tocar config.json)
python 2_corregir.py --solo-evaluar        # rehace SOLO la evaluación, reusa las lecturas (barato)
python 2_corregir.py --solo-evaluar --evaluador sonnet   # evalúa con Sonnet solo esta vez (comparar)
python 2_corregir.py --rehacer 351428      # borra y corrige de nuevo esa prueba completa
python 2_corregir.py --rapido              # sin lote: más rápido (~20–30 min) pero cuesta el doble
python 2_corregir.py --ia gemini           # usar Gemini en vez de Claude
```

**Comparar Opus vs Sonnet como evaluador (piloto):**
```powershell
python 2_corregir.py 351428 351429 351430 351431 351432 --esperar          # normal (evalúa Opus)
python 3_revisar.py
Rename-Item revision_claude.xlsx revision_opus.xlsx
python 2_corregir.py 351428 351429 351430 351431 351432 --solo-evaluar --evaluador sonnet --esperar
python 3_revisar.py
Rename-Item revision_claude.xlsx revision_sonnet.xlsx
```
Compara la hoja "Calibración" de los dos Excel. Después, para volver a Opus:
`python 2_corregir.py <las 5> --solo-evaluar --esperar`.

## 6. Armar el Excel

```powershell
python 3_revisar.py                        # crea revision_claude.xlsx (con secciones: uno en cada carpeta de sección)
python 3_revisar.py --ia gemini            # resultados de Gemini
python 3_revisar.py --ia agente            # resultados del modo agente (Antigravity)
```
En la hoja **Revisión**: revisa amarillas/rojas + algunas verdes, ajusta `PUNTAJE FINAL` (`4` o `6-2`) y `COMENTARIO FINAL`, y pon `SUBIR = SI`.

## 7. Subir a eMarking

```powershell
python 4_subir.py revision_claude.xlsx                 # SIMULACIÓN: muestra qué haría, no escribe nada
python 4_subir.py revision_claude.xlsx --ejecutar      # escribe (pide confirmación por prueba)
python 4_subir.py secciones/S1/revision_claude.xlsx    # con secciones: el Excel de esa sección
```
Opciones: `--sin-confirmar` (no pregunta) · `--sobrescribir` (reemplaza incisos que ya tenían nota).
👉 La primera vez, prueba con **1 sola prueba** (deja `SUBIR = SI` solo en esa). Al terminar: **cierra sesión en WebC**.

## 8. Ver el gasto

Abre `costos.csv` (fecha, prueba, paso, modelo, tokens, costo en US$). Es uno solo para todas las secciones.

---

## Problemas frecuentes

| Mensaje | Qué hacer |
|---|---|
| `can't open file ...` | No estás en la carpeta del proyecto → `cd "ruta"` |
| "¿Expiró la sesión?" | Vuelve a copiar `MoodleSession` desde el navegador |
| "Falta la API key" | El archivo debe llamarse exactamente `claves.json` |
| Error 404 de modelo | Revisa el nombre del modelo en `config.json` |
| "Lote en proceso" | Normal: espera y vuelve a correr el mismo comando |
| "Hay un lote en curso" (con `--rehacer`/`--solo-evaluar`) | Espera a que termine el lote anterior |
| Excel "encontramos un problema" | Cierra el Excel y vuelve a correr `python 3_revisar.py` |

## Lo que NUNCA se sube a GitHub ni se comparte
`claves.json` · tu `MoodleSession` · `pruebas/` · `resultados/` · `secciones/` · `revision_*.xlsx` · `calibracion.csv` · `costos.csv` · `filtro*.csv/pdf` (ya están en `.gitignore`).
