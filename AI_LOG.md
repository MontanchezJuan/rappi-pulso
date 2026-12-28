# Registro de uso de IA

## Preparación previa: 27 de diciembre de 2026

**Herramienta:** Claude. **Aporte humano:** objetivo, tecnologías, requisitos y aprobación del diseño.
**Aporte de la IA:** código, pruebas, datos sintéticos y documentación.
**Pendiente:** revisión del código por Juan Felipe.

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| Funciones de Python con *function calling* | RAG o SQL generado | Son cálculos sobre tablas; los parámetros se pueden validar |
| Un solo servicio en Render | Frontend y backend separados | Sin CORS y con un solo despliegue que cuidar |
| Datos en memoria con pandas | Base de datos | El disco gratuito es efímero y el volumen esperado cabe en memoria |
| Mediana y MAD por hora | Media y desviación estándar | La mediana limita el efecto de valores extremos |
| CSS propio | Biblioteca de componentes | Menos dependencias que explicar |
| Rechazar palabras desconocidas en el modo alternativo | Responder con lo más parecido | Una cifra correcta para otra pregunta también es un error |

### Errores de la IA encontrados al revisar
- La detección de anomalías marcaba cambios de 3 a 5 casos como incidentes. Se agregó un margen para
  cantidades pequeñas.
- «Compara el 2 de febrero y el 10 de febrero» se leía como un rango. Ahora son dos fechas.
- El día con menos cancelaciones era el que tenía un hueco de 3 horas. Ahora se avisa cuando un
  intervalo está incompleto.

### Qué se comprobó
- Pruebas automáticas, incluidas las que comparan las cifras del dashboard y del chat.
- Recorrido en navegador: filtros, chat, cargas, errores y vista de celular.
- El cliente de Gemini se probó con respuestas simuladas, **no** con el servicio real.

## Revisión de la plantilla en ChatGPT con Codex, 27 de diciembre de 2026

Se reprodujeron las 74 pruebas de la base y se añadió un segundo ejercicio con 201 archivos sintéticos. La pregunta por el máximo devolvía 360 registros por hora. Se verificó por separado con la biblioteca estándar de Python que la mayor lectura era 8.891 a las 19:11:40. Se corrigió el manejo de fechas y la interpretación del chat. El tablero separa ahora la lectura individual de la media horaria.

Se revisó la comparación diaria. El 12 de marzo solo tiene datos de la mañana. El cálculo en horarios comunes evita compararlo con tardes que no fueron observadas. También se añadió una prueba manual pequeña con ceros, valores ausentes y un valor extremo en un horario excluido.

La interfaz permite elegir el modo local y lo selecciona al cargar un archivo. El diagnóstico de Gemini requiere una llamada verificable sobre datos sintéticos. Las verificaciones de desarrollo se ejecutaron en Linux con Python 3.13 y Node 24, Chromium y respuestas simuladas del modelo. Queda por verificar el entorno Windows, la conexión real del usuario a Gemini y, si se autoriza, un despliegue.

## El Investigador, 27 de diciembre de 2026

Juan Felipe eligió esta idea entre tres. Claude escribió el código sobre la versión revisada en ChatGPT.

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| Gemini elige pruebas de una lista cerrada | Que escriba código o SQL | Cada paso se puede auditar y repetir |
| Aprobación humana | Envío automático | Una alerta equivocada tiene costo |
| La causa queda abierta | Que el modelo la suponga | Los datos solo muestran coincidencias |
| `gemini-3.5-flash-lite` primero | `gemini-3.8-flash` primero | Este último respondió 503 y 504 al probarlo |

Errores encontrados al revisar: el impacto aparecía con dos cifras (1.356 y 1.336) por sumar de dos formas;
ahora hay un solo cálculo. El filtro de causas rechazaba «queda en duda qué lo originó». El dato por hora
escondía una caída más profunda, y se agregó una prueba para eso.

El Investigador se probó con un Gemini simulado, **no** con el servicio real.

## Durante la prueba

| Hora | Qué pedí a la IA | Qué acepté, cambié o rechacé | Cómo lo verifiqué |
|---|---|---|---|
| | | | |
