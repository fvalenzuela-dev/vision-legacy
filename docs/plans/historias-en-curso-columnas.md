# historias-en-curso-columnas — Historias en curso: En desarrollo, En QA, Bloqueadas y Total

**Rama sugerida:** `feature/estadisticas-tarjetas-historias` (rama ya activa, PR #14; este cambio va en la misma rama)
**Fecha:** 2026-11-22
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?
La tabla «Historias en curso» de Estadísticas pasa a mostrar Asignado · En desarrollo · En QA · Bloqueadas ·
Total · Finalizadas (período), y se quita «Otros». Total es la suma de las tres columnas de trabajo y la nota
dice «N En desarrollo · N En QA · N Bloqueadas». Así la tabla cuenta lo mismo que las tarjetas de la fila de
historias (En QA, En Desarrollo y Bloqueados) y deja de mostrar estados que nadie reconoce.

## Lo que sabemos hoy
- `jira/team_summary.py:30-39` define `BLOCKED_STATUS_NAMES`, `DEV_STATUS_NAMES`, `QA_STATUS_NAMES` y los
  buckets `DEVELOPMENT_BUCKET`, `QA_BUCKET`, `OTHER_BUCKET`.
- `StoryProgressRow` (`team_summary.py:91`) e `InProgressSummary` (`:101`) llevan `development`, `qa`, `other`
  y `total`. `_in_progress` (`:304`) solo mira historias de categoría `indeterminate`; `_story_bucket` (`:282`)
  las reparte en desarrollo, QA u «otros»; `total = buckets.total()`, así que hoy incluye «otros».
  Una historia «Bloqueado» en `indeterminate` hoy cae en «otros».
- `TeamSummary.blocked_stories` sale de `_blocked_stories_count` (`:205`): estado en `BLOCKED_STATUS_NAMES` en
  **cualquier** categoría. Alimenta la tarjeta «Bloqueados» (`stats_jira_view._story_cards`, `:203`).
- `stats_jira_view.py`: `ProgressRowView` (`:63`) tiene `other`; `_progress_row` (`:229`) lo formatea; la nota
  usa `ui_messages.STORIES_PROGRESS_NOTE` con `other` (`:262`).
- `stats.html:138-163`: encabezados con `ui.OTHERS_TAB_LABEL` e `ui.IN_PROGRESS_TOTAL_HEADING`, celdas
  `row.other` y `total.other`. `OTHERS_TAB_LABEL` también lo usa Incidencias (`routes_incidents.py:34`), así que
  se queda; `IN_PROGRESS_TOTAL_HEADING` solo lo usa esta tabla. `ui_messages.TOTAL_HEADING` («Total») ya existe.
- Usos de `other` del resumen de historias: `team_summary.py` (modelos, `_progress_row`, `_in_progress`),
  `stats_jira_view.py:235,263`, `stats.html:148,158`, `tests/unit/test_team_summary.py:361-418, 672-686`,
  `tests/web/test_stats_team_summary_web.py:46-60, 602-620`, `AGENTS.md` (Interfaz, viñeta del Resumen de Jira;
  Dominio, «Historias en curso» e «Historias bloqueadas») y `README.md` (Estadísticas). `PendingCounts.other`
  (tickets) es otra cosa y no se toca.
- `/stats/summary.json` sale de `PeriodSummary`, que no usa `TeamSummary`: no cambia.
- Las tarjetas En QA y En Desarrollo leen `in_progress.qa`/`development`; la prueba
  `test_story_cards_match_the_summary_and_the_story_tables` ya compara con las columnas 1 y 2 de la fila Total.

## Decisiones de diseño (fijas para todo el plan)
- **Clasificación de una historia de `stories_open`** (una sola función, en este orden):
  1. Estado en `BLOCKED_STATUS_NAMES` → **Bloqueadas**, en cualquier categoría.
  2. Si no, y su categoría es `indeterminate`: estado en `DEV_STATUS_NAMES` → En desarrollo; en
     `QA_STATUS_NAMES` → En QA.
  3. Lo demás no se cuenta (desde la etapa 3; ver abajo).
  Las tres listas son disjuntas; si algún día no lo fueran, gana Bloqueadas (va primero). Una prueba de
  caracterización vigila que sean disjuntas.
- **Un solo predicado** `_is_blocked_story(issue)` lo usan `_blocked_stories_count` y la clasificación (R-10), así
  `in_progress.blocked` y `blocked_stories` no pueden divergir.
- **Total** = En desarrollo + En QA + Bloqueadas, por fila y en la fila Total. Las filas se siguen ordenando por
  Total descendente y luego nombre.
- **Personas:** aparece quien tiene alguna historia en desarrollo, QA o bloqueada, o finalizadas en el período.
  Quien solo tenía «otros» y ninguna finalizada desaparece; si tiene finalizadas, sigue con ceros.
- **`other` se quita** de `StoryProgressRow` e `InProgressSummary` (etapa 3). Motivo: ninguna pantalla ni
  exportación lo lee después de la etapa 2 y mantenerlo sería un dato muerto que invita a sumarlo de nuevo.
- Textos: «Bloqueadas» es una constante nueva en `ui_messages.py`; el encabezado de la columna Total reutiliza
  `TOTAL_HEADING`; `IN_PROGRESS_TOTAL_HEADING` se borra en la etapa 2 (queda sin uso).
- **Por qué tres etapas:** el cambio completo toca 10 archivos y no cabe en una tanda (tope 8). Se separa en
  dominio (E1), pantalla (E2) y limpieza de «otros» (E3). Entre E1 y E3 la pantalla tiene estados intermedios
  coherentes pero no finales (ver Riesgos); el PR se integra solo al final.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: E2 y E1 juntas suman 9 archivos (tope 8). |
| 2 | 2 | Va sola: con E1 o E3 pasa de 8 archivos, y depende de que E1 esté aprobada (lee `blocked`). |
| 3 | 3 | Va sola: quita lo que E2 deja de leer; solo se juzga con E2 aprobada. |

## Etapas

### Etapa 1 — Bloqueadas y nuevo Total en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `blocked` a `StoryProgressRow` e `InProgressSummary`, con la clasificación de
«Decisiones de diseño» (bloqueada en cualquier categoría, gana a desarrollo y QA) y el predicado compartido
`_is_blocked_story`. `total` pasa a ser desarrollo + QA + bloqueadas, por fila y en la fila Total. En esta etapa
`other` sigue existiendo (historias `indeterminate` no reconocidas) porque la pantalla todavía lo muestra; deja de
entrar en `total`. Una persona con bloqueadas de categoría `new` o `done` ahora tiene fila.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — `BLOCKED_BUCKET`, `_is_blocked_story`, `_story_bucket`,
  `_progress_row`, `_in_progress` (ya no descarta antes de clasificar: la categoría se mira dentro de la
  clasificación), modelos con `blocked`, `total` sin «otros».
- `tests/unit/test_team_summary.py` — fixture nueva y casos de abajo; se ajustan las pruebas existentes de
  `in_progress` que esperan `total` con «otros».
- `tests/web/test_stats_team_summary_web.py` — solo `test_in_progress_stories_show_the_note_the_rows_and_the_total_row`
  cambia su expectativa (estado intermedio): Ana `1,1,0,2,1`, Zoe `0,0,1,0,1`, Total `1,1,1,2,2`.
- `AGENTS.md` — Dominio.

**Documentación (R-09):**
- `AGENTS.md` — «Dominio», viñetas «Historias en curso» (bloqueadas en cualquier categoría, total sin «otros»,
  `blocked` por fila) e «Historias bloqueadas» (quitar «no cambia `in_progress`»; decir que coincide con
  `in_progress.blocked` por el predicado común).
- `README.md` — sin cambios de documentación — la pantalla aún no muestra Bloqueadas; se documenta en E2.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`pytest`); la prueba web existente se ajusta.
- Crítica: no (cifras informativas, sin dinero ni autorización).
- Fixture `progress_issues()` en la prueba unitaria (valores distintos por columna: desarrollo 2, QA 3,
  bloqueadas 4, «otros» 1):
  - Ana (`ANA_ACCOUNT`): «En Desarrollo» `indeterminate`, «En QA» `indeterminate`, «QA» `indeterminate`,
    «Backlog» `new`, «En QA» `new`, «En desarrollo» `done`, «Bloqueado» `new`.
  - Bruno (`BRUNO_ACCOUNT`): « en desarrollo » `indeterminate`, «EN QA» `indeterminate`, «Revisión»
    `indeterminate`, « BLOQUEADA » `indeterminate`.
  - Zoe (`name="Zoe"`, `account="acc-zoe"`): «Bloqueado» `done`, «bloqueada» `indeterminate`.
  - Finalizadas: Ana 2, Bruno 1.
