# El Investigador

Detecta lo inusual en los datos, lo investiga paso a paso y deja una propuesta lista para que una persona
la apruebe. Incluye además dashboard, revisión de calidad y chat.

## Cómo investiga

```
detect.py   encuentra señales: eventos, huecos o grupos atípicos
    |
checks.py   pruebas con veredicto: si, no o sin certeza   <-- evidence.py calcula
    |
agent.py    Gemini elige la siguiente prueba y redacta; si falla, siguen las reglas
    |
actions.py  una persona aprueba, edita o descarta
```

- **Python** detecta, calcula y dicta cada veredicto. **Gemini** decide el orden y cuándo parar.
- La primera prueba, si faltan datos, es obligatoria.
- La causa siempre queda abierta: coincidir no prueba causa.
- Una conclusión con una causa afirmada o una cifra no calculada se reemplaza.
- La prioridad de la propuesta sale de una regla visible en `propose()`, no del modelo.
- Con datos propios se empieza en modo local. Usar Gemini se activa en el panel del chat.
- `ALERT_WEBHOOK_URL` (opcional) envía la propuesta aprobada a Slack o Discord. No lo uses en una URL
  pública: cualquier visitante podría aprobar.

Límites: el filtro de causas reconoce palabras, no significados. Los umbrales están en `profile.py` y son
decisiones, no verdades. Las decisiones se guardan en memoria y se pierden al reiniciar.

Para adaptar la investigación a un caso nuevo, cambia en `profile.py` las métricas, `action_owner` y
`cause_sources`.

---

# Base de análisis

Esta plantilla sirve para ensayar con dos conjuntos ficticios. Se preparó antes de la prueba con ayuda de IA. El [registro de decisiones](AI_LOG.md) describe esa preparación. Los datos y ejercicios son independientes de Rappi. Lee las instrucciones efectivas de la prueba antes de reutilizar material.

## Inicio en Windows 11

Extrae el ZIP en la carpeta de proyectos. El ZIP contiene una carpeta llamada `el-investigador`. Entra en la que contiene este archivo, `scripts`, `frontend` y `backend`. Usa PowerShell, Python 3.13 y Node.js 22.12 o superior. Necesitas internet para instalar los paquetes.

```powershell
Set-Location "$HOME\projects\el-investigador"
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\preparar.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\verificar.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\iniciar.ps1
```

