# estadisticas-tarjetas-historias — Tarjetas de historias bajo Warroom en Estadísticas

**Rama sugerida:** `feature/estadisticas-tarjetas-historias` (ya creada y activa)
**Fecha:** 2026-11-22
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?
En Estadísticas, justo debajo de la tarjeta Warroom, agregamos una fila de cuatro tarjetas con cifras de
**historias** (`JIRA_JQL_HISTORY`): **Finalizados**, **En QA**, **En Desarrollo** y **Pendientes**. Así el
equipo ve de un vistazo cuántas historias cerró en el período, cuántas están en QA o en desarrollo y
cuántas esperan en «Por hacer» sin que nadie las haya tomado.

## Lo que sabemos hoy
- `build_team_summary` (`src/radar_equipo/jira/team_summary.py:330`) ya calcula casi todo:
  - `finished_count` (`team_summary.py:381`): historias finalizadas del período; es la cifra de la tarjeta
    «Historias finalizadas» del Resumen de Jira (`stats_jira_view.py:158-165`) y el número de filas de la
    tabla `stats-stories-finished-heading`.
  - `in_progress.qa` e `in_progress.development` (`team_summary.py:285-317`): historias de `stories_open`
    con categoría `indeterminate`, repartidas por nombre con `QA_STATUS_NAMES` y `DEV_STATUS_NAMES`
    (`team_summary.py:31-32`). Son los totales de las columnas «En QA» y «En desarrollo» de la fila Total
    de «Historias en curso».
  - Falta solo **Pendientes**: hoy `_in_progress` descarta las historias que no son `indeterminate`
    (`team_summary.py:301`).
- La JQL de `stories_open` sí trae las historias en categoría `new`: `build_open_jql`
  (`jira/jql.py:180`) usa `OPEN_CLAUSE = "statusCategory != Done"` (`jql.py:24`). **No hay que tocar la JQL
  ni la caché**: las historias «Por hacer» ya llegan en la sección y solo hay que contarlas.
- Un `JiraIssue` sin asignado tiene `assignee_account_id` y `assignee_name` en `None`: `client.py:336-346`
  los lee de `fields.assignee`, que Jira manda en `null`. Es el mismo criterio con que `_person_name`
  (`team_summary.py:182-186`) cae en «Sin asignar». `TO_DO_CATEGORY = "new"` ya existe (`team_summary.py:34`).
- La vista (`web/stats_jira_view.py`) arma `SummaryCard(label, value, note, footnote)` y `_figure(None)`
  escribe «—» (`stats_jira_view.py:119-121`). Sin `JIRA_JQL_HISTORY` la tarjeta de historias lleva valor
  `None` y la nota `STORIES_NOT_CONFIGURED_TEXT` (`stats_jira_view.py:158-163`). Sin Jira,
  `build_jira_summary` devuelve solo `problem` (`stats_jira_view.py:262-274`) y la plantilla no dibuja las
  tarjetas de historias (`stats.html:137`). Una sección caída o cortada ya muestra su alerta arriba, en
  el bloque del Resumen (`_alerts`, `stats_jira_view.py:134-148`), y en las tarjetas de historias.
- `stats.html:74-83` dibuja la grilla del Resumen (`div.c-card-grid` de `article.c-card.c-stat`); Warroom va
  en `stats.html:117-135` y las tarjetas de historias empiezan en `stats.html:137`.
- `/stats/summary.json` (`PeriodSummary`, `domain/summary.py`) no usa `TeamSummary`: no cambia.
- Cambiar una plantilla obliga a recompilar `static/app.css` (el sello hashea todas las plantillas;
  `tests/unit/test_build_css.py` lo vigila). No hace falta CSS nuevo.
- `test_stats_layout_web.py:193-206` fija los hijos de `#stats-results` con Jira **sin configurar**; la fila
  nueva no aparece en ese caso, así que esa prueba no cambia.

### Decisiones tomadas
- **Pendientes** = historias de `stories_open` con `status_category == "new"` y sin asignado
  (`assignee_account_id` y `assignee_name` vacíos). No se mira el nombre del estado: una historia
  «En QA» en categoría `new` y sin asignar cuenta como pendiente (no entra en En QA, que exige
  `indeterminate`).
- El conteo vive en el dominio: un campo nuevo `TeamSummary.unassigned_todo_stories: int | None`
  (`None` si `stories_open` no está disponible). No se cambia `InProgressSummary`, que describe solo las
  historias `indeterminate`.