- Casos de prueba (se escriben primero):
  - `progress_issues()` → `in_progress` con `development=2, qa=3, blocked=4, other=1, total=9`.
  - `progress_issues()` → filas `Ana Gómez (1,2,1, other 0, total 4, fin 2)`, `Bruno Díaz (1,1,1, other 1,
    total 3, fin 1)`, `Zoe (0,0,2, other 0, total 2, fin 0)`, en ese orden; fila Total `(2,3,4, other 1, total 9,
    fin 3)`.
  - `progress_issues()` → `blocked_stories == in_progress.blocked == in_progress.total_row.blocked == 4`.
  - Una sola historia «Bloqueado» `new` de Ana → fila de Ana con `blocked=1, total=1`; `development` y `qa` en 0.
  - Una sola historia «Bloqueado» `indeterminate` → `blocked=1, other=0` (antes caía en «otros»).
  - Una historia «Revisión» `indeterminate` sola → `total=0` y `other=1` (estado intermedio).
  - Sin historias → fila Total `(0,0,0,0,0, fin 0)`.
  - Sin finalizadas utilizables → `finished=None` en filas y Total, `blocked` igual se calcula.
  - Caracterización (pasa desde el inicio): `BLOCKED_STATUS_NAMES`, `DEV_STATUS_NAMES` y `QA_STATUS_NAMES` son
    disjuntas de a pares.
  - Se mantienen verdes sin cambios: `test_blocked_story_stays_out_of_development_and_qa_buckets`,
    `test_unassigned_count_in_a_mix_leaves_in_progress_unchanged`, las de `blocked_of`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py tests/web/test_stats_team_summary_web.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=<base de la tanda> --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- Con `progress_issues()`, `in_progress` vale desarrollo 2, QA 3, bloqueadas 4 y total 9, y las filas y la fila
  Total son exactamente las del caso de prueba.
