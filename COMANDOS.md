# Comandos — AutoCorrector v2.0 (machete)

Todos se escriben en la terminal (VS Code / Antigravity / PowerShell), **dentro de la carpeta "IA Corrector"**:

```powershell
cd "RUTA\DE\IA Corrector"      # la que te mostró instalar.py
```

> `100004 100005` en los ejemplos = números de prueba. Sin números, el comando usa **todas**.
> Secciones: **SG** = Santiago, **SV** = Viña, con su número (`SG1`, `SV2`). Todos los comandos trabajan con
> todas las secciones del perfil; `--seccion SG1` (o `--seccion SG1,SV2`) para algunas.

---

## 0. Una vez

| Qué | Comando |
|---|---|
| Instalar en la carpeta "IA Corrector" | `python instalar.py` (desde la carpeta descargada de GitHub) |
| Solo los paquetes | `pip install -r requirements.txt` |
| Evitar subir datos a GitHub (si usas git) | `python revisar_antes_de_subir.py --instalar` |

## 1. Configurar la evaluación

`config.json` → `"perfil": "MiRamo_Examen"` elige `perfiles/MiRamo_Examen.json` (copia `perfiles/ejemplo.json`).

| Campo del **perfil** | Para qué | Ejemplo |
|---|---|---|
| `pauta` | Archivo de la pauta | `"pautas/MiRamo_Examen.json"` |
| `incisos_a_corregir` | Qué preguntas (P1–P12) | `["3","4"]` · `["todos"]` · `["3a","3b"]` |
| `saltar_paginas` | Páginas que nunca se miran | `[1]` (portada) |
| `paginas` | Páginas de cada pregunta + hoja extra | `{"3": "8-9", "4": "10-11", "extra": "21-24"}` |
| `emarking.secciones` | Sección → URL de su lista de pruebas | `{"SG1": "https://...", "SV1": "https://..."}` |

| Campo de **config.json** | Para qué | Valores |
|---|---|---|
| `ia.herramienta` | Qué IA usas (cambia las recomendaciones) | `claude` · `antigravity` · `otra` |
| `ia.tamano_tanda` | Pruebas por tanda | `10` |
| `imagenes.procesar` / `lado` | Gris + contraste / px del lado largo | `true` / `1400` |
| `filtro.umbral_tinta` / `sensibilidad` | Filtro de hojas vacías | `0.5` / `10` |
| `registro.contador_anonimo` | Contador anónimo de uso | `true` · `false` |

## 2. Descargar desde WebC

```powershell
python 1_descargar.py todas                  # todas las secciones (pide tu MoodleSession una vez)
python 1_descargar.py todas --seccion SG2    # solo SG2
python 1_descargar.py 100004 100005 --seccion SG1
```
La cookie se pega **oculta**: no se ve nada en pantalla, pero sí se está escribiendo. 👉 Al terminar: **cierra sesión en WebC**.

## 3. Pauta y mapa de páginas (una vez por evaluación)

```powershell
python verificar_pauta.py --crear MiRamo_Control2   # pauta con los niveles de la rúbrica de eMarking
python verificar_pauta.py                           # revisa la pauta del perfil (forma y tarjetas de eMarking)
python mosaico.py                                   # imagen chica de una prueba → Claude escribe "paginas" en el perfil
python mosaico.py 100004 --seccion SG1              # con una prueba elegida
```

## 4. Filtrar páginas vacías

```powershell
python 1b_filtrar.py                       # aparta las vacías → revisa filtro_revision.pdf
python 1b_filtrar.py --devolver 100004 9   # devuelve UNA página que tenía escritura
python 1b_filtrar.py --deshacer            # devuelve TODAS
```
Si cambias `incisos_a_corregir` o `paginas`, vuelve a correr `python 1b_filtrar.py`.

## 5. Preparar y corregir con el agente

```powershell
python 2_preparar.py                       # imágenes + tandas + blancos detectados por el PC
python 2_preparar.py --incisos 3           # solo la pregunta 3
python 2_preparar.py --pendientes          # solo lo de pendientes.csv (profe ya corrigió)
python 2_preparar.py 100004 --seccion SG1  # solo esa prueba
```
En el chat del agente (uno nuevo por pregunta):
> Lee INSTRUCCIONES_AGENTE.md y corrige todas las tandas de secciones/SG1/preparadas/p3/tandas.json

