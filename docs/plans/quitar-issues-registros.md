# quitar-issues-registros — Registros sin vínculos a issues de Jira

**Rama sugerida:** `feature/quitar-issues-registros` (ya existe, creada desde `main` en `f0a5eb4`)
**Fecha:** 2026-11-21
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

**Registrar** sirve solo para anotar quién participó, en qué y cuándo. Quitamos de toda la app la vinculación de issues de Jira con los registros: el campo del formulario, la precarga por `issue_key`, la columna y el filtro de Registros, la columna del CSV, la tabla "Issues más frecuentes" de Estadísticas, los issues del resumen JSON y el enlace "Registrar tiempo" de Incidencias Jira. La pantalla de Incidencias, el cliente de Jira, la JQL y Sincronizar personas no cambian. Los vínculos que ya existen quedan guardados en la base, sin uso.

## Lo que sabemos hoy

- **Modelo.** `RecordIssue` (`models.py:101-111`, tabla `record_issue`, PK `record_id` + `issue_key`, `CHECK` de `relation`) usa `RELATION_VALUES` (`:18`) e `ISSUE_KEY_MAX_LENGTH` (`:24`), que nadie más usa. La migración `0001_initial.py:58-63` crea la tabla con literales y no importa el modelo. `migrations/env.py:18` usa `target_metadata=None`, así que desmapear no genera ninguna migración.
- **Dominio de registros** (`domain/records.py`): `MAX_ISSUES` e `ISSUE_KEY_PATTERN` (`:45-46`), `IssueRelation` (`:61-65`), `IssueLink` con su validador (`:79-102`), `RecordInput.issues` y `reject_repeated_issue_keys` (`:127, 135-141`), `normalize_issue_key` (`:144-146`), `_replace_links` borra e inserta `RecordIssue` (`:175-183`), el filtro `issue_key` de `list_records` (`:298, 309, 331-337`) e `issue_links_by_record` (`:362-374`). Importa `INVALID_ISSUE_KEY_MESSAGE` y `DUPLICATE_ISSUE_KEY_MESSAGE` (`messages.py:9-10`).
- **Hoy editar un registro borra sus vínculos y los vuelve a escribir** (`_replace_links`). Si el formulario deja de mandar issues antes de cambiar el dominio, editar borraría los vínculos guardados. Por eso las dos cosas van juntas (decisión 1).
- **Estadísticas.** `IssueStats`, `StatsReport.issues`, `_issues`, `TOP_ISSUES` y `BLOCKED_RELATION` (`domain/stats.py:16, 19, 23, 65-71, 89, 215-233, 280`). En la web: `StatsSection.ISSUES` y `_issues_table` (`routes_stats.py:65, 279-292, 317`), la tabla de `stats.html:119-142` y los textos `ISSUES_HEADING`, `BLOCKED_HEADING` e `ISSUE_HEADING` (`ui_messages.py:126, 138, 139`), que solo usa esa pantalla.
- **Resumen del período.** `SummaryIssueLink` y `SummaryRecord.issues` (`domain/summary.py:34-51, 108, 118-121`). Además `PeriodSummary.stats` es un `StatsReport`, así que `stats.issues` también forma parte del contrato. `SummaryTicket.issue_key` es la clave de los tickets del snapshot de Jira y **se queda**.
- **Web de Registros** (`routes_records.py`): `ISSUES_FIELD` y su error (`:40, 50`), `RecordForm.issue_key`/`issue_relation` (`:71-72`), `issue_rows` en `_render_form` (`:98-110`), lectura de `RecordIssue` en `_record_to_form` (`:138-149`), `_add_issue_key` y el parámetro `issue_key` de `GET /records/new` (`:158-196`), `issues` en `_build_record_input` (`:220-224`), el respaldo `ISSUES_FIELD` de `_validation_errors` (`:233`), `RecordFilters.issue_key` (`:342, 352`), `get_filters` (`:397, 411`), `RecordRow.issues` y su celda del CSV (`:433, 445`), `_build_rows` (`:453, 464`) y `_list_page` (`:478`).
- **Plantillas:** fieldset "Issues de Jira" de `record_form.html:56-68`; filtro de `records_list.html:28` y su disparador `keyup … from:#issue_key` (`:8`), el único campo de texto del filtro; columna de `records_table.html:13, 26`; enlace "Registrar tiempo" de `incidents.html:27` y su encabezado vacío (`:15`).
- **Textos:** `ui_messages.py:4-10, 54-60, 65, 78-80` (importa `MAX_ISSUES` e `IssueRelation`), `"Issues"` en `CSV_HEADERS` (`:109`) y `REGISTER_TIME_LINK` (`:166`).
- **`csv_export.py` no se toca:** es genérico y no conoce los issues. Las columnas del CSV salen de `CSV_HEADERS` y de `RecordRow.csv_cells`.
- **Precedente que seguimos:** el plan `configuracion-jira` (etapas 1 a 6) retiró las áreas de afuera hacia adentro y dejó `area` y `record.area_id` en la base sin mapear (`AGENTS.md`, "Base de datos"; `tests/area_sql.py` con SQL directo; `tests/integration/test_models.py:122-169`).
- **Contrato de la fase 2.** `AGENTS.md` ("Dominio") pide actualizar la arquitectura y el plan de la fase 2 si cambian los campos de `PeriodSummary`. No hay un plan de la fase 2 aparte: su diseño vive en `docs/architecture/radar-equipo.md` (cabecera `:5`; issues en `:16, 80, 86, 88, 96, 177`). El plan del MVP, `docs/plans/radar-equipo.md`, define el resumen en su etapa 17 (`:796-844`).
- **Pruebas que tocan issues de registros:** `tests/web/test_incidents_web.py:63-64`, `tests/web/test_stats_web.py:47, 54, 97`, `tests/integration/test_stats.py:19, 143, 162, 172, 232-279`, `tests/integration/test_summary.py:63, 113-115, 254`, `tests/integration/test_records.py:12, 28, 51-53, 71-92, 169-197, 252-268, 346-354`, `tests/web/test_records_list_web.py:39, 93-94, 139-154, 515-518`, `tests/web/test_record_form_web.py:12, 32-33, 60-61, 127-145, 162, 208-273, 287-304, 348-351` y `tests/integration/test_models.py:19, 27-28, 34, 201-223`.
- **Pydantic ignora los campos sobrantes** (`RecordInput` no fija `extra`). Cuando `RecordInput.issues` desaparezca, un `issues=[…]` que quede en una prueba se ignora sin error. Por eso las pruebas afirman la ausencia del campo y cada etapa limpia los `issues=` de sus archivos.
- **Lenguaje:** Python (skill `lang-python`). Comandos comunes de todas las etapas:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`

### Decisiones de diseño que fija este plan

Todas las etapas las respetan. Por eso, las etapas que las aplican en archivos distintos no dependen entre sí para revisarse.

1. **Vínculos: fuera del código, dentro de la base** (decidido por el usuario, como con `area`). Ninguna migración borra ni modifica `record_issue`. Desde la etapa 5, crear o editar un registro **no lee ni escribe** `record_issue`: los registros nuevos no tienen filas y los editados conservan las suyas. En la etapa 6 el modelo deja de mapear `RecordIssue`. Los registros solo se borran de forma lógica (`deleted_at`), así que la clave foránea de `record_issue` nunca estorba.
2. **De afuera hacia adentro.** Primero las pantallas que leen issues (Incidencias y Estadísticas), después el contrato del resumen, luego la lista y el formulario de Registros y al final el modelo y los mensajes. Cada etapa deja la app funcionando.
3. **Enlaces viejos.** `?issue_key=` en `/records`, `/records/export.csv` y `/records/new` se ignora sin aviso (FastAPI descarta los parámetros desconocidos): la página responde `200` como si no estuviera. Un `POST` con campos `issue_key`/`issue_relation` sobrantes se guarda igual. `/stats/export.csv?section=issues` pasa a `400`, como cualquier sección inválida.
4. **Contrato nuevo de `PeriodSummary`:** salen `stats.issues` y `records[].issues`. El resto de los campos no cambia. Un JSON descargado antes de este cambio trae esas claves y ya no coincide con el contrato.
5. **Filtro de Registros sin campo de texto.** El formulario de filtros queda con `hx-trigger="change"`: sin el campo de issue ya no hace falta esperar teclas.
6. **Errores del formulario.** Sin `ISSUES_FIELD`, un error de validación sin campo (`loc` vacío) cae en `INVALID_FORM_ERROR`, el texto genérico que ya existe.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Dos pantallas que dejan de leer issues, en archivos distintos (solo comparten bloques distintos de `ui_messages.py` y `README.md`): 7 archivos y unas 150 líneas. |
| 2 | 3 | Va sola por el tope: cambia el contrato `PeriodSummary` y la arquitectura de la fase 2 (8 archivos); con otra etapa lo pasa. |
| 3 | 4 | Va sola por el tope: 8 archivos (lista, filtro y CSV de Registros). |
| 4 | 5 | Va sola por el tope: 8 archivos y unas 500 líneas, casi todas pruebas borradas. |
| 5 | 6 | Va sola: retira lo que la etapa 5 deja sin uso (modelo y mensajes), así que su revisión depende de que la 5 esté aprobada. |

Tope por tanda (del encargo): 8 archivos distintos sin contar `docs/plans/` (pruebas, `README.md` y `AGENTS.md` incluidos) y menos de 600 líneas cambiadas.

## Etapas

### Etapa 1 — Incidencias Jira sin "Registrar tiempo"
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** quitamos de cada fila de tickets el enlace "Registrar tiempo", que abría `/records/new?issue_key=…`, y la columna con encabezado vacío que lo contenía. El resto de la pantalla (secciones, filtros, Refrescar, enlace a Jira) no cambia.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/incidents.html` — fuera el `<th></th>` (`:15`) y la celda del enlace (`:27`).
- `src/radar_equipo/web/ui_messages.py` — fuera `REGISTER_TIME_LINK`.
- `tests/web/test_incidents_web.py` — se quitan las aserciones del enlace (`:63-64`) y se agregan los casos nuevos.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Jira" (`:135-139`): la fila trae clave con enlace a Jira, resumen, estado, prioridad, creación y última actualización; fuera "**Registrar tiempo**, que abre el formulario con el issue precargado".
- `AGENTS.md` — sin cambios de documentación: no menciona el enlace.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient` con `FakeJira`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /incidents` con 3 tickets → el HTML no contiene `/records/new` ni "Registrar tiempo", y sigue teniendo `href="<JIRA_URL>/browse/OPS-1"` (y 2 y 3).
  - `GET /incidents` con tickets → el HTML no contiene `<th></th>`: cada tabla tiene solo los 6 encabezados con texto.
  - `not hasattr(ui_messages, "REGISTER_TIME_LINK")`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, abrir `/incidents`: las filas no tienen "Registrar tiempo" ni una columna vacía.

