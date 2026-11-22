# migrar-estadisticas — Período por selector, Estadísticas en Tailwind y fin de Pico

**Rama sugerida:** `feature/migrar-estadisticas` (ya existe y está activa, creada desde `main` en `515ec51`)
**Fecha:** 2026-11-22
**Estado:** 🟡 En curso

## ¿Qué queremos lograr?

Estadísticas (`/stats`) es la última pantalla que sigue en Pico. Primero cambiamos cómo se elige el período: quitamos "Desde" y "Hasta" (el usuario no los usa) y ponemos un selector de período como el de Registros (Semana actual, Mes actual, Año actual), con el filtro de Jira aparte, como hoy. Después la pasamos a Tailwind (`layout.html`) con el patrón de Registros e Incidencias: tarjetas, la macro `tables.table`, botones `c-btn`, alertas `c-alert` y filtros que se aplican al cambiar un campo, con Filtrar solo dentro de `<noscript>`. Cuando ninguna página usa Pico, lo borramos: `base.html` se funde en `layout.html` y se van `pico.min.css`, `components.css` y las pruebas y la documentación que solo existían por ellos.

Para quien usa la pantalla cambian el selector de período, el aspecto y que los filtros ya no necesitan botón. Las cifras, las columnas, los CSV, el JSON y su contrato (`PeriodSummary`) se mantienen.

## Lo que sabemos hoy

- `src/radar_equipo/web/templates/stats.html:1` extiende `base.html` (Pico + `components.css`). Estructura actual:
  - `:6` error en `<p class="error" role="alert">`.
  - `:10-24` formulario `GET` `c-form c-form--toolbar` con `forms.field_row("toolbar")`: `from` y `to` (`type="date"`, `ui.DATE_FROM_LABEL`/`DATE_TO_LABEL`), `person_id` (`select`, solo si hay `report`, con `hx-get`, `hx-trigger="change"`, `hx-target="#member-detail"` y `hx-include="closest form"`) y `jira_filter`. Filtrar es un `<button type="submit">` a mano en `forms.actions()`, siempre visible.
  - `:27` "Exportar resumen (JSON)" es un `<a>` suelto.
  - `:28-53` `<div class="grid">` con 4 `<article>` (`header`/`strong`/`footer`): Horas-persona, Registros, Personas con registros y Tickets de Jira (con `jira_counts.problem` en `<p>` si no hay cifra, y el aviso de truncado).
  - `:55-158` cinco tablas escritas a mano dentro de `div.overflow-auto`, cada una precedida de un `h2` y un `<p><a>Exportar CSV</a></p>`: Equipo por tipo, Miembros (`section#member-detail` que incluye `stats_member.html`), Solicitantes (o `NO_DATA_TEXT`), Semanal (columnas por `kinds`) y Tickets de Jira por persona (sin CSV; `jira_counts.problem` en `<p>` y cada aviso en `<p class="error" role="alert">`).
- `stats_member.html` dibuja la tabla de miembros a mano; la fila de una persona inactiva lleva `class="inactive"` (Pico). `settings_people.html` resuelve lo mismo en Tailwind con `text-muted`.
- `src/radar_equipo/web/routes_stats.py`, cómo se resuelve hoy el período:
  - `:45` `DEFAULT_RANGE_DAYS = 30`; `:52` `RawFrom` (alias `from`).
  - `:117-124` `_resolve_period(raw_from, raw_to, clock)`: `optional_date` de cada extremo; por defecto, los 30 días hasta hoy en Santiago.
  - `:127-144` `_run_for_period`: traduce `PeriodTooLongError`, `PeriodOrderError` y `ValueError`/`OverflowError` a `PERIOD_TOO_LONG_ERROR`, `PERIOD_ORDER_ERROR` e `INVALID_STATS_DATE_ERROR` (`ui_messages.py:119-121`). Solo los usa este archivo.
  - `:147-155` `_load_report` y `:362-367` `show_stats`, `:402-425` `export_stats` (`section`, `from`, `to`) y `:428-457` `export_summary` (`from`, `to`, `jira_filter`) pasan por `_run_for_period`.
  - `:220-232` `_export_urls` y `_summary_url` escriben `from` y `to` en los enlaces.
  - `:55-64` `STATS_FILTERS` incluye `JiraFilter.RANGE`, que usa los extremos del período (`jira/jql.py:116-127`); su opción se llama `FILTER_OPTION_RANGE = "Rango de fechas"` (`ui_messages.py:165`, solo la usa Estadísticas) y el pie de la tarjeta de Jira muestra `FILTER_LABEL_RANGE` ("Del … al …").
  - `:310-350` `_context` (con `from_value` y `to_value`) arma el contexto de la página y del parcial; `:353-399` `show_stats` responde solo `stats_member.html` con `HX-Request` y `person_id` (sin consultar Jira) y `400` ante un `StatsRequestError`.
- `domain/periods.py`: `RecordPeriod` (`current_week`, `current_month`, `current_year`, `all`) y `period_bounds(period, today)`, que da los extremos (incluidos) del período que contiene `today`, o `None` con `all`; meses y años completos, también los días futuros. `MAX_RANGE_DAYS = 731` sigue valiendo para `compute_stats` y la JQL.
- `routes_records.py:383-410` `get_filters`: `RecordPeriod(period.strip() or ALL)`, `period_bounds(chosen, records.santiago_today(clock))`, `ValueError` → `400`. Las etiquetas salen de `ui.RECORD_PERIOD_LABELS` (`ui_messages.py:83-88`) y el campo usa `ui.PERIOD_FILTER_LABEL`. `date_from`/`date_to` en la URL se ignoran.
- `routes_records.py:377` `optional_date` solo lo importa `routes_stats.py:35`; `AGENTS.md` dice que "queda para Estadísticas". Ninguna prueba lo llama por su nombre.
- `domain/summary.py:129` `build_period_summary(session, date_from, date_to, jira_filter, service, clock)` recibe fechas: el contrato no cambia si la ruta calcula esas fechas desde el período.
- `_members` (`domain/stats.py:145`) incluye a las personas activas y a las inactivas con registros en el período: las opciones del selector de persona dependen del período.
- `styles/app.css` ya trae todo lo genérico: `c-form`, `c-row--toolbar`, `c-actions` (con `.c-actions > noscript > .c-btn`, `:401-408`), `c-nowrap` (`:416`), `c-table-wrap`/`c-table`, `c-card`, `c-card-header`, `c-card-stack` y `c-card-grid` (`:715-766`), `c-btn--*`, `c-alert--*` y `c-badge`. No hay nada para una tarjeta de cifra (etiqueta, número grande, nota).
- Referencias ya migradas: `incidents.html` (filtro con `hx-get` en el formulario, `hx-select`/`hx-target` sobre un contenedor de resultados, `hx-swap="outerHTML"`, `hx-push-url="true"`, Filtrar en `<noscript>`) y `records_table.html` (`c-card-header` con `h2` y Exportar CSV `c-btn c-btn--success-soft c-btn--sm` con `icons.icon("download")`).
- htmx 2 no intercambia respuestas `4xx`. Con solo selectores, un `400` en Estadísticas solo llega con una URL manipulada, igual que en Registros e Incidencias: se mantiene `400`.
- Pruebas acopladas:
  - Al período por fechas: `tests/web/test_stats_web.py:24-26` (`PERIOD`, `DEFAULT_FROM`, `DEFAULT_TO`), `:106-113` (por defecto 30 días), `:206-224` y `:360-372` (fechas inválidas, orden, más de 731 días), `:393-413` (bordes del calendario), `:415` (`FILTER_NAMES`), `:526-548` (formulario sin `report`, escapado de la fecha); `tests/web/test_stats_cards_web.py:18` y `:187-191` (`from=no-es-fecha`); `tests/web/test_stats_summary_web.py:19`, `:116-130` (períodos inválidos, por defecto 30 días) y `:248-254` (etiquetas de los cinco filtros, con "Rango de fechas"). `PERIOD` coincide con noviembre de 2026 y el reloj de prueba (`NOW`, 2026-11-20) cae en ese mes: `{"period": "current_month"}` da el mismo período, siempre que el cliente tenga el reloj fijo (`client_at_now` o `new_jira_client`; `new_client` a secas usa el reloj real).
  - `tests/web/test_layout_web.py:371` y `tests/web/test_palette_css.py:448` pasan `from`/`to`: se ignorarán.
  - Al HTML de Pico o al parcial: `test_stats_cards_web.py:19-20` (`<article>`, `<div class="grid">`) y `:175-184`; `test_stats_web.py:240-286`, `:416-420`, `:483`, `:495`, `:551-563` (`<td class="c-nowrap">…</td>`, sigue valiendo); `test_stats_summary_web.py:220-245`.
  - A Pico: `test_layout_web.py:21` (`STYLE_SETS`), `:83`, `:161` (sobre `/stats`), `:609` y `:680`; `test_palette_css.py` entero (y `:517`, que exige las clases de `/stats` en `components.css`); `test_components_web.py:10` y `:378-385`; `test_template_classes.py:17-31` (`MIGRATED_TEMPLATES`, `COLOR_CHECKED_TEMPLATES` con `base.html`, `MIGRATED_PAGES`). `PICO_CLASSES` (`:41`) se conserva como guardia. `test_theme_web.py:397` no depende de Pico.
