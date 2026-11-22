# historias-por-ingeniero — Pantalla Historias: historias de Jira por ingeniero

**Rama sugerida:** `feature/historias-por-ingeniero` (ya creada, base `main` en `2060abd`)
**Fecha:** 2026-11-22
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Sumamos una pantalla **Historias** (`/history`) que funciona como Incidencias, pero con las
historias de Jira (`JIRA_JQL_HISTORY`) en vez de los tickets (`JIRA_JQL`). Las historias se
reparten en pestañas, una por ingeniero activo, más «Sin asignar» y «Otros». Así el equipo ve en
un solo lugar qué historias tiene cada persona, de qué épica son y si hay un comentario nuevo
que responder. Reutilizamos el servicio, la caché, las pestañas y la tabla de Incidencias, sin
copiar código.

## Lo que sabemos hoy

- **Ruta de Incidencias:** `src/radar_equipo/web/routes_incidents.py`. `show_incidents`
  (`:150`) valida el filtro con `parse_offered_filter` (`:57`) contra `INCIDENT_FILTERS` (`:36`),
  llama a `service.get_incidents(jira_filter, None, None)` y dibuja con `_render` (`:117`).
  `_render` arma un contexto con el error (`connection.error_text`), `incident_tabs`, las
  etiquetas `tab_label` (`:89`, usa `short_person_name`), `format_ticket_date` (`:77`), los
  ayudantes de enlaces y `not_configured`; responde `400` si no hay vista.
- **Plantilla de Incidencias:** `src/radar_equipo/web/templates/incidents.html`. La macro local
  `ticket_rows` (`:5-41`) dibuja «Sin tickets.» o la tabla de 8 columnas; las celdas de clave
  (`:20`) y de comentario (`:36`) son las que también necesita Historias. El bloque
  `#incident-results` (`:60-82`) dibuja el error, «Jira no está configurado.», los avisos y las
  pestañas (con `forms.tabs`), incluida la pestaña `outside` con un `div.c-ticket-group` y un
  `h3` por grupo.
- **Servicio:** `src/radar_equipo/jira/incidents.py`. `IncidentService.get_incidents` (`:357`)
  lee `settings.jira_jql`, arma la JQL con `build_filter_clause` y `build_final_jql`, pasa por
  `_cached_payload` (`:480`, caché por JQL final en `jira_snapshot`, TTL `JIRA_CACHE_TTL_MIN`,
  `/myself` + búsqueda, dato viejo si Jira falla) y arma la vista con `_build_view` (`:578`).
  `IncidentsView` (`:139`) no dice **por qué** no está configurada; `SummarySection` sí (`reason`,
  `SummaryReason.NO_JIRA` / `NO_HISTORY_JQL`, `:155`).
- **Historias ya se consultan** en `get_summary_issues` (`:403`) con `JIRA_JQL_HISTORY` y
  `build_open_jql`; la JQL de abiertos con la base de historias es la misma que daría el filtro
  `open` sobre esa base, así que Historias (`open`) y la tarjeta «Historias en curso» de
  Estadísticas **comparten snapshot**.
- **La búsqueda ya trae la épica y el comentario:** `JiraIssue.epic_key`, `epic_summary`
  (`jira/client.py:153-154`) y `last_comment` se piden en `SEARCH_FIELDS` para cualquier JQL.
  Por eso **no sube `PAYLOAD_VERSION`** (sigue en 6): el payload no cambia.
- **Pestañas:** `incident_tabs(view)` (`jira/incidents.py:206`) es genérico sobre `IncidentsView`;
  sirve igual para historias.
- **Menú:** `MENU_ITEMS` en `web/navigation.py:42`; cada `NavItem` exige un ícono del conjunto
  cerrado de `components/icons.html` (`pencil`, `trash`, `download`, `list`, `alert`, `chart`,
  `gear`, `radar`). `tests/unit/test_navigation.py:9` y `tests/web/test_layout_web.py:36`
  (`MENU_LINK_COUNT = 5`) fijan íconos y cantidad de enlaces.
- **Verificaciones de plantillas:** `tests/web/test_template_classes.py:17-33`
  (`MIGRATED_TEMPLATES`, `COLOR_CHECKED_TEMPLATES`, `MIGRATED_PAGES`).