**Lista para aprobar cuando:**
- `/incidents` no muestra "Registrar tiempo" ni enlaces a `/records/new`, y la tabla no tiene una columna vacía.
- `grep -rn "REGISTER_TIME\|records/new" src/radar_equipo/web/templates/incidents.html src/radar_equipo/web/ui_messages.py` no devuelve nada.
- Las demás pruebas de Incidencias pasan sin cambios.
- Documentación al día: `README.md` ("Jira") ya no menciona "Registrar tiempo".

### Etapa 2 — Estadísticas sin "Issues más frecuentes" (pantalla y CSV)
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** quitamos la tabla "Issues más frecuentes" de Estadísticas y la sección `issues` de la exportación CSV. El dominio sigue calculando `report.issues` (se retira en la etapa 3); la pantalla deja de leerlo.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — fuera `StatsSection.ISSUES`, `_issues_table` y su entrada en `SECTION_BUILDERS`; el docstring del módulo deja de nombrar issues.
- `src/radar_equipo/web/templates/stats.html` — fuera la sección (`:119-142`).
- `src/radar_equipo/web/ui_messages.py` — fuera `ISSUES_HEADING`, `ISSUE_HEADING` y `BLOCKED_HEADING`.
- `tests/web/test_stats_web.py` — fuera `"issues"` de `SECTION_HEADERS` y `SECTION_FIRST_ROW` (`:47, 54`) y el `issues=` del fixture (`:97`); se agregan los casos nuevos.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso" → Estadísticas (`:89-93`): fuera "los 10 issues más frecuentes (con cuántos están bloqueados)" y `issues` de la lista de secciones del CSV.
- `AGENTS.md` — sin cambios de documentación: no describe las tablas de Estadísticas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats` con un registro en el período → el HTML no contiene "Issues más frecuentes" ni "Bloqueados".
  - `GET /stats` → no hay enlace con `section=issues`; siguen los de `by_kind`, `by_member`, `requesters` y `weekly`.
  - `GET /stats/export.csv?section=issues&from=…&to=…` → `400` con `ui_messages.INVALID_SECTION_ERROR`.
  - Las otras cuatro secciones del CSV siguen respondiendo `200` con sus encabezados y su primera fila (prueba parametrizada existente, sin `issues`).
  - `"issues" not in {section.value for section in routes_stats.StatsSection}` y `not hasattr(ui_messages, name)` para `ISSUES_HEADING`, `ISSUE_HEADING` y `BLOCKED_HEADING` (parametrizada).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, abrir `/stats`: después de "Solicitantes principales" viene la serie semanal.

**Lista para aprobar cuando:**
- `grep -n -i "issue" src/radar_equipo/web/routes_stats.py src/radar_equipo/web/templates/stats.html` no devuelve nada.
- `section=issues` responde `400` y las otras cuatro secciones siguen funcionando.
- `tests/web/test_stats_web.py` no pasa `issues=` a ningún registro.
- Documentación al día: `README.md` ("Uso", Estadísticas) ya no menciona los issues ni la sección `issues` del CSV.

### Etapa 3 — Contrato `PeriodSummary` sin issues
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** quitamos los issues del dominio de estadísticas y del resumen del período (decisión 4): `IssueStats`, `StatsReport.issues`, `_issues`, `TOP_ISSUES`, `BLOCKED_RELATION` y el import de `RecordIssue` en `stats.py`; `SummaryIssueLink`, `SummaryRecord.issues` y el uso de `issue_links_by_record` e `IssueRelation` en `summary.py`. El JSON de `/stats/summary.json` deja de traer `stats.issues` y `records[].issues`. Como es el contrato de la fase 2, actualizamos en la misma etapa la arquitectura, la nota del plan del MVP y `AGENTS.md`. Además creamos `tests/issue_sql.py` (como `tests/area_sql.py`) para insertar y leer vínculos heredados con SQL directo; lo usan esta etapa y las siguientes. `records.issue_links_by_record` se queda: lo usa la lista de Registros hasta la etapa 4.

**Archivos que se tocan:**
- `src/radar_equipo/domain/stats.py` — lo dicho arriba; el docstring del módulo dice que los empates se resuelven por nombre (ya no hay claves).
- `src/radar_equipo/domain/summary.py` — lo dicho arriba; el docstring de `SummaryRecord` deja de nombrar issues.
- `tests/issue_sql.py` — se crea: `insert_record_issue(session, record_id, issue_key, relation)` y `read_record_issues(session, record_id) -> list[tuple[str, str]]`, con `text(...)` y parámetros.
- `tests/integration/test_stats.py` — se borran las pruebas de issues (`:19, 143, 172, 232-279`), el `issues=` de `:162` y se agregan los casos nuevos.
- `tests/integration/test_summary.py` — el fixture (`:63`) deja de pasar `issues=` y carga un vínculo heredado con `insert_record_issue`; se ajustan `:113-115` y `:254` y se agregan los casos nuevos.
- `docs/architecture/radar-equipo.md`, `docs/plans/radar-equipo.md`, `AGENTS.md`, `README.md` — ver Documentación.

**Documentación (R-09):**
- `docs/architecture/radar-equipo.md`:
  - Cabecera: una línea fechada "Actualización 2026-11-21 (plan `quitar-issues-registros`, etapa 3)": el contrato `resumen_periodo` ya no trae `stats.issues` ni `records[].issues`; un JSON anterior no coincide con el contrato actual.
  - Requisitos (`:16`): los datos mínimos por registro ya no incluyen el vínculo a issues (el impacto sigue siendo texto libre).
  - Funcionalidades 1, 3 y 4 (`:80, 86, 88`): sin "issue de Jira validado", sin el botón "Registrar tiempo" y sin "issues más impactados".
  - "Servicio resumen del período" (`:96`): la lista de registros ya no trae claves de issues.
  - Modelo de datos (`:177` y "Decisiones del modelo"): `registro_issue` queda en la base como dato heredado, sin uso en la app y sin migración que la borre.
- `docs/plans/radar-equipo.md` — una línea fechada bajo la cabecera, como la de la arquitectura: el resumen de la etapa 17 ya no trae issues (ver plan `quitar-issues-registros`). No se reescriben las etapas históricas.
- `AGENTS.md` — "Dominio": `PeriodSummary` va "sin áreas ni issues".
- `README.md` — "Exportar resumen (JSON)" (`:105-108`): fuera "issues" de `stats` y "e issues con su relación" de `records`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base (SQLite temporal) y unitarias de los modelos Pydantic.
- Crítica: no (cambia la forma del contrato, no las cifras).
- Casos de prueba (se escriben primero):
  - `"issues" not in stats.StatsReport.model_fields` y `not hasattr(stats, name)` para `IssueStats` y `TOP_ISSUES`.
  - `"issues" not in summary.SummaryRecord.model_fields` y `not hasattr(summary, "SummaryIssueLink")`.
  - `compute_stats` sobre un período con un registro que tiene un vínculo heredado (cargado con `insert_record_issue`) → `model_dump()` no tiene la clave `issues`, y equipo, miembros y solicitantes dan las mismas cifras que sin el vínculo.
  - `build_period_summary` con ese registro → `model_dump()` no tiene `issues` en `stats` ni en ningún registro; las demás cifras (equipo 150 minutos-persona, miembros, solicitante `gerencia`, serie semanal) siguen iguales.
  - `GET /stats/summary.json` (prueba existente de `tests/web/test_stats_summary_web.py`) sigue `200` y se valida con `PeriodSummary`; según `grep`, ese archivo no fija claves de issues y no se toca.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, descargar `/stats/summary.json`: no aparece `issues` en `stats` ni en `records` (sí `issue_key` en `jira.tickets`).

**Lista para aprobar cuando:**
- `grep -n "RecordIssue\|IssueStats\|TOP_ISSUES\|BLOCKED_RELATION\|SummaryIssueLink\|issue_links_by_record\|IssueRelation" src/radar_equipo/domain/stats.py src/radar_equipo/domain/summary.py` no devuelve nada.
- El JSON del resumen no tiene `stats.issues` ni `records[].issues`, y el resto de los campos no cambia.
- `tests/issue_sql.py` existe y solo usa SQL con parámetros (sin el modelo `RecordIssue`).
- La arquitectura describe el contrato nuevo, deja constancia fechada del cambio y declara `registro_issue` como dato heredado; el plan del MVP tiene la nota fechada.
- Documentación al día: `docs/architecture/radar-equipo.md`, `docs/plans/radar-equipo.md`, `AGENTS.md` ("Dominio") y `README.md` ("Exportar resumen (JSON)") describen `PeriodSummary` sin issues.

### Etapa 4 — Lista, filtro y CSV de Registros sin issues
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** quitamos el filtro por issue, la columna "Issues de Jira" de la tabla y la columna "Issues" del CSV. En el dominio sale el parámetro `issue_key` de `list_records` y la función `issue_links_by_record`. El formulario de alta y edición se trata en la etapa 5.

**Archivos que se tocan:**
- `src/radar_equipo/domain/records.py` — fuera el parámetro `issue_key` de `list_records` (firma, docstring y cláusula `exists`) e `issue_links_by_record`. `normalize_issue_key` se queda: la usa `IssueLink` hasta la etapa 5.
- `src/radar_equipo/web/routes_records.py` — fuera `RecordFilters.issue_key` (y en `query_string`), el parámetro de `get_filters`, `RecordRow.issues` y su celda en `csv_cells`, el uso de `issue_links_by_record` en `_build_rows` (docstring incluido) y el argumento en `_list_page`.
- `src/radar_equipo/web/templates/records_list.html` — fuera el campo `issue_key` y el disparador `keyup … from:#issue_key` (decisión 5).
- `src/radar_equipo/web/templates/records_table.html` — fuera la columna.
- `src/radar_equipo/web/ui_messages.py` — `CSV_HEADERS` sin "Issues". `ISSUES_LEGEND` se queda: lo usa el formulario hasta la etapa 5.
- `tests/integration/test_records.py` — se borra `test_list_records_filters_by_issue_key` (`:346-354`) y se agregan los casos nuevos.
- `tests/web/test_records_list_web.py` — `"Issues"` sale de los encabezados esperados (`:39`); `test_list_filters_by_dates_and_issue` (`:139-154`) queda solo con fechas; el CSV de `:505-518` deja de pasar `issues=`; se agregan los casos nuevos.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso" → Registros (`:72-73`): los filtros son rango de fechas, tipo y persona.
- `AGENTS.md` — sin cambios de documentación: no describe filtros ni columnas de Registros.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base y funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `records.list_records(session, issue_key="PROJ-9")` → `TypeError` por argumento inesperado `issue_key`.
  - `not hasattr(records, "issue_links_by_record")`.
  - `GET /records` → el HTML no tiene `name="issue_key"`, `id="issue_key"`, `from:#issue_key` ni el encabezado "Issues de Jira".
  - Petición HTMX (`HX-Request`) a `/records` → la tabla parcial tampoco tiene la columna.
  - Un registro con un vínculo heredado (`insert_record_issue`, clave `PROJ-9`) → `GET /records` responde `200`, lista el registro y el HTML no contiene `PROJ-9`.
  - `GET /records?issue_key=PROJ-9` con dos registros (uno con el vínculo heredado) → `200` y lista los dos (el parámetro se ignora, decisión 3).
  - `GET /records/export.csv` → la primera fila es `CSV_HEADERS` sin "Issues" (7 columnas), cada fila tiene 7 celdas y `PROJ-9` no aparece.
  - Con 51 registros y `?issue_key=X&kind=meeting` → el enlace "Siguiente" no contiene `issue_key=` (`query_string` ya no lo arrastra).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, abrir `/records`, filtrar por fecha, tipo y persona (la tabla se actualiza al cambiar cada filtro) y exportar el CSV: no aparece ninguna columna de issues.