- Fuera de `AGENTS.md`, Pico solo aparece en `README.md:12` y `:132`, en `base.html:12-13` y en las pruebas citadas.
- `tools/build_css.py` hashea todas las plantillas: toda etapa que toque, cree o borre una plantilla recompila y commitea `static/app.css` en el mismo commit (`tests/unit/test_build_css.py` lo vigila).
- Lenguaje: Python (skill `lang-python`). Comandos de todas las etapas:
  - Antes de cada 🔴, sobre los archivos de prueba tocados: `uv run ruff check <pruebas>`, `uv run ruff format --check <pruebas>` y `uv run python -m py_compile <pruebas>`.
  - `uv run python tools/build_css.py` si la etapa toca una plantilla o `styles/app.css`.
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src` y `uv run mypy tools`

### Decisiones de diseño que fija este plan

1. **Período por selector (etapa 1).**
   - `/stats`, `/stats/export.csv` y `/stats/summary.json` reciben `period` en lugar de `from` y `to`. Se reutilizan `RecordPeriod`, `period_bounds` y `records.santiago_today(clock)`; la ruta calcula las fechas y todo lo de abajo (`compute_stats`, `build_period_summary`, la JQL) sigue recibiendo fechas. El contrato `PeriodSummary` no cambia.
   - Se ofrece `STATS_PERIODS = (CURRENT_WEEK, CURRENT_MONTH, CURRENT_YEAR)` en `routes_stats.py`, **sin `all`**. Por qué: Estadísticas necesita un período acotado (serie semanal, `MAX_RANGE_DAYS`, el rango de Jira) y "Todos" recortado a 731 días mentiría sobre lo que muestra.
   - Por defecto, `current_month` (vacío o ausente cuenta como `current_month`). Cambia el comportamiento de hoy (últimos 30 días); lo pidió el coordinador y es el período más natural para un líder de equipo.
   - Un valor fuera de `STATS_PERIODS` (también `all`) es un `StatsRequestError` → `400` en la página (con la alerta) y `400` en los dos exportes. Texto nuevo: `INVALID_STATS_PERIOD_ERROR = "El período elegido no es válido."`.
   - `from` y `to` en la URL se ignoran (como `date_from`/`date_to` en Registros): `200`, con el período pedido o el de por defecto, aunque traigan basura.
   - Los extremos son los de `period_bounds`, iguales a los de Registros: "Mes actual" y "Año actual" llegan hasta el último día del mes o del año, así que la serie semanal muestra en 0 las semanas que faltan. Por qué: las cifras de Estadísticas coinciden con lo que muestra Registros para el mismo período. Decisión tomada por defecto y aceptada por el usuario (2026-11-22).
   - Si `period_bounds` desborda el calendario (`OverflowError`, solo con un reloj cerca del año 9999), `_run_for_period` responde `INVALID_STATS_PERIOD_ERROR`. `PERIOD_TOO_LONG_ERROR`, `PERIOD_ORDER_ERROR` e `INVALID_STATS_DATE_ERROR` dejan de poder ocurrir y se borran, junto con `DEFAULT_RANGE_DAYS`, `RawFrom`, `_resolve_period`, `from_value`/`to_value` y los textos `DATE_FROM_LABEL`/`DATE_TO_LABEL` (solo los usa `stats.html`).
   - El campo es `forms.field(ui.PERIOD_FILTER_LABEL, "period", control="select", options=…)` con las etiquetas de `ui.RECORD_PERIOD_LABELS` filtradas a `STATS_PERIODS` (la ruta pasa las opciones; la plantilla no filtra). Va primero en la fila, antes de Persona y Filtro de Jira.
   - Los enlaces CSV y "Exportar resumen" llevan siempre `period=<valor>` (también el de por defecto), además de `section` o `jira_filter`. Por qué siempre: el archivo descargado no depende de que cambie el valor por defecto. Los nombres de archivo siguen con las fechas reales (`estadisticas_<sección>_<desde>_<hasta>.csv`, `resumen_<desde>_<hasta>.json`).
   - El parseo es `RecordPeriod(raw.strip() or DEFAULT)` más la comprobación contra `STATS_PERIODS`: dos líneas, como en Registros; no justifica un ayudante compartido (`R-10`, coincidencia trivial).
2. **Filtro de Jira `range` (etapa 1).** Se queda en `STATS_FILTERS` y usa los extremos del período elegido, como hoy usa los de Desde/Hasta. Su opción pasa de "Rango de fechas" a **"Período seleccionado"** (`FILTER_OPTION_RANGE`), porque ya no hay fechas en pantalla. El pie de la tarjeta sigue diciendo "Del … al …". Por qué no quitarlo: es la única forma de comparar los tickets de Jira con el mismo período que los registros, y el usuario pidió mantener el filtro de Jira como hoy.
3. **`optional_date` sale (etapa 2).** Tras la etapa 1 nadie lo usa. Se borra de `routes_records.py` y la línea de `AGENTS.md` que dice que "queda para Estadísticas". Es un refactor puro (código muerto).
4. **Estructura de la página (etapa 4).**
   - `h1`, y debajo un `div.c-card-stack` con:
     - `section.c-card[aria-labelledby="stats-filters-heading"]`: `h2#stats-filters-heading` con `ui.FILTERS_HEADING` y el formulario.
     - `div#stats-results.c-stats-results`: todo lo que depende de los filtros. En orden: el error (`forms.alert("danger")`), una fila `div.c-stats-toolbar` con "Exportar resumen (JSON)", la grilla de cifras y una `section.c-card` por tabla.
   - El error va dentro de `#stats-results` porque depende de los filtros (como en Incidencias).
   - `c-stats-results` (columna con `gap` de `1.5rem`) en vez de anidar otro `c-card-stack`, que sumaría su `margin-top` y dejaría 3rem entre Filtros y los resultados.
   - Cada tabla: `section.c-card[aria-labelledby="stats-<sección>-heading"]` con `div.c-card-header` (`h2` + Exportar CSV `c-btn c-btn--success-soft c-btn--sm` con `icons.icon("download")`). Ids: `stats-team-heading`, `stats-members-heading`, `stats-requesters-heading`, `stats-weekly-heading` y `stats-jira-heading` (sin CSV). Los textos no cambian.
   - "Exportar resumen (JSON)" es un enlace `c-btn c-btn--secondary c-btn--sm` con `icons.icon("download")`, a la derecha (`c-stats-toolbar`), dentro de `#stats-results` porque su URL lleva el período y el filtro.
