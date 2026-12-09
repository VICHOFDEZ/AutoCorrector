# AutoCorrector v2.0 — Corrección de pruebas de eMarking (WebC) con un agente de IA

Descarga las pruebas de eMarking, aparta las páginas vacías, prepara imágenes livianas para que **un agente de IA**
(Claude, Antigravity u otro) las corrija con la pauta, y arma un Excel para que **tú revises**. Después sube a
eMarking solo lo que aprobaste: puntaje por pregunta y un comentario corto. Dos formas de corregir:
**con un agente** (la IA de tu chat o editor, sin claves: usa tu plan) o **con la API** de Claude (pago por uso,
sin chat: `2b_corregir_api.py`). Lo demás es igual.

📋 Comandos con todas sus opciones: **[COMANDOS.md](COMANDOS.md)** · 🤖 Para el agente: **[INSTRUCCIONES_AGENTE.md](INSTRUCCIONES_AGENTE.md)**
· 🧭 Página guía "qué pegar y dónde": pídesela al autor o ábrela desde el proyecto de Claude.

```
1_descargar → 1b_filtrar → 2_preparar → [agente corrige por tandas → guardar.py]  → 3_revisar → (revisas el Excel) → 4_subir
                                      └→ [o con la API: 2b_corregir_api.py] ┘
```

---

## Primeros pasos (una sola vez)

1. Instala **Python 3.12 o más nuevo** (python.org; marca "Add Python to PATH").
2. En GitHub: **Code → Download ZIP** y descomprime.
3. En la carpeta descomprimida abre una terminal y corre `python instalar.py`. Te pregunta dónde crear la carpeta
   **"IA Corrector"**, copia el programa e instala los paquetes. Desde ahí trabajas siempre en "IA Corrector".
4. La primera vez que corres cualquier script aparece un aviso de registro (opcional, ver **Privacidad**).

## Preparar una evaluación