- **Textos ya existentes que se reutilizan** (`web/ui_messages.py`): `JIRA_NOT_CONFIGURED_TEXT`,
  `STORIES_NOT_CONFIGURED_TEXT`, `EPIC_HEADING`, `KEY_HEADING`, `SUMMARY_HEADING`,
  `STATE_HEADING`, `CREATED_HEADING`, `COMMENT_HEADING`, `EMPTY_CELL_TEXT`,
  `INCIDENT_TABS_LEGEND` («Responsable»), `FILTERS_HEADING`, `TAB_LABEL_TEXT`.
- **Restricciones (AGENTS.md):** toda ruta nueva se registra en `create_app` (queda detrás de
  `HostOriginMiddleware`); solo `GET`; textos en `ui_messages.py`; ningún texto del navegador
  entra en la JQL; si se toca una plantilla, se recompila y commitea `static/app.css`; las macros
  no leen el contexto y no usan `|safe`; la plantilla no cuenta ni suma.

### Valores por defecto tomados (acordados con el orquestador)

- Sin Jira configurado: `JIRA_NOT_CONFIGURED_TEXT`, como en Incidencias. Con Jira pero sin
  `JIRA_JQL_HISTORY`: `STORIES_NOT_CONFIGURED_TEXT` y **ninguna** llamada a Jira (ni `/myself`).
- Se parametriza el servicio por JQL base (un solo camino interno para tickets e historias) y se
  comparten caché y TTL. No se duplica la plantilla: se extraen macros comunes.
- `PAYLOAD_VERSION` no cambia (no se piden campos nuevos).
- `/history` solo responde `GET`, registrada en `create_app`.
- `history.html` entra en `MIGRATED_TEMPLATES` y `/history` en `MIGRATED_PAGES`; el componente
  nuevo entra en `COLOR_CHECKED_TEMPLATES`.

### Supuestos del planner

- La ruta nueva vive en su propio módulo `web/routes_history.py` (convención `routes_*.py` por
  pantalla) e importa de `routes_incidents` lo compartido (`parse_offered_filter`,
  `INCIDENT_FILTERS`, `JiraRequestError` y el armado del contexto). No se mueve nada de
  `routes_incidents`, para no reescribir sus pruebas.
- Los ids de la página son propios: `history-filters-heading`, `history-stories-heading`,
  `#history-results` y nombre de pestañas `history-tab` (claves `person-<id>`, `unassigned`,
  `outside`, como en Incidencias).
- Textos nuevos: título «Historias», tarjeta «Historias de Jira», vacío «Sin historias.», menú
  «Historias». La leyenda de pestañas reutiliza «Responsable».
- El `label` del snapshot de historias es el mismo `filter_label` de Incidencias: la clave de
  caché sale de la JQL final, que ya es distinta, así que no chocan.
- `IncidentTicket` de una historia también trae `origins` y `links` calculados; Historias no los
  muestra. Es inofensivo y evita un segundo modelo.

### Decisiones del usuario (2026-11-22)

- ✅ **Celda Épica:** el resumen de la épica (`epic_summary`) como enlace a Jira
  (`browse_url(epic_key)`, `target="_blank"`, `rel="noopener noreferrer"`); si hay clave sin
  resumen, la clave como texto del enlace; sin épica, `EMPTY_CELL_TEXT`.
- ✅ **Ícono del menú:** se agrega `book` (libro abierto, trazo de 24×24 como los demás) a la
  tupla de `icons.html` con su rama.
- ✅ **Posición en el menú:** justo después de «Incidencias Jira» (Registros, Registrar,
  Incidencias Jira, Historias, Estadísticas, Configuración).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Refactor de la plantilla (primero, sobre la base aprobada) y servicio de historias tocan archivos distintos y juntos son 8 archivos. |
| 2 | 3 | Va sola: con 8 archivos llena el tope y es la primera que usa a la vez las macros de la etapa 1 y el servicio de la etapa 2. |
| 3 | 4 | Va sola por tamaño: junto con la etapa 5 pasaría de 8 archivos. |
| 4 | 5 | Va sola por tamaño (ver tanda 3); usa el ícono de la etapa 4. |

## Etapas