5. **Tarjetas de cifras (etapas 3 y 4).** `div.c-card-grid` con 4 `article.c-card.c-stat`, cada una con `p.c-stat__label`, `strong.c-stat__value` y `p.c-stat__note` (el pie, o `jira_counts.problem` sin cifra de Jira). `c-card` solo da el marco; falta el número grande y la etiqueta atenuada.
   - `.c-stat__label`: `muted`, `0.8rem`, `font-weight: 600`, mayúsculas y `letter-spacing: 0.06em` (como el `legend` de `c-tabs`).
   - `.c-stat__value`: `display: block`, `font-size: 1.75rem`, `font-weight: 700`, `line-height: 1.2`, `margin-top: 0.25rem`, color `text`.
   - `.c-stat__note`: `muted`, `0.875rem`, `margin-top: 0.25rem`.
   - `.c-stats-results`: `display: flex`, `flex-direction: column`, `gap: 1.5rem`.
   - `.c-stats-toolbar`: `display: flex`, `justify-content: flex-end`.
   - Bloque "Stats" en `@layer components`, antes de la Palette; solo `var(--c-*)` o `@apply` de tokens y `rem`, sin media queries.
6. **Tablas con `tables.table`.** Las cinco usan `{% call tables.table(headers) %}`; los encabezados con `kinds` se arman en una lista Jinja antes de la llamada. Las celdas conservan exactamente `class="c-nowrap"`. `stats_member.html` importa `tables` por su cuenta (en la etapa 4 todavía se dibuja sola como parcial). La fila de un inactivo pasa de `class="inactive"` a `class="text-muted"`; las activas no llevan `class`. Sin datos, `<p>{{ ui.NO_DATA_TEXT }}</p>`.
7. **Alertas.** Error → `forms.alert("danger")`; cada aviso de Jira → `forms.alert("warning")`; `jira_counts.problem` queda en `<p>`, como "Jira no está configurado." en Incidencias.
8. **Filtros con HTMX (etapa 5), patrón de Incidencias.**
   - El `<form>` lleva `hx-get="{{ stats_path }}"`, `hx-trigger="change"`, `hx-target="#stats-results"`, `hx-select="#stats-results"`, `hx-swap="outerHTML"` y `hx-push-url="true"`. El formulario queda fuera de `#stats-results` y no se reemplaza (no se pierde el foco). Sin campos de fecha no hace falta retraso.
   - El `select` de persona pierde sus cuatro `hx-*`: el `change` sube al formulario; si los conserváramos saldrían dos peticiones.
   - **El selector de persona se actualiza con el período (pedido del usuario).** El `select` lleva `id="stats-person-filter"` (parámetro `id` de `forms.field`) y el formulario `hx-select-oob="#stats-person-filter"`: cada respuesta trae también el `select` con las personas del nuevo período y htmx lo reemplaza fuera de `#stats-results`; el formulario sigue fuera de `#stats-results`. El `select` se dibuja siempre, también sin `report` (solo con "Todos"), para que el destino del `oob` exista en todas las páginas. Se verifica que el foco siga en el `select` tras el cambio (htmx lo restaura por `id`).
   - **Persona fuera del período → "Todos".** `_pick_members` ya no lanza error si el `person_id` es un entero que no está en `report.members`: devuelve todos los miembros y `None`, así que la tabla muestra a todos y el `select` queda en "Todos". Un `person_id` no entero sigue siendo `400` (`INVALID_STATS_PERSON_ERROR`).
   - Se borra la rama de parcial de `show_stats` (`is_partial`, `MEMBER_TEMPLATE`) y el `id="member-detail"`; `/stats` responde siempre la página completa. Por qué: un solo mecanismo, la URL refleja todos los filtros y el historial funciona como en Incidencias. Costo: cambiar de persona vuelve a pedir el snapshot de Jira, que dentro del TTL sale de la caché (lo cubre una prueba). `stats_member.html` sigue como `include`.
   - Un valor manipulado sigue respondiendo `400` también con `HX-Request` (htmx no lo intercambia y la pantalla queda como estaba). No se toca el `responseHandling` global: los `400` de Registros y Configuración son JSON.
   - Filtrar pasa a `forms.button(ui.FILTER_BUTTON)` dentro de `<noscript>`, dentro de `actions()`.
9. **Borrado de Pico en dos etapas (6 y 7).** Etapa 6: `layout.html` pasa a ser el esqueleto completo (todo `base.html`) con un solo `<link>` a `app.css` y sin `{% block styles %}`; `base.html` se borra. Etapa 7: se borran `static/pico.min.css`, `static/components.css`, `tests/web/test_palette_css.py` y las pruebas que leen esos archivos. `PICO_CLASSES` se queda. Separadas porque juntas pasan de 8 archivos y la 6 cambia plantillas (recompila) mientras la 7 solo borra.
10. **Verificación con Chrome sin interfaz (etapas 4 y 5)**, como en `migrar-incidencias`: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --window-size=<ancho>,900 --dump-dom file://<ruta>` sobre el HTML real guardado en el scratchpad (con `app.css` por ruta absoluta y un `<script>` de medición que escribe los valores de `getComputedStyle` en el DOM). Nada de eso se commitea.

**Decidido (2026-11-22):** "Mes actual" y "Año actual" llegan hasta fin de mes o de año, igual que en Registros; "Año actual" muestra en 0 las semanas futuras de la serie semanal. Se descartó cortar en hoy para que las cifras coincidan con Registros.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por tamaño: 9 archivos (uno es el CSS compilado) y unas 350 líneas. |
| 2 | 2, 3 | La 2 es un refactor puro y va primera, sobre la base ya aprobada; la 3 solo agrega CSS que ninguna página usa. Archivos distintos; 5 archivos y unas 170 líneas. |
| 3 | 4 | Va sola: pide revisión visual manual del usuario y depende del CSS de la tanda 2. Excede el tope: 10 archivos (ver la etapa). |
| 4 | 5 | Va sola: pide prueba manual del filtro con HTMX en el navegador. 8 archivos y unas 350 líneas (incluye el selector de persona actualizado y la vuelta a "Todos"). |
| 5 | 6 | Va sola: solo se puede juzgar con la etapa 4 aprobada (ninguna página usa `base.html` con Pico) y es un cambio de esqueleto. 6 archivos y unas 150 líneas. |
| 6 | 7 | Va sola por tamaño: unas 1100 líneas, casi todas borradas; 7 archivos. |

