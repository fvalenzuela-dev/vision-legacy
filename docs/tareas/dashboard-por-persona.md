# dashboard-por-persona

- Resultado: aceptada
- Rama: `feature/dashboard-por-persona`
- Camino: `completo`
- SHA base: `4f4832ba514a02254c267c77c0b32dfec0cf6d7f`
- HEAD: `29d7b8f1d8e9c109a5490a0816201bd4d6f167f5`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `Página Dashboard con tabla por persona de tickets e historias abiertos y resueltos`
- Descripción: `Crear una página nueva «Dashboard» en /dashboard, más especializada que Estadísticas, cuya primera pieza es una tabla por persona. Filtros iguales a Estadísticas: Desde y Hasta (date_from, date_to) leídos con periods.parse_date_range, con 400 si un valor no es válido y, con HX-Request, 200 con forms.alert("danger") dentro de los resultados; por defecto la semana en curso de lunes a domingo en hora de Santiago; se aplican al cambiar un campo con HTMX (hx-get, hx-trigger="change", hx-select y hx-target sobre los resultados, hx-push-url="true") y Filtrar va dentro de <noscript>. Tabla con columnas Persona · Tickets abiertos · Tickets resueltos · Historias abiertas · Historias resueltas. Tickets de JIRA_JQL e historias de JIRA_JQL_HISTORY, reutilizando las secciones tickets_open, tickets_resolved, stories_open y stories_resolved de IncidentService.get_summary_issues y su caché, sin búsquedas nuevas. Resueltos: resolutiondate dentro del rango en hora de Santiago y sin desestimados, con las …[recortado 1319]`
- Issue: #34
- Criterio 1: `GET /dashboard responde 200, extiende layout.html y el menú muestra «Dashboard» con un ícono de icons.html, marcado como activo en esa ruta.`
- Criterio 2: `Sin parámetros, Desde y Hasta valen el lunes y el domingo de la semana en curso en hora de Santiago y la tabla tiene las cinco columnas Persona, Tickets abiertos, Tickets resueltos, Historias abiertas e Historias resueltas.`
- Criterio 3: `Una fecha inválida o un rango inválido responde 400 sin HTMX y 200 con forms.alert("danger") dentro de los resultados con HX-Request, sin consultar Jira.`
- Criterio 4: `El formulario lleva hx-get, hx-trigger="change", hx-select y hx-target sobre el contenedor de resultados y hx-push-url="true", y el botón Filtrar está dentro de <noscript>.`
- Criterio 5: `Las cifras se calculan con las secciones de get_summary_issues sin búsquedas nuevas a Jira: con la caché caliente, abrir /dashboard no hace ninguna búsqueda.`
- Criterio 6: `Para un mismo rango y si todos los asignados son personas activas del catálogo, la suma de Tickets resueltos es igual a «Tickets resueltos» de /stats, la de Historias resueltas a «Historias finalizadas» y la de Tickets abiertos a «Tickets pendientes»; los desestimados no cuentan en ninguna columna.`
- Criterio 7: `Las filas son solo las personas activas del catálogo con cuenta de Jira (con su nombre del catálogo; sin filas para personas de fuera del catálogo ni inactivas, ni sus tickets en «Sin asignar»), siguen el orden de person_order_key, omiten a quien tiene todo en 0, incluyen «Sin asignar» si tiene datos y terminan en una fila Total con th scope="row" que suma las filas.`
- Criterio 8: `Sin JIRA_JQL_HISTORY las columnas de historias muestran «—» y STORIES_NOT_CONFIGURED_TEXT; si una sección falla solo sus columnas muestran «—» con forms.alert("danger"); sin Jira se muestra JIRA_NOT_CONFIGURED_TEXT.`
- Criterio 9: `La plantilla usa tables.table, no cuenta ni suma, está en MIGRATED_TEMPLATES y pasa test_template_classes; static/app.css está recompilado y test_build_css pasa.`
- Criterio 10: `Pruebas en TDD (commit rojo y luego verde) con cobertura mayor o igual a 80 % del diff; ruff, ruff format --check y mypy src pasan; README.md y AGENTS.md documentan la página nueva.`

