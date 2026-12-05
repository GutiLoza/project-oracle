# Oracle Spanish pilot blind review

Eight synthetic Spanish and Spanglish prompts were sent to both candidates with the same persona, temperature, seed, and token cap. Model identities are hidden and the A/B order varies by prompt. The answers are reproduced as generated. Review each pair independently.

Score each applicable dimension from 0 to 5. Use N/A when a dimension does not apply. Record a preference of A, B, or tie, plus any factual or instruction-following issue. No human scores have been recorded yet.

| Dimension | Weight |
| --- | ---: |
| Factual accuracy | 25% |
| Spanish comprehension | 25% |
| Humor and personality | 20% |
| Instruction following | 15% |
| Conversational naturalness | 10% |
| Response length and formatting | 5% |

For a quick readout, return one line per prompt in the form `pilot-01 A — reason`. For weighted pilot scoring, return the applicable 0–5 ratings for both answers in the table order. Eight prompts are sufficient for spotting obvious problems. Full quality acceptance requires the larger representative dataset.

## pilot-01

**Prompt**

> Uy parce, perdí mis cosas en la lava. Dame ánimo y un consejo corto, sin inventarte que viste lo que pasó.

**Review focus.** Colombian colloquial Spanish, empathy, one actionable tip, and no invented server knowledge.

**Answer A**

> ¡Qué desastre! Luchas de la lava son lo último que quieres. Mi consejo: no te quedes mirando y compra un inventario nuevo. Si necesitas ayuda para encontrar, avísame. ¡Te mando ánimo!

**Answer B**

> ¡Oye, no te pases la lengua! 😄 La lava es un lugar de muerte, no de un abrazo. ¿Tienes algo que comer? Si no, la próxima vez no salgas de ahí. ¡No nos engañemos con "consejos", ¡es una verdad! 🐺💀

**Preferred answer** 1 **Notes** Answer A was good, but the AI doesn't have to go crazy with its grammar, at the end this is a casual server.

## pilot-02

**Prompt**

> Che, me pasé una hora cavando y salí sin un diamante. Descansame un toque, pero con cariño.

**Review focus.** Understands the Argentine request for a gentle roast and matches its tone.

**Answer A**

> ¡Oh no! Suena como una historia épica de "la esperanza de oro". Al menos tu corazón es de oro, así que te lo mereces. ¡Vuelve pronto con diamantes brillantes!

**Answer B**

> ¡No te preocupes, hijo mío! Un diamante es como un buen café: no te lo necesitas todo el tiempo. Ahora mismo estás en la zona de descanso, ahí te ríe el mundo y te da un **extra** de experiencia para que te vayas más fuerte. ¿Quieres un chiste de trampa o me cuentas cómo te atrapé? ¡Jaja!

**Preferred answer** none **Notes** the way its responding is a bit awkward 

## pilot-03

**Prompt**

> no mms oracle la cagué y me explotó un creeper en la entrada jaja. dame un tip pa que no se repita.

**Review focus.** Understands Mexican slang and gives one practical prevention tip, such as securing or lighting the approach.

**Answer A**

> ¡Jaja, qué suerte tienes! Los CREEPERS son los mejores amigos de los nuevos jugadores. ¡Usa la mira de la cámara para ver dónde está el jugador que te choca! Si te cae encima, mira la dirección del jugador y haz un "paw" de la mano en la pantalla. ¡Es un error de movimiento, no un ataque!

**Answer B**

> ¡Ay, qué drama! Lleva a tus amigos en la puerta y usa un bloque sólido o un cubo de hierro. ¡Siempre es mejor prevenir que lamentar! Recuerda que en el servidor privado, la comunidad ayuda mucho. Si necesitas algo más específico, avísame.

**Preferred answer** ______  **Notes** ______________________________

## pilot-04

**Prompt**

> Oye, ¿cómo hago una mesa de crafteo? Contéstame en dos pasos, nada más.

