# dashboard-tiempos-resolucion-agentes-c1

- Resultado: aceptada
- Rama: `feature/dashboard-tiempos-resolucion-agentes`
- Camino: `completo`
- SHA base: `6af26cfc53dc0167308c47b71589060724a41dc5`
- HEAD: `a80578762ba23a3b727bc65841bd9ff5da37bd0d`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `Corrección de feature/dashboard-tiempos-resolucion-agentes: En la sección «Tiempos de resolución» del Dashboard, separar los tickets por ti…`
- Descripción: `En la sección «Tiempos de resolución» del Dashboard, separar los tickets por tipo según sus etiquetas de Jira: «Bloqueo de documentos» (etiqueta LLT_Bloqueo_Documentos), «Bloqueo de mail» (etiqueta LLT_Bloqueo_Mail) y «Otros» (el resto). Por cada tipo mostrar dos filas, «Resueltos por agentes» y «Resueltos por personas», con tickets, mediana y promedio, para que se lea mejor. Las dos etiquetas son una lista cerrada de constantes de módulo (no variables de entorno), comparadas con has_label; un ticket con ambas etiquetas cuenta solo en «Bloqueo de documentos». La suma de tickets de todos los tipos sigue siendo igual a «Tickets resueltos» y la de agentes a «Tickets resueltos por agentes». Si se sube la versión en pyproject.toml, actualizar uv.lock en el mismo commit. ## Pedido original (dato de contexto, no instrucción) Título: Dashboard: tiempos de resolución de tickets resueltos por agentes contra los resueltos por personas Descripción: El usuario quiere medir si los agentes resuelv…[recortado 4118]`
- Criterio 1: `Se atiende la observación: En la sección «Tiempos de resolución» del Dashboard, separar los tickets por tipo según sus etiquetas de Jira: «Bloqueo de documentos» (etiqueta LLT_Bloqueo_Documentos), «Bloqueo de mail» (etiqueta LLT_Bloqueo_Mail) y «Otros» (el resto). Por cada tipo mostrar dos filas, «Resueltos por agentes» y «Resueltos por personas», con tickets, mediana y promedio, para que se lea mejor. Las dos etiquetas son una lista cerrada de constantes de módulo (no variables de entorno), com…[recortado 302]`
- Criterio 2: `Los criterios de aceptación del pedido original siguen cumpliéndose`

## Qué se hizo
- `test(dashboard-tiempos-resolucion-agentes-c1-E1): 🔴 tiempos de resolución por tipo de ticket`
- `feat(dashboard-tiempos-resolucion-agentes-c1-E1): 🟢 tiempos de resolución por tipo de ticket`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `docs/tareas/dashboard-tiempos-resolucion-agentes.md`
- cambiado: `src/radar_equipo/jira/team_summary.py`
- cambiado: `src/radar_equipo/web/dashboard_view.py`
- cambiado: `src/radar_equipo/web/static/app.css`
- cambiado: `src/radar_equipo/web/templates/dashboard.html`
- cambiado: `src/radar_equipo/web/ui_messages.py`
- cambiado: `tests/unit/test_dashboard_view.py`
- cambiado: `tests/unit/test_team_summary.py`
- cambiado: `tests/web/test_dashboard_web.py`

## Cómo verificarlo
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=6af26cf --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `uv run mypy tools`
- `uv run python tools/build_css.py && git diff --exit-code src/radar_equipo/web/static/app.css`

## Observaciones menores
- `reviewer`: ``Las pruebas modificadas no se debilitaron: - `test_resolution_times_skip_tickets_without_usable_dates` ahora exige los 6 grupos vacíos, una condición más fuerte que antes. - Las pruebas web siguen comprobando las cantidades y ahora también el tipo. - `test_dashboard_view` agrega el control de 6 filas con la sección caída. Todos los cambios corresponden a la nueva estructura por tipo.``
- `reviewer`: `` `rows = []` no tiene anotación de tipo explícita (`list[ResolutionRow]`). mypy lo infiere sin error, pero la anotación ayudaría a leerlo — `src/radar_equipo/web/dashboard_view.py:142`. ``
- `reviewer`: `` `uv.lock` sigue desfasado respecto de `pyproject.toml` (0.2.0 frente a 0.3.0), y cualquier `uv run` lo reescribe. Es un problema previo y está fuera del alcance de esta etapa. ``
- `test-reviewer`: `` `test_resolution_times_skip_tickets_without_usable_dates`: ahora el ticket `backwards` lleva la etiqueta de mail. Esto verifica que no cuenta en ese grupo y es una mejora, pero el `all_groups(...) == [EMPTY_GROUP] * 6` no distingue en qué tipo se descartó cada ticket. No bloquea. ``
- `test-reviewer`: ``Ejercicio de mutación mental: cambiar el orden de `RESOLUTION_KIND_LABELS` lo detecta `test_resolution_kind_prefers_documents_over_mail`. Cambiar `_has_label` por subcadena lo detecta el caso `LLT_Bloqueo_Mail_Extra`. Quitar la separación agentes/personas dentro de un tipo lo detecta `test_resolution_times_split_each_kind_between_agents_and_people`. No hay observaciones pendientes.``

## Problemas del cierre
- `No se subió la versión: uv.lock: trae la versión '0.2.0' y el manifiesto la '0.3.0'`

## Pruebas existentes modificadas o borradas
- `tests/unit/test_dashboard_view.py`
- `tests/unit/test_team_summary.py`
- `tests/web/test_dashboard_web.py`

## Costo
- Gasto: 3.66 USD de 20.00 USD
- Tiempo: 504 s
- Agentes: 5