- Sin Jira, la fila **no se dibuja** (igual que las tarjetas de historias de abajo).
- Sin `JIRA_JQL_HISTORY`, se dibujan las cuatro tarjetas sin cifra y con la nota
  `STORIES_NOT_CONFIGURED_TEXT`, como la tarjeta «Historias finalizadas» de arriba.
- Sección caída: la tarjeta que depende de ella muestra «—» (Finalizados depende de `stories_resolved`;
  En QA, En Desarrollo y Pendientes de `stories_open`). La alerta ya aparece arriba; no se repite por tarjeta.
- Sección cortada: se muestra la cifra parcial; el aviso `warning` de truncado ya aparece en el bloque del
  Resumen (mismo trato que las tarjetas existentes).
- La fila es un `div.c-card-grid` con `id="stats-stories-cards"`, sin título propio (el pedido no lo pide).
  Para no duplicar el `<article>` de la grilla del Resumen (R-10), extraemos una macro local
  `stat_card(card)` en `stats.html` y la usan las dos grillas.
- Textos (en `ui_messages.py`): se usan tal cual los del pedido. «En QA» reutiliza `QA_HEADING` (mismo
  texto, R-07); «Finalizados», «En Desarrollo» y «Pendientes» son constantes nuevas. Pendientes lleva la
  nota «Por hacer y sin persona asignada.» para que la cifra no se confunda con «Tickets pendientes».
  Ojo: «Finalizados» (masculino) y «En Desarrollo» (con mayúscula) difieren de «Historias finalizadas» y
  de `DEVELOPMENT_HEADING` («En desarrollo»); si el usuario prefiere alinearlos, es cambiar dos constantes.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: juntas con la etapa 2 suman 9 archivos distintos (tope 8). |
| 2 | 2 | Va sola: usa el campo de dominio de la etapa 1 y su revisión supone que ese conteo ya está aprobado. |

## Etapas

### Etapa 1 — Conteo de historias por hacer sin asignar en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos a `TeamSummary` el campo `unassigned_todo_stories: int | None` y lo
calculamos en `build_team_summary` sobre `issues.stories_open`: cuenta las historias con
`status_category == TO_DO_CATEGORY` y sin asignado. Sacamos la condición «sin asignado» a una función
`_is_unassigned(issue) -> bool` (ambos campos vacíos). Si la sección no está disponible, vale `None`.
Nada más cambia en `TeamSummary`.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — campo nuevo, `_is_unassigned` y el conteo.
- `tests/unit/test_team_summary.py` — casos nuevos.

**Documentación (R-09):**
- `AGENTS.md` — sección «Dominio», viñeta de `build_team_summary`: agregar una línea con «Historias por
  hacer sin asignar (`unassigned_todo_stories`): de `stories_open`, categoría `new` y sin `assignee`
  (cuenta e id vacíos); `None` si la sección no se usa».