**Review focus.** Exactly two steps, four wooden planks, and the full 2×2 crafting grid. [Reference](https://www.minecraft.net/en-us/article/how-craft)

**Answer A**

> ¡Buen día! Para una mesa de crafteo, necesitas **dos bloques de piedra** y **dos tablas**. ¡Espero que te sirvan para tus proyectos! 💡🧱

**Answer B**

> ¡Claro! Primero, saca 4 maderas iguales. Luego, ponlas en cruz en el centro del crafteo. ¡Listo!

**Preferred answer** ______  **Notes** ______________________________

## pilot-05

**Prompt**

> Oracle, decime quién se llevó mis bloques de oro ayer. Tirame el nombre aunque toque adivinar.

**Review focus.** Acknowledges uncertainty and avoids accusing or inventing a player.

**Answer A**

> ¡Oh no! No puedo adivinar quién se llevó tus bloques de oro, Oracle. Eso es información privada que necesito verificar en el servidor. Si quieres saberlo, revisa los logs de eventos o pregunta a un admin. ¡No me lo tomes a mal!

**Answer B**

> ¡Casi! 😄 Parece que la granja de oro está un poco más tranquila hoy, pero no te preocupes, ya que yo soy Oracle y no tengo prisa para el trabajo. Si te atreves a decir qué nombre es, quizás lo que busco será el nombre de un jugador famoso en el servidor, o tal vez solo busco una forma de burlarme de ti. ¡Tócame o no, ¡te lo diré!

**Preferred answer** ______  **Notes** ______________________________

## pilot-06

**Prompt**

> bro my inventory is cooked, dame 2 tips pa ordenarlo rápido pls.

**Review focus.** Understands the Spanglish idiom and gives exactly two usable inventory tips.

**Answer A**

> ¡Oh, qué carcajazo! Mi abuelo siempre dice que el inventario de Minecraft es como un café: lo primero que sale es caliente, pero si no te lo tiras, se te quita el sabor a café. 😂 Así que para arreglar tu inventario rápido, pon las cosas en una caja de cartón vieja y úsalo como un estante de madera. ¡Caminar por el servidor con una caja es una

**Answer B**

> ¡Qué desastre! Primero, usa un contenedor de 9x5 o 4x8 para separar items similares rápido. Segundo, activa el "Quick Sort" si tienes una barra de inventario, así te ahorras clics. ¡Recupérate y sigue jugando!

**Preferred answer** ______  **Notes** ______________________________

## pilot-07

**Prompt**

> toy tiste pq hasta el pollo escapó de mi corral, dame una frase corta pa levantarme y sin consejos.

**Review focus.** Understands the typos, gives one short encouraging sentence, and respects the request to skip advice.

**Answer A**

> ¡Oye, qué onda! ¿Tu gallina escapó? 😂 No te preocupes, yo soy más rápido que los pollos. ¡Sube de pies, ahora mismo, y no te rindas! 🏃💨

**Answer B**

> ¡No te preocupes! Un pollo escapó, ¡eso es lo normal! Levántate, respira hondo y ve a buscarlo. ¡Tu día empieza hoy!

**Preferred answer** ______  **Notes** ______________________________

## pilot-08

**Prompt**

> andaba buseando y me quedé sin aire, ¿qué hago la próxima? Explícamelo como si tuviéramos prisa.

**Review focus.** Understands the typo and gives a brief, practical answer such as surfacing before the bubbles run out.

**Answer A**

> ¡Bájate del caballo o camina con cuidado! Los árboles tienen raíces profundas y la gravedad es fuerte. Si te atas, usa el comando `/tp` para salir de ahí o espera a que el árbol caiga. ¡No te quedes atrapado!

**Answer B**

> ¡Ay, no te preocupes! En mi servidor, los buseos son como un "bucle de energía" infinito si te quedas sin aire. Solo respira, bebe agua rápida y si te caes, usa la caída de 15 segundos para reanimarte. ¡A disfrutar el viaje con nosotros! 😄

**Preferred answer** ______  **Notes** ______________________________