## Etapas

### Etapa 1 — Período por selector en Estadísticas
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** aplicamos las decisiones 1 y 2 sobre la pantalla actual (todavía en Pico). En el formulario, "Desde" y "Hasta" se reemplazan por el selector Período. `show_stats`, `export_stats` y `export_summary` leen `period` y calculan las fechas con `period_bounds`. Los enlaces CSV y JSON llevan `period`. `range` pasa a llamarse "Período seleccionado". Borramos lo que queda sin uso en `routes_stats.py` y `ui_messages.py`.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — `STATS_PERIODS`, `DEFAULT_PERIOD`, lectura de `period` en las tres rutas, `_run_for_period`, `_export_urls`, `_summary_url`, contexto con `period` y `period_options`; fuera lo de fechas.
- `src/radar_equipo/web/ui_messages.py` — `INVALID_STATS_PERIOD_ERROR`; `FILTER_OPTION_RANGE = "Período seleccionado"`; fuera `DATE_FROM_LABEL`, `DATE_TO_LABEL`, `PERIOD_ORDER_ERROR`, `PERIOD_TOO_LONG_ERROR`, `INVALID_STATS_DATE_ERROR`.
- `src/radar_equipo/web/templates/stats.html` — el `select` `period` en lugar de los dos `input type="date"`.
- `src/radar_equipo/web/static/app.css` — recompilado (cambió una plantilla).
- `tests/web/test_stats_web.py`, `tests/web/test_stats_cards_web.py`, `tests/web/test_stats_summary_web.py`.
- `AGENTS.md`, `README.md`.

Excede el tope de 8 archivos (son 9): uno es el CSS compilado. Partirla dejaría la pantalla por período y los enlaces por fechas, o al revés.

**Documentación (R-09):**
- `README.md` — "Uso", Estadísticas: el período se elige con Período (Semana actual, Mes actual, Año actual; por defecto Mes actual), en lugar de Desde/Hasta y los 30 días. Las URL pasan a `/stats/export.csv?section=<sección>&period=<período>` y `/stats/summary.json?period=&jira_filter=`. El filtro de Jira "Período seleccionado" usa el período elegido. Un período fuera de la lista o una sección inválida responden `400`; `from` y `to` se ignoran.
- `AGENTS.md` — "Dominio", viñeta de períodos: `RecordPeriod`/`period_bounds` los usan Registros y Estadísticas; Estadísticas ofrece `STATS_PERIODS` (sin `all`), por defecto `current_month`, y calcula las fechas en la ruta (`PeriodSummary` sigue recibiendo fechas). "Interfaz": `from`/`to` se ignoran en `/stats` y sus exportes. La mención a `optional_date` se corrige en la etapa 2.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`: página, CSV y JSON) y componente (formulario).
- Crítica: no.
- Las pruebas usan clientes con reloj fijo en `NOW` (2026-11-20): `client_at_now` o `new_jira_client`. `PERIOD` pasa a `{"period": "current_month"}`. Las pruebas existentes que cambian se ajustan **en el 🔴**.
- Casos de prueba (se escriben primero):
  - `GET /stats` sin parámetros → `200`, el `select` `period` marca `current_month` y los enlaces CSV llevan `period=current_month`; las cifras son las de noviembre de 2026 (registro del 2026-11-12 incluido, uno del 2026-10-31 no). Reemplaza la prueba de los 30 días.
  - `period=current_week` → del lunes 2026-11-16 al domingo 2026-11-22 (un registro del 2026-11-15 no cuenta, uno del 2026-11-16 sí); `period=current_year` → del 2026-01-01 al 2026-12-31 y la serie semanal tiene todas las semanas ISO del año.
  - El `select` `period` ofrece exactamente `current_week`, `current_month` y `current_year` con "Semana actual", "Mes actual" y "Año actual", en ese orden; no aparece `all`.
  - Errores: `period=all`, `period=last_week` y `period=<script>` → `400` con "El período elegido no es válido." en la página (escapado), sin tarjetas. `period=` (vacío) → `200` como `current_month`.
  - Bordes: `from=hola&to=2020-01-01` → `200` con el período por defecto; `from=2026-01-01&period=current_week` → la semana actual. La página no tiene `name="from"` ni `name="to"`.
  - Borde: reloj en 9999-12-30 con `period=current_week` → `400` con el texto de período inválido (desborde del calendario), en la página y en el CSV.
  - CSV: `GET /stats/export.csv?section=weekly&period=current_month` → `200` con nombre `estadisticas_weekly_2026-11-01_2026-11-30.csv`; sin `period` → igual; `period=all` → `400`; `section` inválida → `400` (caracterización); `from`/`to` se ignoran.
  - JSON: `GET /stats/summary.json?period=current_week&jira_filter=open` → `meta.date_from` `2026-11-16`, `meta.date_to` `2026-11-22` y el modelo valida; sin `period` → el mes actual; `period=all` → `400`; `jira_filter=range&period=current_month` → la JQL lleva `created >= "2026-11-01" AND created < "2026-12-01"`.
  - Jira en la página: `jira_filter=range&period=current_year` → la JQL lleva los extremos del año y el pie de la tarjeta dice "Del 2026-01-01 al 2026-12-31".
  - El selector de Jira ofrece los cinco filtros con "Período seleccionado" en lugar de "Rango de fechas" (ajuste de la prueba existente).
  - El enlace "Exportar resumen" lleva `period` y `jira_filter`, sin `from` ni `to`.
  - `ui_messages` ya no tiene `DATE_FROM_LABEL`, `DATE_TO_LABEL`, `PERIOD_ORDER_ERROR`, `PERIOD_TOO_LONG_ERROR` ni `INVALID_STATS_DATE_ERROR`; `routes_stats` ya no tiene `DEFAULT_RANGE_DAYS`.
  - Siguen pasando (caracterización): filtro por persona (también con `HX-Request`), persona inválida → `400`, `current_month`/`current_year` de Jira → `400`, caché compartida con Incidencias, Jira caído o no configurado.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_web.py tests/web/test_stats_cards_web.py tests/web/test_stats_summary_web.py tests/web/test_layout_web.py tests/web/test_palette_css.py tests/unit/test_build_css.py`.
- Suite completa, `ruff`, `mypy` y `diff-cover`.
- `git grep -n "DATE_FROM_LABEL\|DATE_TO_LABEL\|DEFAULT_RANGE_DAYS\|INVALID_STATS_DATE_ERROR" -- src tests` no devuelve nada.

