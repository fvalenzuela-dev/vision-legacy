# filtro-periodo-registros — Filtro de período en Registros

**Rama sugerida:** `feature/records-cards` (ya existe, con el PR #8 abierto; el plan se implementa en ella)
**Fecha:** 2026-11-22
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?

En **Registros** (`/records`) cambiamos los dos campos de fecha "Desde" y "Hasta" por un solo selector **Período** con cuatro opciones: "Semana actual", "Mes actual", "Año actual" y "Todos". Así se filtra con un clic, sin escribir fechas. Por defecto queda "Todos", así que quien entra sin elegir nada ve lo mismo que hoy. El período elegido se mantiene al paginar y al exportar el CSV.

## Lo que sabemos hoy

- **Filtros del listado** (`web/routes_records.py`): `RecordFilters` (`:324-343`) guarda `date_from`, `date_to`, `kind`, `person_id` y `page`; `query_string` (`:334-343`) arma la URL omitiendo los valores `None`. `get_filters` (`:380-401`) parsea la query y responde `400` con `INVALID_FILTER_MESSAGE` ante cualquier `ValueError`.
- **Consulta:** `_list_page` (`:452-461`) pasa `date_from`/`date_to` a `records.list_records` (`domain/records.py:232-272`), que ya filtra por rango inclusivo. **El dominio de registros y la consulta no cambian.**
- **Paginación y CSV:** `show_records` (`:474-498`) arma `previous_query`, `next_query` y `export_query` con `filters.query_string(...)`. `export_records` (`:501-510`) nombra el archivo con `CSV_FILENAME` (`registros_{date_from}_{date_to}.csv`) y, sin fechas, usa `CSV_OPEN_START` (`inicio`) y `CSV_OPEN_END` (`fin`) (`ui_messages.py:105-107`).
- **`optional_date` (`routes_records.py:374-377`) también lo usa Estadísticas** (`routes_stats.py:35, 122-123`): **no se borra**.
- **Plantilla:** `records_list.html:14-25` tiene el formulario con `hx-get`, `hx-trigger="change"` y `hx-push-url="true"`; los campos de fecha están en `:17-18`. Tipo y Persona ya usan `forms.field(..., control="select")` con la opción "Todos" (`ui.ALL_OPTION`).
- **Textos:** `DATE_FROM_LABEL` y `DATE_TO_LABEL` (`ui_messages.py:80-81`) los usa también `stats.html:12-13`: **se quedan**.
- **Hoy y la semana:** `records.santiago_today(clock)` (`domain/records.py:95-98`) da el día en Santiago desde un reloj UTC sin zona. La semana ISO por su lunes vive hoy como `_monday` privado en `domain/stats.py:203-205`. `domain/periods.py` tiene `MAX_RANGE_DAYS` y `validate_period`, y solo importa `messages`.
- **Precedentes de valores cerrados:** `PeopleStatus` (`domain/catalog.py:19-24`) y `JiraFilter` (`jira/jql.py:38-47`, que ya usa `current_month` y `current_year`).
- **Reloj en las pruebas web:** `deps.get_clock` se sobrescribe con `fixed_clock(...)` (`tests/web/test_records_list_web.py:72-74`). `NOW` vale `2026-03-01 12:00` UTC (`:30`), que en Santiago es **domingo 1 de marzo de 2026**: sirve de borde de semana y de mes.
- **Pruebas que nombran las fechas del filtro:** `tests/web/test_records_list_web.py:69` (`FILTER_CONTROL_NAMES`), `:155-165` (`test_list_filters_by_dates`), `:236-252` (blancos), `:274-288` (inválidos), `:588-621` (CSV con fechas) y `:644-650` (CSV sin fechas). `tests/web/test_records_cards_web.py` filtra con `kind=meeting` y no nombra fechas.
- **Ningún enlace interno lleva `date_from`/`date_to` a `/records`** (Estadísticas e Incidencias no enlazan al listado con fechas).
- **Lenguaje:** Python (skill `lang-python`). Comandos comunes:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src` y `uv run mypy tools`

### Decisiones de diseño que fija este plan

1. **Valores cerrados.** `RecordPeriod(StrEnum)` en `domain/periods.py` con `CURRENT_WEEK = "current_week"`, `CURRENT_MONTH = "current_month"`, `CURRENT_YEAR = "current_year"` y `ALL = "all"`. Los nombres siguen a `JiraFilter`. El parámetro de la URL se llama `period`.
2. **Cálculo puro en el dominio.** `period_bounds(period: RecordPeriod, today: dt.date) -> tuple[dt.date, dt.date] | None` en `domain/periods.py`: `None` para `ALL`; para los demás, el primer y el último día, ambos incluidos. Recibe el día ya calculado, así que se prueba sin reloj. El reloj inyectable es el de siempre: el router lo recibe con `ClockDep` y le pasa `records.santiago_today(clock)`; las pruebas web lo fijan con `deps.get_clock`. El router no suma ni resta fechas.
3. **Semana ISO compartida.** Agregamos `week_start(day)` en `domain/periods.py` (lunes de la semana ISO) y `domain/stats.py` la importa en vez de su `_monday` privado (R-10). El domingo es `week_start(day) + 6 días`.
4. **Mes y año.** Mes: del día 1 al último día del mes (con `calendar.monthrange`, que resuelve los bisiestos). Año: del 1 de enero al 31 de diciembre.
5. **`RecordFilters` guarda el período y los extremos.** Gana `period: RecordPeriod = RecordPeriod.ALL` y mantiene `date_from`/`date_to`, ahora **derivados** de `period_bounds` en `get_filters`. Así `_list_page` y el nombre del CSV no cambian. `query_string` escribe `period` (no las fechas) y lo **omite si es `ALL`**: sin filtro, la URL y el enlace del CSV quedan iguales que hoy.
6. **Validación.** `period` vacío cuenta como `ALL` (igual que `kind` vacío). Cualquier otro texto que no sea un valor de `RecordPeriod` (`week`, `CURRENT_WEEK`, `last_year`…) responde `400` con `INVALID_FILTER_MESSAGE`, por el mismo `except ValueError` de `get_filters`.
7. **`date_from` y `date_to` en la URL: se ignoran.** `get_filters` deja de declararlos y FastAPI descarta los parámetros desconocidos, así que `/records?date_from=…` y `/records/export.csv?date_from=…` responden `200` como si no estuvieran (período "Todos"). **Por qué:** es el mismo criterio que se usó con `issue_key` (plan `quitar-issues-registros`, decisión 3); ningún enlace interno los usa; aceptarlos obligaría a mantener dos modelos de filtro y a decidir qué gana si llegan junto con `period`; rechazarlos con `400` rompería marcadores viejos con una página de error. El costo: un marcador viejo con fechas muestra todo sin aviso (ver Riesgos).
8. **Nombre del CSV.** Se mantiene `CSV_FILENAME = "registros_{date_from}_{date_to}.csv"` con las fechas reales del período, calculadas al descargar: semana `registros_2026-02-23_2026-03-01.csv`, mes `registros_2026-03-01_2026-03-31.csv`, año `registros_2026-01-01_2026-12-31.csv`, y "Todos" sigue siendo `registros_inicio_fin.csv`. **Por qué:** el archivo dice qué fechas cubre aunque se abra otro día, y `README.md` (`registros_<desde>_<hasta>.csv`) sigue siendo cierto. No hace falta tocar `export_records`.
9. **Control: `forms.field(..., control="select")`, no `forms.segmented`.** **Por qué:** Tipo y Persona ya son selects en la misma fila `toolbar`, con la misma altura (2.4rem) y el mismo patrón de "Todos"; un select de cuatro opciones no ensancha la fila en móvil; dispara `change` igual que hoy y no necesita CSS nuevo. `segmented` está pensado para el formulario de alta (fieldset con `legend` y `required`) y con cuatro opciones ocuparía casi toda la fila de filtros. Las opciones van en el orden del pedido: Semana actual, Mes actual, Año actual, Todos; "Todos" queda marcado por defecto.
10. **Textos.** En `ui_messages.py`: `PERIOD_FILTER_LABEL = "Período"` y `RECORD_PERIOD_LABELS`, un mapa ordenado `RecordPeriod → texto` ("Semana actual", "Mes actual", "Año actual", "Todos"). La plantilla arma las opciones con `RECORD_PERIOD_LABELS.items()`; no compara ni calcula fechas.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por tamaño: junto con la etapa 2 suman 11 archivos distintos, más que el tope de 8. |
| 2 | 2 | Va sola: es el cambio visible de la pantalla y usa el dominio de la etapa 1 ya aprobado. |

## Etapas

### Etapa 1 — Períodos de calendario en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos a `domain/periods.py` el enum `RecordPeriod`, `week_start(day)` y `period_bounds(period, today)` (decisiones 1 a 4). `domain/stats.py` deja su `_monday` privado y usa `week_start`. Nadie más lo usa todavía, así que la app no cambia.

**Archivos que se tocan:**
- `src/radar_equipo/domain/periods.py` — `RecordPeriod`, `week_start`, `period_bounds`, con docstrings Google. El docstring del módulo pasa a mencionar también los períodos de calendario.
- `src/radar_equipo/domain/stats.py` — `_weekly` usa `week_start`; se borra `_monday`.
- `tests/unit/test_periods.py` — pruebas nuevas.
- `AGENTS.md` — sección "Dominio".

**Documentación (R-09):**
- `AGENTS.md` → "Dominio": en la viñeta de semanas ISO, decir que el lunes sale de `periods.week_start` (la usa `stats`); en la viñeta de "Un período (`domain/periods.py`)…", agregar `RecordPeriod` (valores cerrados) y `period_bounds(period, today)` (`None` para `all`, extremos incluidos, sin reloj: recibe el día de Santiago).
- `README.md`: sin cambios de documentación — todavía no hay nada visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`pytest`). La refactorización de `stats` la cubren las pruebas que ya existen en `tests/integration/test_stats.py` (semanas en 0 incluidas); no se agregan.
- Crítica: no (es un filtro de pantalla; no toca dinero, autorización ni las cifras de hora-persona).
- Casos de prueba (se escriben primero, en `tests/unit/test_periods.py`, llamando `periods.<función>` para que cada prueba falle por separado):
  - `RecordPeriod` tiene exactamente los valores `current_week`, `current_month`, `current_year` y `all`; `RecordPeriod("week")` lanza `ValueError`.
  - `week_start(2026-11-16)` (lunes) → `2026-11-16`; `week_start(2026-11-22)` (domingo) → `2026-11-16`; `week_start(2026-11-19)` (jueves) → `2026-11-16`.
  - `period_bounds(CURRENT_WEEK, 2026-11-16)` (lunes) → `(2026-11-16, 2026-11-22)`.
  - `period_bounds(CURRENT_WEEK, 2026-11-22)` (domingo) → `(2026-11-16, 2026-11-22)`.
  - `period_bounds(CURRENT_WEEK, 2026-12-31)` (jueves) → `(2026-12-28, 2027-01-03)`: la semana cruza el año.
  - `period_bounds(CURRENT_WEEK, 2027-01-01)` (viernes) → `(2026-12-28, 2027-01-03)`.
  - `period_bounds(CURRENT_MONTH, 2026-11-01)` → `(2026-11-01, 2026-11-30)`; con `2026-11-30` → el mismo rango.
  - `period_bounds(CURRENT_MONTH, 2026-12-31)` → `(2026-12-01, 2026-12-31)`; con `2027-01-01` → `(2027-01-01, 2027-01-31)`.
  - Febrero: `period_bounds(CURRENT_MONTH, 2026-02-10)` → `(2026-02-01, 2026-02-28)`; `period_bounds(CURRENT_MONTH, 2028-02-29)` (bisiesto) → `(2028-02-01, 2028-02-29)`.
  - `period_bounds(CURRENT_YEAR, 2026-12-31)` → `(2026-01-01, 2026-12-31)`; con `2027-01-01` → `(2027-01-01, 2027-12-31)`; con `2028-02-29` → `(2028-01-01, 2028-12-31)`.
  - `period_bounds(ALL, <cualquier día>)` → `None`.
  - Ningún rango calculado viola `validate_period` (el año bisiesto, 366 días, queda bajo `MAX_RANGE_DAYS`): se comprueba llamando `validate_period` sobre los extremos de `CURRENT_YEAR` en 2028.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_periods.py tests/integration/test_stats.py`
- Suite completa con cobertura y `diff-cover` contra el SHA base de la tanda.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- `grep -n "_monday" src/radar_equipo/domain/stats.py` no devuelve nada.

**Lista para aprobar cuando:**
- `RecordPeriod` es un `StrEnum` con solo los cuatro valores de la decisión 1.
- `period_bounds` devuelve los extremos esperados en todos los casos de arriba (lunes, domingo, 31 de diciembre, 1 de enero, febrero normal y bisiesto) y `None` para `ALL`.
- `period_bounds` y `week_start` reciben un `dt.date` y no leen el reloj ni la zona horaria.
- `domain/stats.py` usa `periods.week_start` y no queda una segunda forma de calcular el lunes; las pruebas de `tests/integration/test_stats.py` siguen verdes sin cambios.
- Commits `test(filtro-periodo-registros-E1): 🔴 …` y luego `feat(filtro-periodo-registros-E1): 🟢 …` (el cambio de `stats` puede ir en el 🟢 o en un `refactor(...-E1): 🔵`).
- Suite, `ruff` y `mypy --strict` en verde; cobertura del diff ≥ 80 %.
- Documentación al día: `AGENTS.md` ("Dominio") describe `RecordPeriod`, `period_bounds` y `week_start`; `README.md` sin cambios de documentación — nada visible todavía.

### Etapa 2 — Selector de período en Registros
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapa 1 (usa `RecordPeriod` y `period_bounds`).

**Qué vamos a hacer:** cambiamos los campos "Desde" y "Hasta" del filtro por el select "Período" (decisiones 5 a 10). `get_filters` lee `period`, calcula los extremos con `period_bounds(period, records.santiago_today(clock))` y los guarda en `RecordFilters`. La paginación y el enlace del CSV llevan `period`. `date_from`/`date_to` dejan de leerse de la URL. Recompilamos `static/app.css` porque cambia una plantilla.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_records.py` — `RecordFilters.period`; `query_string` escribe `period` (omitido si es `ALL`) en vez de las fechas; `get_filters` recibe `period` y `ClockDep` y deja de recibir `date_from`/`date_to`. `optional_date` se queda (la usa Estadísticas). `_list_page` y `export_records` no cambian.
- `src/radar_equipo/web/ui_messages.py` — `PERIOD_FILTER_LABEL` y `RECORD_PERIOD_LABELS` (importa `RecordPeriod` de `domain.periods`). `DATE_FROM_LABEL` y `DATE_TO_LABEL` se quedan (los usa `stats.html`).
- `src/radar_equipo/web/templates/records_list.html` — los dos `forms.field(... type="date")` se reemplazan por `forms.field(ui.PERIOD_FILTER_LABEL, "period", value=filters.period, control="select", options=ui.RECORD_PERIOD_LABELS.items())`, antes de Tipo.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py` (cambia el sello `inputs`).
- `tests/web/test_records_list_web.py` — pruebas nuevas y las que hoy nombran `date_from`/`date_to` pasan a `period`.
- `README.md` — sección de Registros.
- `AGENTS.md` — sección "Interfaz".

**Documentación (R-09):**
- `README.md` → párrafo de **Registros** (`:80-86`): "se filtra … por período (Semana actual, Mes actual, Año actual o Todos, por defecto Todos), tipo y persona"; y que el CSV se llama `registros_<desde>_<hasta>.csv` con las fechas del período, o `registros_inicio_fin.csv` con "Todos".
- `AGENTS.md` → "Interfaz", en la viñeta del listado de Registros (`records_list.html`): el filtro de período es un `forms.field(control="select")` con `period` (`RecordPeriod`, por defecto `all`, otro valor `400`), los extremos salen de `period_bounds` con el día de `santiago_today(clock)`, `query_string` omite `all`, y `date_from`/`date_to` en la URL se ignoran.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient` sobre `/records` y `/records/export.csv`, con base SQLite temporal y reloj fijo por `deps.get_clock`) y de componente (HTML del formulario con `parse_elements`). La consulta a la base no cambia, pero las pruebas web la ejercen contra SQLite, el mismo motor de producción.
- Crítica: no.
- Casos de prueba (se escriben primero; reloj en `NOW` = domingo 2026-03-01 en Santiago, salvo que se diga otro):
  - **Formulario:** `FILTER_CONTROL_NAMES` pasa a `["period", "kind", "person_id"]`; el formulario de filtros no tiene ningún `input type="date"`; el select `period` tiene, en este orden, las opciones `current_week`/"Semana actual", `current_month`/"Mes actual", `current_year`/"Año actual" y `all`/"Todos"; sin `period`, la opción marcada es `all`; con `period=current_month`, la marcada es `current_month`. Los atributos HTMX del formulario no cambian (`FILTER_FORM_ATTRIBUTES`).
  - **Sin filtro (por defecto):** `GET /records` muestra registros de 2025 y de 2026 a la vez (se comporta como hoy).
  - **Semana actual:** con registros el lunes 2026-02-23, el domingo 2026-03-01, el domingo 2026-02-22 y el lunes 2026-03-02, `period=current_week` muestra solo los dos primeros.
  - **Mes actual:** con registros 2026-03-01, 2026-03-31, 2026-02-28 y 2026-04-01, `period=current_month` muestra solo los de marzo.
  - **Año actual:** con registros 2026-01-01, 2026-12-31, 2025-12-31 y 2027-01-01, `period=current_year` muestra solo los de 2026.
  - **Zona horaria:** con el reloj en `2026-01-01 02:00` UTC (todavía 31 de diciembre de 2025 en Santiago), `period=current_year` muestra un registro del 2025-12-31 y no uno del 2026-01-01.
  - **Combinado:** `period=current_month&kind=emergency` muestra solo las emergencias de marzo.
  - **`all` y vacío:** `period=all` y `period=` responden `200` con lo mismo que sin filtro (la prueba de blancos pasa a enviar `period=""` en vez de las fechas).
  - **Inválidos → 400:** `period=week`, `period=CURRENT_WEEK`, `period=last_year`.
  - **Fechas heredadas se ignoran:** `GET /records?date_from=2026-03-01&date_to=2026-03-31` responde `200` y muestra también un registro de 2025; `date_from=not-a-date` responde `200` (antes `400`; se saca de la lista de inválidos).
  - **Paginación:** con 51 registros en marzo y `period=current_month`, el enlace "Siguiente" lleva `period=current_month` y `page=2`, y la página 2 lleva "Anterior" con `period=current_month` y `page=1`; sin período, los enlaces no llevan `period`.
  - **HTMX:** `GET /records?period=current_week` con `HX-Request` devuelve solo el parcial, filtrado, y su enlace del CSV lleva `period=current_week`.
  - **Enlace del CSV sin filtro:** su `href` es exactamente `/records/export.csv` (sin `?`).
  - **CSV:** `period=current_week` → `filename="registros_2026-02-23_2026-03-01.csv"` y solo filas de esa semana; `period=current_month&kind=emergency` → `registros_2026-03-01_2026-03-31.csv` (reemplaza la prueba de `:588-621`); `period=current_year` → `registros_2026-01-01_2026-12-31.csv`; sin período y con `period=all` → `registros_inicio_fin.csv`; `period=week` → `400`; `date_from=2026-03-01` sin período → `registros_inicio_fin.csv` con todas las filas.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_records_list_web.py tests/web/test_records_cards_web.py tests/web/test_template_classes.py tests/unit/test_build_css.py`
- Suite completa con cobertura y `diff-cover` contra el SHA base de la tanda.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`.
- `uv run python tools/build_css.py` y confirmar que `git status` no deja cambios sin commitear en `static/app.css`.
- A mano (opcional): `uv run radar-equipo`, abrir `/records`, elegir "Mes actual" y ver que la tabla cambia sin recargar, que la URL queda con `?period=current_month` y que "Exportar CSV" descarga `registros_<1 del mes>_<último del mes>.csv`.

**Lista para aprobar cuando:**
- El formulario de Filtros muestra el select "Período" con las cuatro opciones en el orden pedido y ya no tiene "Desde" ni "Hasta"; "Todos" está marcado por defecto.
- Sin `period`, el listado, la paginación y el CSV se comportan exactamente como hoy sin fechas (mismos registros, URL sin `period`, archivo `registros_inicio_fin.csv`).
- Cada período filtra por los extremos de `period_bounds` con el día de Santiago del reloj inyectado; el router no hace aritmética de fechas.
- "Siguiente", "Anterior" y "Exportar CSV" conservan `period`, también en el parcial HTMX.
- El CSV de un período se llama con sus fechas reales (decisión 8).
- `period` fuera de `RecordPeriod` responde `400`; `date_from`/`date_to` se ignoran y responden `200`.
- Los textos nuevos están en `ui_messages.py` y la plantilla no compara ni calcula fechas; `test_template_classes.py` sigue verde (sin colores crudos ni `style=`).
- `static/app.css` está recompilado y `tests/unit/test_build_css.py` pasa.
- Estadísticas no cambia: `optional_date`, `DATE_FROM_LABEL` y `DATE_TO_LABEL` siguen en su lugar y sus pruebas siguen verdes.
- Commits `test(filtro-periodo-registros-E2): 🔴 …` y luego `feat(filtro-periodo-registros-E2): 🟢 …`.
- Suite, `ruff` y `mypy --strict` en verde; cobertura del diff ≥ 80 %.
- Documentación al día: `README.md` (Registros) describe el filtro de período y el nombre del CSV; `AGENTS.md` ("Interfaz") describe el select `period`, su validación, `query_string` sin `all` y que las fechas heredadas se ignoran.

## Riesgos y cosas a vigilar

- **Marcadores viejos con `date_from`/`date_to`** muestran todo sin aviso → es local y de un solo usuario, y ningún enlace interno los usa; queda documentado en `AGENTS.md`. Si molesta, se puede agregar un aviso después (fuera de alcance).
- **El período es relativo al día de la descarga.** Si alguien deja la página abierta de un domingo a un lunes y exporta "Semana actual", el CSV trae la semana nueva → el nombre del archivo dice las fechas reales, así que no engaña.
- **Zona horaria.** Calcular "hoy" en UTC correría el período cerca de medianoche → se usa siempre `santiago_today(clock)` y hay una prueba de borde de año en UTC.
- **Reemplazar `_monday` en `stats`** podría cambiar la serie semanal → es la misma fórmula y las pruebas de `tests/integration/test_stats.py` lo vigilan sin cambios.
- **Sello del CSS.** Olvidar recompilar rompe `test_build_css.py` → es un criterio de aprobación de la etapa 2.
- **Revisor trabajando en paralelo en `feature/records-cards`** → cada tanda parte del `HEAD` actualizado de la rama y anota su SHA base para `diff-cover`.

## Fuera de alcance

- Cambiar los filtros de Estadísticas o de Incidencias (siguen con sus fechas y `JiraFilter`).
- Períodos móviles ("últimos 7 días") o un rango libre de fechas en Registros.
- Avisar en pantalla cuando llegan `date_from`/`date_to` heredados.
- Cambiar `records.list_records`, el modelo o la base.
- Recordar el último período elegido (cookie o sesión).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Tanda 1 (E1) · base `7f49675` · E1: reviewer APROBADA (0.92, tras 1 rechazo por R-07), test-reviewer APROBADA (0.95) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_filtro-periodo-registros.md`.
- Tanda 2 (E2) · base `e4c894c` · E2: reviewer APROBADA (0.90), test-reviewer APROBADA (0.93) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_filtro-periodo-registros.md`.