### Etapa 1 — Macros comunes para las tablas de Jira (refactor de Incidencias)
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** sacamos de `incidents.html` lo que Historias va a repetir y lo dejamos en
un componente nuevo, sin cambiar el HTML que ve el usuario. También extraemos de `_render` el
armado del contexto común, para que la ruta de Historias lo reutilice.

- `components/jira_issues.html` (nuevo, se importa como `jira_issues`):
  - una macro para la celda de clave (`td.c-nowrap` con el enlace `url`, `target="_blank"`,
    `rel="noopener noreferrer"`);
  - una macro para la celda de comentario (misma lógica de hoy: «Sin datos» si
    `comments_incomplete`, insignia «Último» si `comment_unseen`, autor o
    `COMMENT_UNKNOWN_AUTHOR_TEXT`, `EMPTY_CELL_TEXT` sin comentario);
  - una macro para el contenido del contenedor de resultados: error (`forms.alert("danger")`),
    texto de no configurado (recibe el texto por parámetro), avisos (`forms.alert("warning")`) y
    pestañas (`forms.tabs`) con los grupos de `outside` (`div.c-ticket-group` + `h3`). Recibe el
    texto de lista vacía y llama al bloque del `call` con la lista de issues solo cuando no está
    vacía, así cada pantalla define únicamente sus encabezados y sus celdas.
  - Las macros no leen el contexto: los textos entran por parámetro (se puede pasar el módulo
    `ui`), sin `|safe`.
- `routes_incidents.py`: extraemos de `_render` una función pública (por ejemplo
  `issues_page_context(view, raw_filter, error)`) que devuelve las claves comunes (`error`,
  `selected_filter`, `filters`, `filter_labels`, `has_data`, `tab_items`, `outside_kind`,
  `format_date`, `not_configured`, `not_configured_text`, `ui`) y otra para el código de estado
  (`400` sin vista). `_render` le suma lo propio de Incidencias (`tabs_name`, `incidents_path`,
  ayudantes de enlaces). Hoy `not_configured_text` es siempre `JIRA_NOT_CONFIGURED_TEXT`.
- `incidents.html` usa esas macros; el `div#incident-results` y los ids quedan en la página.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/jira_issues.html` — se crea.
- `src/radar_equipo/web/templates/incidents.html` — usa las macros; desaparece la lógica movida.
- `src/radar_equipo/web/routes_incidents.py` — extrae el contexto común.
- `src/radar_equipo/web/static/app.css` — recompilado (cambia el sello `inputs`).
- `tests/web/test_template_classes.py` — suma `components/jira_issues.html` a
  `COLOR_CHECKED_TEMPLATES`.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md`, sección "Estructura": nombra `components/jira_issues.html` (macros de tablas de
  Jira). Sección "Interfaz", párrafos de Incidencias: las celdas de clave y comentario, y el
  bloque de resultados con pestañas, salen de `components/jira_issues.html`.
- `README.md`: sin cambios de documentación — refactor interno sin efecto visible.

**Pruebas:**
- TDD: no aplica el rojo (refactor puro, `T-12` "Refactor puro"). Commit
  `refactor(historias-por-ingeniero-E1): 🔵 …`. Si al revisar las pruebas de Incidencias falta
  cubrir alguna variante de lo que se mueve, va antes un commit
  `test(historias-por-ingeniero-E1): caracterización …` sin 🔴. La entrada del componente en
  `COLOR_CHECKED_TEMPLATES` va en el mismo commit de refactor o en un `test(...)` posterior sin
  🔴 (caracterización: pasa desde el inicio).
- Tipos exigidos: componente (pruebas web existentes de Incidencias); unitarias de la función de
  contexto si se agrega alguna rama nueva.