**Lista para aprobar cuando:**
- La lista, la tabla parcial y el CSV no muestran issues; `?issue_key=` se ignora sin error.
- El formulario de filtros sigue actualizando la tabla por HTMX al cambiar fechas, tipo o persona (`hx-trigger="change"`).
- `list_records` no acepta `issue_key` e `issue_links_by_record` ya no existe.
- La tabla `record_issue` no cambia (la etapa no escribe en ella).
- Documentación al día: `README.md` ("Uso", Registros) ya no menciona el filtro por issue.

### Etapa 5 — Formulario de registro sin issues (alta, edición, duplicar y precarga), conservando los vínculos
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** quitamos el fieldset "Issues de Jira" del formulario de alta, edición y duplicado, y la precarga por `?issue_key=`. Se mantienen Tipo, Fecha, Duración, Personas, Solicitante, Impacto y Descripción (decidido por el usuario). En el dominio sale todo lo de issues de `records.py` y `_replace_links` pasa a reemplazar solo las personas: crear o editar ya no lee ni escribe `record_issue`, así que un registro editado **conserva** sus vínculos heredados (decisión 1). Este cambio de dominio va en la misma etapa que el formulario: separado, editar borraría los vínculos.

**Archivos que se tocan:**
- `src/radar_equipo/domain/records.py` — fuera `MAX_ISSUES`, `ISSUE_KEY_PATTERN`, `IssueRelation`, `IssueLink`, `RecordInput.issues`, `reject_repeated_issue_keys`, `normalize_issue_key`, la parte de `RecordIssue` de `_replace_links` (renombrarla a `_replace_people` es opcional), los imports de `re`, `model_validator`, `ISSUE_KEY_MAX_LENGTH`, `RecordIssue` y de los dos mensajes, y las menciones a issues en docstrings.
- `src/radar_equipo/web/routes_records.py` — fuera `ISSUES_FIELD` y su entrada en `FIELD_ERRORS`, `RecordForm.issue_key`/`issue_relation`, `issue_rows`, la lectura de `RecordIssue` en `_record_to_form`, `_add_issue_key`, el parámetro `issue_key` de `show_record_form` (y su docstring), `issues` en `_build_record_input` y el import de `RecordIssue`. `_validation_errors` usa `INVALID_FORM_ERROR` cuando el error no tiene campo (decisión 6).
- `src/radar_equipo/web/templates/record_form.html` — fuera el fieldset (`:56-68`).
- `src/radar_equipo/web/ui_messages.py` — fuera `ISSUES_LEGEND`, `ISSUE_KEY_LABEL`, `ISSUE_RELATION_LABEL`, `RELATION_LABELS`, `INVALID_ISSUE_KEY_NOTICE`, `INVALID_ISSUES_ERROR` y los imports de `MAX_ISSUES` e `IssueRelation`.
- `tests/integration/test_records.py` — se borran las pruebas de issues (`:28, 51-53, 169-197`) y su parte en `:71-92` y `:252-268` (quedan las de personas); se agregan las de conservación.
- `tests/web/test_record_form_web.py` — se borran las pruebas de issues (`:32-33, 60-61, 127-145, 208-273`), su parte en `:162` y `:287-304` y los casos `issue_key` de `:348-351`; se agregan los casos nuevos.
- `tests/web/test_records_list_web.py` — el helper del formulario de edición (`:93-94`) deja de mandar `issue_key`/`issue_relation`; se agregan los casos de lista, edición y borrado con vínculos heredados.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso" → Registrar (`:64-70`): fuera "y hasta 10 issues de Jira con su relación", la frase de precarga con `?issue_key=PROJ-123` e "issues" de lo que copia Duplicar (queda "tipo, personas y descripción, con la fecha de hoy").
- `AGENTS.md` — sin cambios de documentación: la regla de datos de `record_issue` se documenta en la etapa 6, junto con el modelo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base y funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - **Dominio, ausencia:** `"issues" not in records.RecordInput.model_fields`; `not hasattr(records, name)` para `IssueLink`, `IssueRelation`, `MAX_ISSUES`, `ISSUE_KEY_PATTERN` y `normalize_issue_key` (parametrizada).
  - **Dominio, alta:** `create_record` → `SELECT count(*) FROM record_issue` sigue en 0.
  - **Dominio, conservación al editar:** registro con un vínculo heredado (`insert_record_issue`, `PROJ-9`, `blocked`) → `update_record` cambia personas y descripción → `read_record_issues` devuelve `[("PROJ-9", "blocked")]`.
  - **Dominio, borrado lógico:** `soft_delete_record` de ese registro → `deleted_at` queda fijado y el vínculo sigue en la tabla.
  - **Web, formulario:** `GET /records/new` y `GET /records/{id}/edit` → sin `name="issue_key"`, `name="issue_relation"` ni "Issues de Jira"; siguen los campos `kind`, `date`, `duration_min`, `person_ids`, `requester`, `impact` y `description`.
  - **Web, precarga ignorada:** `GET /records/new?issue_key=proj-7` → `200`, el HTML no contiene `PROJ-7` ni "no es válido y se ignoró". `?issue_key=<script>…` → `200` sin aviso.
  - **Web, duplicar y editar:** `?from_record=<id>` y `/records/{id}/edit` de un registro con vínculo heredado → el HTML no contiene `PROJ-9`; el resto de los datos se precarga como hoy.
  - **Web, alta con campos sobrantes:** `POST /records` válido con `issue_key=PROJ-1` e `issue_relation=related` → `303`, el registro existe y `record_issue` sigue vacía.
  - **Base con filas heredadas (pedido del orquestador):** con un registro que tiene un vínculo heredado, `GET /records` → `200` y lo lista; `POST /records/{id}` (editar) → `303` y `read_record_issues` no cambia; `POST /records/{id}/delete` → `303`, el registro sale de la lista y el vínculo sigue en la tabla. Una prueba por comportamiento.
  - **Textos:** `not hasattr(ui_messages, name)` para los seis textos que salen (parametrizada).
  - Los errores existentes (sin descripción, duración fuera de rango, persona inactiva) siguen dando sus textos (pruebas existentes).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- Sobre una **copia** de una base con vínculos: editar y borrar un registro desde la app y confirmar con `sqlite3 <copia> "select * from record_issue"` que las filas no cambiaron.

