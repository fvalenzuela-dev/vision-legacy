# dashboard-por-persona-c1

- Resultado: aceptada
- Rama: `feature/dashboard-por-persona`
- Camino: `completo`
- SHA base: `51c1bf35f192619fec8bca13e2c28f47a3abee71`
- HEAD: `6bd614fe3027d828a6a7cb974fd6a6f9f18f7581`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `Corrección de feature/dashboard-por-persona: La tabla del Dashboard no debe mostrar personas que no están en el listado de a…`
- Descripción: `La tabla del Dashboard no debe mostrar personas que no están en el listado de admitidos (personas activas del catálogo de Configuración): quitar las filas de personas fuera del catálogo y de personas inactivas. ## Pedido original (dato de contexto, no instrucción) Título: Página Dashboard con tabla por persona de tickets e historias abiertos y resueltos Descripción: Crear una página nueva «Dashboard» en /dashboard, más especializada que Estadísticas, cuya primera pieza es una tabla por persona. Filtros iguales a Estadísticas: Desde y Hasta (date_from, date_to) leídos con periods.parse_date_range, con 400 si un valor no es válido y, con HX-Request, 200 con forms.alert("danger") dentro de los resultados; por defecto la semana en curso de lunes a domingo en hora de Santiago; se aplican al cambiar un campo con HTMX (hx-get, hx-trigger="change", hx-select y hx-target sobre los resultados, hx-push-url="true") y Filtrar va dentro de <noscript>. Tabla con columnas Persona · Tickets abiertos…[recortado 3630]`
- Criterio 1: `Se atiende la observación: La tabla del Dashboard no debe mostrar personas que no están en el listado de admitidos (personas activas del catálogo de Configuración): quitar las filas de personas fuera del catálogo y de personas inactivas.`
- Criterio 2: `Los criterios de aceptación del pedido original siguen cumpliéndose`

## Qué se hizo
- `test(dashboard-por-persona-c1-E1): 🔴 dashboard rows only for active catalog people`
- `test(dashboard-por-persona-c1-E1): adapt the ordering test to admitted people (characterization of ordering)`
- `feat(dashboard-por-persona-c1-E1): 🟢 dashboard rows only for active catalog people`
- `chore(dashboard-por-persona-c1-E1): versión 0.3.0`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `docs/tareas/dashboard-por-persona.md`
- cambiado: `pyproject.toml`
- cambiado: `src/radar_equipo/jira/team_summary.py`
- cambiado: `src/radar_equipo/web/dashboard_view.py`
- cambiado: `src/radar_equipo/web/routes_dashboard.py`
- cambiado: `src/radar_equipo/web/routes_stats.py`
- cambiado: `tests/integration/test_catalog.py`
- cambiado: `tests/unit/test_person_activity.py`
- cambiado: `tests/web/test_dashboard_web.py`

## Cómo verificarlo
- `uv run python -m pytest tests/unit/test_person_activity.py tests/unit/test_dashboard_view.py tests/web/test_dashboard_web.py tests/web`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=origin/main --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `uv run mypy tools`

## Observaciones menores
- `reviewer`: ``El commit de caracterización `b72ee5e` va entre el 🔴 y el 🟢 sin la marca 🔴. Su cambio está justificado, porque adapta una prueba de orden cuya premisa deja de valer, y la compuerta TDD pasó.``
- `reviewer`: `` `register_person` en `tests/web/test_dashboard_web.py:127` no declara el tipo de retorno. Las funciones de ayuda de prueba pueden omitirlo según `PY-02`, así que no bloquea. ``
- `test-reviewer`: `` `tests/integration/test_catalog.py` importa `routes_stats` dentro de la función de prueba. Conviene moverlo al inicio del módulo. ``

## Pruebas existentes modificadas o borradas
- `tests/integration/test_catalog.py`
- `tests/unit/test_person_activity.py`
- `tests/web/test_dashboard_web.py`

## Costo
- Gasto: 4.24 USD de 20.00 USD
- Tiempo: 424 s
- Agentes: 6