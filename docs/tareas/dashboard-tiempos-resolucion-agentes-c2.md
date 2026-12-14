# dashboard-tiempos-resolucion-agentes-c2

- Resultado: no aceptada
- Motivo: La ronda de revisión no pudo completarse.
- Rama: `feature/dashboard-tiempos-resolucion-agentes`
- Camino: `completo`
- SHA base: `f877a4f0ac60ac94c5713751fa2c2195c8f03d79`
- HEAD: `5097ecdb3f1a426ebba8b591dc104fa155370198`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `Corrección de feature/dashboard-tiempos-resolucion-agentes: En «Tiempos de resolución» del Dashboard, el tiempo debe medirse desde la creac…`
- Descripción: `En «Tiempos de resolución» del Dashboard, el tiempo debe medirse desde la creación del ticket (created) hasta la primera vez que pasó al estado «En Deploy» (EN_DEPLOY_STATUS_NAME de ticket_actions, comparado con strip() y casefold()), ya no hasta resolutiondate. La base de tickets no cambia: los resueltos en el rango sin desestimados (la misma de «Tickets resueltos»), con la misma separación por tipo y por agentes/personas. La fecha de paso a «En Deploy» sale del historial de cambios de Jira (changelog, ítems con field == status y toString «En Deploy»), pedido en la misma búsqueda de tickets resueltos (por ejemplo expand=changelog) sin agregar una petición por ticket; guardar en JiraIssue solo la fecha de la primera transición a «En Deploy» (no el changelog completo) y subir PAYLOAD_VERSION documentando el cambio como las versiones anteriores. Según el usuario, todo ticket resuelto pasa por «En Deploy»; si igual falta la fecha (changelog truncado o ausente), ese ticket no entra en medi…[recortado 4776]`
- Criterio 1: `Se atiende la observación: En «Tiempos de resolución» del Dashboard, el tiempo debe medirse desde la creación del ticket (created) hasta la primera vez que pasó al estado «En Deploy» (EN_DEPLOY_STATUS_NAME de ticket_actions, comparado con strip() y casefold()), ya no hasta resolutiondate. La base de tickets no cambia: los resueltos en el rango sin desestimados (la misma de «Tickets resueltos»), con la misma separación por tipo y por agentes/personas. La fecha de paso a «En Deploy» sale del histo…[recortado 960]`
- Criterio 2: `Los criterios de aceptación del pedido original siguen cumpliéndose`

## Qué se hizo
- `test(dashboard-tiempos-resolucion-agentes-c2-E1): 🔴 medir la resolución de la creación al primer paso a En Deploy`
- `feat(dashboard-tiempos-resolucion-agentes-c2-E1): 🟢 medir la resolución de la creación al primer paso a En Deploy`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `src/radar_equipo/jira/client.py`
- cambiado: `src/radar_equipo/jira/incidents.py`
- cambiado: `src/radar_equipo/jira/team_summary.py`
- cambiado: `src/radar_equipo/jira/ticket_actions.py`
- cambiado: `src/radar_equipo/web/dashboard_view.py`
- cambiado: `src/radar_equipo/web/static/app.css`
- cambiado: `src/radar_equipo/web/templates/dashboard.html`
- cambiado: `src/radar_equipo/web/ui_messages.py`
- cambiado: `tests/integration/test_incidents.py`
- cambiado: `tests/integration/test_stories.py`
- cambiado: `tests/integration/test_summary_issues.py`
- cambiado: `tests/jira_fakes.py`
- cambiado: `tests/unit/test_dashboard_view.py`
- cambiado: `tests/unit/test_jira_client.py`
- cambiado: `tests/unit/test_team_summary.py`
- cambiado: `tests/web/test_dashboard_web.py`

## Cómo verificarlo
- `uv run python tools/build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=origin/main --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `uv run mypy tools`

## Por qué no se aceptó
- Detalle: `Quedaron cambios versionados sin commitear: uv.lock.`

## Pruebas existentes modificadas o borradas
- `tests/integration/test_incidents.py`
- `tests/integration/test_stories.py`
- `tests/integration/test_summary_issues.py`
- `tests/jira_fakes.py`
- `tests/unit/test_dashboard_view.py`
- `tests/unit/test_jira_client.py`
- `tests/unit/test_team_summary.py`
- `tests/web/test_dashboard_web.py`

## Costo
- Gasto: 5.18 USD de 20.00 USD
- Tiempo: 611 s
- Agentes: 5