**Lista para aprobar cuando:**
- El formulario de alta, edición y duplicado tiene Tipo, Fecha, Duración, Personas, Solicitante, Impacto y Descripción, y nada de issues; `?issue_key=` se ignora sin aviso.
- Crear un registro no escribe en `record_issue`; editar y borrar uno con vínculos heredados los conserva (pruebas con SQL directo).
- `grep -rn "issue" src/radar_equipo/domain/records.py src/radar_equipo/web/routes_records.py src/radar_equipo/web/templates/record_form.html` no devuelve nada, y `grep -n -i "issue" src/radar_equipo/web/ui_messages.py` tampoco.
- `grep -rn "issues=\|issue_relation\|IssueLink\|IssueRelation" tests` no devuelve nada.
- Documentación al día: `README.md` ("Uso", Registrar) ya no menciona issues ni la precarga por `issue_key`.

### Etapa 6 — Modelo y mensajes sin `RecordIssue` (los datos quedan en la base)
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** dejamos de mapear `RecordIssue` en `models.py` y borramos `RELATION_VALUES` e `ISSUE_KEY_MAX_LENGTH`, que solo usaba esa clase. Quitamos de `messages.py` `INVALID_ISSUE_KEY_MESSAGE` y `DUPLICATE_ISSUE_KEY_MESSAGE`, sin uso desde la etapa 5. **No** se crea ninguna migración: la tabla `record_issue` sigue en la base con sus datos y su `CHECK` (decisión 1). Si quedó alguna referencia, mypy y las pruebas la delatan.

