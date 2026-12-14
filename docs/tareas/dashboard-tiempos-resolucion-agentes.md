# dashboard-tiempos-resolucion-agentes

- Resultado: aceptada
- Rama: `feature/dashboard-tiempos-resolucion-agentes`
- Camino: `completo`
- SHA base: `24c44c68dc9ce01f4422886c21120fac9ffda710`
- HEAD: `d30f05f795af04e5bd39a30ba78137f010036f8d`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `Dashboard: tiempos de resolución de tickets resueltos por agentes contra los resueltos por personas`
- Descripción: `El usuario quiere medir si los agentes resuelven los tickets más rápido que las personas. Agregar al Dashboard (/dashboard, routes_dashboard.py, dashboard_view.py, dashboard.html) una sección nueva bajo la tabla «Por persona», con los mismos filtros Desde y Hasta, que compare el tiempo de resolución (JiraIssue.resolved menos JiraIssue.created) de dos grupos de tickets: (1) «Resueltos por agentes»: tickets con la etiqueta de Settings.jira_agent_label (JIRA_AGENT_LABEL; el usuario la configurará con el valor llt_ai_resolved, que no se escribe fijo en el código), comparada con jira.incidents.has_label; (2) «Resueltos por personas»: el resto. La base de ambos grupos es la misma de «Tickets resueltos» de Estadísticas: sección tickets_resolved de IncidentService.get_summary_issues (misma caché, sin búsquedas nuevas a Jira), resueltos dentro del rango en hora de Santiago y sin desestimados, reutilizando las reglas y ayudantes de jira/team_summary.py (_resolved_in_period, _is_dismissed, _label…[recortado 1318]`
- Criterio 1: `Con JIRA_AGENT_LABEL definida y Jira configurado, /dashboard muestra bajo «Por persona» una sección con dos grupos, «Resueltos por agentes» y «Resueltos por personas», cada uno con cantidad de tickets, mediana y promedio del tiempo entre created y resolved.`
- Criterio 2: `La base es la de «Tickets resueltos» de /stats para el mismo rango: la suma de las cantidades de los dos grupos es igual a esa cifra (sin desestimados, resueltos en el rango en hora de Santiago) y la cantidad de «Resueltos por agentes» es igual a «Tickets resueltos por agentes».`
- Criterio 3: `Un ticket pertenece a «Resueltos por agentes» solo si trae la etiqueta de JIRA_AGENT_LABEL según has_label (sin distinguir mayúsculas, igualdad exacta, nunca subcadena); la etiqueta no está escrita fija en el código.`
- Criterio 4: `Mediana y promedio se calculan con una función pura probada con casos concretos (cantidad par e impar, un solo ticket, grupo vacío, ticket sin created o sin resolved, resolved anterior a created excluido) y la vista los formatea en español legible (días, horas, minutos); la plantilla no calcula.`
- Criterio 5: `Un grupo vacío muestra 0 y «—»; sin JIRA_AGENT_LABEL o sin Jira la sección no se dibuja; si tickets_resolved falla, la sección muestra «—» y forms.alert("danger").`
- Criterio 6: `No se agregan búsquedas a Jira: con la caché caliente, abrir /dashboard no hace ninguna búsqueda; cambiar Desde/Hasta actualiza también la sección por HTMX.`
- Criterio 7: `Sin colores fijos ni clases nuevas no permitidas: dashboard.html sigue en MIGRATED_TEMPLATES y pasa test_template_classes; static/app.css recompilado y test_build_css pasa.`
- Criterio 8: `Pruebas en TDD (commit rojo y luego verde) con cobertura mayor o igual a 80 % del diff; ruff check, ruff format --check y mypy src pasan; README.md y AGENTS.md describen la sección; si cambia la versión en pyproject.toml, uv.lock queda con la misma versión.`

## Qué se hizo
- `test(dashboard-tiempos-resolucion-agentes-E1): 🔴 tiempos de resolución de agentes y personas en el Dashboard`
- `feat(dashboard-tiempos-resolucion-agentes-E1): 🟢 tabla de tiempos de resolución de agentes contra personas en el Dashboard`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `src/radar_equipo/jira/team_summary.py`
- cambiado: `src/radar_equipo/web/dashboard_view.py`
- cambiado: `src/radar_equipo/web/routes_dashboard.py`
- cambiado: `src/radar_equipo/web/static/app.css`
- cambiado: `src/radar_equipo/web/stats_jira_view.py`
- cambiado: `src/radar_equipo/web/templates/dashboard.html`
- cambiado: `src/radar_equipo/web/ui_messages.py`
- cambiado: `tests/unit/test_dashboard_view.py`
- cambiado: `tests/unit/test_team_summary.py`
- cambiado: `tests/web/test_dashboard_web.py`

