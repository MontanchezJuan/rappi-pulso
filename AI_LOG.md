# Uso de IA

## Antes de la prueba (27 de diciembre)

Preparé con Claude y ChatGPT una plantilla con datos ficticios: React, FastAPI, ECharts y Gemini con *function calling*. El primer commit la conserva tal como estaba.

## Durante la prueba (28 de diciembre, desde las 14:00)

| Herramienta | Para qué | Cómo se verificó |
|---|---|---|
| ChatGPT | Analizar los CSV, proponer la idea de Pulso y las cifras de aceptación | Claude las recalculó desde el ZIP con otro código; coincidieron |
| Claude Code | Escribir la aplicación, las pruebas y el despliegue | Pruebas automáticas y recorrido en el navegador |
| Gemini | Dentro de la app: interpretar la pregunta y redactar | Preguntas reales y comprobación automática de cifras |

De la plantilla se reutilizaron la estructura, la conexión con Gemini y los scripts. El motor de cálculo, el simulador, las consultas y la pantalla se escribieron hoy.

| Decisión | Alternativa | Motivo |
|---|---|---|
| *Function calling* | RAG o SQL generado | Son números en una serie; cada consulta se puede validar y repetir |
| Mediana de días anteriores en el mismo segundo | Promedio general | La señal cambia mucho durante el día y la mediana resiste extremos |
| Matriz en memoria | Base de datos | Son 67.141 lecturas que no cambian |
| Un solo servicio | Web y API separadas | Un despliegue y sin CORS |
| No calcular dinero ni tiendas cerradas | Estimarlo | Los datos no lo permiten |

Hallazgo al revisar: ChatGPT propuso subir el umbral de 20 % a 25 % para evitar tres avisos. Los tres eran del domingo 8. Frente al domingo anterior no suena ninguno, así que el problema es con qué día se compara, no solo el umbral.