**Archivos que se tocan:**
- `src/radar_equipo/models.py` — fuera `RecordIssue`, `RELATION_VALUES` e `ISSUE_KEY_MAX_LENGTH`; el docstring del módulo (o el de `Record`) dice que la tabla `record_issue` existe en la base como dato heredado y no se mapea a propósito.
- `src/radar_equipo/messages.py` — fuera las dos constantes.
- `tests/integration/test_models.py` — `test_record_issue_rejects_unknown_relation` y `test_record_issue_rejects_same_key_twice_in_a_record` (`:201-223`) pasan a SQL directo con `insert_record_issue`; fuera `VALID_RELATION`/`INVALID_RELATION`/`ISSUE_KEY` si quedan sin uso; se agregan los casos nuevos. La lista de tablas de `:14-22` no cambia.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Base de datos": "La tabla `record_issue` (vínculos de registros con issues de Jira) queda en la base como dato heredado: el modelo no la mapea y ninguna migración la borra ni la modifica. Los registros solo se borran de forma lógica, así que su clave foránea no estorba". Se puede fundir con la línea de `area` en una sola.
- `README.md` — sin cambios de documentación: no hay efecto visible para el usuario (lo visible ya se documentó en las etapas 1 a 5).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `not hasattr(models, name)` para `RecordIssue`, `RELATION_VALUES` e `ISSUE_KEY_MAX_LENGTH` (parametrizada), y `"record_issue" not in models.Base.metadata.tables`.
  - `not hasattr(messages, name)` para `INVALID_ISSUE_KEY_MESSAGE` y `DUPLICATE_ISSUE_KEY_MESSAGE`.
  - Caracterización (pasan desde el inicio; el `implementer` lo justifica): después de `upgrade_to_head`, la tabla `record_issue` existe con sus columnas (`PRAGMA table_info`); un `relation = 'other'` por SQL directo → `IntegrityError`; la misma clave dos veces en un registro → `IntegrityError`; un vínculo heredado sobrevive a crear otro registro, editar el suyo y borrarlo de forma lógica por el dominio.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes (`mypy src` sin errores confirma que no queda ninguna referencia).