Abre [el tablero local](http://127.0.0.1:8000). Con la clave vacía funciona el chat por reglas. Si el panel de práctica anterior sigue en el puerto 8000, detén ese proceso con Ctrl+C. También puedes arrancar esta aplicación desde la raíz con el comando de abajo y abrir [el puerto 8001](http://127.0.0.1:8001).

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8001
```

Para cambiar la interfaz con recarga inmediata, deja el servidor en 8000 y ejecuta `npm.cmd --prefix frontend run dev` en otra terminal.

## Comprobar Gemini con datos ficticios

1. Ejecuta `preparar.ps1` una vez. El script crea el archivo local `.env` si falta.
2. Ejecuta `notepad.exe .env`. En la línea `GEMINI_API_KEY=` agrega tu clave a la derecha del signo igual y guarda. Mantén la clave fuera de capturas, conversaciones, repositorios y archivos comprimidos.
3. Ejecuta el comando siguiente desde la raíz. Hace una consulta real al proveedor, que puede requerir varias llamadas y consumir cuota. Solo utiliza dos registros de control en memoria, independientemente de la carpeta de datos configurada.

```powershell
.\.venv\Scripts\python.exe .\scripts\probar_gemini.py
```

El resultado esperado es `OK | Gemini + resumen_metrica | 12 + 25 = 37 pedidos`. Se comprueba la función, el cálculo, el número de registros y la respuesta final. Si el modelo contesta con otro formato, el diagnóstico es inconcluso aunque haya podido conectarse. Si ves un error 429, revisa la cuota del proyecto. La alternativa local sigue disponible.

Reinicia el servidor después de editar la configuración. «Clave sin probar» indica que se detectó una clave. Tras una consulta real en la aplicación, revisa el modo, la función y el aviso de la respuesta. Si cambias de modo se vacía la conversación.

Al cargar otro archivo, la interfaz selecciona reglas locales. Con clave configurada puedes activar «Usar Gemini para este conjunto» cuando corresponda. En la API directa, envía `use_gemini: false` en el JSON de `/api/chat` para forzar el uso de reglas. Para trabajar con datos reservados, deja vacía la clave y elimina cualquier valor de GEMINI_API_KEY del entorno del proceso. El script de verificación funciona por separado.

## Ensayo de cinco minutos

1. **Pedidos.** En el inicio, pregunta «¿Qué ciudad tuvo más pedidos?». Verifica Bogotá con 52.548 de los 126.956 pedidos. Cambia el cálculo a Promedio, escribe «pedidos» en modo local y comprueba que el panel y el chat muestran 15,89.
2. **Visibilidad.** Pulsa «Cargar CSV o ZIP» y elige `data/ejemplos/visibilidad_201_simulada.zip` sin descomprimirlo. Revisa «Calidad de los datos». Hay 201 CSV con una serie agregada, 72.280 lecturas y 1.948 repeticiones exactas. Quedan 70.332 instantes únicos.
3. **Máximo.** Pregunta «¿Cuál fue el máximo y a qué hora se registró?». La lectura puntual más alta fue 8.891 el 7 de marzo de 2026 a las 19:11:40, hora colombiana. El promedio horario más alto fue 8.650,97 entre las 19:00 y las 19:59:59. El gráfico agrupa lecturas. El indicador puntual conserva el dato original.
4. **Calidad.** Selecciona «6 mar» en la tabla diaria y pregunta «¿Hay huecos en los datos?». La diferencia entre las 20:03:50 y las 20:46:00 es de 2.530 segundos. Con una lectura cada 10 segundos, faltan 2.530 ÷ 10 − 1 = 252 registros, equivalentes a 42 minutos. Quita los filtros y selecciona «7 mar». Hubo 18 ceros y ninguna marca ausente dentro del tramo observado.
5. **Decisión.** Quita los filtros. Pregunta «¿Qué día tuvo el mayor promedio en horarios comunes?». El 12 de marzo termina a las 11:59:50. Su promedio sin ajustar es 3.703,58, el menor de la muestra. Al conservar únicamente las 2.388 horas, minutos y segundos coincidentes de cada fecha, su promedio es 3.606,42, el más alto entre los 11 días. Este resultado describe la franja compartida. No permite concluir cómo habría terminado el día.
6. **Alcance.** Pregunta «¿Cuál tienda de Manizales se desconectó?». Para atribuir un evento a una tienda hacen falta identificadores, ubicación y eventos por comercio. Antes de notificar una incidencia, revisa el horario de operación, los registros del recolector y una segunda fuente de actividad. El botón «Volver a los datos incluidos» restaura el primer ejercicio.

## Cómo defender los cálculos

- Cada encabezado temporal de los CSV anchos representa una medición. El lector conserva el desplazamiento de la hora y la convierte a la zona de Colombia. Se eliminan duplicados exactos. Para una misma clave con valores diferentes se informa el conflicto y, por defecto, se conserva la última entrada en el orden de lectura de los archivos ordenados por nombre.
- El promedio observado del simulacro de visibilidad es 357.760.388 ÷ 70.332 = 5.086,74. Incluye los 19 ceros y excluye las ausencias. Sumar existencias de distintas horas como si fueran tiendas diferentes contaría la misma tienda varias veces.
- La cobertura mide instantes registrados entre la primera y la última lectura. Incluye las pausas nocturnas. Sobre toda la serie, 70.332 ÷ 88.920 × 100 = 79,1 %. Para este simulacro, una separación superior a 60 segundos cuenta como hueco. Se detectan 16, diez entre días y seis dentro de un día. Las discontinuidades menores o iguales al umbral se cuentan aparte. La cobertura describe la medición, no el porcentaje de tiendas disponibles.
- La tabla diaria cuenta las ausencias dentro de cada tramo y señala las ventanas recortadas usando el inicio y el cierre más frecuentes. Para las horas comunes se intersectan las marcas con valor válido de cada fecha observada. Este criterio deja fuera las tardes si el último día solo contiene la mañana. Para comparar días completos, excluye ese último día con el filtro de fecha.
- Hay una señal de caída el 5 de marzo a las 18:00. La media de la hora fue 5.698,32 frente a una mediana de 7.906,73. La variación es (5.698,32 − 7.906,73) ÷ 7.906,73 × 100 = −27,9 %. La referencia incluye el intervalo evaluado. El detector exige al menos cinco observaciones comparables, un cambio de al menos 25 % y una distancia mínima de cuatro veces la escala ajustada. La escala usa la desviación absoluta mediana, un mínimo relativo y, cuando corresponde, ruido de muestreo. Los umbrales son supuestos de exploración. No permiten atribuir una causa.
- Una razón se calcula como cociente de las sumas. El diálogo usa funciones autorizadas de Python, con filtros que solo pueden acotar la selección. El cálculo elegido en el tablero se usa por defecto. Una petición explícita puede cambiarlo. La descripción del conjunto y la calidad global se refieren a la carga completa.

## Adaptación a otro caso

| Necesidad | Archivo |
|---|---|
| Declarar métricas, reglas, nombres y alcance de la serie | `backend/app/domain/profile.py` |
| Leer CSV o ZIP, detectar tipos y revisar conflictos | `backend/app/core/ingest.py`, `schema.py` y `quality.py` |
| Calcular indicadores para el tablero y las preguntas | `backend/app/core/analytics.py` |
| Validar funciones y argumentos | `backend/app/chat/tools.py` |
| Adaptar la interpretación local y los textos | `backend/app/chat/rules.py` y `wording.py` |
| Revisar lo que se envía al proveedor | `backend/app/chat/gemini.py` |
| Ajustar los gráficos | `frontend/src/components/chartOptions.ts` |

Para cargar datos al iniciar, usa `data/caso/` y configura `DATA_DIR=data/caso` en el archivo local. Revisa qué representa una fila y qué columnas identifican una medición antes de aplicar reglas de limpieza. La detección especial de visibilidad exige la etiqueta sintética y una única serie. Para un esquema diferente revisa `choose_profile`. Los cambios en la estructura o la lógica pueden exigir modificar otros archivos. Verifica al menos un valor con un cálculo independiente.

## Límites, datos y despliegue

- La interfaz y la API comparten un conjunto de datos en memoria. Cargar un archivo cambia los datos para todos los clientes conectados a ese proceso. La tabla muestra registros individuales. Un repositorio privado no restringe el acceso a la URL de la aplicación.
- El chat local interpreta preguntas sencillas. La revisión numérica de Gemini detecta algunas cifras sin respaldo, pero no garantiza la interpretación correcta, la unidad o la relación entre cada cifra y su etiqueta. Revisa la función y los filtros en la respuesta.
- Una consulta a Gemini puede enviar la pregunta, el historial reciente, el contexto, los filtros, los nombres y valores de grupos y los resultados de funciones. En el nivel gratuito evita información sensible, personal o confidencial. Consulta las [condiciones de Gemini](https://aistudio.google.com/docs/terms#unpaid-services).
- `render.yaml` define un único servicio, con datos sintéticos de `data/sample` y carga web desactivada. Antes de publicar, confirma que el caso lo permite. Para una demostración autorizada, usa un repositorio limpio con datos ficticios, el Blueprint de Render y la clave almacenada como variable del servicio. Revisa `/health` y comprueba `datos_cargados`. El [plan gratuito de Render](https://render.com/docs/free) suspende el servicio tras 15 minutos de inactividad. Conserva la demo local preparada.