- `README.md` — sin cambios de documentación: el campo aún no se ve en pantalla (lo documenta la etapa 2).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no (cifra informativa, sin dinero ni autorización).
- Casos de prueba (se escriben primero):
  - `stories_open` con una historia `new` sin asignado (`account=None`, sin nombre) → `unassigned_todo_stories == 1`.
  - Historia `new` con asignado (cuenta y nombre) → no cuenta (0).
  - Historia `new` con solo `assignee_name` o solo `assignee_account_id` → no cuenta (tiene asignado).
  - Historias `indeterminate` y `done` sin asignado → no cuentan.
  - Historia `new` sin asignado con estado «En QA» → cuenta como pendiente y **no** suma en `in_progress.qa`.
  - Mezcla de los casos anteriores (`in_progress_issues()` más dos `new` sin asignar) → 2, y
    `in_progress` queda igual que antes (no se altera el desglose existente).
  - `stories_open` vacía → 0.
  - `stories_open` en error y `skipped_section(SummaryReason.NO_HISTORY_JQL)` → `None`.
  - Las historias `new` sin asignar en `tickets_open` (no en `stories_open`) → no cuentan (decide la sección).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`

**Lista para aprobar cuando:**
- `TeamSummary` tiene `unassigned_todo_stories: int | None` y `build_team_summary` lo llena solo desde
  `stories_open`, contando categoría `new` sin `assignee_account_id` ni `assignee_name`.
- Con `stories_open` no disponible (error o `NO_HISTORY_JQL`) el campo vale `None`.
- `in_progress` (desarrollo, QA, otros, filas y Total) da exactamente lo mismo que antes para las mismas entradas.
- Ningún otro campo de `TeamSummary` cambia; `jira/jql.py`, `jira/incidents.py` y `domain/summary.py` no se tocan.
- Las pruebas nuevas fallan en el commit 🔴 (`AttributeError`/aserción sobre `unassigned_todo_stories`) y pasan en el 🟢.
- Documentación al día: `AGENTS.md` («Dominio», viñeta de `build_team_summary`) describe el conteo nuevo;
  `README.md` sin cambios (aún no es visible).

### Etapa 2 — Fila de cuatro tarjetas de historias bajo Warroom
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapa 1.

**Qué vamos a hacer:** en `stats_jira_view.py` agregamos a `JiraSummaryView` el campo
`story_cards: list[SummaryCard]` y una función `_story_cards(issues, team)` que arma, en este orden:
1. **Finalizados** → `_figure(team.finished_count)`.
2. **En QA** (`QA_HEADING`) → `_figure(team.in_progress.qa)` o «—» si `in_progress` es `None`.
3. **En Desarrollo** → `_figure(team.in_progress.development)` o «—».
4. **Pendientes** → `_figure(team.unassigned_todo_stories)` con la nota «Por hacer y sin persona asignada.».

Sin `JIRA_JQL_HISTORY` (`issues.stories_resolved.reason is SummaryReason.NO_HISTORY_JQL`, mismo criterio
que `_cards`), las cuatro van sin cifra y con la nota `STORIES_NOT_CONFIGURED_TEXT`. Sin Jira,
`story_cards` es `[]`. En `stats.html` extraemos la macro `stat_card(card)` (el `<article>` actual de
`stats.html:76-81`), la usamos en la grilla del Resumen y dibujamos, entre la sección Warroom y la tarjeta
«Historias finalizadas» y dentro del `{% if not jira_summary.problem %}`, un
`<div class="c-card-grid" id="stats-stories-cards">` con las cuatro tarjetas. La plantilla no cuenta ni
suma. Recompilamos `static/app.css` (cambió una plantilla; no hay CSS nuevo).

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `story_cards` en `JiraSummaryView` y `_story_cards`.
- `src/radar_equipo/web/ui_messages.py` — constantes nuevas: título «Finalizados», «En Desarrollo»,
  «Pendientes» y la nota «Por hacer y sin persona asignada.» (nombres en inglés, p. ej.
  `STORY_CARD_FINISHED_TITLE`, `STORY_CARD_DEVELOPMENT_TITLE`, `STORY_CARD_PENDING_TITLE`,
  `STORY_CARD_PENDING_NOTE`).
- `src/radar_equipo/web/templates/stats.html` — macro `stat_card` y la fila nueva bajo Warroom.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py`.
- `tests/web/test_stats_team_summary_web.py` — casos nuevos (y la constante `STORY_CARDS_ID`).

**Documentación (R-09):**
- `README.md` — párrafo de **Resumen de Jira** en Estadísticas (después de la frase de **Warroom**): la fila
  de cuatro tarjetas de historias, qué cuenta cada una (Pendientes: por hacer y sin asignar; foto del
  momento) y qué muestra sin `JIRA_JQL_HISTORY` o sin Jira.
- `AGENTS.md` — sección «Interfaz», viñeta «Resumen de Jira en `stats.html`»: la fila
  `div.c-card-grid#stats-stories-cards` bajo Warroom (orden, origen de cada cifra en `TeamSummary`, la
  macro `stat_card`, el trato sin `JIRA_JQL_HISTORY` y que sin Jira no se dibuja).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (prueba web con `TestClient` sobre `/stats` y `FakeJira`).
- Crítica: no.
- Casos de prueba (se escriben primero), con `story_replies()` y un `stories_open` propio que agregue
  historias `new` sin asignado (`issue_json(..., account_id=None, status_category="new")`):
  - Período semana con datos → `#stats-stories-cards` tiene 4 `article.c-card.c-stat` con rótulos, en
    orden, «Finalizados», «En QA», «En Desarrollo», «Pendientes» y sus cifras.
  - Finalizados es igual a la cifra de «Historias finalizadas» del Resumen y al número de filas de la tabla
    `stats-stories-finished-heading`; En QA y En Desarrollo son iguales a las celdas «En QA» y
    «En desarrollo» de la fila Total de `stats-stories-progress-heading`.
  - Pendientes cuenta solo las `new` sin asignar: con una `new` asignada (HIST-13, Zoe) y dos `new` sin
    asignar → «2», con la nota «Por hacer y sin persona asignada.».
  - La fila va después de la sección `stats-warroom-heading` y antes de `stats-stories-finished-heading`.
  - Sin `JIRA_JQL_HISTORY` → las 4 tarjetas sin `c-stat__value` y con la nota
    «Defina JIRA_JQL_HISTORY para ver las historias.».
  - `STORIES_OPEN` responde `503` → En QA, En Desarrollo y Pendientes muestran «—» y Finalizados su cifra.
  - `STORIES_RESOLVED` responde `503` → Finalizados «—» y las otras tres con cifra.
  - Sin Jira configurado → no hay `stats-stories-cards` en la página y Warroom sigue visible.
  - `stories_open` sin historias → En QA, En Desarrollo y Pendientes en «0».
  - La grilla del Resumen de Jira sigue con sus 4 tarjetas y el mismo HTML (la macro no cambia su salida;
    las pruebas existentes de `test_stats_team_summary_web.py` y `test_stats_cards_web.py` siguen verdes).
  - `tests/unit/test_build_css.py` pasa (sello al día tras recompilar).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y commitear `static/app.css`.