- `ls migrations/versions` sigue mostrando solo `0001_initial.py`.

**Lista para aprobar cuando:**
- `grep -rnE "RecordIssue|IssueLink|IssueRelation|IssueStats|SummaryIssueLink|MAX_ISSUES|issue_links_by_record|normalize_issue_key|REGISTER_TIME|ISSUES_LEGEND|issue_relation|ISSUE_KEY_|DUPLICATE_ISSUE" src` no devuelve nada, y `record_issue` solo aparece en el docstring de `models.py` y en la migración `0001_initial.py`.
- Lo que queda con "issue" en `src` es del lado de Jira y se queda a propósito: `jira/`, `JiraSnapshot.issues_json`, `SummaryTicket.issue_key` y `ticket.issue_key` en `incidents.html`.
- No hay migraciones nuevas y las pruebas con SQL directo demuestran que los vínculos heredados se conservan.
- Documentación al día: `AGENTS.md` ("Base de datos") explica que `record_issue` queda en la base sin mapear.

## Riesgos y cosas a vigilar

- **Editar borra los vínculos si el formulario cambia antes que el dominio** → la etapa 5 hace las dos cosas juntas y lo prueba con SQL directo.
- **Pydantic ignora campos sobrantes:** un `issues=[…]` olvidado en una prueba pasa en silencio y la vuelve engañosa → las pruebas afirman `"issues" not in model_fields` y el criterio de la etapa 5 exige `grep` vacío en `tests`.
- **Consumidores del JSON del resumen** (fase 2 o archivos ya descargados) esperan `stats.issues` y `records[].issues` → nota fechada en la arquitectura y en el plan del MVP; la fase 2 aún no existe, así que no hay código que romper.
- **Marcadores o enlaces viejos** con `?issue_key=` → se ignoran sin error (decisión 3). `/stats/export.csv?section=issues` pasa a `400`, igual que con `areas`.
- **Filtro de Registros:** al quitar el único campo de texto, el `hx-trigger` con `from:#issue_key` apuntaría a un elemento inexistente → la etapa 4 lo deja en `change` y lo prueba.
- **Clave foránea de `record_issue`:** si algún día se agrega un borrado físico de registros, la fila heredada lo impediría (`foreign_keys=ON`) → queda escrito en `AGENTS.md` (etapa 6).
- **`downgrade` de la migración** sigue borrando `record_issue`, como siempre → no cambia; nadie lo usa sobre datos reales.
- **Cobertura del diff:** casi todo el diff son líneas borradas; las líneas nuevas (helper de pruebas, respaldo de `_validation_errors`) quedan cubiertas por los casos de cada etapa.

