# estadisticas-sin-tablas-de-registros — Estadísticas sin las tablas de registros ni el filtro Persona

**Rama sugerida:** `feature/estadisticas-sin-tablas-de-registros`, creada desde `feature/estadisticas-tarjetas-historias` (PR #14) si esa rama aún no se fusionó; si el usuario prefiere seguir en la rama activa, el plan no cambia.
**Fecha:** 2026-11-22
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?
En Estadísticas, debajo de «Tarea no oficial» quedan cuatro tarjetas con tablas de registros que ya
no se usan: **Equipo por tipo**, **Por persona**, **Solicitantes principales** y **Serie semanal
(minutos-persona)**. Las quitamos, junto con todo lo que solo existía para ellas: sus botones
«Exportar CSV», la ruta `/stats/export.csv` y el filtro **Persona** (solo filtraba la tabla «Por
persona»). La pantalla queda con el filtro Período, «Exportar resumen (JSON)», el Resumen de Jira, el
Resumen de Historias, Historias finalizadas y en curso, Incidencias no planeadas (Warroom), Reunión y
Tarea no oficial. El JSON (`/stats/summary.json`) no cambia.

## Lo que sabemos hoy
- `src/radar_equipo/web/templates/stats.html:179-242` dibuja las cuatro tarjetas (`stats-team-heading`,
  `stats-members-heading`, `stats-requesters-heading`, `stats-weekly-heading`), cada una con su botón
  de la macro `export_button` (`stats.html:6-8`, solo la usan ellas). «Por persona» incluye
  `stats_member.html` (18 líneas, solo la usa esa tarjeta).
- El filtro Persona está en `stats.html:55-60`: el `select` `person_id` con `id="stats-person-filter"`,
  sus opciones salen de `report.members` y el formulario lleva `hx-select-oob="#stats-person-filter"`.
- `src/radar_equipo/web/routes_stats.py`:
  - `show_stats` (`:291-351`) recibe `person_id` y llama a `_pick_members` (`:137-161`), que responde
    `400` si no es entero (`INVALID_STATS_PERSON_ERROR`) y cae en «Todos» si no está en el período.
    `optional_int` se importa de `routes_records` solo para esto (`:21`); `routes_records` la sigue usando.
  - `_context` (`:256-288`) publica `members`, `selected_person_id`, `export_urls`, `kinds`,
    `format_decimal`, `format_percent`, `format_hours`, `format_share` y `kind_label`: hoy solo los usan
    las cuatro tarjetas y el filtro Persona.
  - `/stats/export.csv` (`export_stats`, `:354-376`) usa `StatsSection` (`:51-57`), `CsvTable`
    (`:60-64`), los armadores `_by_kind_table`, `_by_member_table`, `_requesters_table`, `_weekly_table`
    (`:177-245`), `SECTION_BUILDERS` (`:248-253`), `_export_urls` (`:164-169`), `format_decimal` y
    `_kind_label`. Las constantes `EXPORT_PATH`, `MINUTES_PER_HOUR` y `DECIMALS` solo sirven a esto.
  - `/stats/summary.json` (`export_summary`, `:379-407`) usa `_run_for_period`, `_summary_url` y
    `STATS_JIRA_FILTER`: se queda igual.
- `src/radar_equipo/web/csv_export.py` **se queda entero**: `routes_records.py` usa `Cell`, `to_csv` y
  `csv_download` para `/records/export.csv`. Solo se quita su import en `routes_stats.py`.
- Dominio (`src/radar_equipo/domain/stats.py`): `compute_stats`, `StatsReport`, `MemberStats`,
  `RequesterStats`, `WeekStats` y los internos `_members`, `_requesters`, `_weekly` **siguen en uso**:
  `PeriodSummary.stats` (`domain/summary.py:81`) es el `StatsReport` completo del JSON, y
  `stats_jira_view.build_kind_records` lee `report.team.by_kind`. No se borra nada del dominio.
  `period_totals`/`PeriodTotals` (`stats.py:80`, `:245`) ya estaban sin uso en `src/` antes de este
  trabajo: queda fuera de alcance (ver al final).
- `ui_messages.py:118-139`: textos que quedan huérfanos al terminar (solo los usan las tarjetas, el CSV
  o el filtro Persona): `INVALID_STATS_PERSON_ERROR`, `INVALID_SECTION_ERROR`, `TEAM_HEADING`,
  `MEMBERS_HEADING`, `REQUESTERS_HEADING`, `WEEKLY_HEADING`, `RECORDS_HEADING`,
  `PERSON_MINUTES_HEADING`, `PERSON_HOURS_HEADING`, `PERCENT_HEADING`, `WEEK_HEADING`,
  `DECIMAL_SEPARATOR`, `PERCENT_FORMAT`, `SHARE_FORMAT`, `KIND_MINUTES_HEADING` y `STATS_CSV_FILENAME`.
  **Se quedan** porque los usan otras pantallas o tablas: `KIND_LABELS`, `KIND_LEGEND`,
  `PERSON_FILTER_LABEL` (Registros y la tabla «Tickets resueltos por persona»), `STATE_HEADING`,
  `MINUTES_HEADING`, `ACTIVE_STATUS`, `INACTIVE_STATUS`, `REQUESTER_LABEL`, `TOTAL_HEADING`,
  `ALL_OPTION`, `EXPORT_CSV_LINK`, `NO_DATA_TEXT` e `INVALID_STATS_PERIOD_ERROR`.
- Pruebas que fijan lo que cambia: `tests/web/test_stats_web.py` (tablas, CSV y filtro Persona),
  `tests/web/test_stats_layout_web.py` (`SECTION_HEADINGS`, `record_sections`, orden de hijos de
  `#stats-results`, nombres del formulario), `tests/web/test_stats_team_summary_web.py` (`TEAM_ID` en
  dos pruebas de orden), `tests/web/test_stats_summary_web.py` (`STATS_FILTER_FIELDS`) y
  `tests/web/test_template_classes.py` (`stats_member.html` en `MIGRATED_TEMPLATES` y en la lista de
  tablas con macro).
- Cobertura de lo que sigue: `compute_stats` (equipo, personas, solicitantes, semanas) está cubierto
  por `tests/integration/test_stats.py` y el JSON por `tests/integration/test_summary.py` y
  `tests/web/test_stats_summary_web.py`; borrar las pruebas web de las tablas no deja sin cubrir el
  dominio.
- `tests/unit/test_build_css.py` falla si se toca una plantilla sin recompilar: cada etapa que cambia
  `stats.html` recompila `static/app.css` con `uv run python tools/build_css.py`.

### Decisiones tomadas
- **`person_id` en la URL se ignora** (`200`), igual que `jira_filter`: con cualquier valor (entero, no
  entero o vacío), con y sin HTMX. Así los enlaces guardados siguen abriendo la pantalla.
- **`/stats/export.csv` responde `404`** (ruta no registrada), con o sin parámetros.
- **Orden:** primero el filtro Persona (la tabla «Por persona» pasa a mostrar siempre a todos, un
  estado coherente), después las tres tablas de equipo, después «Por persona» y por último la ruta CSV
  con el barrido de Python huérfano. Cada estado intermedio funciona.
- **El barrido de Python va al final (etapa 4):** las etapas 2 y 3 solo tocan plantilla, CSS, pruebas y
  documentación; las funciones y claves de contexto que dejan de usarse en la plantilla
  (`format_hours`, `format_percent`, `format_share`, `kind_label`, `kinds`, `members`, `export_urls`)
  y los textos huérfanos de `ui_messages.py` se borran en la etapa 4 junto con la ruta. Motivo: varias
  (`format_decimal`, `_kind_label`) las sigue usando el CSV hasta la etapa 4, y sumar `routes_stats.py`
  y `ui_messages.py` a las etapas 2 y 3 las pasa del tope de 8 archivos. Ninguna queda sin uso más
  allá del final del plan.
- **Borrado de símbolos con prueba:** como ya hace el proyecto (`test_issue_texts_were_removed`), la
  etapa 4 fija con `hasattr(...) is False` que los símbolos quitados no vuelven.
- **Dominio intacto:** no se borra ninguna función de `domain/stats.py` (todas siguen en uso por el JSON
  o por las tarjetas por tipo).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: junto a la etapa 2 suma 9 archivos (tope 8). |
| 2 | 2 | Va sola: junto a la etapa 3 suma 9 archivos (tope 8). |
| 3 | 3 | Va sola: junto a la etapa 4 suma 12 archivos (tope 8). |
| 4 | 4 | Va sola: es el barrido final y toca archivos distintos de la etapa 3. |

## Etapas

### Etapa 1 — Quitar el filtro Persona
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** quitamos el `select` Persona del formulario de Estadísticas y el
`hx-select-oob="#stats-person-filter"`. `show_stats` deja de recibir `person_id` (FastAPI ignora el
parámetro extra) y pasa `report.members` tal cual a la tabla «Por persona», que muestra siempre a
todos. Borramos `_pick_members`, el import de `optional_int` y `selected_person_id` de `_context`.
`INVALID_STATS_PERSON_ERROR` queda sin uso hasta la etapa 4, que lo borra (ver Decisiones).

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — sin `person_id`, `_pick_members`, `optional_int` ni `selected_person_id`; docstring de `show_stats` al día.
- `src/radar_equipo/web/templates/stats.html` — sin el `select` Persona ni `hx-select-oob`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_web.py` — pruebas del filtro Persona: se reescriben a «se ignora» o se borran; `FORM_HTMX_ATTRIBUTES` sin `hx-select-oob`; `FILTER_NAMES` = `["period"]`.
- `tests/web/test_stats_layout_web.py` — el formulario tiene solo `["period"]`.
- `tests/web/test_stats_summary_web.py` — `STATS_FILTER_FIELDS = ["period"]`; `test_stats_form_has_only_the_period_and_person_fields` y `test_changing_person_with_htmx_queries_jira_once_within_the_ttl` renombradas a su sentido nuevo (solo Período; un `person_id` ignorado no consulta Jira de nuevo).
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — sección de Estadísticas (`README.md:94-100` y `:125`): solo se elige **Período**; un `person_id` en la URL se ignora; se quitan «El selector de persona…» y «El selector de persona no filtra este resumen».
- `AGENTS.md` — «Interfaz», bloque de `stats.html` (`AGENTS.md:259-272`): formulario solo con Período, sin `stats-person-filter` ni `hx-select-oob`, `person_id` ignorado (`200`); se quitan las menciones «el selector de persona no filtra…» (`AGENTS.md:188` y `:190`).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`) y de componente (HTML de la página).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats?period=current_month&person_id=abc` → `200` (antes `400`); igual con `1.5` y con `HX-Request`.
  - `GET /stats?period=current_month&person_id=<id de Eva>` → `200` y la tabla «Por persona» lista a Ana, Eva y Luis.
  - `GET /stats?period=current_month&person_id=999999` → `200`, misma página que sin `person_id`.
  - El formulario de filtros tiene un solo `select`, `name="period"`; la página no contiene `stats-person-filter` ni `hx-select-oob`.
  - El formulario conserva `hx-get="/stats"`, `hx-trigger="change"`, `hx-target`/`hx-select` `#stats-results`, `hx-swap="outerHTML"` y `hx-push-url="true"`.
  - Borde: `GET /stats?period=all&person_id=1` → `400` por el período (el `person_id` no cambia el error) y el formulario sigue teniendo solo Período.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`
- `rg -n "person_id|stats-person-filter|hx-select-oob|_pick_members|optional_int" src/radar_equipo/web/routes_stats.py src/radar_equipo/web/templates/stats.html` no devuelve nada.

**Lista para aprobar cuando:**
- `/stats` con `person_id` (entero, no entero, inexistente o vacío; con o sin HTMX) responde `200` y muestra lo mismo que sin él.
- El formulario de Estadísticas tiene solo el `select` `period`, sin `stats-person-filter` ni `hx-select-oob`, y conserva los demás atributos `hx-*`.
- `routes_stats.py` no tiene `_pick_members`, `person_id`, `selected_person_id` ni el import de `optional_int`; `routes_records.optional_int` sigue igual.
- Un período no ofrecido sigue respondiendo `400` con el aviso en `#stats-results`.
- `static/app.css` recompilado y `tests/unit/test_build_css.py` en verde.
- Suite completa, ruff y mypy en verde; diff-cover ≥ 80 %.
- Documentación al día: `README.md` (Estadísticas) dice que solo se filtra por Período y que `person_id` se ignora; `AGENTS.md` (Interfaz → `stats.html`) describe el formulario sin Persona y sin `hx-select-oob`, y ya no menciona el selector de persona.