| # | Qué | Cómo |
|---|---|---|
| 1 | **Perfil** | Copia `perfiles/ejemplo.json` como `perfiles/<Asignatura_Evaluacion>.json` y en `config.json` pon `"perfil": "<ese nombre>"`. Un perfil por evaluación: cambias de prueba cambiando una línea. |
| 2 | **Secciones** | En el perfil → `emarking.secciones`: una línea por sección, **SG** = Santiago y **SV** = Viña con su número (`"SG1"`, `"SV2"`), con la URL de la lista de pruebas de esa sección. Cada sección queda en `secciones/<nombre>/`. |
| 3 | **Preguntas** | `incisos_a_corregir`: `["3","4"]`, `["todos"]`, etc. (P1–P12). |
| 4 | **Descargar** | `python 1_descargar.py todas` (pide tu cookie, ver Privacidad). |
| 5 | **Pauta** | `python verificar_pauta.py --crear <Nombre>` arma la pauta con los niveles de la **rúbrica de eMarking**; pásale a Claude el PDF de la **pauta oficial** para completar enunciado y solución. Luego `python verificar_pauta.py`. Ver [Pautas](#pautas). |
| 6 | **Mapa de páginas** | `python mosaico.py` hace una imagen chica de una prueba; Claude la mira **una vez** y escribe `paginas` en el perfil. Así solo se envían las páginas de cada pregunta. |

## Corregir (cada vez)

| # | Paso | Comando |
|---|---|---|
| B1 | Apartar páginas vacías y **revisar `filtro_revision.pdf`** | `python 1b_filtrar.py` (si una tenía escritura: `--devolver <prueba> <página>`) |
| B2 | Preparar imágenes y tandas | `python 2_preparar.py` → muestra el mensaje para el agente |
| B3 | El **agente** corrige cada tanda y guarda un archivo por tanda | En el chat del agente: *"Lee INSTRUCCIONES_AGENTE.md y corrige todas las tandas de secciones/SG1/preparadas/p3/tandas.json"* |
| B4 | Guardar cada tanda (si el agente no puede correr comandos) | `python guardar.py secciones/SG1/resultados/agente_p3` |
| B3' | **O con la API** (en vez de B3 y B4) | `python 2b_corregir_api.py` (`--batch` = −50%, tarda hasta 24 h). Ver [Corregir con la API](#corregir-con-la-api) |
| B5 | Armar el Excel | `python 3_revisar.py` (uno por sección y pregunta: `revision_agente_p3.xlsx`) |
| B6 | **Revisar el Excel**: amarillas/rojas + una muestra de verdes; ajusta `PUNTAJE FINAL` (`4`, `6-1`, `0+1`), `COMENTARIO FINAL`, `SUBIR = SI` | — |
| B7 | Subir: primero simula, luego ejecuta | `python 4_subir.py secciones/SG1/revision_agente_p3.xlsx` → `... --ejecutar` |
| B8 | **Cerrar sesión en WebC** | (el programa te lo recuerda) |

**Qué hace `2_preparar.py`:** página completa (sin recortar) en gris, con más contraste y ~1400 px; hoja y reverso
juntos en **una** imagen; las respuestas **en blanco** las detecta el PC (todas sus páginas quedaron apartadas) y se
anotan solas como "en blanco" sin gastar IA (quedan en REVISAR: no se suben solas). Si una hoja tiene lápiz muy
tenue y la procesada se ve peor, pon `"imagenes": {"procesar": false}` en `config.json`.

**Qué modelo usar** (detalle en INSTRUCCIONES_AGENTE.md): en Claude, **Opus** para evaluar, **Sonnet** para leer y
**Haiku** solo para tareas simples. En Antigravity, Claude Opus/Sonnet 5.5 si tu plan los tiene, o Gemini 4.
`config.json` → `ia.herramienta` dice cuál usas (`claude`, `antigravity` u `otra`).

**Para gastar menos uso:** un chat nuevo por pregunta; desactiva en ese chat las herramientas que no se usan
(búsqueda web, conectores, imágenes); revisa en el Excel, no pidiendo capturas; usa `aplicar_revision.py` para
aplicar cambios al Excel en un solo paso.

**Cuando la profe ya corrigió** (solo buscar mejoras): `python exportar_mis_notas.py` → `python pendientes_profe.py`
→ `python 2_preparar.py --pendientes` → … → `python 3_revisar.py --solo-mejoras` → `4_subir.py ... --sobrescribir`.

### Colores del Excel
- 🟩 **OK**: sin alertas, viene con `SUBIR = SI`. Revisa igual algunas al azar.
- 🟨 **REVISAR**: la columna *Alertas* dice por qué. El link de *Prueba* abre la prueba en eMarking.
- 🟥 **Sin puntaje**: no se encontró la respuesta o la IA falló.
- **Ilegible** → `PUNTAJE FINAL` vacío (nunca 0). **En blanco** → REVISAR, no se sube sola.
- Si vuelves a correr `3_revisar.py`, el Excel anterior queda en `respaldos/`; si ya lo editaste, te pide confirmación.

## Corregir con la API

En vez del chat, `2b_corregir_api.py` manda las mismas tandas a la API de Claude y deja el resultado en el mismo
formato (después: `3_revisar.py`, igual que siempre). Conviene cuando el plan no te alcanza o quieres corregir
sin estar pendiente del chat.

- **Clave:** créala en platform.claude.com → API Keys y carga saldo. La primera vez el programa te la pide (oculta,
  como la cookie) y te ofrece guardarla en `claves.json`, que **nunca** se sube a GitHub.
- **Dos fases, igual que el agente:** Sonnet transcribe la imagen **sin ver la pauta**; Opus evalúa la transcripción
  con la pauta. Instrucciones y pauta van con **caché** (se cobran ~5% desde la segunda prueba).
- **Antes de gastar** muestra el costo estimado y pide confirmación. El costo real de cada llamada queda en
  `secciones/<S>/costos.csv`.
- **`--batch`:** 50% más barato; los resultados tardan de minutos a horas (máx. 24 h). Puedes cerrar la ventana:
  al volver a correr el mismo comando recoge el lote (no se cobra de nuevo).
- **`--solo-sonnet`:** Sonnet también evalúa (~35% más barato). Compáralo con la calibración antes de usarlo siempre.
- **Supuestos** (como en la página guía): `--exigencia normal|estricta|flexible`, `--error menos1|baja|nada`,
  `--extra "criterio"`.
- Lo ya corregido no se repite: si algo falla o lo detienes, vuelve a correr el comando.
- Modelos y esfuerzo: `config.json` → `ia.api`.

**Costo aproximado** (por prueba y pregunta, hoja + reverso): ≈ US$0,07 normal · ≈ US$0,035 con `--batch`.
Ej.: 49 alumnos × 4 preguntas ≈ US$12 normal o ≈ US$6 con Batch. Mide con 10 pruebas antes de una sección completa.

## Pautas

Cada pauta (`pautas/*.json`) tiene, por inciso: `enunciado`, `solucion` (de la pauta oficial), `niveles` (de la
rúbrica de eMarking), `respuestas_equivalentes` y **`casos_frecuentes`**: decisiones ya tomadas para situaciones
que se repiten (ej. *"Deja C(10,4)·64 sin evaluar → queda en 4"*). El agente las aplica tal cual. Antes de
corregir, el agente hace una verificación rápida de la pauta (recalcula la solución y revisa los niveles).

Después de las recorrecciones: `python exportar_mis_notas.py` y `python discrepancias.py` → `discrepancias.xlsx`
muestra en qué incisos la IA se aleja de la nota final y los patrones más frecuentes. La recorrección no siempre
es correcta: tú decides qué se agrega como caso frecuente.

## Criterios generales (lo aprendido en la calibración)

`criterios/generales.md` reúne las decisiones de corrección que salieron de comparar la IA con las notas finales
de los profesores y que sirven para **cualquier prueba** (qué es "X−1", cuándo un salto cuenta como omitir un paso,
probar valores no es demostrar, arrastre, etc.). El agente y la API lo leen siempre.

- **Prioridad:** `casos_frecuentes` de la pauta > criterios generales > criterio propio de la IA.
- **Después de `discrepancias.py`:** lo que depende de esa prueba va a `casos_frecuentes` de la pauta; lo que
  serviría en otra prueba va a `criterios/generales.md`.
- **Tus propios criterios:** crea `criterios/propios.md`. También se lee, no se sube a GitHub y no se pisa al
  actualizar con `instalar.py`.

## Cómo evita que la IA "invente"
| Riesgo | Defensa |
|---|---|
| "Arregla" lo que escribió el alumno | Transcribe **sin ver la pauta** (Fase 1) y evalúa solo lo transcrito (Fase 2). |
| Letra que no se entiende | Debe poner `[ilegible]` → REVISAR y sin nota precargada. |
| Puntaje completo por la respuesta final | Cada nivel exige una **cita exacta** del alumno y el código verifica que exista. |
| La IA elige el puntaje a su gusto | La IA dice qué niveles se cumplen; **el puntaje lo calcula el código** (`comun/reglas.py`). |
| Se sube algo sin revisar | Solo sube `SUBIR = SI`, primero simula, pide confirmación y no toca notas ya puestas (salvo `--sobrescribir`). |

## Carpetas y archivos
| | Qué es | ¿Lo editas? |
|---|---|---|
| `config.json` | Perfil activo, herramienta de IA, imágenes, filtro, contador | Poco |
| `perfiles/` | Una evaluación por archivo: pauta, preguntas, páginas, secciones | Por evaluación |
| `pautas/` · `prompts/` | Pautas en JSON · reglas de transcribir/evaluar | Por evaluación · rara vez |
| `criterios/` | Criterios generales de calibración (`generales.md`) y los tuyos (`propios.md`) | Tras cada calibración |
| `claves.json` | Tu API key, solo si usas el modo API (**privado**, nunca a GitHub) | Una vez |
| `secciones/<S>/` | Pruebas, imágenes preparadas, resultados, Excel, calibración (**privado**) | Solo el Excel |
| `limpiar.py` | Borra temporales; `--final` archiva lo liviano y borra las secciones | — |

## Limpieza
`python limpiar.py` (simula) · `--ejecutar` borra temporales (imágenes preparadas, filtro_revision.pdf, mosaicos) ·
`python limpiar.py --final --seccion SG1 --ejecutar` guarda un zip liviano en `archivo/` y borra la sección
(imágenes de las pruebas incluidas). Hazlo cuando terminen las recorrecciones.

## Privacidad

- **Tus credenciales:** para descargar y subir, el programa te pide la cookie **MoodleSession** de WebC (equivale a
  tu contraseña). Se escribe oculta (no se ve en pantalla, pero sí se está escribiendo), **no se guarda en ningún
  archivo** y deja de servir cuando **cierras sesión en WebC**. Nunca la pegues en un chat.
- **Datos de alumnos:** un ayudante maneja imágenes de las pruebas y sus ID; un profesor además puede ver nombre,
  apellido y quizás RUT de los alumnos (vienen en la información de eMarking). Todo eso queda **solo en tu PC**
  (carpeta `secciones/`), **nunca se sube a GitHub** (`.gitignore` + `python revisar_antes_de_subir.py --instalar`)
  y se borra con `python limpiar.py --final --ejecutar`. Al agente solo le llegan las imágenes de las respuestas.
- **Registro y contador:** la primera vez se te ofrece registrarte (nombre, institución y curso, a un formulario del
  autor); es **opcional** y el programa funciona igual si dices que no. Además hay un **contador anónimo** de uso
  (solo versión, nombre del script y fecha; sin datos personales ni de alumnos), que puedes desactivar en el mismo
  aviso o en `config.json` → `"registro": {"contador_anonimo": false}`. No hay ningún otro envío de datos.
- **Modo API:** las imágenes de las respuestas (sin nombres) van a la API de Anthropic, igual que al chat del
  agente. Tu API key queda solo en `claves.json` de tu PC.
- **Copias entregadas por el autor:** cada una lleva un identificador de entrega escrito dentro de los archivos,
  para saber a quién se le entregó si aparece una copia no autorizada. No envía nada ni registra tu uso.

## Licencia y uso

© 2026 Vicente Fernández Fonseca — **Todos los derechos reservados.** Desarrollado con apoyo de Claude (Anthropic).

Este repositorio usa una licencia propia, **Custom Non-Commercial & Responsible Use License** (ver [`LICENSE`](LICENSE)). En resumen:

- ✅ **Puedes** verlo, descargarlo, estudiarlo y modificarlo para uso personal, aprendizaje o portafolio, manteniendo el aviso de autoría.
- ❌ **No puedes** venderlo, sublicenciarlo ni usarlo en productos o servicios con fines de lucro.
- 🏫 **Instituciones** (universidades, colegios, facultades, empresas u organismos públicos), y quienes corrijan en su nombre, necesitan **autorización previa y por escrito** del autor, aunque no tengan fines de lucro.
- 🧑‍🏫 **Uso responsable:** está prohibido usarlo para corregir evaluaciones a escala institucional o para reemplazar a ayudantes y docentes sin que una persona revise y apruebe cada nota antes de publicarla.
- ⚠️ Se entrega **"tal cual"**, sin garantías. Quien publica una nota es responsable de revisarla.

Para pedir autorización, escribe al autor a través de GitHub ([VICHOFDEZ](https://github.com/VICHOFDEZ)).
