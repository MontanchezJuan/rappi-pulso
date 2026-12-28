# Instrucciones para asistentes de código

Lee `README.md` antes de cambiar algo. Quien mantiene este proyecto debe poder explicar cada línea:
prefiere la solución más corta y clara.

## Reglas
1. **Toda cifra sale de `core/`** (`analytics.py` y `evidence.py`). Ni el frontend ni Gemini calculan.
2. **Lo específico del negocio va en `domain/profile.py`.** `core/` no menciona ningún negocio.
3. **Datos insuficientes se dicen.** Devuelve `insufficient("motivo")`; nunca un cero o un estimado.
4. **Un hueco es `None`, no `0`.**
5. **El chat solo usa el registro de `chat/tools.py`.** Nada de `eval`, SQL ni código generado.
6. **Los filtros activos siempre se aplican** con `active.narrow(...)`.
7. **No abras, imprimas ni copies `.env`.** Una variable nueva se documenta en `.env.example`.
8. **No subas datos reales ni publiques o despliegues** sin autorización explícita.
9. No agregues dependencias si la biblioteca estándar, pandas o ECharts ya lo resuelven.

## Agregar una función al chat
1. Método en `Analyzer` que devuelva `{"suficiente": True, ...}`.
2. Registro en `TOOLS` (`chat/tools.py`).
3. Frase en `describe` (`chat/wording.py`).
4. Si debe funcionar sin Gemini, una regla en `chat/rules.py`.
5. Una prueba con un resultado calculado a mano.

## Agregar una prueba al Investigador
1. Cálculo en `core/evidence.py`.
2. Función en `cases/checks.py` que devuelva veredicto (`si`, `no`, `incierto`), respuesta y hallazgo.
3. Registro en `available()`, con la pregunta y el motivo.
4. Una prueba con resultado calculado a mano.

Nunca: afirmar una causa, saltar la primera prueba, o ejecutar una acción sin aprobación humana.

## Comprobar
```powershell
powershell -ExecutionPolicy Bypass -File scripts\verificar.ps1
```
No des una tarea por terminada si falla. Las pruebas no usan la red ni la clave.

## Estilo
- Código en inglés; textos, comentarios y nombres de funciones del chat en español.
- Los comentarios explican por qué, no qué.
- Registra en `AI_LOG.md` las decisiones importantes, incluidas las que rechazaste.
