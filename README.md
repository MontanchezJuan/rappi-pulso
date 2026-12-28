# Pulso

**Aplicación:** https://rappi-pulso-production.up.railway.app

Dashboard y chat sobre la visibilidad de tiendas de Rappi, del 1 al 11 de febrero de 2026. Muestra qué pasó, lleva la gráfica al segundo exacto y responde: **¿cuándo habría avisado una alerta?**

Prueba técnica de Rappi Makers, Interns (Tech/AI). Juan Felipe Montanchez Botina.

![La caída del 10 de febrero en Pulso, con el simulador de alertas y el chat](docs/pulso.jpg)

## Qué probar

1. **Reproducir:** la tarde del 10 avanza y la cifra, la gráfica y el simulador cambian juntos.
2. **Día completo**, y luego pregunta «¿Cuándo sonaría una alerta del 25 % durante 30 segundos?». En siete días, los avisos bajan de 19 a 3, y los tres caen dentro de las dos caídas.
3. **El hueco del 8:** con 3 de 360 lecturas, Pulso dice que faltan datos y no diagnostica.

## Qué miden los datos

201 CSV con una sola serie agregada, `synthetic_monitoring_visible_stores`, con una lectura cada 10 segundos. No identifican tiendas, ciudades, pedidos ni causas. Por eso Pulso no habla de tiendas cerradas, porcentaje de disponibilidad ni dinero perdido.

| Comprobación | Resultado |
|---|---|
| Lecturas | 69.128, de las que 1.987 están repetidas y ninguna en conflicto |
| Instantes únicos | 67.141, con 17 saltos |
| Período | 1 feb 06:11:20 a 11 feb 15:00:00, hora de Colombia |

## Cómo funciona

```
CSV -> series.py    matriz de 11 días por 8.640 lecturas diarias
       metrics.py   todos los cálculos (dashboard, chat y simulador usan los mismos)
       tools.py     ocho consultas permitidas, con parámetros validados
       chat.py      Gemini traduce la pregunta a una consulta; Python escribe la respuesta
       rules.py     modo local si Gemini falla
       main.py      FastAPI entrega la API y la web de React + ECharts
```

- **Lo habitual** es la mediana de los días anteriores en ese mismo segundo. Exige 3 días previos y nunca usa datos futuros.
- **Variación** = observado ÷ habitual − 1.
- **Cobertura:** con menos del 90 % de las lecturas no se diagnostica la franja. Un hueco no se rellena ni cuenta como cero.
- **Alerta:** suena cuando la señal pasa un tiempo continuo bajo el límite. Siete lecturas seguidas abarcan 60 segundos. Un hueco reinicia el conteo.
- **Chat:** Gemini nunca escribe cifras. Elige consultas de una lista cerrada, y Python calcula y redacta. Si tarda más de 3 segundos se consulta también un segundo modelo; a los 9 responde el modo local.

## Ejecutar

Requiere Python 3.13 y Node 22.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\preparar.ps1
powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1
powershell -ExecutionPolicy Bypass -File scripts\iniciar.ps1
```

Abre http://127.0.0.1:8000. Sin `GEMINI_API_KEY` en `.env`, el chat usa el modo local.

`data/serie.csv.gz` es la serie ya procesada. Para regenerarla, descarga el ZIP del reto en `data/raw` y, desde `backend`, ejecuta `python -m app.series ../data/raw/Archivo.zip ../data/serie.csv.gz`.

## Límites

- La referencia mezcla días hábiles y fines de semana. Con la regla del 20 %, los tres avisos del domingo 8 entre las 15:00 y las 17:00 desaparecen al compararlo con el domingo anterior. Con once días no se puede aprender un patrón semanal.
- Los umbrales son decisiones de diseño. La regla de 25 % durante 30 segundos se eligió mirando estos mismos días, así que hay que probarla con semanas nuevas. Sin incidentes etiquetados no se sabe qué avisos eran falsos.
- La simulación mira al pasado: no predice.
- Gemini puede entender mal una pregunta. Por eso cada respuesta muestra la consulta usada.

El uso de IA está en [AI_LOG.md](AI_LOG.md).
