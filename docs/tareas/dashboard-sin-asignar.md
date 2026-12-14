# dashboard-sin-asignar

- Resultado: aceptada
- Rama: `feature/dashboard-sin-asignar`
- Camino: `completo`
- SHA base: `24c44c68dc9ce01f4422886c21120fac9ffda710`
- HEAD: `44f584604f6f81a34e5a32804a296202d4baffdf`
- Rondas de revisión: 2
- Devoluciones: 2

## Qué se pidió
- Título: `Dashboard: tabla de tickets e historias abiertos sin asignar`
- Descripción: `El usuario quiere ver en el Dashboard (/dashboard, routes_dashboard.py, dashboard_view.py, dashboard.html) una tabla aparte con solo los tickets e historias abiertos que no tienen asignado, para saber qué queda sin dueño. La fila «Sin asignar» de la tabla «Por persona» solo da cifras; esta tabla lista los issues. Agregar una sección nueva «Sin asignar» (h2 con c-stats-heading) justo después de la tabla «Por persona». Fuente: las secciones tickets_open y stories_open de IncidentService.get_summary_issues (misma caché, sin búsquedas nuevas a Jira); abiertos = foto del momento, sin desestimados (_is_dismissed / is_dismissed_status) y sin asignado según la misma regla que ya usa la fila «Sin asignar» de build_person_activity (_is_unassigned o equivalente; no duplicar reglas). Columnas: Clave (enlace browse_url con target="_blank" y rel="noopener noreferrer") · Resumen (c-ticket-summary) · Tipo («Ticket» si viene de tickets_open, «Historia» si viene de stories_open; lo decide la sección, nu…[recortado 1175]`
- Criterio 1: `Con Jira configurado, /dashboard muestra bajo «Por persona» una sección «Sin asignar» con una tabla de columnas Clave, Resumen, Tipo, Estado y Creación.`
- Criterio 2: `La tabla lista solo los tickets de tickets_open y las historias de stories_open sin asignado y no desestimados; la cantidad de filas «Ticket» es igual a Tickets abiertos de la fila «Sin asignar» y la de filas «Historia» a Historias abiertas de esa fila.`
- Criterio 3: `Cada clave es un enlace a Jira (browse_url) con target="_blank" y rel="noopener noreferrer"; las filas van de la más antigua a la más nueva por fecha de creación y, a igual fecha, por clave.`
- Criterio 4: `No se agregan búsquedas a Jira: con la caché caliente, abrir /dashboard no hace ninguna búsqueda; la tabla está dentro de los resultados que reemplaza el filtro HTMX.`
- Criterio 5: `Sin filas muestra «Sin datos»; sin JIRA_JQL_HISTORY lista solo tickets; si una sección falla se muestran las filas de la otra con forms.alert("danger"); sin Jira la sección no se dibuja.`
- Criterio 6: `La vista entrega las filas armadas (la plantilla no filtra, ordena ni cuenta), se usa tables.table, dashboard.html sigue en MIGRATED_TEMPLATES y pasa test_template_classes, y static/app.css está recompilado (test_build_css pasa).`
- Criterio 7: `Pruebas en TDD (commit rojo y luego verde) con cobertura mayor o igual a 80 % del diff; ruff check, ruff format --check y mypy src pasan; README.md y AGENTS.md describen la sección; si cambia la versión en pyproject.toml, uv.lock queda con la misma versión.`

## Qué se hizo
- `test(dashboard-sin-asignar-E1): 🔴 tabla de tickets e historias abiertos sin asignar en el Dashboard`
- `feat(dashboard-sin-asignar-E1): 🟢 tabla de tickets e historias abiertos sin asignar en el Dashboard`
- `chore(dashboard-sin-asignar-E1): revisión 1: sincronizar uv.lock con la versión 0.3.0 de pyproject.toml`
- `refactor(dashboard-sin-asignar-E1): 🔵 revisión 2: extraer _aware_moment y unificar el respaldo de _created_order`
- `chore(dashboard-sin-asignar-E1): versión 0.4.0`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `pyproject.toml`
- cambiado: `src/radar_equipo/jira/team_summary.py`
- cambiado: `src/radar_equipo/web/dashboard_view.py`
- cambiado: `src/radar_equipo/web/routes_dashboard.py`
- cambiado: `src/radar_equipo/web/routes_incidents.py`
- cambiado: `src/radar_equipo/web/static/app.css`
- cambiado: `src/radar_equipo/web/templates/dashboard.html`
- cambiado: `src/radar_equipo/web/ticket_dates.py`
- cambiado: `src/radar_equipo/web/ui_messages.py`
- cambiado: `tests/unit/test_dashboard_view.py`
- cambiado: `tests/unit/test_person_activity.py`
- cambiado: `tests/unit/test_ticket_dates.py`
- cambiado: `tests/web/test_dashboard_web.py`
- cambiado: `tests/web/test_incidents_web.py`
- cambiado: `uv.lock`

## Cómo verificarlo
- `uv run python tools/build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `uv run mypy tools`

## Observaciones menores
- `reviewer`: ``Se mantiene lo de `uv.lock` fuera de `stage.files`. El cambio está justificado, porque la base ya tenía `uv.lock` y `pyproject.toml` desalineados.``
- `reviewer`: `` `LAST_MOMENT` se declaró a mitad del módulo, junto a `_aware_moment`, y no con las demás constantes. Además, se llama sin `_` aunque solo se usa dentro de `team_summary.py`. No es bloqueante. ``
- `test-reviewer`: ``No medí la cobertura global de la base, así que "no debe bajar" no está comprobado contra una referencia. El 99.9 % en `HEAD` es muy alto.``

## Pruebas existentes modificadas o borradas
- `tests/unit/test_dashboard_view.py`
- `tests/unit/test_person_activity.py`
- `tests/web/test_dashboard_web.py`
- `tests/web/test_incidents_web.py`

## Costo
- Gasto: 7.44 USD de 20.00 USD
- Tiempo: 857 s
- Agentes: 9