## Corrección (dashboard-por-persona-c1)
- Criterios 6 y 7 acotados: el Dashboard solo muestra personas activas del catálogo y «Sin asignar»; el Total suma las filas visibles.

## Qué se hizo
- `test(dashboard-por-persona-E1): 🔴 dashboard por persona: actividad, vista, ruta y menú`
- `feat(dashboard-por-persona-E1): 🟢 página Dashboard con la tabla por persona`
- `chore(dashboard-por-persona-E1): versión 0.2.0`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `pyproject.toml`
- cambiado: `src/radar_equipo/app.py`
- cambiado: `src/radar_equipo/jira/team_summary.py`
- cambiado: `src/radar_equipo/web/dashboard_view.py`
- cambiado: `src/radar_equipo/web/navigation.py`
- cambiado: `src/radar_equipo/web/routes_dashboard.py`
- cambiado: `src/radar_equipo/web/routes_stats.py`
- cambiado: `src/radar_equipo/web/static/app.css`
- cambiado: `src/radar_equipo/web/stats_jira_view.py`
- cambiado: `src/radar_equipo/web/templates/components/icons.html`
- cambiado: `src/radar_equipo/web/templates/dashboard.html`
- cambiado: `src/radar_equipo/web/ui_messages.py`
- cambiado: `tests/unit/test_dashboard_view.py`
- cambiado: `tests/unit/test_navigation.py`
- cambiado: `tests/unit/test_person_activity.py`
- cambiado: `tests/web/test_components_web.py`
- cambiado: `tests/web/test_dashboard_web.py`
- cambiado: `tests/web/test_layout_web.py`
- cambiado: `tests/web/test_template_classes.py`

## Cómo verificarlo
- `uv run python tools/build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `uv run mypy tools`

## Observaciones menores
- `reviewer`: `` `ALERT_INFO` se declara en `dashboard_view.py:14`, mientras que `ALERT_DANGER` y `ALERT_WARNING` viven en `stats_jira_view.py:46-47`. Convendría tener las constantes de tipo de alerta en un solo lugar, según `R-07`. No hay duplicado real hoy. ``
- `reviewer`: ``En `AGENTS.md` (bloque Dashboard), la frase «`alerts` con `figure_text` y `section_alerts`» mezcla las dos cosas: `figure_text` formatea las cifras, no las alertas.``
- `reviewer`: ``Una persona del catálogo que se llamara literalmente «Sin asignar» se juntaría con la fila de sin asignar (`team_summary.py:183`). Es un caso teórico y hereda la regla de `_person_name`.``
- `test-reviewer`: ``En `tests/web/test_dashboard_web.py`, la prueba de la plantilla usa `assert "c-stats-total-row" in response.text` y `'<th scope="row"'`. Son comprobaciones por subcadena, más débiles que las aserciones de contenido de las filas que la acompañan (`rows == [...]`). - Ejercicio mental de mutación, con resultado esperado: - Cambiar `resolved=False` por `True` en `tickets_open`: falla la prueba de abiertos y resueltos de una misma fila. - Quitar el filtro de desestimados: falla `test_dismissed_issues_count_nowhere…`. - Invertir el orden de `person_order_key`: falla `test_rows_follow_the_person_order_key…`. - Cambiar `_resolved_in_period` por el día previo en Santiago: falla la prueba del día anterior.``

## Pruebas existentes modificadas o borradas
- `tests/unit/test_navigation.py`
- `tests/web/test_components_web.py`
- `tests/web/test_layout_web.py`
- `tests/web/test_template_classes.py`

## Costo
- Gasto: 4.61 USD de 20.00 USD
- Tiempo: 771 s
- Agentes: 5