**Lista para aprobar cuando:**
- `/stats` no tiene campos Desde/Hasta; el selector Período ofrece semana, mes y año actuales y por defecto marca el mes actual.
- Página, CSV y JSON calculan el período con `period_bounds` y el día de Santiago; `all` u otro valor no ofrecido responde `400`; vacío es el mes actual; `from`/`to` se ignoran.
- Los enlaces CSV y "Exportar resumen" llevan `period`; los nombres de archivo llevan las fechas reales.
- `range` usa los extremos del período elegido y se llama "Período seleccionado".
- `build_period_summary` y `PeriodSummary` no cambiaron (el diff no toca `domain/summary.py`).
- Documentación al día: `README.md` describe el selector de período y las URL nuevas; `AGENTS.md` describe `STATS_PERIODS` y el valor por defecto.

### Etapa 2 — Quitar `optional_date`
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** borramos `optional_date` de `routes_records.py` (decisión 3) y su import, si quedó alguno. Es código muerto tras la etapa 1. Refactor puro: no lleva 🔴; la suite pasa antes y después.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_records.py` — fuera `optional_date` (y `dt` si queda sin uso).
- `AGENTS.md` — "Interfaz", viñeta de Registros: se quita "`optional_date` queda para Estadísticas".

**Documentación (R-09):**
- `AGENTS.md` — la frase de `optional_date`, borrada.
- `README.md` — sin cambios de documentación: no cambia nada visible.

**Pruebas:**
- TDD: no (refactor puro sobre código sin uso; commit `refactor(migrar-estadisticas-E2): 🔵 …`).
- Tipos exigidos: ninguno nuevo; la suite existente demuestra que no cambia nada.
- Crítica: no.
- Casos de prueba: no hay nuevos. Antes de borrar, `git grep -n "optional_date" -- src tests tools` solo devuelve la definición.
- Cobertura mínima sobre lo cambiado: no aplica (solo líneas borradas).

**Cómo lo comprobamos:**
- `git grep -n "optional_date"` sin resultados en `src`, `tests`, `tools` y `AGENTS.md`.
- Suite completa, `ruff` y `mypy`.

**Lista para aprobar cuando:**
- `optional_date` no existe y nada lo importa; la suite, `ruff` y `mypy` pasan.
- Documentación al día: `AGENTS.md` ya no menciona `optional_date`.

### Etapa 3 — Componentes de Estadísticas en `app.css`
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** agregamos a `styles/app.css` el bloque "Stats" de la decisión 5 y recompilamos. Ninguna página lo usa todavía. Van escritas a mano en `@layer components`, que se emite siempre, como el bloque "Incidents".

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — bloque "Stats".
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_app_css.py` — pruebas sobre el compilado (`tests/css_rules.py`).
- `AGENTS.md` — "Interfaz".

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": viñeta nueva junto a la del bloque "Incidents" con `c-stat`, `c-stat__label|value|note`, `c-stats-results` y `c-stats-toolbar`, qué hace cada una y que no usan media queries.
- `README.md` — sin cambios de documentación: no cambia nada visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias sobre el CSS compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `.c-stat__label` → color de `--c-muted`, `font-size:.8rem`, `font-weight:600`, `text-transform:uppercase`, `letter-spacing` en `em`.
  - `.c-stat__value` → `display:block`, `font-size:1.75rem`, `font-weight:700`, `line-height:1.2`, `margin-top:.25rem`, color de `--c-text`.
  - `.c-stat__note` → color de `--c-muted`, `font-size:.875rem`, `margin-top:.25rem`.
  - `.c-stats-results` → `display:flex`, `flex-direction:column`, `gap:1.5rem`.
  - `.c-stats-toolbar` → `display:flex`, `justify-content:flex-end`.
  - Borde: ninguna regla del bloque contiene `#` hexadecimal, `rgb(`, `hsl(` ni `px`, y ninguna de esas clases aparece dentro de una `@media`.
  - Borde: `.c-stat` no redefine `padding`, `border` ni `background` (los da `.c-card`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (solo CSS y pruebas).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_app_css.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.

**Lista para aprobar cuando:**
- El compilado tiene cada regla de la decisión 5 con esos valores, solo con tokens y `rem`, sin `px`, colores fijos ni media queries.
- `static/app.css` está recompilado en el mismo commit que la fuente y `test_build_css.py` pasa.
- Ninguna plantilla cambió.
- Documentación al día: `AGENTS.md` describe el bloque "Stats".

### Etapa 4 — Estadísticas extiende `layout.html`
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** cambiamos `stats.html` a `{% extends "layout.html" %}` y la armamos según las decisiones 4 a 7: tarjeta de filtros (Período, Persona y Filtro de Jira), `#stats-results` con el error, Exportar resumen, las 4 tarjetas de cifras y una tarjeta por tabla con `tables.table` y su CSV como botón. Migramos `stats_member.html`. Filtrar pasa a `forms.button` visible; el selector de persona conserva sus `hx-*` y `#member-detail` (el cambio de HTMX es la etapa 5). No cambian rutas, contexto, textos ni URLs.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — la migración.
- `src/radar_equipo/web/templates/stats_member.html` — macro de tabla y `text-muted`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_web.py` — estructura, tablas y botones.
- `tests/web/test_stats_cards_web.py` — tarjetas en `article.c-card.c-stat` dentro de `div.c-card-grid`.
- `tests/web/test_template_classes.py` — `stats.html` y `stats_member.html` en `MIGRATED_TEMPLATES`, `/stats` en `MIGRATED_PAGES`, páginas renderizadas y tablas por macro.
- `tests/web/test_layout_web.py` — `test_error_page_keeps_alert_message_with_pico_loaded` pasa a mirar `app.css` y `c-alert--danger`, con `period=all`.
- `tests/web/test_palette_css.py` — se borra `test_every_c_class_drawn_by_the_stats_page_has_a_rule_in_components_css` y su ayudante `stats_classes`.
- `AGENTS.md`, `README.md`.

Excede el tope de 8 archivos (son 10): uno es el CSS compilado, y `test_layout_web.py`, `test_palette_css.py` y `README.md` cambian pocas líneas. No se puede partir: una página carga Pico o Tailwind, nunca la mitad, y esas pruebas fallan apenas `/stats` deja Pico. Unas 450 líneas.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz":
  - Viñeta de tablas: "Configuración, Registros, Incidencias y Estadísticas la usan".
  - Viñeta de `components.css`: ya no lo carga ninguna página; se borra en la etapa 7.
  - Viñeta de `MIGRATED_TEMPLATES`: suma `stats.html` y `stats_member.html`.
  - Viñeta nueva de Estadísticas: `layout.html`, tarjeta de filtros, `#stats-results` con el error, Exportar resumen, `c-card-grid` de `article.c-card.c-stat`, una `section.c-card` por tabla con `c-card-header` y `tables.table`, `text-muted` en inactivos, alertas `danger`/`warning`.
- `README.md` — "Estilos": "Todas las pantallas usan ese archivo" en lugar de "Estadísticas sigue con Pico".

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML con `TestClient` y el doble de Jira) y las funcionales de la ruta, que ya existen.
- Crítica: no.
- Pruebas existentes que se ajustan **en el 🔴, nunca en el 🟢**:
  - `test_stats_cards_web.py`: `ARTICLE_PATTERN` busca `<article class="c-card c-stat">`; `GRID_MARKUP` pasa a `<div class="c-card-grid">`; las cifras se buscan en `<strong class="c-stat__value">3</strong>`.
  - `test_stats_web.py:495`: Filtrar es `c-btn c-btn--primary` dentro de `div.c-actions`.
  - `test_layout_web.py:161`: `/stats?period=all` → `400`, enlaza solo `/static/app.css` y muestra `p.c-alert.c-alert--danger[role="alert"]`; no hay `class="error"`.
  - El borrado en `test_palette_css.py` va también en el 🔴.