## Cómo verificarlo
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `uv run mypy tools`
- `uv run python tools/build_css.py && git diff --exit-code src/radar_equipo/web/static/app.css (tras commitear el compilado)`
- `uv run python -m pytest tests/web/test_template_classes.py tests/unit/test_build_css.py tests/web/test_app_css.py`

## Observaciones menores
- `reviewer`: ``**Pruebas existentes modificadas: ninguna se debilitó.** - `tests/unit/test_team_summary.py` solo agrega el parámetro opcional `created=None` al constructor `issue(...)`; el valor por defecto no cambia. - `tests/unit/test_dashboard_view.py` solo amplía un import. - `tests/web/test_dashboard_web.py` solo agrega pruebas.``
- `reviewer`: `**Un ticket sin fechas utilizables no se cuenta en su grupo.** Por eso la suma de los dos grupos podría quedar por debajo de «Tickets resueltos». Es el riesgo que el plan aceptó, y la documentación lo dice («los tickets sin fechas utilizables no entran»).`
- `reviewer`: ``**La alerta `danger` de la sección repite la de la lista general** cuando falla `tickets_resolved`. Es otro riesgo que el plan aceptó.``
- `reviewer`: ``**Fuera del alcance de la etapa:** en la base, `uv.lock` declara `radar-equipo` 0.2.0 y `pyproject.toml` 0.3.0, por eso `uv run` reescribe el lock. Conviene alinearlos en otra etapa.``
- `reviewer`: ``**Se puede derivar `MINUTES_PER_DAY`.** Hoy es el número `1440` (`dashboard_view.py:26`); podría calcularse como horas del día por `MINUTES_PER_HOUR`. Es solo legibilidad.``
- `test-reviewer`: ``Mutación mental: cambiar `resolved < created` por `<=` en `_resolution_duration` no hace fallar ninguna prueba. Falta un caso con duración exactamente 0. — `src/radar_equipo/jira/team_summary.py`, `_resolution_duration`.``
- `test-reviewer`: ``En `test_resolution_times_split_agents_and_people_with_median_and_mean`, el grupo de personas tiene mediana igual a promedio (2 h, 2 h). Solo el grupo de agentes distingue mediana de promedio; si se cambiara `median` por `mean` en `people`, nada fallaría. — `tests/unit/test_team_summary.py`.``
- `test-reviewer`: `` `duration_text` redondea a minutos, pero solo se prueba el caso de 30 s (que da "0 min"). Faltan casos de 59 s, 90 s y el cambio de unidad al redondear, como 59 min 40 s, que pasa a "1 h". — `tests/unit/test_dashboard_view.py`. ``
- `test-reviewer`: ``Las pruebas web comprueban cantidades, pero no las celdas de mediana ni de promedio con tiempos reales. Esa parte queda cubierta solo por las pruebas unitarias. — `tests/web/test_dashboard_web.py`.``

## Corrección: tipos de ticket
- La tabla «Tiempos de resolución» reparte los tickets en «Bloqueo de documentos» (`LLT_Bloqueo_Documentos`), «Bloqueo de mail» (`LLT_Bloqueo_Mail`) y «Otros», con las filas «Resueltos por agentes» y «Resueltos por personas» en cada tipo (columna nueva «Tipo»).
- Un ticket con las dos etiquetas de bloqueo cuenta solo en documentos; las etiquetas son constantes de `jira/team_summary.py`, sin variables de entorno.

## Problemas del cierre
- `No se subió la versión: uv.lock: trae la versión '0.2.0' y el manifiesto la '0.3.0'`

## Pruebas existentes modificadas o borradas
- `tests/unit/test_dashboard_view.py`
- `tests/unit/test_team_summary.py`
- `tests/web/test_dashboard_web.py`

## Costo
- Gasto: 3.70 USD de 20.00 USD
- Tiempo: 493 s
- Agentes: 5