### Etapa 2 — Quitar Equipo por tipo, Solicitantes principales y Serie semanal
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** borramos de `stats.html` las tarjetas `stats-team-heading`,
`stats-requesters-heading` y `stats-weekly-heading`, con sus botones «Exportar CSV». La única tarjeta
de registros que queda debajo de «Tarea no oficial» es «Por persona». No tocamos Python: lo que queda
sin uso en la plantilla se borra en la etapa 4 (la ruta CSV todavía lo usa).

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — sin las tres tarjetas.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_web.py` — pruebas de esas tablas y de sus enlaces CSV: se borran o se reescriben a «no aparecen»; la de enlaces por sección queda solo con `by_member`.
- `tests/web/test_stats_layout_web.py` — `SECTION_HEADINGS` solo con `stats-members-heading`; orden de hijos de `#stats-results` y conteo de tablas al día; se borra `WEEKLY_HEADERS` y la parte de solicitantes de la prueba «sin personas».
- `tests/web/test_stats_team_summary_web.py` — las dos pruebas de orden ya no incluyen `TEAM_ID` (se borra la constante).
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — Estadísticas (`README.md:94-108`): se quitan el equipo por tipo, los solicitantes, la serie semanal (y «muestra en 0 las semanas que faltan») y sus secciones `by_kind`, `requesters` y `weekly` del enlace CSV; la línea del JSON (`README.md:134`) pasa a «`stats`: las cifras de registros del período (equipo por tipo, personas, solicitantes y serie semanal); no todas se muestran en pantalla».
- `AGENTS.md` — Interfaz, bloque de `stats.html` (`AGENTS.md:259-266`): una sola tarjeta de tabla de registros (miembros) con su CSV.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: de componente (HTML de la página).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Página del mes con registros → no contiene `stats-team-heading`, `stats-requesters-heading` ni `stats-weekly-heading`, ni los títulos «Equipo por tipo», «Solicitantes principales» y «Serie semanal (minutos-persona)».
  - Página del mes → no contiene `section=by_kind`, `section=requesters` ni `section=weekly`; sí contiene `section=by_member`.
  - Hijos de `#stats-results` en orden: barra, Resumen de Jira, Incidencias no planeadas, Reunión, Tarea no oficial y la tarjeta `stats-members-heading` (la última).
  - Con Jira configurado e historias: orden Historias en curso < Warroom < Reunión < Tarea no oficial (sin `TEAM_ID`).
  - Borde: período sin registros → `200`, Reunión y Tarea no oficial en «0», «Por persona» con «Sin datos en el período.» y ninguna de las tres tarjetas quitadas.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (el cambio es de plantilla; diff-cover no mide HTML).

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y la suite con cobertura, ruff y mypy (mismos comandos que la etapa 1).
- `rg -n "stats-team-heading|stats-requesters-heading|stats-weekly-heading" src` no devuelve nada.
- Abrir `/stats` y ver que debajo de «Tarea no oficial» solo queda «Por persona».