- Casos de prueba nuevos (se escriben primero):
  - `GET /stats` enlaza solo `/static/app.css`; `stats.html` y `stats_member.html` no tienen colores crudos, clases de Pico, `style=` ni `<style>`, y cada clase `c-*` suya existe en el compilado.
  - Las dos plantillas importan `tables`, usan `{% call tables.table(` y no contienen `<table`.
  - Páginas renderizadas sin clases prohibidas: `/stats` con datos y Jira; el parcial con `HX-Request` y `person_id`; `period=all` (`400`); Jira caído; sin Jira; con un inactivo con registros.
  - Estructura: el `h1` va antes de un `div.c-card-stack` cuyo primer hijo es `section.c-card[aria-labelledby="stats-filters-heading"]` (con `h2` "Filtros" y el formulario `GET` con los selectores `period`, `person_id` y `jira_filter`, en ese orden) y el segundo es el único `div#stats-results`.
  - Dentro de `#stats-results`, en orden: `div.c-stats-toolbar` con el enlace a `/stats/summary.json?period=…` (`c-btn c-btn--secondary c-btn--sm`, primer hijo `svg[data-icon="download"]`), `div.c-card-grid` con 4 `article.c-card.c-stat` y 5 `section.c-card` con `aria-labelledby` que apunta a su `h2` (ids de la decisión 4).
  - Cada tarjeta con CSV tiene `div.c-card-header` con el `h2` y un enlace `c-btn c-btn--success-soft c-btn--sm` a `/stats/export.csv?section=<sección>&period=…` con `svg[data-icon="download"]` antes de "Exportar CSV". La de Tickets de Jira no tiene CSV.
  - Cada tabla está en `div.c-table-wrap > table.c-table`, sin `overflow-auto`; la semanal tiene Semana, una columna por tipo y Total.
  - Miembros: la fila de un inactivo lleva `class="text-muted"` y las activas no tienen `class`; no aparece `inactive`.
  - Errores y avisos: con `period=all`, el error está en `p.c-alert.c-alert--danger[role="alert"]` dentro de `#stats-results` y no hay tarjetas ni tablas; con snapshot viejo, cada aviso está en `p.c-alert.c-alert--warning`; no hay `class="error"`.
  - Borde: sin Jira, la tarjeta de Jira muestra el motivo en `p.c-stat__note` sin `c-stat__value`, y la tarjeta de Tickets de Jira lo muestra en un `<p>`. Con snapshot truncado, la nota lleva el aviso.
  - Borde: sin personas, Miembros y Solicitantes muestran "Sin datos" en `<p>` y no hay `c-table-wrap` en esas tarjetas.
  - Borde: un nombre de persona o de solicitante con `<script>` sale escapado.
  - Siguen pasando (caracterización): los cuatro `hx-*` del selector de persona y el parcial; `<td class="c-nowrap">`; las opciones marcadas; los porcentajes con coma; los enlaces CSV y JSON con `period` y filtro.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_web.py tests/web/test_stats_cards_web.py tests/web/test_stats_summary_web.py tests/web/test_template_classes.py tests/web/test_layout_web.py tests/web/test_palette_css.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.
- Chrome sin interfaz (decisión 10) sobre `/stats` con datos, en claro y oscuro:
  - Ninguna hoja de Pico está cargada.
  - A 375 px, `document.documentElement.scrollWidth` ≤ 375; la tabla semanal se desplaza dentro de su `c-table-wrap`.
  - A 1280 px, las 4 tarjetas de cifras están en una fila y los tres selectores en la misma fila de filtros; a 375 px, una tarjeta por fila.
  - `strong.c-stat__value` mide 26.25px de letra y `p.c-stat__label` usa el color `muted` del tema.
  - La fila de un inactivo tiene el color `muted`.
- Manual (usuario): mirar la pantalla en escritorio y a 375 px, en claro y oscuro; cambiar de persona (sigue filtrando sin recargar); cambiar período o filtro de Jira y pulsar Filtrar; descargar un CSV y el JSON.

**Lista para aprobar cuando:**
- `stats.html` extiende `layout.html`; las dos plantillas están en `MIGRATED_TEMPLATES` y `/stats` enlaza solo `app.css`.
- Las 5 tablas las dibuja `tables.table`; las cifras están en `article.c-card.c-stat` dentro de `c-card-grid`; cada CSV es un botón `success-soft` con ícono en el `c-card-header` de su tarjeta.
- Los errores son `c-alert--danger` y los avisos `c-alert--warning`, dentro de `#stats-results`; el inactivo usa `text-muted`.
- Cifras, textos, URLs y el filtro por persona con HTMX funcionan igual que al terminar la etapa 1.
- Las pruebas ajustadas y el borrado en `test_palette_css.py` están en el commit 🔴.
- La verificación con Chrome sin interfaz da lo esperado y el usuario confirma la revisión visual.
- Documentación al día: `AGENTS.md` describe Estadísticas en Tailwind y `README.md` dice que todas las pantallas usan `app.css`.

### Etapa 5 — Filtros de Estadísticas con HTMX
**Estado:** ⬜ Pendiente
**Tanda:** 4

**Qué vamos a hacer:** aplicamos la decisión 8: el formulario filtra con HTMX al cambiar cualquier selector y reemplaza `#stats-results`; el selector de persona pierde sus `hx-*` y se actualiza con las personas del nuevo período (`hx-select-oob`); una persona que ya no está en el período vuelve a "Todos" en lugar de `400`; Filtrar queda en `<noscript>`; `show_stats` deja de responder el parcial y se va `id="member-detail"`.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — `hx-*` y `hx-select-oob` en el formulario, `select` de persona con `id="stats-person-filter"`, sin `hx-*` y siempre presente, Filtrar en `<noscript>`, sin `#member-detail`.
- `src/radar_equipo/web/routes_stats.py` — sin `is_partial`, `MEMBER_TEMPLATE` ni el import de `HTMX_REQUEST_HEADER`; `_pick_members` vuelve a "Todos" con una persona fuera del período; docstrings de `show_stats`, `_pick_members` y `_context`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_web.py` — atributos HTMX, Filtrar, `HX-Request`.
- `tests/web/test_stats_cards_web.py` — `test_htmx_person_partial_has_no_cards` pasa a "con `HX-Request` y persona hay 4 tarjetas".
- `tests/web/test_stats_summary_web.py` — `test_member_partial_does_not_query_jira` pasa a la prueba de caché.
- `AGENTS.md`, `README.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", viñeta de Estadísticas: formulario con `hx-get`, `hx-trigger="change"`, `hx-select`/`hx-target="#stats-results"`, `hx-swap="outerHTML"`, `hx-push-url="true"`; `/stats` sin parcial; Filtrar en `<noscript>`; un valor manipulado responde `400` también con HTMX.
- `README.md` — "Uso", Estadísticas: Período, Persona y Filtro de Jira se aplican al cambiarlos, sin recargar la página (hoy dice que solo el selector de persona); el selector de persona muestra las personas del período elegido y, si la persona elegida no está en él, la pantalla vuelve a "Todos".

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente y funcionales de la ruta.
- Crítica: no.
- Pruebas existentes que se ajustan **en el 🔴**:
  - `test_stats_web.py:416-420` y `:483`: el `select` de persona no tiene ningún `hx-*`.
  - `test_stats_web.py:240-266`: con `HX-Request` y `person_id` la respuesta es la página completa (`h1`, `#stats-results`, tarjetas y la tabla de miembros solo con esa persona); con `person_id` vacío, todas las personas.
  - `test_stats_web.py:495`: Filtrar (`c-btn c-btn--primary`) tiene como padre `noscript`, dentro de `div.c-actions`.
  - `test_stats_web.py:224-235` (`test_stats_rejects_person_filters_that_are_not_valid`): `person_id=abc` sigue en `400`; `person_id=<id inexistente>` pasa a `200` con "Todos".
  - `test_stats_web.py:526` (formulario sin `report`): ahora sí hay `select` de persona, solo con la opción "Todos".
  - `test_stats_cards_web.py:175`: con `HX-Request` y persona hay 4 tarjetas.
  - `test_stats_summary_web.py:220`: dos peticiones seguidas con `HX-Request` y personas distintas, dentro del TTL, hacen una sola búsqueda en Jira (`fake_jira.requests` con 1 elemento) y ambas muestran la tabla de Tickets de Jira.
