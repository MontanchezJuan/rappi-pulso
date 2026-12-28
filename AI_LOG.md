# Uso de IA

## Antes de la prueba (27 de diciembre)

Preparé con Claude y ChatGPT una plantilla con datos ficticios: React, FastAPI, ECharts y Gemini con *function calling*. El primer commit la conserva tal como estaba.

## Durante la prueba (28 de diciembre, desde las 14:00)

| Herramienta | Para qué | Cómo se verificó |
|---|---|---|
| ChatGPT | Analizar los CSV, proponer la idea de Pulso y las cifras de aceptación | Claude las recalculó desde el ZIP con otro código; coincidieron |
| Claude Code | Escribir la aplicación, las pruebas y el despliegue | Pruebas automáticas y recorrido en el navegador |
| Gemini | Dentro de la app: traducir la pregunta a una consulta | Preguntas reales y pruebas automáticas |

De la plantilla se reutilizaron la estructura, la conexión con Gemini y los scripts. El motor de cálculo, el simulador, las consultas y la pantalla se escribieron hoy.

| Decisión | Alternativa | Motivo |
|---|---|---|
| *Function calling* | RAG o SQL generado | Son números en una serie; cada consulta se puede validar y repetir |
| Mediana de días anteriores en el mismo segundo | Promedio general | La señal cambia mucho durante el día y la mediana resiste extremos |
| Matriz en memoria | Base de datos | Son 67.141 lecturas que no cambian |
| Un solo servicio | Web y API separadas | Un despliegue y sin CORS |
| No calcular dinero ni tiendas cerradas | Estimarlo | Los datos no lo permiten |

## Errores de la IA que cambiaron el diseño

**Gemini invirtió una comparación.** Primero redactaba la respuesta y un verificador revisaba sus cifras. En una prueba dijo que el domingo 1 estuvo «18,74 % más» que el 8. La cifra existía, pero el sentido era otro: el 8 estuvo 18,74 % por debajo del 1. Desde entonces Gemini solo elige la consulta y Python escribe.

**Una caída quedó sin ver.** El análisis de ChatGPT solo miró de 15:00 a 17:00. Al ver los once días completos apareció otra el domingo 8: a las 18:36:20 la señal estuvo 56,31 % por debajo de lo habitual, poco antes del hueco de las 19:00.

**Gemini funcionaba en mi equipo y fallaba en Railway.** Claude dejó un tiempo de espera de 7 segundos, pero Gemini exige al menos 10. En local no se notó porque otro archivo definía 10. Se encontró al probar la URL pública. Ahora hay un mínimo fijo, una prueba y un aviso con el código del error.

**El modo local confundía fechas.** ChatGPT revisó el repositorio publicado y encontró dos fallos: «el domingo 8» se respondía con el día 10, y «el 20 %» se leía como el día 20. Se corrigieron y ahora son pruebas automáticas.

**La versión publicada tenía cuatro fallos más.** ChatGPT la probó como usuario. Al pedir una alerta del 5 %, el modo local simulaba 20 % sin decirlo. La tabla mostraba horas completas en franjas de media hora. La gráfica unía con una línea tardes separadas por 22 horas. Y un hueco se veía en rojo, como si fuera una caída. Los cuatro están corregidos. También vio que Gemini a veces no respondía a tiempo; en mis pruebas no se repitió, pero ahora se consulta un segundo modelo a los 3 segundos.

**El umbral y el día de comparación importan.** ChatGPT propuso subir el umbral de 20 % a 25 % para evitar tres avisos entre las 15:00 y las 17:00. Claude respondió que el problema era la comparación: los tres eran del domingo 8 y desaparecen frente al domingo anterior. Al medir los siete días completos, las dos ideas ayudan. Con 20 % durante 1 minuto hay 19 avisos; con 25 % durante 30 segundos hay 3, todos dentro de las dos caídas. Falta probarlo con otras semanas.

**El simulador mostraba el aviso equivocado.** En el día completo, el 10 suena dos veces temprano, antes de la caída. Claude mostraba el primero, de las 06:35, como si hubiera avisado casi diez horas antes. Ahora se muestra el aviso de la caída más fuerte y cuántas veces sonó antes.