- Crítica: no.
- Casos de prueba que deben seguir verdes sin tocarlos (caracterización):
  - `tests/web/test_incidents_web.py` completo (121 pruebas): columnas y orden, celdas
    `c-nowrap`, enlaces con `target`/`rel`, insignia «Último», «Sin datos», «—», «Sin tickets.»,
    pestañas, grupos `outside` con `h3`, error, aviso de dato viejo, «Jira no está configurado.».
  - `tests/web/test_template_classes.py` con el componente nuevo → sin colores crudos ni
    `style=`.
  - `tests/unit/test_build_css.py` → el sello coincide tras recompilar.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_incidents_web.py tests/web/test_template_classes.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py` y `git diff --stat` muestra `static/app.css` recompilado.
- Suite completa, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- Comparar el HTML de `/incidents` (con datos de `tests/jira_fakes.py`) antes y después: igual,
  salvo espacios en blanco.

**Lista para aprobar cuando:**
- `components/jira_issues.html` existe, sus macros no leen el contexto ni usan `|safe`, y está
  en `COLOR_CHECKED_TEMPLATES`.
- `incidents.html` ya no contiene el HTML de la celda de clave, de la celda de comentario ni el
  bloque de error/no configurado/avisos/pestañas/grupos: los toma del componente.
- `_render` usa la función de contexto común; ninguna prueba existente de Incidencias se
  modificó y todas pasan.
- `static/app.css` está recompilado y `test_build_css.py` pasa.
- Documentación al día: `AGENTS.md` ("Estructura" e "Interfaz") nombra el componente; `README.md`
  sin cambios de documentación — refactor interno.

### Etapa 2 — Servicio: historias por JQL de historias
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `IncidentService.get_stories(jira_filter, date_from, date_to)`,
igual a `get_incidents` pero con `JIRA_JQL_HISTORY`. Para no duplicar, las dos llaman a un
método privado común que recibe la JQL base (armado de JQL, `_cached_payload`, vista de error,
dato viejo y `_build_view`). Sumamos a `IncidentsView` el campo `reason: SummaryReason | None`
(por defecto `None`) para distinguir "sin Jira" de "sin `JIRA_JQL_HISTORY`". La vista no se
guarda en la caché, así que el payload y `PAYLOAD_VERSION` no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — `get_stories`, método común, `IncidentsView.reason`.
- `tests/integration/test_stories.py` — se crea.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md`, sección "Dominio": `IncidentService.get_stories` usa `JIRA_JQL_HISTORY` con los
  mismos filtros, caché y TTL que `get_incidents`; con `open` comparte snapshot con
  `stories_open` del resumen; sin `JIRA_JQL_HISTORY` devuelve `NOT_CONFIGURED` con
  `reason=NO_HISTORY_JQL` sin llamar a Jira; `IncidentsView.reason` (`NO_JIRA` sin Jira).
  `PAYLOAD_VERSION` sigue en 6.
- `README.md`: sin cambios de documentación — aún no hay pantalla que lo use.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con base (SQLite temporal en `tmp_path`, `FakeJira` sobre
  `httpx.MockTransport`, reloj fijo); unitarias si queda alguna función pura nueva.