- `blocked_stories` y `in_progress.blocked` salen del mismo predicado `_is_blocked_story` (no hay dos
  comparaciones con `BLOCKED_STATUS_NAMES`) y valen lo mismo en la prueba.
- Una historia bloqueada en `indeterminate` cuenta en bloqueadas y no en «otros» ni en desarrollo o QA.
- `total` no incluye «otros» en ninguna fila ni en la fila Total.
- `stats.html`, `stats_jira_view.py` y `ui_messages.py` no cambian; la suite completa está verde.
- Documentación al día: `AGENTS.md` («Dominio») describe bloqueadas por fila, el nuevo total y la coincidencia
  con `blocked_stories`; README sin cambios (motivo declarado).

### Etapa 2 — Columnas nuevas en la tabla y la nota
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapa 1 aprobada.

**Qué vamos a hacer:** la vista y la plantilla dejan de leer `other`. `ProgressRowView` cambia `other` por
`blocked`; la tabla queda Asignado · En desarrollo · En QA · Bloqueadas · Total · Finalizadas (período); la nota
pasa a «N En desarrollo · N En QA · N Bloqueadas». Recompilamos `static/app.css` (cambió una plantilla).

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `ProgressRowView.blocked`, `_progress_row`, formato de la nota.
- `src/radar_equipo/web/ui_messages.py` — `BLOCKED_STORIES_HEADING = "Bloqueadas"`;
  `STORIES_PROGRESS_NOTE = "{development} En desarrollo · {qa} En QA · {blocked} Bloqueadas"`; se borra
  `IN_PROGRESS_TOTAL_HEADING`.