**Lista para aprobar cuando:**
- `stats.html` no tiene las tarjetas de equipo, solicitantes ni serie semanal, ni sus botones CSV.
- El HTML de `/stats` sigue teniendo Resumen de Jira, Resumen de Historias, Historias finalizadas/en curso, Warroom, Reunión, Tarea no oficial y «Por persona», en ese orden.
- `/stats/export.csv` sigue respondiendo como antes (se quita en la etapa 4).
- `static/app.css` recompilado; suite, ruff y mypy en verde.
- Documentación al día: `README.md` (Estadísticas y la línea `stats` del JSON) y `AGENTS.md` (Interfaz → `stats.html`) ya no describen las tres tarjetas quitadas.

### Etapa 3 — Quitar Por persona y `stats_member.html`
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** borramos la tarjeta `stats-members-heading` de `stats.html`, la plantilla
`stats_member.html` y la macro `export_button`, que queda sin uso. «Tarea no oficial» pasa a ser la
última tarjeta de la página. Python sigue sin cambios hasta la etapa 4.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — sin la tarjeta «Por persona» ni la macro `export_button`.
- `src/radar_equipo/web/templates/stats_member.html` — se borra.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_web.py` — se borran `members_section` y las pruebas de la tabla de miembros (nombres sin cortar, una fila por persona en pantalla); la prueba de enlaces CSV pasa a «la página no tiene ningún enlace a `/stats/export.csv`».
- `tests/web/test_stats_layout_web.py` — se borran `SECTION_HEADINGS`, `record_sections`, `SECTION_COUNT`, la prueba de fila inactiva y la de botones CSV; el orden de hijos termina en Tarea no oficial; la prueba de escape sigue (el nombre con script sale en la tarjeta Reunión).
- `tests/web/test_template_classes.py` — `stats_member.html` fuera de `MIGRATED_TEMPLATES` y de la lista de tablas con macro; la página HTMX de la prueba de Estadísticas se pide sin `person_id`.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — Estadísticas: se quitan «cada persona», el párrafo de «Exportar CSV» (`/stats/export.csv`) y la explicación de horas-persona pasa al párrafo del JSON (es donde siguen las cifras).
- `AGENTS.md` — Interfaz: el bloque de `stats.html` ya no tiene tarjetas de tablas de registros ni «Exportar CSV»; se quita la frase de `stats_member.html`; `MIGRATED_TEMPLATES` sin `stats_member.html` (`AGENTS.md:254`); en «Estructura», si se lista, se quita `stats_member.html`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: de componente (HTML de la página) y unitaria (archivo de plantilla).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Página del mes con registros → no contiene `stats-members-heading` ni «Por persona» ni ningún `/stats/export.csv`.
  - El último hijo de `#stats-results` es la tarjeta `stats-unofficial-heading`.
  - `src/radar_equipo/web/templates/stats_member.html` no existe.
  - Persona inactiva con registros en el período → la página responde `200` y no tiene `text-muted` en `#stats-results`.
  - Borde: sin personas ni registros → `200`, Reunión y Tarea no oficial en «0» con «Sin datos en el período.».
  - Nombre con `<script>` en persona y solicitante → aparece escapado (en la tarjeta Reunión), nunca crudo.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y la suite con cobertura, ruff y mypy.