- Crítica: no.
- Casos de prueba (se escriben primero, en `tests/integration/test_stories.py`):
  - Jira configurado y `JIRA_JQL_HISTORY="project = DEV AND issuetype = Story"`, filtro `open` →
    una búsqueda cuya JQL es exactamente `build_open_jql(<history>, date_field)`; vista `OK`.
  - Historias asignadas a una persona activa del catálogo, a nadie y a una cuenta fuera del
    catálogo → quedan en `people`, `unassigned` y `outside`, como en Incidencias.
  - Filtro `current_month` → la JQL lleva la base de historias entre paréntesis y la cláusula de
    `startOfMonth()` sobre el campo de fecha.
  - Segunda llamada dentro del TTL → ninguna búsqueda ni `/myself` nuevo.
  - `get_summary_issues(...)` y luego `get_stories(open)` dentro del TTL → `get_stories` no hace
    búsquedas (comparte snapshot con `stories_open`).
  - `get_incidents(open)` y `get_stories(open)` → dos búsquedas distintas (cachés separadas).
  - Jira configurado sin `JIRA_JQL_HISTORY` → `status=NOT_CONFIGURED`,
    `reason=SummaryReason.NO_HISTORY_JQL`, `requests == 0` y `myself_calls == 0`.
  - `JIRA_JQL_HISTORY` definida pero Jira sin configurar → `NOT_CONFIGURED`,
    `reason=NO_JIRA`, sin llamadas.
  - `get_incidents` sin Jira → `reason=NO_JIRA` (prueba nueva sobre el campo nuevo).
  - Jira responde 401 sin snapshot previo → `status=ERROR`, `error_kind=AUTH`.
  - Jira cae con snapshot previo vencido → vista `OK`, `stale=True` y aviso de dato viejo
    primero.
  - Búsqueda truncada → aviso de tope en `warnings`.
  - Una historia con `parent` épica → el `IncidentTicket` conserva `epic_key` y `epic_summary`;
    sin padre → ambos `None`.
  - Último comentario de otra cuenta → `comment_unseen=True`; de la cuenta del token → `False`.
  - `PAYLOAD_VERSION == 6` y el snapshot guardado lleva `version` 6.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/integration/test_stories.py tests/integration/test_incidents.py tests/integration/test_summary_issues.py`
- Suite completa con cobertura y `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`.
- `uv run mypy src`, `uv run ruff check`.

**Lista para aprobar cuando:**
- `get_stories` existe, usa `settings.jira_jql_history` y comparte con `get_incidents` un único
  método interno (no hay dos copias del armado de JQL, la caché ni el manejo de dato viejo).
- Sin `JIRA_JQL_HISTORY` no hay ninguna petición a Jira (ni búsqueda ni `/myself`) y la vista
  trae `reason=NO_HISTORY_JQL`.
- `get_stories(open)` reutiliza el snapshot de `stories_open` de `get_summary_issues`.
- `PAYLOAD_VERSION` sigue en 6 y `jira/client.py` no cambia.
- Las pruebas existentes de `test_incidents.py` y `test_summary_issues.py` pasan sin cambios.
- Documentación al día: `AGENTS.md` ("Dominio") describe `get_stories` y `IncidentsView.reason`;
  `README.md` sin cambios de documentación — sin pantalla todavía.

### Etapa 3 — Pantalla `/history`
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapas 1 y 2.

**Qué vamos a hacer:** creamos `web/routes_history.py` con `GET /history` y la plantilla
`history.html`, registrada en `create_app`. La ruta valida el filtro con `parse_offered_filter`
y `INCIDENT_FILTERS` (otro valor → `400` con «El filtro elegido no existe.»), llama a
`service.get_stories(jira_filter, None, None)` y arma el contexto con la función común de la
etapa 1. La ruta de Historias reemplaza `not_configured_text` según `view.reason`
(`NO_HISTORY_JQL` → `STORIES_NOT_CONFIGURED_TEXT`; si no, queda `JIRA_NOT_CONFIGURED_TEXT`).
`routes_incidents.py` no se toca en esta etapa: así Incidencias sigue igual y la etapa cabe en
el tope de 8 archivos.

La página copia la estructura de Incidencias con las macros comunes: `h1` «Historias»,
`div.c-card-stack` con la tarjeta de filtros (`history-filters-heading`, formulario `GET` con
`hx-get="/history"`, `hx-trigger="change"`, `hx-target="#history-results"`,
`hx-select="#history-results"`, `hx-swap="outerHTML"`, `hx-push-url="true"` y Filtrar en
`<noscript>`) y la tarjeta «Historias de Jira» (`history-stories-heading`) con el único
`div#history-results`. Sin parcial: siempre la página completa.

Tabla con `tables.table`, 6 columnas en este orden: Clave (macro común), Resumen
(`c-ticket-summary`), Épica (ver «Decisiones del usuario»), Estado, Creación (`format_ticket_date`) y Comentario (macro
común). Todas salvo Resumen llevan `c-nowrap`. La celda Épica sale de una función de la ruta
(por ejemplo `epic_cell(ticket)`), no de lógica en la plantilla. Vacío: «Sin historias.».

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_history.py` — se crea.
- `src/radar_equipo/web/templates/history.html` — se crea.
- `src/radar_equipo/app.py` — `app.include_router(routes_history.router)`.
- `src/radar_equipo/web/ui_messages.py` — `HISTORY_TITLE`, `STORIES_CARD_TITLE`,
  `NO_STORIES_TEXT`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_history_web.py` — se crea.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md`, sección "Jira": párrafo nuevo de **Historias** (`/history`): historias de
  `JIRA_JQL_HISTORY` en pestañas por persona como Incidencias, columnas (Clave, Resumen, Épica,
  Estado, Creación, Comentario), mismos filtros y mismo `400`, caché compartida con «Historias en
  curso» de Estadísticas con `open`, y los textos sin Jira o sin `JIRA_JQL_HISTORY`. En la tabla
  de variables, `JIRA_JQL_HISTORY` menciona que la usa Historias.
- `AGENTS.md`, sección "Estructura" (`routes_history.py`, `history.html`) y "Interfaz" (párrafo de
  `history.html`: ids, HTMX, columnas, macros comunes, `epic_cell`, texto por `reason`).
  Sección "Seguridad" sin cambios (la regla general ya cubre la ruta).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient` con `new_jira_client` y `FakeJira`) y
  componente (HTML con `tests/html_tree.py`).
