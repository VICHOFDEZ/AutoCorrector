# Instrucciones para el agente (modo sin API)

Este archivo es para cuando la corrección la hace un **agente** (Antigravity con Gemini, o Claude) en vez de `2_corregir.py`.
La persona solo tiene que abrir esta carpeta en el agente y escribirle:

> Lee INSTRUCCIONES_AGENTE.md y síguelo al pie de la letra para las pruebas de la carpeta `pruebas/`.

---

## Para el agente

Vas a corregir pruebas manuscritas. Trabajas en **dos fases separadas**. No mezcles las fases.

### Datos
- `config.json` → `incisos_a_corregir`: los incisos que debes procesar. `saltar_paginas`: páginas que no debes mirar (portada).
- `pruebas/<numero>/pag_XX.jpg`: páginas de cada prueba, en orden (XX = número de página). Usa SOLO las que están directamente en esa carpeta: las de `posibles_vacias/` fueron apartadas por el filtro.
- La pauta está en el archivo indicado en `config.json` → `pauta`. **No la abras durante la Fase 1.**

### Fase 1 — Transcribir TODAS las pruebas (sin mirar la pauta)
Para cada carpeta `pruebas/<numero>/` que no tenga ya `resultados/agente/<numero>/lectura1.json`:
1. Mira todas sus páginas (salvo `saltar_paginas`).
2. Sigue exactamente las reglas de `prompts/transcribir.md` (copiar literal, conservar errores, `[ilegible]` si no estás seguro, no completar pasos).
3. Guarda el JSON que pide ese archivo en `resultados/agente/<numero>/lectura1.json`.

Termina la Fase 1 para todas las pruebas antes de empezar la Fase 2.

### Fase 2 — Evaluar (ahora sí con la pauta)
Para cada `resultados/agente/<numero>/lectura1.json` que no tenga `evaluacion.json`:
1. Usa SOLO el texto de `lectura1.json` (no vuelvas a mirar las imágenes: se evalúa lo transcrito).
2. Sigue exactamente las reglas de `prompts/evaluar.md` con la pauta de cada inciso respondido.
3. La "evidencia" de cada nivel debe ser una copia exacta de un trozo de la transcripción.
4. Guarda el JSON en `resultados/agente/<numero>/evaluacion.json`. Si ningún inciso fue respondido, guarda `{}`.

### No hagas
- No calcules puntajes finales ni notas: eso lo hace `3_revisar.py`.
- No modifiques archivos fuera de `resultados/agente/`.
- No te conectes a WebC ni subas notas.

Al terminar, dile a la persona: "Listo. Corre: python 3_revisar.py --ia agente".