- `rg -n "stats_member|stats-members-heading|export_button|export_urls" src/radar_equipo/web/templates` no devuelve nada.
- Abrir `/stats`: después de «Tarea no oficial» no hay más tarjetas.

**Lista para aprobar cuando:**
- `stats_member.html` está borrada y ninguna plantilla la incluye; `stats.html` no tiene `export_button` ni ningún enlace a `/stats/export.csv`.
- «Tarea no oficial» es la última tarjeta de `#stats-results`; todo lo anterior a ella se ve igual que antes.
- `test_template_classes.py` ya no lista `stats_member.html` y sigue en verde.
- `static/app.css` recompilado; suite, ruff y mypy en verde.
- Documentación al día: `README.md` (Estadísticas) sin «Por persona» ni «Exportar CSV» de Estadísticas; `AGENTS.md` (Interfaz y `MIGRATED_TEMPLATES`) sin `stats_member.html`.

### Etapa 4 — Quitar `/stats/export.csv` y el código que quedó sin uso
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** quitamos la ruta `/stats/export.csv` (`export_stats`) y todo lo que solo la
servía a ella o a las tarjetas: `EXPORT_PATH`, `StatsSection`, `CsvTable`, los cuatro armadores,
`SECTION_BUILDERS`, `_export_urls`, `format_decimal`, `format_percent`, `format_hours`,
`format_share`, `_kind_label`, `MINUTES_PER_HOUR`, `DECIMALS` y el import de `csv_export`. `_context`
deja de recibir y publicar `members`, `export_urls`, `kinds` y las funciones de formato. Borramos de
`ui_messages.py` los 16 textos huérfanos listados en «Lo que sabemos hoy». Renombramos las pruebas que
aún hablan del «selector de persona» a su sentido actual (un `person_id` ignorado). `csv_export.py` y el
dominio no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — sin la ruta CSV ni sus ayudantes; docstring del módulo («…with CSV export») y de `_context` al día; los imports sin uso (`NamedTuple`, `StrEnum`, `csv_export`) se quitan.
- `src/radar_equipo/web/ui_messages.py` — sin los 16 textos huérfanos.
- `tests/web/test_stats_web.py` — se borran las pruebas de exportación CSV (`test_export_*`, `test_stats_sections_do_not_include_issues`, `SECTION_HEADERS`, `read_csv`, `EXPORT_PATH` como ruta válida); `test_period_that_overflows_the_calendar_is_a_400` queda solo con `/stats`; se agregan las pruebas de `404` y de símbolos quitados.
- `tests/web/test_stats_team_summary_web.py` — `test_the_person_selector_does_not_filter_the_kind_cards` y `test_htmx_request_for_another_person_reuses_the_cache_and_the_summary` renombradas a «un `person_id` en la URL…» (sin cambiar sus aserciones).
- `tests/web/test_stats_cards_web.py` — `test_htmx_request_with_person_shows_the_jira_cards` renombrada igual.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — Estadísticas: «Un período fuera de la lista (también `all`) responde `400`» sin la parte de «sección inválida»; ninguna mención de `/stats/export.csv`.
- `AGENTS.md` — Dominio (`AGENTS.md:429`): el `400` por período no ofrecido aplica a `/stats` y `/stats/summary.json`; Interfaz: `/stats/export.csv` responde `404`. Se revisa que no quede ninguna mención de `/stats/export.csv` como ruta viva.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`) y unitarias (símbolos del módulo).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats/export.csv?section=by_kind&period=current_month` → `404`; también sin parámetros y con `section=weekly`.
  - `routes_stats` no tiene `EXPORT_PATH`, `StatsSection`, `CsvTable`, `SECTION_BUILDERS`, `_export_urls`, `_by_kind_table`, `_by_member_table`, `_requesters_table`, `_weekly_table`, `format_decimal`, `format_percent`, `format_hours`, `format_share`, `_kind_label`, `MINUTES_PER_HOUR`, `DECIMALS`, `_pick_members` (parametrizada, `hasattr` falso).
  - `ui_messages` no tiene los 16 textos huérfanos (parametrizada).
  - Lo que sigue (ya cubierto, debe seguir en verde): `/stats/summary.json?period=current_month` → `200` con `stats.members`, `stats.requesters` y `stats.weekly`; `/stats/summary.json?period=all` → `400`; `/records/export.csv` → `200` con BOM y `;`; `/stats` con período que desborda el calendario → `400` sin error de servidor.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas; la cobertura global no baja (`compute_stats` sigue cubierto por `tests/integration/test_stats.py`).