- Crítica: no.
- Casos de prueba (se escriben primero, en `tests/web/test_history_web.py`):
  - `GET /history` con historias de dos personas activas, una sin asignar y una fuera del
    catálogo → `200`, pestañas «Nombre corto (n)», «Sin asignar (1)» y «Otros (1)»; ids
    `history-tab-person-<id>`, `history-tab-unassigned`, `history-tab-outside`.
  - La búsqueda enviada a `FakeJira` usa la base de `JIRA_JQL_HISTORY`, no la de `JIRA_JQL`.
  - Encabezados en orden: Clave, Resumen, Épica, Estado, Creación, Comentario; no aparecen
    Origen, Estado origen ni Enlazados.
  - Clave → enlace a `<base>/browse/<KEY>` con `target="_blank"` y `rel="noopener noreferrer"`.
  - Épica con clave y resumen → enlace a la épica con el resumen como texto; épica sin resumen →
    la clave; sin épica → «—».
  - Comentario de otra cuenta → insignia «Último» y autor; de la cuenta del token → solo autor;
    lista cortada → «Sin datos»; sin comentario → «—».
  - Creación → fecha en hora de Santiago (`dd-mm-YYYY HH:MM` como en Incidencias).
  - Persona activa sin historias → pestaña con «(0)» y «Sin historias.» en su panel.
  - `?filter=current_month` y `?filter=current_year` → `200` y JQL con la cláusula del período.
  - `?filter=week`, `?filter=range`, `?filter=xyz` → `400` con «El filtro elegido no existe.» y el
    valor no se repite crudo.
  - Sin filtro → usa `open`.
  - Formulario con `hx-get="/history"`, `hx-trigger="change"`, `hx-select` y `hx-target`
    `#history-results`, `hx-swap="outerHTML"`, `hx-push-url="true"`; Filtrar dentro de
    `<noscript>`; el selector queda fuera de `#history-results`.
  - Petición con `HX-Request` → la misma página completa.
  - Jira configurado sin `JIRA_JQL_HISTORY` → «Defina JIRA_JQL_HISTORY para ver las historias.»,
    sin pestañas y `fake_jira.requests == 0`.
  - Sin Jira → «Jira no está configurado.» y ninguna petición.
  - Error de credenciales sin snapshot → `forms.alert("danger")` con el texto de credenciales y
    sin el token.
  - Snapshot previo y Jira caído → pestañas y aviso de dato viejo (`warning`).
  - Resumen con `<script>` → aparece escapado.
  - `Host` ajeno → `400` (middleware); `POST /history` → `405`.
  - Incidencias sin Jira sigue mostrando «Jira no está configurado.» (no hereda el texto de
    historias).
  - La página enlaza solo `/static/app.css` y el sello de `app.css` coincide
    (`test_build_css.py`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_history_web.py tests/web/test_incidents_web.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py` antes del commit verde.
- Suite completa con cobertura, `diff-cover` contra `main`, `ruff`, `mypy src`.
- Manual (opcional): `uv run radar-equipo`, abrir `http://127.0.0.1:8000/history`, cambiar el
  filtro y ver que solo cambia `#history-results` y la URL.

**Lista para aprobar cuando:**
- `GET /history` responde `200` con las pestañas por persona activa, «Sin asignar» siempre y
  «Otros» solo si corresponde, con historias de `JIRA_JQL_HISTORY`.
- La tabla tiene exactamente las 6 columnas en orden y usa las macros comunes de
  `components/jira_issues.html` (no copia el HTML de clave, comentario, pestañas ni grupos).
- Un filtro no ofrecido responde `400`; sin `JIRA_JQL_HISTORY` se ve
  `STORIES_NOT_CONFIGURED_TEXT` sin ninguna petición a Jira; sin Jira, `JIRA_NOT_CONFIGURED_TEXT`.
- La ruta está registrada en `create_app` y solo acepta `GET`.
- Los textos nuevos viven en `ui_messages.py`; `history.html` no tiene `style=`, `|safe` ni
  colores crudos (se automatiza en la etapa 4).
- `static/app.css` recompilado y todas las pruebas de Incidencias siguen verdes.
- Documentación al día: `README.md` ("Jira" y tabla de variables) describe Historias y
  `AGENTS.md` ("Estructura" e "Interfaz") describe `routes_history.py` y `history.html`.

### Etapa 4 — Ícono `book` y verificaciones de la plantilla nueva
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** agregamos el ícono `book` a `components/icons.html` (nombre en la tupla y
una rama con sus trazos, mismo SVG base, sin colores) y sumamos `history.html` a
`MIGRATED_TEMPLATES` y `/history` a `MIGRATED_PAGES`, para que las pruebas automáticas vigilen
colores, `style=`, clases de componentes y el CSS enlazado.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/icons.html` — ícono `book`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_components_web.py` — `book` en la lista de íconos probados.
- `tests/web/test_template_classes.py` — `history.html` y `/history`.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md`, sección "Interfaz", párrafo de `icons.html`: el conjunto cerrado suma `book`. Y la
  lista de `MIGRATED_TEMPLATES` (párrafo de Configuración) suma `history.html`.
- `README.md`: sin cambios de documentación — un ícono sin uso visible todavía y pruebas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `icons.icon("book")` → SVG con `class="c-icon"`, `data-icon="book"`, `viewBox="0 0 24 24"`,
    `stroke="currentColor"`, `aria-hidden="true"`, `focusable="false"` (parámetro nuevo en
    `test_icon_draws_a_decorative_stroke_svg`).
  - `book` se dibuja distinto de los demás íconos (`test_icons_differ_from_each_other`).
  - `history.html` sin colores crudos, sin clases de Pico y sin `style=`; sus clases de
    componente existen en el compilado (pasan en cuanto la plantilla cumple; si ya cumple desde
    la etapa 3, son caracterización y se justifican así).
  - `/history` enlaza solo `/static/app.css`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_components_web.py tests/web/test_template_classes.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py`.

**Lista para aprobar cuando:**
- `icons.icon("book")` dibuja un SVG decorativo con `currentColor` y distinto del resto; un
  nombre desconocido sigue sin dibujar nada.
- `history.html` está en `MIGRATED_TEMPLATES` y `/history` en `MIGRATED_PAGES`, y las pruebas
  pasan.
- `static/app.css` recompilado.
- Documentación al día: `AGENTS.md` ("Interfaz") nombra `book` y `history.html` en las listas;
  `README.md` sin cambios de documentación — sin efecto visible.

### Etapa 5 — Historias en el menú
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapas 3 y 4.

**Qué vamos a hacer:** sumamos a `MENU_ITEMS` un `NavItem(path=HISTORY_PATH,
label=ui_messages.MENU_HISTORY, icon=HISTORY_ICON)` con `HISTORY_ICON = "book"`, después de
Incidencias. `MENU_HISTORY = "Historias"`. `/history` queda marcado como activo con
`aria-current="page"`.

**Archivos que se tocan:**
- `src/radar_equipo/web/navigation.py` — constante de ícono y `NavItem`.
- `src/radar_equipo/web/ui_messages.py` — `MENU_HISTORY`.
- `tests/unit/test_navigation.py` — íconos esperados y `current_menu_path("/history")`.
- `tests/web/test_layout_web.py` — 6 enlaces y su orden.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md`, sección "Uso" o "Jira": **Historias** aparece en el menú, después de Incidencias.
- `AGENTS.md`, sección "Interfaz", párrafo del menú: `MENU_ITEMS` suma Historias (`book`).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias y componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `[item.icon for item in MENU_ITEMS]` → `["list", "pencil", "alert", "book", "chart", "gear"]`.
  - `current_menu_path("/history")` → `"/history"`; `current_menu_path("/historyx")` → `None`.
  - El menú de cualquier página muestra 6 enlaces en orden: Registros, Registrar, Incidencias
    Jira, Historias, Estadísticas, Configuración (`MENU_LINK_COUNT = 6`).
  - En `/history`, solo el enlace de Historias lleva `aria-current="page"`.
  - El enlace de Historias dibuja el ícono `book` antes del texto.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_navigation.py tests/web/test_layout_web.py`
- Manual (opcional): en una ventana angosta el menú se envuelve sin desplazamiento horizontal.

**Lista para aprobar cuando:**
- El menú tiene 6 enlaces y «Historias» (con ícono `book`) va justo después de «Incidencias Jira».
- En `/history` el enlace activo es Historias y en las demás pantallas no.
- Ningún `routes_*` importa `navigation`.
- Documentación al día: `README.md` menciona Historias en el menú y `AGENTS.md` ("Interfaz",
  menú) lista el nuevo ítem.

## Riesgos y cosas a vigilar

- **`caller` anidado en Jinja (etapa 1):** la macro común llama a `forms.tabs` con su propio
  `call` y, dentro, necesita el `caller` de la página. Dentro del bloque interno `caller` puede
  apuntar al bloque equivocado → guardarlo antes en una variable (`{% set rows = caller %}`) y
  probarlo con las pruebas de pestañas existentes.
- **El refactor cambia el HTML sin querer:** espacios o el orden de atributos pueden romper
  pruebas de Incidencias → son la red de seguridad; no se modifican en la etapa 1.
- **Tope de archivos ajustado:** la tanda 1 y las etapas 3 y 4 llegan a 8 archivos → si el
  implementer necesita tocar otro archivo, avisa y se parte la etapa antes de seguir.
- **Caché compartida con Estadísticas:** Historias (`open`) y «Historias en curso» comparten
  snapshot → es lo buscado (menos llamadas); la prueba de la etapa 2 lo fija.
- **Muchas historias:** con más de 2000 se trunca, igual que Incidencias → el aviso de tope se
  muestra.
- **`history.html` sin chequeo automático durante la etapa 3:** se suma en la etapa 4 → el
  revisor de la etapa 3 lo comprueba a mano.
- **Retención de la caché (`MAX_CACHED_KEYS = 20`):** las historias suman hasta 3 claves más →
  sigue holgado; no se cambia.

## Fuera de alcance

- Filtros distintos a los de Incidencias, filtro por persona o por épica.
- Columnas Origen, Estado origen y Enlazados en Historias.
- Exportar CSV o JSON de las historias.
- Cambiar `JiraClient`, `SEARCH_FIELDS` o `PAYLOAD_VERSION`.
- Cambiar Estadísticas o el resumen de Jira.
- Guardar la pestaña elegida en la URL.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261122_historias-por-ingeniero.md`.
- Tanda 1 (etapas 1 y 2) · base `a6134b8` · E1 APROBADA (reviewer 0.85, test-reviewer 0.92) · E2 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 99.82 % · tiempos en el reporte.
- SHA base de la tanda 2: `112cc94`.
- Tanda 2 (etapa 3) · base `112cc94` · E3 APROBADA (reviewer 0.88, test-reviewer 0.93) · cobertura global 99.82 % · menores: `Returns:` en `epic_cell`, `routes_history.py` mal ubicado en «Estructura» de AGENTS.md, `startOfMonth()`/`startOfYear()` sin distinguir en la prueba de filtros · `history.html` y `/history` ya entraron en las listas de `test_template_classes.py` (adelanto de E4) · tiempos en el reporte.
- SHA base de la tanda 3: `51c32ea`.
- Tanda 3 (etapa 4) · base `51c32ea` · E4 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99.82 % · menores de E3 corregidos en `6490f01`, `82e4633`, `8157693` · menores nuevos: el ícono `book` es un libro cerrado (el plan decía abierto), separadores mixtos en «Estructura» de AGENTS.md · tiempos en el reporte.
- SHA base de la tanda 4: `49a0c61`.
- Tanda 4 (etapa 5) · base `49a0c61` · E5 APROBADA (reviewer 0.93, test-reviewer 0.95) · cobertura global 99.82 % · menor de E3 corregido en `1218e08` · menor nuevo: la nota de Historias en el párrafo de `NavItem` de AGENTS.md se leería mejor como oración aparte · tiempos en el reporte.