Después de cada tanda (si el agente no lo corrió):
```powershell
python guardar.py secciones/SG1/resultados/agente_p3/tanda_01.json   # una tanda
python guardar.py secciones/SG1/resultados/agente_p3                 # todas las de esa pregunta
```

### 5b. O corregir con la API (pago por uso, sin chat)
```powershell
python 2b_corregir_api.py                              # todas las tandas preparadas (muestra el costo y pregunta)
python 2b_corregir_api.py --seccion SG1,SV2 --incisos 3
python 2b_corregir_api.py --batch                      # −50%; tarda hasta 24 h; si cierras, corre lo mismo otra vez
python 2b_corregir_api.py --solo-sonnet                # Sonnet también evalúa (más barato)
python 2b_corregir_api.py --exigencia estricta --error baja --extra "criterio adicional"
```
La primera vez pide tu API key (oculta) y ofrece guardarla en `claves.json`. Costo real: `secciones/<S>/costos.csv`.
Al terminar deja las tandas guardadas: sigue con el paso 6.

## 6. Armar el Excel

```powershell
python 3_revisar.py                        # un Excel por sección y pregunta (revision_agente_p3.xlsx, ...)
python 3_revisar.py --ia agente_p3         # solo la pregunta 3
python 3_revisar.py --ia agente_p3 --solo-mejoras   # profe ya corrigió: SUBIR = SI solo si la IA da más
```
Si el Excel ya existía: copia en `respaldos/`; si lo editaste, pide escribir REESCRIBIR.

## 7. Subir a eMarking

```powershell
python 4_subir.py secciones/SG1/revision_agente_p3.xlsx              # SIMULACIÓN
python 4_subir.py secciones/SG1/revision_agente_p3.xlsx --ejecutar   # escribe (confirma prueba por prueba)
```
Opciones: `--sin-confirmar` · `--sobrescribir` (reemplaza incisos que ya tenían nota). La primera vez prueba con
**1 sola prueba**. 👉 Al terminar: **cierra sesión en WebC**.

## 8. Calibración y discrepancias

```powershell
python exportar_mis_notas.py --seccion SG1   # notas actuales de eMarking → calibracion.csv
python pendientes_profe.py                   # lista de incisos con nota < máximo o sin corregir (sin mostrar notas)
python discrepancias.py                      # discrepancias.xlsx: IA vs. nota final, patrones frecuentes
```
Lo aprendido: si depende de esa prueba → `casos_frecuentes` de la pauta; si sirve para cualquier prueba →
`criterios/generales.md` (o `criterios/propios.md`, que no se sube a GitHub).

## 9. Limpieza

```powershell
python limpiar.py                                   # simula
python limpiar.py --ejecutar                        # borra temporales (preparadas, filtro_revision.pdf, mosaicos)
python limpiar.py --final --seccion SG1 --ejecutar  # zip liviano en archivo/ + borra la sección
```

---

## Problemas frecuentes

| Mensaje | Qué hacer |
|---|---|
| `can't open file ...` / "No encuentro config.json" | No estás en la carpeta → `cd "RUTA\DE\IA Corrector"` |
| "La MoodleSession no sirve" | Entra a WebC, copia la MoodleSession NUEVA y repite |
| "Windows no deja escribir el archivo" | Cierra el Excel y repite |
| "error de formato en la línea N" | Coma o comillas mal puestas en config.json, el perfil o la pauta |
| `guardar.py` muestra ❌ | Pídele al agente que corrija esas pruebas y repite `guardar.py` |
| "no existe perfiles/X.json" | Revisa `"perfil"` en config.json |

## Lo que NUNCA se sube a GitHub ni se comparte
Tu `MoodleSession` · `secciones/` · `pruebas/` · `resultados/` · Excel · `calibracion.csv` · `pendientes.csv` ·
`filtro*` · mosaicos · `perfiles/` propios · `.registro.json` (ya están en `.gitignore`; `revisar_antes_de_subir.py` lo verifica).