**Cómo lo comprobamos:**
- La suite con cobertura, diff-cover, ruff y mypy (mismos comandos que la etapa 1).
- `rg -n "export\.csv|StatsSection|format_(decimal|percent|hours|share)|kind_label|INVALID_SECTION_ERROR|STATS_CSV_FILENAME" src` solo encuentra `/records/export.csv` de Registros.
- Con la app levantada, `/stats/export.csv?section=by_kind` responde `404` y «Exportar resumen (JSON)» descarga el mismo JSON que antes.

**Lista para aprobar cuando:**
- `/stats/export.csv` responde `404` con o sin parámetros.
- `routes_stats.py` no tiene ninguno de los símbolos listados en los casos ni el import de `csv_export`; `_context` no publica `members`, `export_urls`, `kinds` ni funciones de formato.
- `ui_messages.py` no tiene los 16 textos huérfanos y conserva los que usan otras pantallas (`KIND_LABELS`, `PERSON_FILTER_LABEL`, `MINUTES_HEADING`, `TOTAL_HEADING`, `EXPORT_CSV_LINK`, `NO_DATA_TEXT`, etc.).
- `csv_export.py` y `domain/stats.py` sin cambios; `/stats/summary.json` y `/records/export.csv` responden igual que antes.
- Ninguna prueba se llama «person_selector»/«person» refiriéndose a un selector que ya no existe.
- Suite, ruff y mypy en verde; diff-cover ≥ 80 %; la cobertura global no baja.
- Documentación al día: `README.md` y `AGENTS.md` (Dominio e Interfaz) sin `/stats/export.csv` como ruta viva y con el `400` por período solo en `/stats` y `/stats/summary.json`.