- `src/radar_equipo/web/templates/stats.html` — encabezados (`DEVELOPMENT_HEADING`, `QA_HEADING`,
  `BLOCKED_STORIES_HEADING`, `TOTAL_HEADING`, `FINISHED_IN_PERIOD_HEADING`) y celdas `blocked` en filas y Total.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py`.
- `tests/web/test_stats_team_summary_web.py` — `PROGRESS_HEADERS`, `PROGRESS_NOTE`, fixture y casos.
- `AGENTS.md`, `README.md`.

**Documentación (R-09):**
- `AGENTS.md` — «Interfaz», viñeta «Resumen de Jira en `stats.html`»: la nota «N En desarrollo · N En QA · N
  Bloqueadas», columnas nuevas, sin «Otros», y que la columna Bloqueadas de la fila Total coincide con la tarjeta
  Bloqueados.
- `README.md` — «Estadísticas» (párrafo del Resumen de Jira): «Historias en curso» muestra en desarrollo, en QA,
  bloqueadas y su total por asignado; las de otros estados no se muestran.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente/funcionales web (`TestClient`, `tests/web/`).
- Crítica: no.
- Fixture web (valores distintos: desarrollo 1, QA 2, bloqueadas 3): `story_replies()` con `STORIES_OPEN` =
  las cuatro de base (HIST-10 desarrollo, HIST-11 QA, HIST-12 Zoe «Review», HIST-13 Zoe «To do» `new`) más
  HIST-14 «En QA» `indeterminate` (Ana), HIST-40 «Bloqueado» `new` (Zoe), HIST-41 «Bloqueada» `indeterminate`
  (Zoe) y HIST-42 «Bloqueado» `indeterminate` (Ana).
- Casos de prueba (se escriben primero):
  - Fixture web → encabezados `["Asignado", "En desarrollo", "En QA", "Bloqueadas", "Total",
    "Finalizadas (período)"]`; filas `["Ana Pérez", "1", "2", "1", "4", "1"]`, `["Zoe", "0", "0", "2", "2", "1"]`,
    `["Total", "1", "2", "3", "6", "2"]`.
  - Fixture web → la nota dice «1 En desarrollo · 2 En QA · 3 Bloqueadas» y la tarjeta no contiene «Otros» ni
    «Total en curso».
  - Fixture web → tarjetas «En QA|2», «En Desarrollo|1», «Bloqueados|3»; cada una igual a su columna de la fila
    Total (índices 2, 1 y 3). Se amplía `test_story_cards_match_the_summary_and_the_story_tables` con la columna
    Bloqueadas.
  - Base sin bloqueadas → columna Bloqueadas en 0 en todas las filas y la nota dice «0 Bloqueadas».
  - Sin historias abiertas ni finalizadas → «Sin datos» y sin tabla (prueba existente, sigue verde).
  - Sección `stories_open` caída → alerta `danger` y sin tabla (prueba existente, sigue verde).
  - Nombre con `<script>` en una historia bloqueada → aparece escapado.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y `uv run python -m pytest tests/unit/test_build_css.py`.
- `uv run python -m pytest tests/web/test_stats_team_summary_web.py tests/web/test_template_classes.py`
- Suite completa con cobertura y `diff-cover` como en E1; `ruff` y `mypy src`.
- A mano (opcional): abrir `/stats` con Jira configurado y ver la tabla con las columnas nuevas.

**Lista para aprobar cuando:**
- La tabla muestra exactamente Asignado · En desarrollo · En QA · Bloqueadas · Total · Finalizadas (período), sin
  «Otros» ni «Total en curso», y con la fixture web da las filas del caso de prueba.
- La nota dice «1 En desarrollo · 2 En QA · 3 Bloqueadas» con la fixture web.
- Las tarjetas En QA, En Desarrollo y Bloqueados coinciden con las columnas de la fila Total.
- `stats_jira_view.py` y `stats.html` no leen `other`; la plantilla no cuenta ni suma, no usa `|safe` ni clases
  nuevas; `OTHERS_TAB_LABEL` sigue existiendo (Incidencias) e `IN_PROGRESS_TOTAL_HEADING` ya no existe.
- `static/app.css` recompilado y `test_build_css.py` verde; `styles/app.css` sin cambios.
- `/stats/summary.json` no cambia (sus pruebas siguen verdes sin tocarlas).
- Documentación al día: `AGENTS.md` («Interfaz», Resumen de Jira) y `README.md` («Estadísticas») describen las
  columnas nuevas y la nota.

### Etapa 3 — Las historias de otros estados dejan de contarse
**Estado:** ✅ Aprobada
**Tanda:** 3
**Depende de:** etapa 2 aprobada (nadie lee `other`).

**Qué vamos a hacer:** quitamos `other` de `StoryProgressRow` e `InProgressSummary` y `OTHER_BUCKET` del
resumen de historias. La clasificación devuelve «ningún grupo» para lo que no es desarrollo, QA ni bloqueada, y
esas historias no entran en ningún contador. Con eso, una persona que solo tenía «otros» y ninguna finalizada
deja de tener fila; si tiene finalizadas, sigue con ceros.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — modelos sin `other`, `_story_bucket` devuelve `str | None`,
  `_in_progress` ignora `None`; se borra `OTHER_BUCKET` si queda sin uso.
- `tests/unit/test_team_summary.py` — se quitan `other` de las expectativas y se agregan los casos de abajo.
- `AGENTS.md` — Dominio.

**Documentación (R-09):**
- `AGENTS.md` — «Dominio», viñeta «Historias en curso»: las de otros estados no se cuentan; quién tiene fila.
- `README.md` — sin cambios de documentación — E2 ya dice que las de otros estados no se muestran.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Carla (`name="Carla"`, `account="acc-carla"`) con solo «Revisión» `indeterminate` y sin finalizadas → no
    aparece en `in_progress.rows`.
  - Diego con solo «Revisión» `indeterminate` y una finalizada → fila `Diego (0,0,0, total 0, fin 1)`.
  - `progress_issues()` → filas y Total iguales a E1 pero sin `other`; Bruno sigue con total 3.
  - `StoryProgressRow` e `InProgressSummary` no tienen el campo `other`
    (`"other" not in StoryProgressRow.model_fields`, ídem `InProgressSummary`).
  - `PendingCounts.other` (tickets) sigue igual (pruebas existentes verdes).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py tests/web/test_stats_team_summary_web.py`