- Casos de prueba nuevos (se escriben primero):
  - El `form` tiene `method="get"`, `action="/stats"`, `hx-get="/stats"`, `hx-trigger="change"`, `hx-target="#stats-results"`, `hx-select="#stats-results"`, `hx-swap="outerHTML"` y `hx-push-url="true"`, y no está dentro de `#stats-results`.
  - La página no contiene `id="member-detail"` y tiene un solo `id="stats-results"`.
  - `routes_stats` ya no tiene `MEMBER_TEMPLATE`.
  - El `form` tiene `hx-select-oob="#stats-person-filter"` y el `select` de persona tiene `id="stats-person-filter"`, fuera de `#stats-results`.
  - Persona fuera del período, página completa: un inactivo con registros solo en octubre de 2026 y `period=current_month&person_id=<su id>` → `200`, la tabla de miembros muestra a todos, el `select` marca "Todos" (`value=""` con `selected`) y no lista al inactivo; no hay alerta de error.
  - Lo mismo con `HX-Request` → `200`, la respuesta trae `#stats-results` con todos los miembros y el `select#stats-person-filter` actualizado (marca "Todos", sin el inactivo).
  - Cambio de período con `HX-Request`: `period=current_year` (donde el inactivo sí tiene registros) → el `select` de la respuesta lo lista; `period=current_week` → no.
  - Persona que sí está en el período, con `HX-Request` → su opción sale marcada y la tabla solo la muestra.
  - Errores: `person_id=abc` y `person_id=1.5` → `400` con "La persona elegida no es válida." (página completa y con `HX-Request`).
  - Borde: `period=all` con `HX-Request` → `400` (caracterización de la decisión 8), con el formulario, su `hx-*` y el `select` de persona solo con "Todos".
  - Siguen pasando: opciones marcadas, `open` por defecto, `range` con el período, enlaces CSV y JSON, la página sin `HX-Request`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_web.py tests/web/test_stats_cards_web.py tests/web/test_stats_summary_web.py tests/web/test_template_classes.py tests/unit/test_build_css.py`.
- Suite completa, `ruff`, `mypy` y `diff-cover`.
- Chrome sin interfaz (decisión 10), a 1280 px: con JavaScript, Filtrar no se ve y la fila de filtros no deja hueco a la derecha.
- Manual (usuario), con la app levantada: cambiar período, persona y filtro de Jira; solo cambian los resultados y la URL; Atrás vuelve al filtro anterior; elegir un inactivo y cambiar a un período sin sus registros deja "Todos" y el selector sin esa persona; con el teclado, el foco sigue en el selector tras cada cambio; con JavaScript desactivado, Filtrar aparece y funciona.

**Lista para aprobar cuando:**
- Cambiar cualquier selector filtra sin recargar y reemplaza solo `#stats-results`; la URL refleja los filtros.
- El `select` de persona no tiene `hx-*`, no existe `#member-detail` y `show_stats` no tiene rama de parcial.
- Filtrar está dentro de `<noscript>`.
- Cambiar de persona dentro del TTL no vuelve a consultar Jira.
- Al cambiar el período, el selector de persona muestra las personas del nuevo período; una persona que no está en él deja la pantalla en "Todos" (sin `400`); un `person_id` no entero sigue en `400`. El foco sigue en el `select` tras cada cambio.
- Documentación al día: `AGENTS.md` y `README.md` describen el filtro con HTMX de Estadísticas.

### Etapa 6 — `layout.html` es el esqueleto completo y se borra `base.html`
**Estado:** ⬜ Pendiente
**Tanda:** 5