## Riesgos y cosas a vigilar
- Alguien usa `/stats/export.csv` desde un script o un marcador → pasa a `404`. Es lo que decidió el usuario; queda escrito en README.
- Enlaces guardados con `person_id` → siguen abriendo la pantalla (`200`), porque se ignora.
- Borrar pruebas web de las tablas baja la cobertura de `compute_stats` → no la baja: `tests/integration/test_stats.py` lo cubre entero; el revisor compara la cobertura global antes y después de cada tanda.
- Olvidar recompilar `static/app.css` → `tests/unit/test_build_css.py` falla; cada etapa con plantilla lo exige en sus criterios.
- Entre las etapas 2 y 4 quedan en `routes_stats.py` funciones y claves de contexto que la plantilla ya no usa → es intencional (ver Decisiones) y la etapa 4 las borra con prueba.
- Las pruebas de orden de `#stats-results` cambian en tres etapas → cada etapa solo ajusta la parte que quita, sin reescribir las demás.

## Fuera de alcance
- Cambiar `PeriodSummary` o el contenido de `/stats/summary.json`.
- Borrar funciones de dominio: todas siguen en uso por el JSON o las tarjetas por tipo.
- `period_totals`/`PeriodTotals` (`domain/stats.py:80`, `:245`): ya no se usaban en `src/` antes de este trabajo (solo en `tests/integration/test_stats.py`) y `AGENTS.md` (Dominio) aún dice que dan los totales de la pantalla. Se informa como observación; si se quiere borrar, va en otro trabajo.
- `tests/unit/test_navigation.py` usa la ruta `"/stats/export.csv"` solo como texto para probar el prefijo del enlace activo; no depende de que la ruta exista y no se toca.
- `csv_export.py` (lo sigue usando Registros).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261122_estadisticas-sin-tablas-de-registros.md`
- Tanda 1 (E1): base `76d5838` · E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte. Menores: PERSON_SELECT_ID declarado tras su uso en tests/web/test_stats_web.py.
- SHA base de la tanda 2: `04c1f15`
- Tanda 2 (E2): base `04c1f15` · E2 APROBADA (reviewer 0.90, test-reviewer 0.92) · cobertura global 99.75 % · tiempos en el reporte. Cobertura baja temporal: format_percent/format_hours sin uso hasta E4. Menores: renombrar test_stats_page_shows_every_table_with_decimal_comma_percentages; línea en blanco sobrante en stats.html:183; ajustes de 9d1b6bc debieron ir en el 🔴.
- SHA base de la tanda 3: `d469975`
- Tanda 3 (E3): base `d469975` · E3 APROBADA (reviewer 0.90, test-reviewer 0.92) · cobertura global 99.71 % · tiempos en el reporte. Cobertura baja temporal (format_share sin uso hasta E4). Menores: pruebas con nombres que prometen más (test_stats_web.py:284, :468), constantes de prueba duplicadas (PAGE_EXPORT_LINK=EXPORT_PATH; MEMBER_* en dos archivos), test_stats_with_a_person_id_ignores_it redundante.
- SHA base de la tanda 4: `2117196`
- Tanda 4 (E4): base `2117196` · E4 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte. Menores: test_current_week_period_runs_from_monday_to_sunday ya no verifica los extremos (cubiertos en summary.json y periods); noqa SLF001 sobrante; test_stats_member_page_requested_with_htmx_wraps_its_tables con nombre viejo; menores de E2/E3 commiteados con ámbito E4.