## Fuera de alcance

- Borrar la tabla `record_issue` o sus datos, o escribir cualquier migración.
- La pantalla de Incidencias Jira (salvo el enlace), el cliente de Jira, la JQL, la caché y Sincronizar personas.
- Cambiar los campos que se mantienen en el formulario (Tipo, Fecha, Duración, Personas, Solicitante, Impacto y Descripción).
- Tocar `csv_export.py` (no conoce los issues).
- Reescribir las etapas históricas de `docs/plans/radar-equipo.md` o `docs/plans/configuracion-jira.md`.
- Cualquier parte de la fase 2.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261121_quitar-issues-registros.md`.
- Tanda 1 (base `b5114b1`): E1 APROBADA (reviewer 0.93, test-reviewer 0.95) · E2 APROBADA (reviewer 0.93, test-reviewer 0.95) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: `README.md:90` quedó con una línea corta tras el reflujo; `test_incidents_tables_have_no_empty_header` cuenta `<th>`/`<table>` literales; la fixture de stats ya no tiene registros con issues.
- Tanda 2 (base `1d9d9a2`): E3 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: la arquitectura ya describe el estado final (se cumple al cerrar E4 y E5); `read_record_issues` de `tests/issue_sql.py` aún sin uso (lo usa E5); solapamiento leve entre pruebas de áreas e issues en `test_summary.py`.
- Tanda 3 (base `918f751`): E4 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: ninguna prueba afirma `hx-trigger="change"` en Registros; `ISSUE_HEADER` de la prueba duplica `ui_messages.ISSUES_LEGEND` (desaparece en E5).
- Tanda 4 (base `baae8cd`): E5 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Incluye el menor de E4 (`2ff075b`, aserción `hx-trigger="change"`). Menores: el `grep` sobre `tests` del criterio deja 4 coincidencias, todas aserciones de ausencia o campos sobrantes del `POST` (cumple el espíritu); `_validation_errors` podría no depender de la clave `""`; la aserción `count_record_issues == 0` al crear es débil por sí sola.
- Tanda 5 (base `e19f29c`): E6 APROBADA (reviewer 0.92, test-reviewer 0.93) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: la prueba de borrado lógico en `test_models.py` usa el ORM (el dominio ya lo cubre `test_records.py`); `alembic check` no funciona porque `migrations/env.py` no define `target_metadata`; si algún día se configura, el autogenerate propondría borrar `record_issue`, `area` y `record.area_id`.