**Qué vamos a hacer:** movemos todo `base.html` a `layout.html` (decisión 9) con un solo `<link rel="stylesheet" href="/static/app.css">`, sin `{% block styles %}` y sin `extends`, y borramos `base.html`. Lo que se ve no cambia: todas las páginas ya extienden `layout.html`.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/layout.html` — esqueleto completo.
- `src/radar_equipo/web/templates/base.html` — se borra.
- `src/radar_equipo/web/static/app.css` — recompilado (cambia el hash de las plantillas).
- `tests/web/test_layout_web.py` — pruebas del esqueleto.
- `tests/web/test_template_classes.py` — `COLOR_CHECKED_TEMPLATES` cambia `base.html` por `layout.html`.
- `AGENTS.md` — todas las menciones a `base.html`.

**Documentación (R-09):**
- `AGENTS.md`:
  - "Estructura": `layout.html` es el esqueleto de todas las páginas (se quita "el layout de Tailwind sobre `base.html`").
  - "Interfaz": "Convivencia Pico/Tailwind" se reemplaza por una viñeta corta (`layout.html` es el único esqueleto y enlaza solo `app.css`). Las viñetas de htmx-config, menú y tema pasan a decir `layout.html`.
- `README.md` — sin cambios de documentación: no menciona `base.html` y no cambia nada visible.

**Pruebas:**
- TDD: sí (las pruebas del esqueleto fallan hoy).
- Tipos exigidos: componente (render de plantillas y páginas).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `templates/base.html` no existe.
  - Ninguna plantilla de `templates/` contiene `base.html`.
  - `layout.html` empieza con `<!DOCTYPE html>`, no contiene `{% extends` ni `{% block styles %}` y tiene exactamente un `<link rel="stylesheet"`, a `/static/app.css`.
  - El cambio de `COLOR_CHECKED_TEMPLATES` va en el 🔴 (pasa: caracterización justificada).
  - Siguen pasando (caracterización): en cada página de `PAGES`, `main.container.c-container`, la `meta` de htmx-config, los 5 enlaces del menú con `aria-current`, el botón de tema con su `data-theme`, el `<head>` sin URLs de internet; `render_layout_probe`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (no hay `.py` de `src/` tocado).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_layout_web.py tests/web/test_template_classes.py tests/web/test_theme_web.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.
- `git grep -n "base.html" -- src tests tools AGENTS.md README.md` no devuelve nada.

**Lista para aprobar cuando:**
- `base.html` no existe y `layout.html` no extiende nada, tiene todo el esqueleto y un solo enlace a `app.css`.
- Todas las páginas responden igual (menú, tema, htmx-config, `main`) y la suite pasa.
- `static/app.css` está recompilado y `test_build_css.py` pasa.
- Documentación al día: `AGENTS.md` ya no menciona `base.html` ni la convivencia de dos layouts.

### Etapa 7 — Borrar Pico y `components.css`
**Estado:** ⬜ Pendiente
**Tanda:** 6

**Qué vamos a hacer:** borramos `static/pico.min.css`, `static/components.css` y `tests/web/test_palette_css.py`, y quitamos de las otras pruebas lo que solo existía por ellos (decisión 9). Ninguna plantilla cambia: no hay que recompilar.

**Archivos que se tocan:**
- `src/radar_equipo/web/static/pico.min.css` — se borra.
- `src/radar_equipo/web/static/components.css` — se borra.
- `tests/web/test_palette_css.py` — se borra entero.
- `tests/web/test_layout_web.py` — fuera `STYLESHEET_LINK`, `COMPONENTS_LINK`, `COMPONENTS_CSS`, `STYLE_SETS` (la prueba de "un solo juego de estilos" pasa a "cada página enlaza solo `/static/app.css`"), `test_pico_stylesheet_is_served_…`, `test_menu_row_gap_is_the_same_in_pico_and_tailwind` y `test_pico_theme_toggle_…`.
- `tests/web/test_components_web.py` — fuera `COMPONENTS_CSS` y `test_components_stylesheet_highlights_selection_with_has` (el implementer confirma antes que `test_app_css.py` ya prueba `:has()` sobre el compilado).
- `README.md`, `AGENTS.md`.

Excede las ~400 líneas (unas 1100), pero son borrados: 487 de `components.css`, unas 500 de `test_palette_css.py` y el minificado de Pico.

**Documentación (R-09):**
- `README.md` — "Requisitos": fuera la línea de Pico CSS. "Estilos" sin menciones a Pico.
- `AGENTS.md`:
  - "Estructura": `static/` queda con `htmx.min.js` y `app.css`.
  - "Interfaz": fuera las viñetas de `pico.min.css` (y cómo actualizarlo), de `components.css` (estilos propios, paleta "Grafito y ámbar", qué carga, densidad con `--pico-font-size`) y de los tokens `--c-header-*`; en las viñetas del menú y del tema se quitan las variantes "en Pico". La mención a `PICO_CLASSES` se mantiene.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales (estáticos servidos) y componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /static/pico.min.css` → `404`.
  - `GET /static/components.css` → `404`.
  - La carpeta `web/static/` contiene exactamente `app.css` y `htmx.min.js`.
  - Cada página de `PAGES` enlaza solo `/static/app.css` y no tiene `<style` (reemplaza la prueba con `STYLE_SETS`).
  - Siguen pasando: `test_tokens_css.py`, `test_app_css.py`, `test_template_classes.py` (con `PICO_CLASSES`) y `test_build_css.py`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (no hay `.py` de `src/` tocado).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_layout_web.py tests/web/test_components_web.py tests/web/test_tokens_css.py tests/web/test_app_css.py tests/web/test_template_classes.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.
- `git grep -n -i "pico\|components\.css" -- src tests tools README.md AGENTS.md` solo devuelve `PICO_CLASSES` y sus pruebas, la prueba del `404` y la mención a `PICO_CLASSES` en `AGENTS.md`.

**Lista para aprobar cuando:**
- `pico.min.css`, `components.css` y `test_palette_css.py` no existen y los dos estáticos responden `404`.
- Ninguna prueba lee `components.css` ni enlaza Pico; la suite pasa.
- Documentación al día: `README.md` ya no lista Pico y `AGENTS.md` no describe `pico.min.css` ni `components.css`.

## Riesgos y cosas a vigilar

- **Cambio del período por defecto.** Pasa de "últimos 30 días" a "Mes actual": los primeros días del mes la pantalla muestra pocas cifras. Lo dice el README y es lo pedido.
- **Pruebas con reloj real.** Con `period` las cifras dependen del día; toda prueba de Estadísticas debe usar un cliente con reloj fijo (`client_at_now`, `new_jira_client`). El revisor busca `new_client()` sin reloj en las pruebas tocadas de `/stats`.
- **Foco al reemplazar el selector de persona (etapa 5).** `hx-select-oob` reemplaza el `select` que el usuario acaba de usar. htmx restaura el foco por `id`; lo comprueba la prueba manual con teclado. Si no lo restaura, el implementer lo informa antes de seguir (alternativa: reemplazar solo las `<option>` con `hx-select-oob="#stats-person-filter:innerHTML"`).
- **Pruebas del 🔴 que tocan plantillas.** Si un 🔴 tuviera que tocar una plantilla, recompila en ese mismo commit.
- **Guardia `PICO_CLASSES`.** Sigue sirviendo para que nadie vuelva a escribir `grid`, `error` o `inactive`; no se borra en la etapa 7.
- **Tamaño de las etapas 1 y 4.** Pasan el tope de archivos; en la 4 los revisores pueden concentrarse en `stats.html`, `stats_member.html` y las dos pruebas de Estadísticas.
- **Chrome sin interfaz no disponible.** Si falta, el implementer lo dice y la revisión visual del usuario queda como única evidencia; el revisor baja la confianza.

## Fuera de alcance

- Cambiar cifras, columnas, el contrato `PeriodSummary` o el formato de los CSV y el JSON.
- Ofrecer "Todos" o períodos libres en Estadísticas, o cambiar `MAX_RANGE_DAYS`.
- Mostrar en pantalla las fechas exactas del período (los nombres de archivo y el pie de Jira con "Período seleccionado" las llevan).
- Cambiar el filtro de período de Registros.
- Gráficos en Estadísticas.
- Reescribir los comentarios de `styles/app.css` que nombran los selectores "de Pico".
- Cambiar el `responseHandling` global de htmx.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

Reporte de telemetría: `<dir>/vision-legacy/20261122_migrar-estadisticas.md`.

- Tanda 1 (base `cb3ff82`): E1 APROBADA — reviewer 0.88, test-reviewer 0.95. Cobertura global 99.70 % (base 99.79 %; baja por `optional_date` muerto, la E2 lo borra). Tiempos en el reporte.
- SHA base tanda 2: `8fe3294`
- Tanda 2 (base `8fe3294`): E2 APROBADA — reviewer 0.93, test-reviewer 0.95; E3 APROBADA — reviewer 0.90, test-reviewer 0.92. Cobertura global 99.79 %. Tiempos en el reporte.
- SHA base tanda 3: `2f64ee4`
- Tanda 3 (base `2f64ee4`): E4 APROBADA tras 1 rechazo (R-09) — reviewer 0.90, test-reviewer 0.92. Cobertura global 99.79 %. El usuario aprobó la base visual y pidió sumar contenido de Jira (se replanifica). Tiempos en el reporte.