- `grep -n "other" src/radar_equipo/jira/team_summary.py` solo muestra lo de `PendingCounts`.
- Suite completa con cobertura y `diff-cover`; `ruff` y `mypy src`.

**Lista para aprobar cuando:**
- `StoryProgressRow` e `InProgressSummary` no tienen `other` y ningún archivo de `src/` lo lee para historias.
- Una persona con solo historias de otros estados y sin finalizadas no tiene fila; con finalizadas, tiene fila
  con ceros.
- `PendingCounts.other` y la nota de Tickets pendientes no cambian.
- Las pruebas web de E2 siguen verdes sin tocarlas.
- Documentación al día: `AGENTS.md` («Dominio») describe que los otros estados no se cuentan; README sin
  cambios (motivo declarado).

## Riesgos y cosas a vigilar
- Estados intermedios entre etapas: tras E1, la columna «Otros» sigue visible pero no entra en «Total en curso»;
  tras E2, puede quedar una fila con ceros de alguien que solo tenía «otros». Todo va en el mismo PR (#14) y se
  integra cuando E3 está aprobada; los revisores juzgan cada etapa contra sus propios criterios.
- Columnas cruzadas (por ejemplo, QA mostrado como desarrollo) → las fixtures dan valores distintos en cada
  columna (2/3/4 en dominio, 1/2/3 en la web).
- Bloqueadas y la tarjeta Bloqueados divergen → un solo predicado y una prueba de igualdad en dominio y web.
- Historias bloqueadas de categoría `done` en `stories_open` → cuentan como bloqueadas, igual que la tarjeta; es
  el criterio pedido.
- Olvidar recompilar el CSS en E2 → `test_build_css.py` falla.
- Sin cambios en JQL, caché ni `PAYLOAD_VERSION`: el número de búsquedas no cambia.

## Fuera de alcance
- `PendingCounts.other` y la nota de Tickets pendientes.
- `/stats/summary.json`, `PeriodSummary` y la arquitectura de la fase 2.
- Ajustar las listas de nombres de estado.
- Filtrar la tabla por el selector de persona.
- Estilos nuevos en `styles/app.css`.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261122_historias-en-curso-columnas.md`
- Tanda 1 (E1): base `f09c537` · E1 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte.
- SHA base de la tanda 2: `5a594b7`
- Tanda 2 (E2): base `5a594b7` · E2 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte.
- SHA base de la tanda 3: `f0eed9f`
- Tanda 3 (E3): base `f0eed9f` · E3 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99.82 % · tiempos en el reporte.
