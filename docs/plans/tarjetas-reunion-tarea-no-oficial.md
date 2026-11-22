# tarjetas-reunion-tarea-no-oficial — Tarjetas Reunión y Tarea no oficial en Estadísticas

**Rama sugerida:** `feature/estadisticas-tarjetas-historias` (ya creada y activa, PR #14; el trabajo sigue en ella)
**Fecha:** 2026-11-22
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?
En Estadísticas, la tarjeta **Warroom** muestra las emergencias del período: la cifra y una tabla con
las personas, la fecha, la duración y la descripción. Agregamos dos tarjetas iguales para los otros
tipos de registro: **Reunión** y **Tarea no oficial**. Así el equipo ve en un mismo lugar en qué se
fue el tiempo que no está en Jira. Para no copiar la tarjeta tres veces, primero generalizamos Warroom
y después sumamos las dos nuevas.

## Lo que sabemos hoy
- `build_warroom(session, report)` (`src/radar_equipo/web/stats_jira_view.py:314`) toma la cifra de
  `report.team.by_kind` (tipo `RecordKind.EMERGENCY`), lista hasta `PAGE_SIZE` (50) registros con
  `records.list_records(kind=EMERGENCY)` (ya excluye los borrados), arma las personas con
  `records.people_names_by_record` y escribe «y N más» con `ui_messages.WARROOM_MORE_TEXT`. Devuelve
  `Warroom(total, rows, more)` con filas `WarroomRow` (`stats_jira_view.py:94-108`).
- `show_stats` (`src/radar_equipo/web/routes_stats.py:341`) la pasa como `warroom`; `_context`
  (`routes_stats.py:255-284`) la publica a la plantilla.
- `stats.html:150-171`: `section[aria-labelledby=stats-unplanned-heading]` con el `h2` «Incidencias no
  planeadas» y, dentro, la `section.c-card[aria-labelledby=stats-warroom-heading]` (cabecera con `h2`
  y `strong.c-stat__value`; tabla `tables.table` Nombre · Fecha · Duración · Descripción; «Sin datos en
  el período.» si no hay filas). Se dibuja también sin Jira. Las macros de la página están arriba
  (`stats.html:6-24`: `export_button`, `story_card`, `stat_card`).
- Textos: `ui_messages.WARROOM_HEADING = "Warroom"`, `WARROOM_MORE_TEXT = "y {count} más"`
  (`ui_messages.py:258-261`) y `KIND_LABELS` (`ui_messages.py:44-48`: `meeting` → «Reunión»,
  `unofficial` → «Tarea no oficial»).
- Pruebas que fijan lo que se toca: `tests/web/test_stats_team_summary_web.py` (Warroom: `:250-312`,
  `:506-563`, orden `:879-990`, sección no planeada `:1094-1114`) y
  `tests/web/test_stats_layout_web.py:190-215` (hijos de `#stats-results`: tras la sección no
  planeada vienen exactamente `SECTION_COUNT` tarjetas `c-card`).
- `tests/unit/test_build_css.py` falla si cambia una plantilla sin recompilar `static/app.css`.
- `/stats/summary.json` y los CSV no usan Warroom y no cambian.

## Decisiones de diseño (fijas para las dos etapas)
- **Un solo armador:** `build_kind_records(session, report, kind) -> KindRecords` reemplaza a
  `build_warroom`, que desaparece (sin alias: un solo nombre evita dos caminos, R-10). `Warroom` y
  `WarroomRow` pasan a llamarse `KindRecords` y `KindRecordsRow`. `KindRecords` suma `heading_id` y
  `heading` a `total`, `rows` y `more`, así la macro no decide textos ni ids.
- **Ids y títulos** en una constante de módulo de `stats_jira_view.py` (mapa `RecordKind` →
  (sufijo del id, título)): `EMERGENCY` → `stats-warroom-heading` / `WARROOM_HEADING` (se conservan el
  id y el título de hoy); `MEETING` → `stats-meeting-heading` / `KIND_LABELS["meeting"]`;
  `UNOFFICIAL` → `stats-unofficial-heading` / `KIND_LABELS["unofficial"]`. Se reutiliza `KIND_LABELS`
  para no duplicar textos.
- `WARROOM_MORE_TEXT` pasa a `KIND_RECORDS_MORE_TEXT` (mismo texto «y {count} más»), porque ya no es
  solo de Warroom.
- **Macro** `kind_records_card(card)` en `stats.html` (junto a las demás macros): dibuja la
  `section.c-card[aria-labelledby=<heading_id>]` completa con el mismo marcado de hoy.
- **Contexto:** `warroom` (un `KindRecords` de `EMERGENCY`) se mantiene; la etapa 2 agrega
  `other_kind_records` (lista de `KindRecords`) en el orden de la constante
  `OTHER_KIND_CARDS = (RecordKind.MEETING, RecordKind.UNOFFICIAL)`. La plantilla solo itera.
- **Ubicación:** Warroom sigue dentro de «Incidencias no planeadas»; Reunión y Tarea no oficial van
  justo después de esa sección, como hermanas en `#stats-results` y antes de la tarjeta «Equipo»
  (`stats-team-heading`). Las tres se ven también sin Jira.
- Las cifras salen de `report.team.by_kind`; la plantilla no cuenta ni suma.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: es la generalización (refactor con prueba nueva) y su "antes" debe ser la base ya verificada; además, junto con la etapa 2 suman 10 archivos, por encima del tope de 8. |
| 2 | 2 | Va sola: agrega las tarjetas sobre lo que crea la etapa 1 y por sí sola ya ocupa 7 archivos. |

## Etapas

### Etapa 1 — Generalizar Warroom por tipo de registro
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** cambiamos `build_warroom` por `build_kind_records(session, report, kind)` y la
tarjeta de Warroom por la macro `kind_records_card`. La pantalla queda idéntica: Warroom muestra lo
mismo, con el mismo id y el mismo título. Es la base para sumar las otras dos tarjetas sin duplicar.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `KindRecords`, `KindRecordsRow`, la constante de ids y
  títulos y `build_kind_records`; se quitan `Warroom`, `WarroomRow` y `build_warroom`; docstring del
  módulo.
- `src/radar_equipo/web/ui_messages.py` — `WARROOM_MORE_TEXT` → `KIND_RECORDS_MORE_TEXT`.
- `src/radar_equipo/web/routes_stats.py` — `show_stats` llama a
  `build_kind_records(session, report, RecordKind.EMERGENCY)`; tipo de `warroom` en `_context`.
- `src/radar_equipo/web/templates/stats.html` — macro `kind_records_card(card)`; la tarjeta Warroom se
  dibuja con ella dentro de la sección no planeada.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py` (cambia
  solo el sello `inputs`).
- `tests/integration/test_kind_records.py` — nuevo (usa sesión SQLite en `tmp_path`, como el resto de
  `tests/integration/`).

**Documentación (R-09):**
- `AGENTS.md` — "Estructura" (línea de `stats_jira_view.py`: «tarjetas por tipo de registro» en vez de
  «Warroom») e "Interfaz", párrafo del resumen de Jira: la tarjeta Warroom sale de
  `build_kind_records(..., EMERGENCY)` y de la macro `kind_records_card`; `show_stats` sigue pasando
  `warroom`.
- `README.md` — sin cambios de documentación — la pantalla no cambia para quien la usa.

**Pruebas:**
- TDD: sí. El 🔴 falla con `AttributeError` sobre `build_kind_records` (o `KindRecords`) de
  `stats_jira_view`; importar el módulo, no el símbolo, para que cada prueba falle por separado.
- Tipos exigidos: integración con base (SQLite temporal) para `build_kind_records`; las pruebas web de
  Warroom existentes quedan como caracterización (deben seguir verdes sin tocarlas).
- Crítica: no.
- Casos de prueba (se escriben primero), con un período fijo y la fixture **1 emergencia, 2 reuniones y
  3 tareas no oficiales** dentro del período, más 1 reunión fuera del período y 1 reunión borrada:
  - `kind=MEETING` → `total == 2`, 2 filas, solo descripciones de reuniones, `more is None`,
    `heading == "Reunión"`, `heading_id == "stats-meeting-heading"`.
  - `kind=UNOFFICIAL` → `total == 3`, 3 filas, `heading == "Tarea no oficial"`,
    `heading_id == "stats-unofficial-heading"`.
  - `kind=EMERGENCY` → `total == 1`, `heading == "Warroom"`, `heading_id == "stats-warroom-heading"`.
  - La reunión borrada y la de fuera del período no aparecen en filas ni en el total.
  - Una fila trae fecha `dd/mm/aaaa`, «N min», las personas ordenadas por nombre y la descripción tal
    cual (el escape lo hace Jinja y ya lo vigilan las pruebas web).
  - Sin registros del tipo → `total == 0`, `rows == []`, `more is None`.
  - Borde: `PAGE_SIZE + 2` reuniones → 50 filas, `total == 52`, `more == "y 2 más"`.
- Si una prueba existente fija lo que cambia (por ejemplo, algo que importe `build_warroom` o
  `WARROOM_MORE_TEXT`), se ajusta en el commit 🔴.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/integration/test_kind_records.py tests/web/test_stats_team_summary_web.py tests/web/test_stats_layout_web.py tests/unit/test_build_css.py`
- Suite completa con cobertura y `uv run diff-cover coverage.xml --compare-branch=<base de la tanda> --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- `grep -rn "build_warroom\|WarroomRow\|WARROOM_MORE_TEXT" src tests` no devuelve nada.

**Lista para aprobar cuando:**
- `build_kind_records(session, report, kind)` existe, devuelve `KindRecords` con `heading_id`,
  `heading`, `total`, `rows` y `more`, y los casos de arriba pasan.
- `build_warroom`, `Warroom`, `WarroomRow` y `WARROOM_MORE_TEXT` ya no existen.
- `stats.html` dibuja Warroom con `kind_records_card` y la tarjeta no tiene marcado propio fuera de la
  macro.
- Todas las pruebas web de Warroom existentes pasan **sin modificarse** (mismo HTML visible).
- El id y el título siguen saliendo de la constante de `stats_jira_view.py`; la plantilla no tiene
  literales de id ni de título para estas tarjetas.
- `static/app.css` recompilado y `tests/unit/test_build_css.py` en verde.
- Documentación al día: `AGENTS.md` (Estructura e Interfaz) nombra `build_kind_records` y
  `kind_records_card`; `README.md` sin cambios — la pantalla no cambia.

### Etapa 2 — Tarjetas Reunión y Tarea no oficial
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapa 1 aprobada.

**Qué vamos a hacer:** `show_stats` arma también las tarjetas de `MEETING` y `UNOFFICIAL` y la
plantilla las dibuja con `kind_records_card`, una tras otra, justo después de la sección «Incidencias no
planeadas». Se ven con y sin Jira.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — constante `OTHER_KIND_CARDS`.
- `src/radar_equipo/web/routes_stats.py` — `show_stats` pasa `other_kind_records` (una por tipo de
  `OTHER_KIND_CARDS`); `_context` lo publica; docstring de `show_stats`.
- `src/radar_equipo/web/templates/stats.html` — tras la sección no planeada,
  `{% for card in other_kind_records %}{{ kind_records_card(card) }}{% endfor %}`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_team_summary_web.py` — pruebas nuevas de las dos tarjetas.
- `tests/web/test_stats_layout_web.py` — `test_results_hold_toolbar_cards_and_four_sections_in_order`
  pasa a esperar dos `section.c-card` más tras la sección no planeada (ajuste en el 🔴).

**Documentación (R-09):**
- `README.md` — párrafo de Estadísticas (hoy «…la tarjeta **Warroom** … y es lo último del bloque»):
  después de «Incidencias no planeadas» vienen las tarjetas **Reunión** y **Tarea no oficial**, con la
  misma forma que Warroom, también sin Jira.
- `AGENTS.md` — "Interfaz", párrafo del resumen de Jira: las dos tarjetas (`stats-meeting-heading`,
  `stats-unofficial-heading`), su ubicación fuera de `stats-unplanned-heading`, `OTHER_KIND_CARDS` y la
  clave de contexto `other_kind_records`; corregir «es lo último del bloque».

**Pruebas:**
- TDD: sí. El 🔴 falla por aserción (las secciones `stats-meeting-heading` y
  `stats-unofficial-heading` no existen) y, en la prueba de layout, por la lista de hijos.
- Tipos exigidos: funcionales web (request → HTML con `TestClient`, base SQLite temporal, Jira con
  `httpx.MockTransport` o no configurado).
- Crítica: no.
- Casos de prueba (se escriben primero), con la fixture **1 emergencia, 2 reuniones y 3 tareas no
  oficiales** en la semana, para detectar tarjetas cruzadas:
  - Sin Jira → la tarjeta Warroom muestra `1`, Reunión `2` y Tarea no oficial `3` en su
    `strong.c-stat__value`, y cada tabla tiene solo las descripciones de su tipo.
  - Títulos: `<h2 id="stats-meeting-heading">Reunión</h2>` y
    `<h2 id="stats-unofficial-heading">Tarea no oficial</h2>`; Warroom conserva «Warroom».
  - Encabezados de cada tabla nueva: Nombre · Fecha · Duración · Descripción.
  - Orden en la página: `stats-warroom-heading` < `stats-meeting-heading` <
    `stats-unofficial-heading` < `stats-team-heading`.
  - Las dos nuevas **no** están dentro de `section_of(html, "stats-unplanned-heading")`; Warroom sí.
  - Con Jira configurado (respuestas de historias) se ven igual y en el mismo orden, tras la sección
    no planeada.
  - Un tipo sin registros → su cifra es `0`, muestra «Sin datos en el período.» y no tiene `<table>`.
  - Una reunión borrada (`soft_delete_record`) no cuenta en la cifra ni aparece su persona.
  - Escape: una persona llamada `<script>alert(1)</script>` en una tarea no oficial y una descripción
    igual en una reunión aparecen escapadas en su tarjeta y nunca crudas en la página.
  - Borde: 52 reuniones → 50 filas más el encabezado y «y 2 más» en la tarjeta Reunión, sin «más» en las
    otras.
  - El selector de persona no filtra las tarjetas (con `person_id` de una persona, las cifras siguen
    siendo 1, 2 y 3).
  - `/stats/summary.json` y `/stats/export.csv` responden igual que antes (las pruebas existentes de
    esos endpoints siguen verdes sin tocarlas).
- Si una prueba existente fija lo que cambia (layout de `#stats-results`, «Warroom es lo último»), se
  ajusta en el commit 🔴.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_team_summary_web.py tests/web/test_stats_layout_web.py tests/unit/test_build_css.py`
- Suite completa con cobertura y `diff-cover` contra la base de la tanda (≥ 80 %); `ruff` y `mypy`.
- A mano (opcional): `uv run radar-equipo`, abrir `/stats` y ver Warroom, Reunión y Tarea no oficial
  una tras otra, en claro y en oscuro.

**Lista para aprobar cuando:**
- `/stats` muestra, en este orden, la sección «Incidencias no planeadas» con Warroom dentro y, después y
  fuera de ella, `section.c-card[aria-labelledby=stats-meeting-heading]` («Reunión») y
  `section.c-card[aria-labelledby=stats-unofficial-heading]` («Tarea no oficial»), antes de la tarjeta
  «Equipo».
- Con 1 emergencia, 2 reuniones y 3 tareas no oficiales, las cifras son 1, 2 y 3 y cada tabla lista solo
  sus registros; los borrados no cuentan.
- Las tres tarjetas salen de `kind_records_card` y de `build_kind_records`; no hay marcado ni lógica
  duplicados (R-10) y la plantilla no cuenta.
- Se ven también sin Jira.
- Nombres y descripciones se escapan.
- `/stats/summary.json` y los CSV no cambian.
- `static/app.css` recompilado y `tests/unit/test_build_css.py` en verde.
- Documentación al día: `README.md` (Estadísticas) y `AGENTS.md` (Interfaz) describen las dos tarjetas
  nuevas y su ubicación.

## Riesgos y cosas a vigilar
- Cambiar el id de Warroom rompería pruebas y enlaces → la constante conserva `stats-warroom-heading`.
- Tarjetas cruzadas (un tipo con los datos de otro) → la fixture usa cantidades distintas por tipo.
- Más consultas por página (dos `list_records` y dos `people_names_by_record` más) → son consultas
  locales a SQLite limitadas a 50 filas; no tocan Jira ni la caché.
- Olvidar recompilar el CSS → `tests/unit/test_build_css.py` lo detecta.

## Fuera de alcance
- Cambiar `/stats/summary.json`, los CSV o `PeriodSummary`.
- Cambiar la sección «Incidencias no planeadas» o su título.
- Filtrar las tarjetas por persona.
- Agregar CSV o paginación propia a las tarjetas.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261122_tarjetas-reunion-tarea-no-oficial.md`
- Tanda 1 (E1): base `9e90e1b` · E1 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte. Menores: borde exacto de PAGE_SIZE / PAGE_SIZE+1 sin prueba; docstring de show_stats (para E2).
- SHA base de la tanda 2: `2e1f11d`
- Tanda 2 (E2): base `2e1f11d` · E2 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte.