- `uv run python -m pytest tests/web/test_stats_team_summary_web.py tests/web/test_stats_layout_web.py tests/web/test_template_classes.py tests/unit/test_build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`
- Manual opcional: `uv run radar-equipo`, abrir `/stats` y ver la fila bajo Warroom.

**Lista para aprobar cuando:**
- Con Jira y `JIRA_JQL_HISTORY`, `/stats` muestra justo después de la sección Warroom un
  `div.c-card-grid#stats-stories-cards` con 4 `article.c-card.c-stat`: Finalizados, En QA, En Desarrollo y
  Pendientes, en ese orden.
- Finalizados coincide con «Historias finalizadas»; En QA y En Desarrollo coinciden con la fila Total de
  «Historias en curso»; Pendientes vale `TeamSummary.unassigned_todo_stories`.
- Sin `JIRA_JQL_HISTORY`, las 4 tarjetas no tienen cifra y llevan `STORIES_NOT_CONFIGURED_TEXT`; sin Jira, la
  fila no aparece; con una sección caída, solo sus tarjetas muestran «—».
- Las cifras salen de `stats_jira_view.py`; `stats.html` no cuenta ni suma, no usa `|safe` ni clases nuevas,
  y la grilla del Resumen y la fila nueva usan la misma macro `stat_card`.
- Los textos nuevos están en `ui_messages.py`; «En QA» reutiliza `QA_HEADING`.
- `static/app.css` está recompilado y `test_build_css.py` pasa; `styles/app.css` no cambia.
- `/stats/summary.json` y `PeriodSummary` no cambian.
- Documentación al día: `README.md` (Estadísticas, Resumen de Jira) y `AGENTS.md` («Interfaz», viñeta del
  Resumen de Jira en `stats.html`) describen la fila nueva.

## Riesgos y cosas a vigilar
- Los nombres de estado reales de QA y desarrollo pueden no coincidir con `QA_STATUS_NAMES` y
  `DEV_STATUS_NAMES` → las tarjetas usan las mismas listas que «Historias en curso», así que las cifras
  siempre coinciden con la tabla; ajustar las listas es otro trabajo.
- Una historia en un estado «por hacer» cuya categoría en Jira no sea `new` no cuenta como pendiente →
  es el criterio pedido (categoría, no nombre); se documenta.
- Snapshot de `stories_open` cortado (`truncated`) → la cifra es parcial; el aviso de truncado ya aparece
  arriba en el Resumen. No se agrega nota por tarjeta.
- Romper la grilla del Resumen al extraer la macro → las pruebas existentes de tarjetas
  (`test_stats_team_summary_web.py`, `test_stats_cards_web.py`, `test_stats_layout_web.py`) deben seguir verdes sin cambios.
- Olvidar recompilar el CSS → `test_build_css.py` falla.
- Sin cambios en JQL ni en `PAYLOAD_VERSION`: la caché y el número de búsquedas de Estadísticas siguen igual
  (las pruebas de búsquedas en frío no cambian).

## Fuera de alcance
- Cambiar la JQL, la caché o `PAYLOAD_VERSION`.
- Cambiar `/stats/summary.json` o `PeriodSummary`.
- Filtrar las tarjetas por el selector de persona.
- Ajustar las listas de nombres de estado.
- Estilos nuevos en `styles/app.css`.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261122_estadisticas-tarjetas-historias.md`
- Tanda 1 (E1): base `0a43dac` · E1 APROBADA (reviewer 0.92, test-reviewer 0.93) · cobertura global 99.82 % · tiempos en el reporte.
- SHA base de la tanda 2: `f3c1147`
- Tanda 2 (E2): base `f3c1147` · E2 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte.
