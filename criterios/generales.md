# Criterios generales de corrección (sirven para cualquier prueba)

Decisiones que salieron de calibrar la IA contra las notas finales de los profesores y que se repiten en cualquier
asignatura. El agente y la API las leen siempre, junto con `prompts/evaluar.md` y la pauta.

**Orden de prioridad:** 1) `casos_frecuentes` de la pauta de esa prueba · 2) estos criterios · 3) el criterio propio
de la IA. Si la pauta dice otra cosa, manda la pauta.

¿Dónde guardar un aprendizaje nuevo de `discrepancias.xlsx`?
- Si depende del enunciado de esa prueba (un número, un paso concreto, una decisión del profesor) → en
  `casos_frecuentes` de la pauta.
- Si se aplicaría igual en otra prueba → aquí, con un ejemplo genérico.
- Tus criterios propios, sin tocar este archivo: crea `criterios/propios.md` (también se lee y no se pisa al actualizar).

---

## Niveles y descuentos

1. **"X−1" significa "llegó al nivel X, pero faltó algo".** Lo que falta es secundario dentro del nivel o de niveles
   anteriores. Nunca se usa para decir "llegó solo al nivel de abajo".
2. **Omitir una acción que nombra el descriptor** (factoriza, separa, analiza, concluye…) → ese nivel no se cumple.
   **Hacerla con un error acotado** → nivel cumplido con −1.
3. **Un salto que oculta la acción nombrada** (pasa directo al resultado sin mostrar el paso que el nivel pide) cuenta
   como omitirla, aunque el resultado escrito sea correcto.
4. **El resultado que define el nivel queda mal** (número final distinto, conjunto mal determinado, factorización
   incorrecta, fórmula sin su estructura) → el nivel no se cumple. No es un −1.
5. **Error menor que no cambia el resultado ni la conclusión** (de escritura, un signo que se arregla después) → sin
   descuento; solo se menciona en el comentario.
6. **Nunca se descuenta por notación o forma** (nombres de variables, paréntesis, omitir "= 0", forma equivalente).
7. **Error de signo en el resultado final con todo lo demás correcto** → X−1.
8. **Resultado correcto con una operación aritmética final sin hacer** (ej. deja "210·64") → X−1. **Si deja sin
   calcular justo lo que el nivel pide evaluar** (ej. el nivel dice "evalúa el coeficiente" y no lo evalúa) → el nivel
   no se cumple.
9. **Expresión correcta sin simplificar** → vale completa, salvo que el descriptor pida simplificar o dar el valor.
10. **Varios resultados pedidos**: falta 1 → −1; faltan 2 o más → −2. Solo cuentan los que salen de su propio
    desarrollo, no los que aparecen sin cálculo.
11. **Fórmula bien planteada pero mal aplicada** → crédito parcial, salvo que el descriptor diga que basta plantearla
    (entonces el nivel se cumple completo).

## Qué cuenta como trabajo

12. **Copiar el enunciado o los datos no es avance**, salvo que el nivel pida justamente identificarlos.
13. **Lo que el estudiante marca sobre el enunciado cuenta** (ej. valores de verdad escritos sobre la proposición) si
    deja claro el valor o el paso.
14. **La conclusión tiene que salir de un cálculo visible**: escribir solo la palabra final ("Falsa", "converge") sin
    la evaluación que la justifica no cumple el nivel de conclusión. Una frase equivalente al valor de verdad sí
    cuenta como conclusión.
15. **Probar algunos valores no es analizar todos los casos**, y comprobar con ejemplos no es demostrar.
16. **Un resultado correcto por coincidencia**, obtenido con una fórmula o un paso falso, no cumple el nivel.
17. **Usar un valor que no cumple las condiciones del problema** (fuera del dominio o del conjunto dado) invalida ese
    análisis.
18. **Si el enunciado exige un método** (ej. "por inducción") y lo resuelve por otro camino, no responde lo pedido: 0.
    Si no exige método, un método distinto y correcto vale igual (y se marca `metodo_distinto`).
19. **Variante válida de un paso** (ej. caso base en n = 0 en vez de n = 1, índice al revés en una sumatoria) → vale si
    es correcta; se marca `metodo_distinto`.

## Dependencia y arrastre

20. **Sin premio de consuelo**: si falla el primer nivel con puntaje y lo demás depende de él, el puntaje es 0.
21. **Lo que usa un dato equivocado de un nivel anterior** no se cumple, salvo arrastre.
22. **Arrastre +1**: solo si el error viene de un paso o inciso anterior y el desarrollo posterior está completo y
    correcto con ese dato. Un error dentro del propio nivel no es arrastre.

## Ilegibles, blancos y subida

23. **Ilegible** → puntaje vacío y confianza baja, nunca 0 automático.
24. **En blanco** → REVISAR; nunca se sube sola.
25. **No se sobrescriben notas ya puestas** salvo que se pida (`--sobrescribir`).
