# configuracion-jira — Personas desde Jira, grilla de personas y adiós a las Áreas

**Rama sugerida:** `feature/configuracion-jira` (ya existe, creada desde `feature/mejoras-visuales` en `62739f3`; el PR #2 de esa rama sigue abierto)
**Fecha:** 2026-11-21
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Las personas del equipo dejan de cargarse a mano. Se traen desde Jira con un botón **Sincronizar**, que lee las personas asignadas a tickets recientes del proyecto configurado en `JIRA_PROJECT` (al principio se leían los usuarios asignables; ver decisión 9). Las personas nuevas llegan inactivas y el líder activa las que quiera desde una grilla con orden por columna y filtro por estado. Además retiramos las **Áreas** de toda la aplicación (pantallas, dominio y contrato del resumen), sin borrar ni un dato de la base.

## Lo que sabemos hoy

- **Modelo.** `Person` (`models.py:49-61`): `name` único, `email`, `jira_account_id` único, `active`. `Area` (`models.py:64-71`) y `Record.area_id` (`models.py:91`). `RecordPerson` no tiene cascade, así que una persona con registros no se puede borrar.
- **Esquema por migraciones.** `migrations/env.py:18` usa `target_metadata=None` y las pruebas migran con `db.upgrade_to_head` (`tests/conftest.py:19`). El esquema lo definen las migraciones, no `Base.metadata`. Por eso podemos dejar de mapear una tabla sin que Alembic proponga borrarla.
- **Catálogo** (`domain/catalog.py`): CRUD genérico sobre `CatalogEntry = Person | Area` (`:18`), con `create_person`, `update_person`, `set_jira_account_id`, `activate/deactivate_person`, `list_people` y las funciones de áreas (`:227-293`).
- **Áreas en registros** (`domain/records.py`): `InvalidAreaError` (`:55`), `RecordInput.area_id` (`:122`), `_ensure_area_is_valid` (`:182-190`), `_apply` escribe `record.area_id` (`:208`), filtro `area_id` en `list_records` (`:320-352`) y `area_names` (`:403-405`). En la web: `RecordForm.area`, `_resolve_area_id` y `keep_area_id` (`routes_records.py:69, 207-299, 353-360`), filtro y columna (`:381-392, 438-453, 473-507, 525, 552`), plantillas `record_form.html:41-45`, `records_list.html:28-35`, `records_table.html:11, 25` y la columna "Área" de `ui_messages.CSV_HEADERS` (`ui_messages.py:103`).
- **Áreas en estadísticas y resumen.** `AreaStats`, `StatsReport.areas`, `_areas` y `TOP_AREAS` (`domain/stats.py:18, 58-61, 98, 208-221, 307`). `SummaryRecord.area` (`domain/summary.py:43-49, 111-118`). En la web: `StatsSection.AREAS` y `_areas_table` (`routes_stats.py:59, 263-273, 327`) y la tabla de `stats.html:94-110`.
- **Áreas en Configuración.** Rutas `POST /settings/areas` y `/settings/areas/{id}` (`routes_settings.py:193-220`) y la sección de `settings.html:46-77`.
- **Contrato de la fase 2.** `PeriodSummary` (`stats`, `records`, `jira`, `meta`) es el contrato de la fase 2. `AGENTS.md` ("Dominio") exige actualizar el diseño de la fase 2 si cambian sus campos. No hay un plan aparte de la fase 2: su diseño vive en `docs/architecture/radar-equipo.md` (secciones "Servicio resumen del período" y "Fase 2", y las líneas 79, 87, 88, 95, 167, 171, 185 y 225, que nombran áreas).
- **Alta manual de personas.** `POST /settings/people` y la edición `POST /settings/people/{id}` (nombre, email y `accountId`; la misma ruta con `action=activate|deactivate`) en `routes_settings.py:153-190`. Búsqueda manual de cuentas: `POST /settings/jira/user-search` y `POST /settings/jira/assign` (`:240-285`), que usan `JiraClient.search_users` (`jira/client.py:375-395`, `GET /rest/api/3/user/search`).
- **Cliente Jira** (`jira/client.py`): de solo lectura. Expone `search_issues`, `validate_jql` y `search_users`. `JiraUser` solo tiene `account_id` y `display_name` (`:111-117`). `_parse_user` ya descarta las cuentas que no son `atlassian` (`:191-198`). Reintenta una vez en red, `5xx` y `429` (`_request`, `:247-300`).
- **Dobles de prueba.** `tests/jira_fakes.py:19` tiene la lista blanca `JIRA_ROUTES` y `FakeJira` falla con cualquier otra ruta. `tests/unit/test_jira_client.py:22, 37` fija las rutas y el conjunto `PUBLIC_METHODS`. El fixture `new_jira_client` (`tests/web/conftest.py`) arma `jira_settings(configured)` sin overrides.
- **Configuración** (`config.py`): las cuatro variables de Jira van juntas o ninguna (`_validate_jira_completeness`, `:84-96`). `tests/conftest.py:26-36` limpia las variables de entorno conocidas.
- **Patrón de filtros inválidos.** Registros y Estadísticas responden `400` con `INVALID_FILTER_MESSAGE` o un texto propio ante un valor fuera de la lista (`routes_records.py:409-458`, `routes_stats.py:432-435`). Registros usa `HX-Request` (`HTMX_REQUEST_HEADER`, `routes_records.py:31`) para devolver solo la tabla.
- **Resultado de la prueba manual de la etapa 14 (2026-11-21).** Sincronizar contra el proyecto `LLT` trajo prácticamente todos los usuarios del sitio Jira. `user/assignable/search` devuelve a quien *puede* recibir tickets, y en ese sitio el permiso lo tiene casi todo el mundo. En `LLT` trabajan hoy unas 5 personas. Lo corrigen las etapas 15 y 16 (decisión 9).
- **Búsqueda de tickets reutilizable.** `JiraClient.search_issues` (`jira/client.py:323-356`) hace `POST /rest/api/3/search/jql`, pagina con `nextPageToken` hasta `MAX_PAGES` (20) páginas de `PAGE_SIZE` (100) y marca `truncated`. Pide `SEARCH_FIELDS`, que ya incluye `assignee`. `_parse_issue` (`:180-198`) guarda solo `accountId` y `displayName` del asignado; `_parse_user` (`:208-219`) sí lee `accountType` y `emailAddress`. `jira/jql.py` ya tiene `RELATIVE_CLAUSE = "{field} >= -{days}d"` y `DATE_FIELDS` (incluye `updated`).
- **Errores de búsqueda en Sincronizar.** La ruta (`routes_settings.py:250-275`) atrapa `JiraError` y muestra `error_text(classify_error(...))`. Un `400` de Jira (por ejemplo, un proyecto inexistente en la JQL) sale como `JIRA_STATE_INVALID_JQL` ("La JQL no es válida: <detalle de Jira>").
- **Estado de la conexión en Configuración (pedido del usuario del 2026-11-21: "Borra eso de JQL válida y probar conexión, no tiene sentido").** La sección Jira de `settings.html:11-25` muestra un párrafo con el estado (`JIRA_NOT_CONFIGURED_TEXT`, `JIRA_STATE_UNCHECKED`, `JIRA_STATE_VALID`, `JIRA_STATE_INVALID_JQL` o el detalle del error) y el botón **Probar conexión** (`TEST_CONNECTION_BUTTON`, `POST /settings/jira/test`, `test_jira_connection` en `routes_settings.py:241-247`). El estado sale de `app.state.jira_connection`: `app.py:57-68` lo inicia con `initial_connection` y el `lifespan` lo recalcula con `check_connection` (valida la JQL base con `client.validate_jql`). Según `grep`, el **único** consumidor de ese estado es `_render_settings` (`routes_settings.py:194-195`).
  - Del módulo `jira/connection.py` solo `error_text` lo usan otras pantallas (Incidencias, Estadísticas y Sincronizar). `ConnectionState`, `JiraConnection`, `initial_connection`, `check_connection` y `ERROR_SEPARATOR` solo sirven al estado.
  - `JIRA_STATE_INVALID_JQL` y `JIRA_QUERY_UNKNOWN_TEXT` los usa `error_text`, así que se quedan. `JIRA_STATE_UNCHECKED`, `JIRA_STATE_VALID` y `TEST_CONNECTION_BUTTON` solo los usa `settings.html`.
  - `JiraClient.validate_jql` (`jira/client.py:389-425`, con `JqlValidation` y `PARSE_PATH`) solo lo llama `check_connection`. Al retirar el chequeo queda sin uso en `src`; también `FALLBACK_PARSE_STATUSES`, `VALIDATION_MODE`, `PROBE_FIELDS`, `PROBE_PAGE_SIZE` y el parámetro `accepted` de `_request` (`:285-314`), que solo usa `validate_jql`. Lo retira la etapa 19 (decisión 10).
  - Contrato documentado: `AGENTS.md` "Jira" ("Al arrancar se valida la JQL base; un fallo no detiene la app") y "Estructura" (`connection.py (estado de la conexión)`), `README.md:131-134` y `docs/architecture/radar-equipo.md:125, 311`.
- **Cobertura actual:** 100 % global.
- **Lenguaje:** Python (skill `lang-python`). Comandos comunes de todas las etapas:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`

### Decisiones de diseño que fija este plan

Todas las etapas las respetan. Por eso, las etapas que las aplican en archivos distintos no dependen entre sí para revisarse.

1. **Áreas: fuera del código, dentro de la base.** Ninguna migración borra la tabla `area` ni la columna `record.area_id`. Al terminar, el modelo **deja de mapear** `Area` y `Record.area_id` (etapa 6). Así ningún camino del ORM puede leer ni escribir esos datos por error. Las filas nuevas quedan con `area_id` en `NULL` y las ediciones no tocan el valor que ya tenía el registro. Es seguro porque el esquema lo fijan las migraciones (`target_metadata=None`). Mientras tanto, desde la etapa 4, `_apply` ya no escribe `area_id`, de modo que editar un registro conserva su área histórica.
2. **Orden de retiro de áreas: de afuera hacia adentro.** Primero las pantallas que leen áreas, después el dominio que las calcula y al final el modelo. Cada etapa deja la app funcionando. Un enlace viejo con `?area_id=3` se ignora (FastAPI descarta parámetros desconocidos). `/stats/export.csv?section=areas` pasa a `400`, como cualquier sección inválida.
3. **`JIRA_PROJECT`.** Es opcional e independiente de las cuatro variables de Jira (no entra en `_validate_jira_completeness`). Se valida con `PROJECT_KEY_PATTERN = ^[A-Z][A-Z0-9_]{1,9}$` (formato de clave de Jira Cloud: empieza con mayúscula, hasta 10 caracteres). No se pasa a mayúsculas: una clave en minúsculas es un error de configuración. Nunca entra en una JQL: viaja como parámetro de consulta (`params`) que codifica `httpx`.
   - **Cambio de regla (2026-11-21, etapa 15):** desde la decisión 9, `JIRA_PROJECT` **sí entra en una JQL**, la de Sincronizar, y solo por `jql.build_project_assignees_jql`. Ver la decisión 9 para las condiciones.
4. **Método nuevo de solo lectura.** `JiraClient.list_assignable_users(project_key) -> AssignableUsers` (`users: list[JiraUser]`, `truncated: bool`). **Hipótesis por verificar con el Jira real:** `GET /rest/api/3/user/assignable/search?project=<KEY>&startAt=<n>&maxResults=<m>` devuelve una lista JSON de usuarios (`accountId`, `displayName`, `accountType`, `emailAddress` opcional), sin total. Paginamos con `ASSIGNABLE_PAGE_SIZE = 100` hasta recibir una página con menos de 100 elementos crudos, con un tope `MAX_USER_PAGES = 20` (si se alcanza, `truncated=True`). Filtramos con `_parse_user` (solo `accountType == "atlassian"`) y quitamos duplicados por `accountId`. `JiraUser` gana `email: str | None = None` (Jira puede ocultarlo por privacidad). El método rechaza con `ValueError` una clave que no cumpla `PROJECT_KEY_PATTERN` (defensa en profundidad).
   - **Hipótesis descartada (2026-11-21).** El endpoint responde como se supuso (lista JSON, paginación sin total), pero su **significado** no sirve: en el sitio del usuario devuelve casi todo el sitio, porque el permiso de ser asignado lo tiene casi todo el mundo. La decisión 9 reemplaza la fuente. `list_assignable_users`, `ASSIGNABLE_USERS_PATH`, `ASSIGNABLE_PAGE_SIZE` y `MAX_USER_PAGES` se retiran en la etapa 16. `JiraUser.email` y `_parse_user` se quedan: los usa la fuente nueva.
5. **Sincronización en el dominio** (`domain/people_sync.py`). `sync_people(session, users) -> SyncResult` (`created`, `updated`, `unchanged`, `skipped`), todo en una sola transacción (se revierte si algo falla). Procesa los usuarios ordenados por `account_id`, para que el resultado sea determinista. Por cada usuario:
   - Si ya hay una persona con ese `jira_account_id`, actualiza el nombre (con la regla de choques de abajo) y el email solo si Jira trae uno. **No toca `active`.**
   - Si no existe, la crea **inactiva**, con `jira_account_id` y email.
   - Las personas cuyo `accountId` ya no aparece en el proyecto **no se tocan** (ni se borran ni se desactivan).
   - **Regla de choques de nombre** (el nombre es único sin distinguir mayúsculas, como en `catalog._ensure_name_is_free`):
     1. El nombre base es `display_name` sin espacios alrededor, cortado a `NAME_MAX_LENGTH` (100). Si queda vacío, se usa el `accountId`.
     2. Si otra persona ya usa ese nombre, se prueba `"<base> (<últimos 6 caracteres del accountId>)"`, cortando la base para no pasar de 100.
     3. Si también está ocupado, se prueba `"<base> (<accountId completo>)"`.
     4. Si aun así choca, el usuario se omite y suma a `skipped`.
     - Es estable: una persona que ya tiene el nombre con sufijo no cambia en la siguiente sincronización mientras el nombre base siga ocupado.
   - **Sin vinculación de personas manuales** (decidido por el usuario el 2026-11-21: "no se crearán personas manuales"): el upsert es solo por `accountId`; no hay conteo `linked`. Las personas manuales existentes quedan en la grilla y solo se activan o desactivan.
6. **Botón Sincronizar.** `POST /settings/jira/sync`, detrás del middleware. Sin Jira configurado o sin `JIRA_PROJECT`, muestra un aviso y no llama a Jira. Con error de Jira, muestra el texto de `connection.error_text`. Si todo sale bien, muestra los conteos. Los avisos de error siguen el patrón actual de `_render_settings` (`422` con `role="alert"`). El resultado correcto se muestra con `200` y `role="status"`.
7. **Sin alta ni edición manual.** Se retiran `POST /settings/people`, la edición de nombre, email y `accountId`, `POST /settings/jira/user-search` y `POST /settings/jira/assign`, con sus pruebas. `POST /settings/people/{id}` solo acepta `action` en `{activate, deactivate}`; cualquier otro valor responde `400`. Después se borra el código que queda sin uso: `catalog.update_person`, `set_jira_account_id`, `DuplicateJiraAccountError`, `_rename_entry`, `JiraClient.search_users` y sus mensajes. `catalog.create_person` **se conserva**: las pruebas lo usan como fixture y comparte con la sincronización la creación de personas (`R-10`).
8. **Grilla de personas.** `GET /settings` acepta `status` (`all` | `active` | `inactive`; por defecto `all`), `sort` (`name` | `account` | `status`; por defecto `name`) y `order` (`asc` | `desc`; por defecto `asc`). Los valores se validan contra `StrEnum` cerrados; cualquier otro responde `400` con `INVALID_FILTER_MESSAGE`. El orden se aplica en Python con `casefold` (son menos de unas decenas de filas):
   - `account` ordena por email y, si falta, por `accountId`; las personas sin cuenta van al final.
   - `status` pone primero a los activos en `asc`.
   - Los empates se resuelven por nombre y luego por `id`.

   Las columnas son Nombre, Cuenta Jira (email o `accountId`; si no tiene, "Sin cuenta de Jira"), Estado y Acción. Los encabezados son enlaces con `hx-get` y `aria-sort`. El filtro es un `<select>` con `hx-get` al cambiar. Activar y desactivar usa `hx-post` y devuelve solo la tabla con el mismo filtro y orden (campos ocultos `status`, `sort` y `order`). Sin HTMX, redirige con `303` a `/settings?status=…&sort=…&order=…`. No se agregan dependencias: HTMX y Pico ya están en `web/static/`.
9. **Fuente de la sincronización: personas asignadas a tickets recientes del proyecto** (decidido por el usuario el 2026-11-21, con la ventana de 90 días propuesta por el orquestador). Reemplaza la fuente de la decisión 4.
   - **Quién cuenta.** Una persona es "del proyecto" si está asignada a algún ticket de `JIRA_PROJECT` actualizado en los últimos `PROJECT_PEOPLE_WINDOW_DAYS = 90` días. La constante vive en `jira/jql.py` y es **ajustable** en un solo lugar.
   - **JQL** (`jql.build_project_assignees_jql(project_key) -> str`):
     `project = "<KEY>" AND assignee IS NOT EMPTY AND updated >= -90d`.
     La cláusula de fecha reutiliza `RELATIVE_CLAUSE` con el campo `updated` y la ventana (`R-10`). Es relativa, así que no depende del reloj de la app y las pruebas son deterministas. No lleva `ORDER BY` ni usa la JQL base (`JIRA_JQL`): son consultas independientes.
   - **Regla de seguridad de la clave** (cambia la regla de la decisión 3 y la de `AGENTS.md` "Jira"):
     1. La clave sale de la configuración, nunca del navegador. La ruta no lee ningún campo del formulario para armar la JQL.
     2. `build_project_assignees_jql` vuelve a validar la clave con `PROJECT_KEY_PATTERN` (importado de `config.py`, sin copiarlo) y lanza `ValueError(INVALID_PROJECT_KEY_MESSAGE)` antes de componer nada.
     3. La clave va **entre comillas dobles**. El patrón ya excluye comillas, espacios, paréntesis y guiones, así que no puede cerrar la cadena. Las comillas además evitan que una clave válida que coincide con una palabra reservada de JQL (`OR`, `IN`, `IS`, `NOT`) cambie el sentido de la consulta.
     4. Es el **único** lugar donde un valor de configuración distinto de la JQL base entra en una JQL.
   - **Método de lectura** (`JiraClient.list_project_assignees(project_key) -> ProjectUsers`). `AssignableUsers` se renombra a `ProjectUsers` (`users`, `truncated`), con los mismos campos. El método:
     - arma la JQL con `build_project_assignees_jql`, así que una clave inválida da `ValueError` sin ninguna petición;
     - busca con `POST /rest/api/3/search/jql` y `fields=["assignee"]`, para no traer datos que no usa;
     - pagina con `nextPageToken`, con el mismo tope `MAX_PAGES` y las mismas reglas de `truncated` que `search_issues`. El bucle de paginación se extrae a un helper privado que comparten los dos métodos (`R-10`); `search_issues` no cambia de comportamiento;
     - lee `fields.assignee` de cada ticket con `_parse_user`: sin asignado se ignora; cuenta distinta de `atlassian` (o sin `accountType`) se ignora; `emailAddress` es opcional. Quita duplicados por `accountId` (se queda el primero que aparece).
   - **Por qué `_parse_user` estricto** aunque el encargo diga "si viene": Jira Cloud siempre envía `accountType` en el objeto de usuario, y reutilizar `_parse_user` evita una segunda regla de filtrado. Si en la prueba manual llegaran 0 personas, es lo primero que se revisa (ver Riesgos).
   - **`sync_people` no cambia** (decisión 5): recibe la misma `list[JiraUser]`. Solo cambia la fuente.
10. **Sección Jira sin estado de conexión** (pedido del usuario del 2026-11-21; retiro del chequeo al arrancar decidido por el orquestador). Etapas 17 y 18.
    - **Qué queda en pantalla:** el título "Jira", el formulario de **Sincronizar** (siempre visible, como hoy) y sus avisos (`role="alert"` / `role="status"`).
    - **"Jira no está configurado." se queda**, solo cuando no hay cliente de Jira (`request.app.state.jira_client is None`, el mismo criterio que usa `sync_jira_people`). Por qué: explica de antemano por qué Sincronizar va a fallar y evita un clic inútil. No habla de la JQL ni de una verificación, que es lo que el usuario pidió quitar. Con Jira configurado no se muestra ningún texto de estado.
    - **Fuera:** el párrafo de estado, "Sin verificar", "JQL válida", el error de la JQL base en Configuración, el botón **Probar conexión** y `POST /settings/jira/test`. La ruta no se reemplaza: un `POST` ahí responde `404`, como cualquier ruta inexistente. El middleware sigue antes del ruteo, así que sin `Origin` sigue siendo `403`.
    - **Chequeo al arrancar fuera** (etapa 18): `create_app` ya no tiene `lifespan` ni `app.state.jira_connection` y **no hace ninguna petición a Jira al arrancar**. Un error de la JQL base se ve al usarla: Incidencias y Estadísticas ya muestran el detalle de Jira (`error_text`). El rechazo de `ORDER BY` en `config.py` sigue igual, porque no llama a Jira.
    - **Se quedan:** `connection.error_text` (con su módulo, para no tocar tres importadores), `JIRA_STATE_INVALID_JQL`, `JIRA_QUERY_UNKNOWN_TEXT` y `JIRA_NOT_CONFIGURED_TEXT`. No se renombran (`JIRA_STATE_INVALID_JQL` ya no describe un "estado", pero renombrarlo toca más archivos sin cambiar nada visible).
    - **`JiraClient.validate_jql` fuera (resuelta por el orquestador el 2026-11-21).** Tras la etapa 18 nadie la llama en `src` (`grep`), y no se deja código muerto. La etapa 19 retira `validate_jql`, `_validate_by_search`, `JqlValidation`, `PARSE_PATH`, `FALLBACK_PARSE_STATUSES`, `VALIDATION_MODE`, `PROBE_FIELDS`, `PROBE_PAGE_SIZE` y el parámetro `accepted` de `_request`. `JiraClient` queda con **dos** métodos públicos, los dos de lectura: `search_issues` y `list_project_assignees`. `tests/jira_fakes.py` saca `jql/parse` de la lista blanca, así que cualquier llamada futura a ese endpoint rompe las pruebas. `JiraQueryError` se queda (la usan la búsqueda, Sincronizar y `error_text`).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por el tope de tamaño: con la etapa 2 suma 11 archivos. |
| 2 | 2 | Va sola: cambia el contrato `PeriodSummary` y la arquitectura de la fase 2 (7 archivos), y junto a otra etapa pasa el tope. |
| 3 | 3 | Va sola por el tope de tamaño: con la etapa 4 suma 11 archivos (las dos tocan `records.py` y `routes_records.py`). |
| 4 | 4 | Va sola por el tope de tamaño (ver tanda 3). |
| 5 | 5 | Va sola por el tope de tamaño: con la etapa 6 suma 10 archivos. |
| 6 | 6, 7 | Dos cambios chicos e independientes (modelo y configuración), en archivos distintos: 8 archivos y unas 250 líneas. |
| 7 | 8, 9 | El método del cliente y la sincronización comparten `JiraUser` según las decisiones 4 y 5, que fijan el contrato entre ellas. Son 7 archivos. La decisión de vinculación de la etapa 9 quedó resuelta (no vincular). |
| 8 | 10, 11 | Agregar Sincronizar y retirar el flujo manual cambian la misma pantalla en bloques distintos, con el diseño fijado en las decisiones 6 y 7. Son 8 archivos y unas 500 líneas. |
| 9 | 12, 13 | Limpieza del código sin uso y datos de la grilla en el dominio: archivos de dominio y cliente, 8 archivos. La etapa 12 va primero, así su "antes" es la base de la tanda. |
| 10 | 14 | Va sola: pide una revisión visual manual de la grilla y una prueba manual de Sincronizar contra el Jira real del usuario. |
| 11 | 15 | Va sola por el tope de tamaño: con la etapa 16 suma 11 archivos. Además cambia una regla de seguridad (JQL), que conviene revisar aislada. |
| 12 | 16 | Va sola: pide la prueba manual del usuario contra `LLT` (y cierra la revisión visual pendiente de la etapa 14). |
| 13 | 17 | Va sola: pide revisión visual manual (la final de la grilla y la sección Jira, junto con la de la etapa 16, en la misma sesión del usuario). Además, con la etapa 18 suma 10 archivos. |
| 14 | 18 | Va sola: retira lo que la etapa 17 deja sin consumidor, así que su revisión depende de que la 17 esté aprobada. |
| 15 | 19 | Va sola: retira lo que la etapa 18 deja sin uso, así que su revisión depende de que la 18 esté aprobada. Son 7 archivos. |

Tope por tanda (del encargo): 8 archivos distintos sin contar `docs/plans/` (pruebas, `README.md` y `AGENTS.md` incluidos) y unas 600 líneas cambiadas.

## Etapas

### Etapa 1 — Estadísticas sin áreas (pantalla y CSV)
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** quitamos la tabla "Áreas con más horas-persona" de Estadísticas y la sección `areas` de la exportación CSV. El dominio sigue calculando `report.areas` (se retira en la etapa 2); la pantalla simplemente deja de leerlo.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — fuera `StatsSection.AREAS`, `_areas_table` y su entrada en el mapa de exportadores; el docstring del módulo deja de nombrar áreas.
- `src/radar_equipo/web/templates/stats.html` — fuera el bloque de áreas (`:94-110`).
- `src/radar_equipo/web/ui_messages.py` — fuera `AREAS_HEADING_STATS` y `NO_AREA_LABEL`. `AREA_LABEL` se queda: lo usa Registros hasta la etapa 4.
- `tests/web/test_stats_web.py` — se quitan las expectativas de `areas` y se agregan los casos nuevos.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Estadísticas": se quita "las 5 áreas con más horas-persona (… «Sin área»)" y `areas` de la lista de secciones del CSV (`:82-87`).
- `AGENTS.md` — sin cambios de documentación: no describe las secciones de Estadísticas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats` con un registro de un área (insertado antes de la etapa con `catalog.create_area` y `area_id`) → el HTML no contiene "Áreas con más horas-persona" ni "Sin área".
  - `GET /stats` → no hay ningún enlace `section=areas`; siguen los de `team`, `by_member`, `requesters`, `issues` y `weekly`.
  - `GET /stats/export.csv?section=areas&from=…&to=…` → `400` con `ui_messages.INVALID_SECTION_ERROR`.
  - Las demás secciones del CSV siguen respondiendo `200` con sus encabezados (prueba parametrizada existente, sin `areas`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo` y abrir `/stats`: no aparece la tabla de áreas y las tarjetas y demás tablas siguen igual.

**Lista para aprobar cuando:**
- `grep -n -i "area" src/radar_equipo/web/routes_stats.py src/radar_equipo/web/templates/stats.html` no devuelve nada.
- `section=areas` responde `400` y las otras cinco secciones siguen funcionando.
- `domain/stats.py` y `domain/summary.py` no cambian en esta etapa.
- Documentación al día: `README.md` ("Estadísticas") ya no menciona áreas ni la sección `areas` del CSV.

### Etapa 2 — Contrato `PeriodSummary` sin áreas
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** quitamos las áreas del dominio de estadísticas y del resumen del período: `AreaStats`, `StatsReport.areas`, `_areas` y `TOP_AREAS` en `stats.py`, y `SummaryRecord.area` en `summary.py`. El JSON de `/stats/summary.json` deja de traer `stats.areas` y `records[].area`. Como `PeriodSummary` es el contrato de la fase 2, actualizamos en la misma etapa su diseño en la arquitectura y la nota de `AGENTS.md`. `records.area_names` se queda: lo usa la lista de Registros hasta la etapa 3.

**Archivos que se tocan:**
- `src/radar_equipo/domain/stats.py` — fuera `AreaStats`, `StatsReport.areas`, `_areas`, `TOP_AREAS` y el import de `Area`.
- `src/radar_equipo/domain/summary.py` — fuera `SummaryRecord.area` y el uso de `area_names`.
- `tests/integration/test_stats.py` — se borran las pruebas de áreas (`:142, 157-173, 237-266, 377`), los fixtures dejan de pasar `area_id` y se agregan los casos nuevos.
- `tests/integration/test_summary.py` — el fixture deja de crear un área y se agregan los casos nuevos.
- `docs/architecture/radar-equipo.md` — ver Documentación.
- `AGENTS.md`, `README.md` — ver Documentación.

**Documentación (R-09):**
- `docs/architecture/radar-equipo.md`:
  - "Servicio resumen del período": la lista de registros ya no incluye área.
  - Funcionalidades 1, 4 y 5 (`:79, 87, 88`): sin área ni "top de áreas".
  - Modelo de datos (`:167, 171, 185`): nota "`area` y `record.area_id` quedan en la base como datos heredados, sin uso en la app y sin migración que los borre".
  - Fase 2 (`:225`): "focos de interrupción por solicitante y por persona".
  - Una línea fechada en la bitácora o en la cabecera que explique el cambio del contrato.
- `AGENTS.md` — "Dominio": `PeriodSummary` ya no trae áreas, y se recuerda que la fase 2 se diseña sobre el contrato actualizado en la arquitectura.
- `README.md` — "Exportar resumen (JSON)" (`:99-101`): fuera "áreas" de `stats` y "área" de `records`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base (SQLite temporal) y unitarias del modelo Pydantic.
- Crítica: no (cambia la forma del contrato, no cálculos ni cifras).
- Casos de prueba (se escriben primero):
  - `"areas" not in stats.StatsReport.model_fields` y `not hasattr(stats, "AreaStats")`.
  - `"area" not in summary.SummaryRecord.model_fields`.
  - `build_period_summary` sobre un registro con `area_id` cargado → `model_dump()` no tiene la clave `area` en ningún registro ni `areas` en `stats`, y las demás cifras (equipo, miembros, solicitantes, issues, semanal) son las mismas que antes.
  - `GET /stats/summary.json` (prueba existente de `tests/web/test_stats_summary_web.py`) sigue `200`. Si alguna prueba de ese archivo fija las claves, se ajusta aquí y cuenta como archivo de la etapa.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, descargar `/stats/summary.json` y confirmar que no aparecen `areas` ni `area`.

**Lista para aprobar cuando:**
- `grep -n -i "area" src/radar_equipo/domain/stats.py src/radar_equipo/domain/summary.py` no devuelve nada.
- El JSON del resumen no tiene `stats.areas` ni `records[].area`, y el resto de los campos no cambia.
- La arquitectura describe el contrato nuevo y deja constancia del cambio; ya no promete áreas en la fase 2.
- Documentación al día: `docs/architecture/radar-equipo.md`, `AGENTS.md` ("Dominio") y `README.md` ("Exportar resumen (JSON)") describen `PeriodSummary` sin áreas.

### Etapa 3 — Lista, filtros y CSV de Registros sin área
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** quitamos el filtro por área, la columna "Área" de la tabla y del CSV, el parámetro `area_id` de `records.list_records` y la función `records.area_names`. El formulario de alta y edición se trata en la etapa 4.

**Archivos que se tocan:**
- `src/radar_equipo/domain/records.py` — fuera el parámetro `area_id` de `list_records` y `area_names`.
- `src/radar_equipo/web/routes_records.py` — fuera `RecordFilters.area_id` (y en `query_string`), `RecordRow.area`, la celda del CSV, el uso de `area_names` en `_build_rows` y `"areas"` del contexto de la lista.
- `src/radar_equipo/web/templates/records_list.html` — fuera el `<select name="area_id">`.
- `src/radar_equipo/web/templates/records_table.html` — fuera la columna Área.
- `src/radar_equipo/web/ui_messages.py` — `CSV_HEADERS` sin "Área".
- `tests/integration/test_records.py` — se borra la parte de área de `test_list_records_filters_by_area_and_issue_key` (queda el filtro por issue) y se agregan los casos nuevos.
- `tests/web/test_records_list_web.py` — pruebas de lista, filtros y CSV sin área (las de edición son de la etapa 4).
- `tests/web/test_layout_web.py` — el fixture (`:253-263`) deja de crear un área.

**Documentación (R-09):**
- `README.md` — "Registros": fuera "área" de los filtros (`:66`) y de la descripción del CSV si la nombra.
- `AGENTS.md` — sin cambios de documentación: no describe filtros ni columnas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base y funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `records.list_records(session, area_id=1)` → `TypeError` por argumento inesperado `area_id`.
  - `not hasattr(records, "area_names")`.
  - `GET /records` → el HTML no tiene `name="area_id"` ni el encabezado "Área".
  - `GET /records?area_id=3` → `200` y lista todos los registros (el parámetro se ignora). Reemplaza el caso `{"area_id": "-1"}` de `test_invalid_filters_return_bad_request`, que se quita.
  - `GET /records/export.csv` → la primera fila es `CSV_HEADERS` sin "Área" y cada fila tiene una celda menos.
  - Petición HTMX (`HX-Request`) a `/records` → la tabla parcial tampoco tiene la columna.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, abrir `/records`, filtrar y exportar el CSV: no aparece el área en ningún lado.

**Lista para aprobar cuando:**
- La lista, la tabla parcial y el CSV no muestran área, y `?area_id=` se ignora sin error.
- `list_records` no acepta `area_id` y `area_names` ya no existe.
- La columna `record.area_id` de la base no cambia (la etapa no escribe en ella).
- Documentación al día: `README.md` ("Registros") ya no menciona el filtro ni la columna de área.

### Etapa 4 — Formulario de registro sin área (alta, edición y duplicar), conservando el dato
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** quitamos el campo Área del formulario de alta, edición y duplicado. También quitamos `RecordInput.area_id`, `_ensure_area_is_valid`, `InvalidAreaError` y la escritura de `record.area_id` en `_apply` (decisión 1). Un registro que ya tenía área la **conserva** al editarse.

**Archivos que se tocan:**
- `src/radar_equipo/domain/records.py` — fuera `InvalidAreaError`, `RecordInput.area_id`, `_ensure_area_is_valid`, la línea `record.area_id = …` de `_apply`, los `Raises` de los docstrings y el import de `Area`.
- `src/radar_equipo/web/routes_records.py` — fuera `RecordForm.area`, `_resolve_area_id`, `keep_area_id`, el `except InvalidAreaError` y `"areas"` del contexto del formulario.
- `src/radar_equipo/web/templates/record_form.html` — fuera el campo y la `datalist` (`:41-45`).
- `src/radar_equipo/messages.py` — fuera `INVALID_AREA_MESSAGE`.
- `src/radar_equipo/web/ui_messages.py` — fuera `AREA_LABEL` e `INVALID_AREA_ERROR`.
- `tests/integration/test_records.py` — se borran las pruebas de área (`:67-86, 216-223, 253-284`) y se agregan las de conservación.
- `tests/web/test_record_form_web.py` — se borran las pruebas de área y se agregan los casos nuevos.
- `tests/web/test_records_list_web.py` — pruebas de edición (`:288-412, 487-492`) sin área.

**Documentación (R-09):**
- `README.md` — "Registrar": fuera "el área (escriba o elija …)" (`:58`) y "área" de lo que copia "Duplicar" (`:63`).
- `AGENTS.md` — sin cambios de documentación: la regla de datos se documenta en la etapa 6, junto con el modelo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base y funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `records.RecordInput(..., area_id=1)` → error de validación (campo desconocido) o `TypeError`, según la configuración de Pydantic de `RecordInput`; la prueba fija el comportamiento real.
  - `not hasattr(records, "InvalidAreaError")`.
  - **Conservación:** se inserta un área con SQL directo (`INSERT INTO area …`) y se fija `record.area_id` con `UPDATE` sobre un registro creado. Luego `records.update_record(...)` cambia la descripción → `SELECT area_id FROM record WHERE id = …` devuelve el mismo id.
  - **Alta:** `create_record` deja `area_id` en `NULL` (comprobado con SQL directo).
  - `GET /records/new` y `GET /records/{id}/edit` → sin `name="area"` ni `datalist id="areas-list"`.
  - `POST /records` con un campo `area=Soporte` sobrante → se guarda igual (`303`) y `area_id` queda `NULL`.
  - `POST /records/{id}` (editar) de un registro con área → `303` y `area_id` se conserva (web, con SQL directo).
  - Duplicar un registro con área → el formulario prellenado no tiene área.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- Sobre una copia de una base con áreas: editar un registro desde la app y confirmar con `sqlite3 <copia> "select id, area_id from record"` que el valor no cambió.

**Lista para aprobar cuando:**
- `grep -rn -i "area" src/radar_equipo --include=*.py --include=*.html | grep -vi textarea` solo encuentra `models.py`, `catalog.py`, `routes_settings.py`, `settings.html` y textos de Configuración en `ui_messages.py` (se retiran en las etapas 5 y 6).
- Editar un registro con área conserva `area_id` y crear uno lo deja en `NULL` (pruebas con SQL directo).
- Documentación al día: `README.md` ("Registrar") ya no menciona el área.

### Etapa 5 — Configuración y catálogo sin áreas
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** retiramos la sección Áreas de Configuración, sus dos rutas `POST` y las funciones de áreas del catálogo. `CatalogEntry` deja de incluir `Area`: los helpers genéricos pueden quedar tipados solo con `Person`, sin cambiar su comportamiento.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_settings.py` — fuera `create_area`, `edit_area`, `"areas"` del contexto y "areas" de los docstrings.
- `src/radar_equipo/web/templates/settings.html` — fuera la sección de áreas (`:46-77`).
- `src/radar_equipo/web/ui_messages.py` — fuera `AREAS_HEADING`, `ADD_AREA_BUTTON`, `NO_AREAS_TEXT` y `AREA_DUPLICATE_NAME_ERROR`.
- `src/radar_equipo/domain/catalog.py` — fuera `create_area`, `update_area`, `activate_area`, `deactivate_area`, `list_areas` y `Area` de `CatalogEntry`; docstring del módulo.
- `tests/integration/test_catalog.py` — se borran las pruebas de áreas (`:196-264`) y se agrega el caso nuevo.
- `tests/web/test_settings_web.py` — se borran las pruebas de áreas (`:249-299`), se ajusta `test_get_settings_lists_people_areas…` y se agregan los casos nuevos.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso" (`:52-54`): "abra Configuración y cargue las personas del equipo"; fuera las áreas. El texto de sincronización llega en la etapa 10.
- `AGENTS.md` — "Estructura": `catalog.py` sigue igual de nombre; sin cambios de documentación (no menciona áreas).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base y funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `not hasattr(catalog, name)` para `create_area`, `update_area`, `activate_area`, `deactivate_area` y `list_areas` (parametrizada).
  - `GET /settings` → sin "Áreas", sin `action="/settings/areas"`.
  - `POST /settings/areas` con `Origin` válido → `404` o `405` (la ruta ya no existe), y la tabla `area` no gana filas (`SELECT count(*) FROM area`).
  - `POST /settings/areas/1` → `404` o `405`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, abrir `/settings`: solo quedan Personas y Jira.

**Lista para aprobar cuando:**
- Configuración no muestra áreas y sus rutas no existen.
- `catalog.py` no importa `Area` y las funciones de personas pasan sus pruebas sin cambios.
- Documentación al día: `README.md` ("Uso") ya no pide cargar áreas.

### Etapa 6 — Modelo sin `Area` ni `Record.area_id` (los datos quedan en la base)
**Estado:** ✅ Aprobada
**Tanda:** 6

**Qué vamos a hacer:** dejamos de mapear la clase `Area` y la columna `Record.area_id` en `models.py` (decisión 1). **No** se crea ninguna migración. La tabla y la columna siguen en la base con sus datos. Si quedó alguna referencia, mypy y las pruebas la delatan.

**Archivos que se tocan:**
- `src/radar_equipo/models.py` — fuera `class Area` y `Record.area_id`; el docstring de `Record` dice que la columna `area_id` existe en la base como dato heredado y no se mapea a propósito.
- `tests/integration/test_models.py` — `test_area_rejects_duplicate_name` pasa a SQL directo (la restricción `UNIQUE` sigue en la base) y se agregan los casos nuevos.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Base de datos": "La tabla `area` y la columna `record.area_id` quedan en la base como datos heredados: el modelo no las mapea y ninguna migración las borra ni las modifica".
- `README.md` — sin cambios de documentación: no hay efecto visible para el usuario.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `not hasattr(models, "Area")` y `"area_id" not in models.Record.__table__.columns`.
  - Después de `upgrade_to_head`, `PRAGMA table_info(record)` sigue listando `area_id` y la tabla `area` existe (la lista de tablas de `test_models.py:15` no cambia).
  - Un área y un `record.area_id` cargados con SQL directo sobreviven a crear, editar y borrar lógicamente registros por el ORM (`deleted_at`): el valor sigue igual.
  - Insertar dos áreas con el mismo nombre por SQL directo → `IntegrityError` (la restricción sigue en la base).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes (`mypy src` sin errores confirma que no queda ninguna referencia).
- `ls migrations/versions` sigue mostrando solo `0001_initial.py`.

**Lista para aprobar cuando:**
- `grep -rn -i "area" src/radar_equipo --include=*.py --include=*.html | grep -vi textarea` solo encuentra el docstring de `Record`.
- No hay migraciones nuevas y las pruebas con SQL directo demuestran que los datos de área se conservan.
- Documentación al día: `AGENTS.md` ("Base de datos") explica que `area` y `record.area_id` quedan en la base sin mapear.

### Etapa 7 — Variable `JIRA_PROJECT`
**Estado:** ✅ Aprobada
**Tanda:** 6

**Qué vamos a hacer:** agregamos `jira_project: str | None` a `Settings` (alias `JIRA_PROJECT`), validado con `PROJECT_KEY_PATTERN` (decisión 3). También agregamos la propiedad `jira_sync_ready` (Jira configurado **y** `jira_project` definido). La variable no entra en el chequeo de "todas o ninguna".

**Archivos que se tocan:**
- `src/radar_equipo/config.py` — `JIRA_PROJECT_VAR`, `PROJECT_KEY_PATTERN`, `INVALID_PROJECT_KEY_MESSAGE` (en inglés), campo, `field_validator` y propiedad.
- `tests/unit/test_config.py` — casos nuevos.
- `tests/conftest.py` — `JIRA_PROJECT` en `CONFIG_ENV_VARS`, para que la máquina no contamine las pruebas.
- `.env.example` — línea comentada `# JIRA_PROJECT=OPS` con su explicación.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — tabla de "Configuración": fila `JIRA_PROJECT` ("Clave del proyecto de Jira cuyas personas asignables se sincronizan; mayúsculas, hasta 10 caracteres", "sin definir"), y una línea que aclara que es opcional y no forma parte del grupo de cuatro.
- `AGENTS.md` — "Configuración": `JIRA_PROJECT` se valida con `PROJECT_KEY_PATTERN`, nunca entra en una JQL y solo habilita Sincronizar.
- `.env.example` — la línea nueva.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `JIRA_PROJECT=OPS` → `settings.jira_project == "OPS"`.
  - Válidos en el borde: `AB`, `A1`, `A_B`, `ABCDEFGHIJ` (10).
  - Inválidos → `ValidationError` con `INVALID_PROJECT_KEY_MESSAGE`: `ops` (minúsculas), `1OPS`, `A` (1), `ABCDEFGHIJK` (11), `OPS-1`, `OPS) OR (1=1`, `""`, `" OPS"`.
  - Sin `JIRA_PROJECT` → `None` y la configuración de Jira completa sigue válida.
  - Con `JIRA_PROJECT` y sin las otras cuatro → válido (es independiente) y `jira_sync_ready is False`.
  - `jira_sync_ready` es `True` solo con Jira completo y proyecto definido (tabla de 4 combinaciones).
  - `.env.example` contiene `JIRA_PROJECT=` (prueba de texto, como las existentes si las hay; si no, se omite este caso).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `JIRA_PROJECT=ops uv run radar-equipo` → no arranca y el error dice qué variable falló, sin mostrar el token.

**Lista para aprobar cuando:**
- `Settings` acepta solo claves que cumplen `^[A-Z][A-Z0-9_]{1,9}$` y la variable es independiente del grupo de cuatro.
- `tests/conftest.py` limpia `JIRA_PROJECT`.
- Documentación al día: `README.md` (tabla de Configuración), `AGENTS.md` ("Configuración") y `.env.example` describen `JIRA_PROJECT`.

### Etapa 8 — `JiraClient.list_assignable_users`
**Estado:** ✅ Aprobada
**Tanda:** 7

**Qué vamos a hacer:** agregamos el método de solo lectura de la decisión 4, con paginación `startAt`/`maxResults`, tope de páginas, filtro `atlassian`, quitado de duplicados y email opcional en `JiraUser`. La hipótesis del endpoint queda escrita en el docstring y en la arquitectura; la verificación real es la prueba manual de la etapa 14.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — `ASSIGNABLE_USERS_PATH = "/rest/api/3/user/assignable/search"`, `ASSIGNABLE_PAGE_SIZE`, `MAX_USER_PAGES`, modelo `AssignableUsers`, `JiraUser.email`, `_parse_user` lee `emailAddress` (vacío o mayor a `EMAIL_MAX_LENGTH` → `None`) y el método nuevo.
- `tests/unit/test_jira_client.py` — ruta nueva en la lista blanca, `PUBLIC_METHODS` con `list_assignable_users` y los casos nuevos.
- `AGENTS.md`, `docs/architecture/radar-equipo.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Jira": el cliente expone también `list_assignable_users` (lectura, `GET`). Se mantiene la regla de no agregar métodos que escriban.
- `docs/architecture/radar-equipo.md` — "Solo lectura por diseño" (`:161`) suma el método. "Mapeo persona ↔ Jira" (`:144`) describe la sincronización por proyecto. "Preguntas abiertas" (`:346`) suma la hipótesis del endpoint de asignables.
- `README.md` — sin cambios de documentación: todavía no hay nada visible (llega en la etapa 10).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias con `httpx.MockTransport` (lista blanca de rutas) y `sleep` inyectado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Una página con 2 `atlassian` y 1 `app` → 2 usuarios, `truncated=False`. La petición es `GET` a `ASSIGNABLE_USERS_PATH` con `project=OPS`, `startAt=0` y `maxResults=100`.
  - Dos páginas (100 crudos + 3) → se piden `startAt=0` y `startAt=100`, se devuelven todos y no hay tercera petición.
  - Página exacta de 100 seguida de una vacía → termina sin error.
  - Un usuario repetido en dos páginas → aparece una sola vez.
  - `MAX_USER_PAGES` páginas llenas → se detiene en el tope y devuelve `truncated=True`.
  - `emailAddress` presente → `email` igual; ausente, vacío o de más de 254 caracteres → `None`.
  - Respuesta que no es lista, o un usuario sin `accountId` → `JiraUnavailableError`.
  - `401` → `JiraAuthError`; `503` dos veces → `JiraUnavailableError` con un solo `sleep`.
  - `list_assignable_users("ops")` o `"OPS) OR 1=1"` → `ValueError` sin ninguna petición.
  - `PUBLIC_METHODS` es exactamente `{search_issues, validate_jql, search_users, list_assignable_users}` y ninguna petición usa un método distinto de `GET`/`POST` de lectura (prueba existente de la lista blanca).
  - El token no aparece en el `repr` de ningún error (prueba existente, extendida al método nuevo).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes. No se llama a Jira real.

**Lista para aprobar cuando:**
- El método solo hace `GET` a la ruta de asignables, pagina como dice la decisión 4 y respeta el tope.
- La clave del proyecto va como parámetro de consulta, nunca en una JQL, y se valida antes de cualquier petición.
- Documentación al día: `AGENTS.md` ("Jira") y la arquitectura nombran el método y la hipótesis.

### Etapa 9 — Sincronización de personas en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 7

**Qué vamos a hacer:** creamos `domain/people_sync.py` con `SyncResult` y `sync_people(session, users)` según la decisión 5: alta inactiva, actualización de nombre y email por `jira_account_id`, regla de choques y sin borrar a nadie. La creación de personas reutiliza un helper compartido con `catalog.create_person` (`R-10`).

**Decisión tomada (2026-11-21) — no vincular personas manuales.** El usuario indicó que no se crean personas manuales: el upsert es solo por `accountId` y no existe `linked`. Si Jira trae un nombre que ya usa una persona manual, se aplica la regla de choques (sufijo); la persona manual se desactiva a mano si sobra.

**Archivos que se tocan:**
- `src/radar_equipo/domain/people_sync.py` — se crea.
- `src/radar_equipo/domain/catalog.py` — helper compartido de creación (`_new_person(name, email, jira_account_id, active)`) usado por `create_person` y por la sincronización. Se reutilizan `normalize_name` y el chequeo de nombre libre, sin copiarlos.
- `tests/integration/test_people_sync.py` — se crea.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura": `domain/` suma `people_sync.py`. "Dominio": las reglas de la decisión 5 en tres líneas (alta inactiva, no se borra ni se desactiva a nadie, regla de choques con sufijo del `accountId`) y que no se vincula a personas manuales.
- `README.md` — sin cambios de documentación: el efecto visible llega con el botón (etapa 10).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base (SQLite temporal).
- Crítica: no. No toca dinero ni autorización y es determinista; las pruebas cubren cada rama de la regla de choques.
- Casos de prueba (se escriben primero):
  - Usuario nuevo → persona creada **inactiva**, con `jira_account_id` y email; `created == 1`.
  - Usuario existente con otro nombre en Jira → nombre actualizado y `active` sin cambiar (probado con un activo y con un inactivo); `updated == 1`.
  - Usuario existente idéntico → `unchanged == 1` y ninguna escritura (`updated_at` no aplica a `Person`; se comprueba que los valores no cambian).
  - Email: Jira trae email → se guarda o actualiza; Jira trae `None` → se conserva el email anterior.
  - Persona con `accountId` que ya no viene en la lista → intacta (nombre, email y `active`).
  - Persona con registros (`record_person`) → la sincronización nunca falla por FK y no borra nada.
  - Choque con una persona de **otra** cuenta: `"Ana Gómez"` ocupado → `"Ana Gómez (abc123)"` (últimos 6 del `accountId`); también ocupado → `"Ana Gómez (<accountId>)"`; también ocupado → omitido, `skipped == 1`.
  - Choque que solo difiere en mayúsculas (`"ANA GÓMEZ"` vs `"ana gómez"`, comparados con `casefold`) → se trata como choque.
  - Dos usuarios de Jira con el mismo `displayName` → el de `accountId` menor se queda el nombre base y el otro lleva sufijo; repetir la sincronización no cambia nada (`unchanged == 2`).
  - `displayName` de 150 caracteres → nombre de 100; con sufijo, base recortada para que el total sea 100.
  - `displayName` en blanco → nombre = `accountId`.
  - Lista vacía → todo en 0 y sin cambios.
  - `accountId` repetido en la entrada → se procesa una vez.
  - Fallo a mitad (se fuerza con un usuario cuyo email supera la columna, o con un `flush` que falla) → `rollback`: ninguna persona nueva queda guardada.
  - Sin vinculación: una persona manual `"Luis Pérez"` sin cuenta y Jira trae `"luis pérez"` → la manual queda intacta (sin `accountId`) y se crea `"luis pérez (<últimos 6>)"` inactiva por la regla de choques.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.

**Lista para aprobar cuando:**
- Cada regla de la decisión 5 (sin vinculación) tiene su prueba y pasa.
- Una persona creada por la sincronización nace inactiva y ninguna persona existente cambia de estado.
- La sincronización es atómica (prueba de rollback) y repetirla no cambia nada.
- Documentación al día: `AGENTS.md` ("Estructura" y "Dominio") describe `people_sync.py` y sus reglas.

### Etapa 10 — Botón "Sincronizar" en Configuración
**Estado:** ✅ Aprobada
**Tanda:** 8

**Qué vamos a hacer:** agregamos `POST /settings/jira/sync` y el botón en la sección Jira de Configuración, visible siempre en esa sección (decisión 6). El botón llama a `client.list_assignable_users(settings.jira_project)` y después a `people_sync.sync_people`, y muestra los conteos. Si la lista se truncó, lo avisa.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_settings.py` — ruta nueva (usa `SettingsDep` y `JiraClientDep`).
- `src/radar_equipo/web/templates/settings.html` — formulario `POST` con el botón y el aviso de resultado (`role="status"`).
- `src/radar_equipo/web/ui_messages.py` — `SYNC_BUTTON` ("Sincronizar personas desde Jira"), `SYNC_RESULT_TEXT` (conteos), `SYNC_TRUNCATED_TEXT`, `SYNC_NO_PROJECT_TEXT` ("Defina `JIRA_PROJECT` para sincronizar las personas.").
- `tests/web/test_settings_jira_web.py` — casos nuevos.
- `tests/jira_fakes.py` — `ASSIGNABLE_USERS_PATH` en `JIRA_ROUTES` y `assignable_pages` en `FakeJira`.
- `tests/web/conftest.py` — `new_jira_client(..., project="OPS")` pasa `JIRA_PROJECT` a `jira_settings`.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso", primer paso: "Defina `JIRA_PROJECT`, abra Configuración y pulse **Sincronizar personas desde Jira**. Las personas nuevas llegan inactivas: active las que forman parte del equipo. Quienes salen del proyecto no se borran". Sección Jira: qué hace el botón y qué endpoint usa (lectura).
- `AGENTS.md` — sin cambios en esta etapa: la ruta queda detrás del middleware como todas, y la estructura no cambia.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient` + `FakeJira` sobre `httpx.MockTransport`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Jira configurado y `JIRA_PROJECT=OPS`, con dos usuarios `atlassian` y un `app` → `200`, el aviso dice "2 nuevas" y, al recargar `/settings`, las dos personas aparecen como **Inactiva**.
  - Repetir la sincronización → el aviso dice 0 nuevas y 2 sin cambios.
  - Sin Jira configurado → `422`, aviso "Jira no está configurado." y `fake_jira.requests == []`.
  - Jira configurado sin `JIRA_PROJECT` → `422`, `SYNC_NO_PROJECT_TEXT` y ninguna petición.
  - Jira responde `401` → texto de credenciales (`JIRA_AUTH_TEXT`), sin el token en el HTML y sin cambios en `person`.
  - Jira responde `503` dos veces → `JIRA_UNAVAILABLE_TEXT` y sin cambios en `person`.
  - Tope de páginas alcanzado → el aviso incluye `SYNC_TRUNCATED_TEXT`.
  - `POST /settings/jira/sync` sin `Origin` → `403` y ninguna petición a Jira.
  - `GET /settings/jira/sync` → `405` (nunca se sincroniza con `GET`).
  - `GET /settings` con Jira configurado → el formulario `method="post" action="/settings/jira/sync"` está presente.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- La prueba contra el Jira real queda para la etapa 14.

**Lista para aprobar cuando:**
- Sincronizar solo funciona por `POST` con `Origin` válido y no llama a Jira si falta configuración.
- Las personas nuevas aparecen inactivas y un error de Jira no deja cambios a medias.
- `FakeJira` sigue fallando ante cualquier ruta fuera de la lista blanca.
- Documentación al día: `README.md` ("Uso" y sección Jira) explica cómo sincronizar y que las personas llegan inactivas.

### Etapa 11 — Fuera el alta y la edición manual de personas
**Estado:** ✅ Aprobada
**Tanda:** 8

**Qué vamos a hacer:** retiramos el formulario de alta, la edición de nombre, email y `accountId`, y la búsqueda y asignación de cuentas (decisión 7). Cada fila de personas queda con nombre, cuenta, estado y el botón Activar/Desactivar (la grilla completa llega en la etapa 14). `POST /settings/people/{id}` solo acepta `activate` o `deactivate`.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_settings.py` — fuera `create_person`, `_create_person_with_account`, `_update_person_with_account`, `search_jira_users`, `assign_jira_account` y `_parse_person_id`; `edit_person` pasa a `set_person_status` con `action` en una lista cerrada (`400` si no).
- `src/radar_equipo/web/templates/settings.html` — fuera los `<input>` editables, el formulario de alta y el de búsqueda; la fila muestra el texto y el botón.
- `src/radar_equipo/web/ui_messages.py` — fuera los textos que quedan sin uso (`ADD_PERSON_BUTTON`, `SAVE_BUTTON` si nadie más lo usa, `USER_SEARCH_*`, `USE_ACCOUNT_BUTTON`, `NO_USERS_TEXT`, `BLANK_USER_QUERY_ERROR`, `USER_QUERY_TOO_LONG_ERROR`, `USER_QUERY_MAX_LENGTH`, `SELECT_PERSON_ERROR`, `BLANK_JIRA_ACCOUNT_ERROR`, `DUPLICATE_JIRA_ACCOUNT_ERROR` y los que correspondan). Cada uno se confirma sin uso con `grep`.
- `tests/web/test_settings_web.py` — se borran las pruebas de alta y edición (`:73-215`) y se agregan los casos nuevos.
- `tests/web/test_settings_jira_web.py` — se borran las pruebas de `user-search` y `assign` (`:141-277, 305-360`).

**Documentación (R-09):**
- `README.md` — fuera "Mapear el `accountId` de cada persona" (`:149-152`) y la mención a pegarlo a mano (`:53`); queda la frase de la etapa 10.
- `AGENTS.md` — sin cambios de documentación: no describe esas rutas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `POST /settings/people` con `name=Ana` y `Origin` válido → `404` o `405`, y `person` sigue vacía.
  - `POST /settings/people/{id}` con `name=Otro` y sin `action` → `400` y el nombre no cambia.
  - `POST /settings/people/{id}` con `action=rename` → `400`.
  - `POST /settings/people/{id}` con `action=deactivate` → `303` y queda inactiva; con `action=activate` → activa (pruebas existentes, sin cambios).
  - `POST /settings/people/999` con `action=activate` → `404`.
  - `POST /settings/jira/user-search` y `POST /settings/jira/assign` → `404` o `405`.
  - `GET /settings` → sin `<input name="name"`, sin `name="jira_account_id"` y sin `action="/settings/people"` de alta; una persona manual existente sigue en la tabla con su botón.
  - Un nombre con `<script>` se sigue mostrando escapado (prueba existente, adaptada a una persona creada por fixture).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`, abrir `/settings`: no hay campos editables ni búsqueda de usuarios; activar y desactivar sigue funcionando.

**Lista para aprobar cuando:**
- No existe ninguna ruta que cree o edite personas. Solo quedan Sincronizar y activar/desactivar.
- Las personas manuales existentes se ven y se pueden activar o desactivar.
- `ui_messages.py` no deja constantes sin uso de los formularios retirados.
- Documentación al día: `README.md` ya no explica la búsqueda ni el pegado manual del `accountId`.

### Etapa 12 — Fuera el código de edición manual que quedó sin uso
**Estado:** ✅ Aprobada
**Tanda:** 9

**Qué vamos a hacer:** borramos las funciones del dominio y del cliente que ya nadie llama (decisión 7): `catalog.update_person`, `set_jira_account_id`, `_rename_entry`, `DuplicateJiraAccountError`, `JiraClient.search_users`, `USERS_PATH` y `USER_PAGE_SIZE`, además de los mensajes `DUPLICATE_JIRA_ACCOUNT_MESSAGE` e `INVALID_JIRA_ACCOUNT_MESSAGE` si quedan sin uso. `_parse_user` se queda (lo usa `list_assignable_users`).

**Archivos que se tocan:**
- `src/radar_equipo/domain/catalog.py` — las funciones y la excepción.
- `src/radar_equipo/messages.py` — los mensajes sin uso.
- `src/radar_equipo/jira/client.py` — `search_users` y sus constantes.
- `tests/integration/test_catalog.py` — se borran las pruebas de `update_person` y `set_jira_account_id` (`:79-156`) y se agrega el caso nuevo.
- `tests/unit/test_jira_client.py` — se borran las pruebas de `search_users`; ruta fuera de la lista blanca; `PUBLIC_METHODS` actualizado.
- `tests/jira_fakes.py` — `USERS_PATH` fuera de `JIRA_ROUTES`.
- `AGENTS.md`, `docs/architecture/radar-equipo.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Jira": `JiraClient` expone únicamente `search_issues`, `validate_jql` y `list_assignable_users`.
- `docs/architecture/radar-equipo.md` — "Solo lectura por diseño" y "Mapeo persona ↔ Jira": sin `buscar_usuarios()` ni el pegado manual; "Preguntas abiertas": fuera la de `user/search`.
- `README.md` — sin cambios de documentación: ya se actualizó en la etapa 11.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias e integración.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `PUBLIC_METHODS == {"search_issues", "validate_jql", "list_assignable_users"}` (falla en el rojo porque `search_users` existe).
  - `not hasattr(catalog, name)` para `update_person`, `set_jira_account_id` y `DuplicateJiraAccountError` (parametrizada).
  - `FakeJira` con una petición a `/rest/api/3/user/search` → la prueba falla por la lista blanca (caso explícito con `pytest.raises(AssertionError)`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes; `grep -rn "search_users\|set_jira_account_id\|update_person" src tests` no devuelve nada.

**Lista para aprobar cuando:**
- No queda código ni prueba de la edición manual ni de `user/search`.
- El cliente sigue siendo de solo lectura con tres métodos públicos.
- Documentación al día: `AGENTS.md` ("Jira") y la arquitectura listan los tres métodos.

### Etapa 13 — Datos de la grilla en el dominio (filtro y orden)
**Estado:** ✅ Aprobada
**Tanda:** 9

**Qué vamos a hacer:** agregamos en `catalog.py` los `StrEnum` `PeopleStatus` (`all`, `active`, `inactive`), `PeopleSort` (`name`, `account`, `status`) y `SortOrder` (`asc`, `desc`), y la función `people_grid(session, status, sort, order) -> list[Person]` con las reglas de orden de la decisión 8. `list_people` no cambia: la siguen usando los formularios de Registros.

**Archivos que se tocan:**
- `src/radar_equipo/domain/catalog.py` — enums y función.
- `tests/integration/test_catalog.py` — casos nuevos.

**Documentación (R-09):**
- `AGENTS.md` — "Dominio": una línea: "la grilla de personas filtra y ordena en `catalog.people_grid` con valores de `StrEnum` cerrados".
- `README.md` — sin cambios de documentación: todavía no hay efecto visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con la base.
- Crítica: no.
- Casos de prueba (se escriben primero), con Ana (activa, `ana@x.cl`), beto (inactivo, solo `accountId`) y Ca (activa, sin cuenta):
  - `status=all, sort=name, asc` → Ana, beto, Ca (sin distinguir mayúsculas).
  - `sort=name, desc` → Ca, beto, Ana.
  - `status=active` → Ana, Ca; `status=inactive` → beto.
  - `sort=account, asc` → Ana (email), beto (`accountId`), Ca (sin cuenta, al final); en `desc` las personas sin cuenta también van al final.
  - `sort=status, asc` → activos primero (Ana, Ca) y después beto; empate resuelto por nombre.
  - Base vacía → `[]`.
  - Dos personas con el mismo email (posible tras la sincronización) → orden estable por nombre y luego por `id`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.

**Lista para aprobar cuando:**
- `people_grid` cumple cada regla de la decisión 8 y no usa texto libre: solo valores de los enums.
- `list_people` y sus llamadores no cambian.
- Documentación al día: `AGENTS.md` ("Dominio") nombra `people_grid`.

### Etapa 14 — Grilla de personas con HTMX y Pico (con revisión manual)
**Estado:** ✅ Aprobada
**Tanda:** 10

**Qué vamos a hacer:** convertimos la tabla de personas de Configuración en la grilla de la decisión 8. `GET /settings` lee y valida `status`, `sort` y `order`; con `HX-Request` devuelve solo la grilla. Los encabezados ordenan, el `<select>` filtra y Activar/Desactivar responde con la grilla actualizada sin recargar la página. Cerramos con dos pruebas manuales del usuario: la revisión visual y Sincronizar contra su Jira real.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_settings.py` — parseo de los tres parámetros (`400` con `INVALID_FILTER_MESSAGE` si no están en la lista), respuesta parcial con `HX-Request` (reutiliza `HTMX_REQUEST_HEADER`) y `set_person_status`, que lee los campos ocultos y responde con la grilla parcial (HTMX) o con un `303` a `/settings?…` (sin HTMX).
- `src/radar_equipo/web/templates/settings.html` — incluye la grilla y el filtro.
- `src/radar_equipo/web/templates/settings_people.html` — se crea (parcial de la grilla, dentro de `<div class="overflow-auto" id="people-grid">`).
- `src/radar_equipo/web/ui_messages.py` — encabezados (`NAME_COLUMN`, `JIRA_ACCOUNT_COLUMN`, `STATUS_COLUMN`, `ACTION_COLUMN`), `NO_JIRA_ACCOUNT_TEXT`, etiquetas del filtro (`STATUS_FILTER_LABEL`, `ALL_PEOPLE_OPTION`, `ACTIVE_PEOPLE_OPTION`, `INACTIVE_PEOPLE_OPTION`), `NO_PEOPLE_MATCH_TEXT` y textos `aria-label` de orden.
- `tests/web/test_people_grid_web.py` — se crea.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso": cómo filtrar, ordenar y activar desde la grilla.
- `AGENTS.md` — "Estructura": `templates/` suma `settings_people.html`. "Interfaz": la grilla usa HTMX (`hx-get`/`hx-post` sobre `#people-grid`), sin JavaScript propio ni dependencias, y sus parámetros salen de los enums de `catalog`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web. Prueba manual del usuario (visual y contra Jira real). Sin end-to-end automático: no es un flujo crítico de login ni de pago, y el proyecto no tiene Playwright.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /settings` sin parámetros → filas en orden de nombre ascendente, el `<th>` de Nombre con `aria-sort="ascending"` y el `<select name="status">` en "Todas".
  - `GET /settings?sort=name&order=desc` → orden inverso y `aria-sort="descending"`; el enlace del encabezado Nombre apunta a `order=asc`.
  - `GET /settings?status=inactive` → solo inactivos; sin coincidencias → `NO_PEOPLE_MATCH_TEXT`.
  - `GET /settings?sort=account` → la columna Cuenta Jira muestra el email, el `accountId` o `NO_JIRA_ACCOUNT_TEXT`.
  - Parámetros inválidos (`status=x`, `sort=email`, `order=up`, `sort=name;drop`) → `400` (parametrizada).
  - `GET /settings?status=active` con `HX-Request` → solo el parcial (sin `<html>` ni `<nav>`) con `id="people-grid"`.
  - `POST /settings/people/{id}` con `action=activate`, `status=inactive`, `sort=name`, `order=asc` y `HX-Request` → `200`, parcial con el filtro aplicado (la persona ya no aparece porque quedó activa) y la base actualizada.
  - El mismo `POST` sin `HX-Request` → `303` con `Location: /settings?status=inactive&sort=name&order=asc`.
  - `POST` con `status` inválido en los campos ocultos → `400` y la persona no cambia.
  - `POST` sin `Origin` → `403` (también con `HX-Request`).
  - Cada botón de la grilla usa `hx-post` y `method="post"` (nunca `GET`) e incluye los campos ocultos con el estado actual.
  - Un nombre con `<script>` se muestra escapado en el parcial.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- **Prueba manual del usuario (1), visual:** `uv run radar-equipo` y abrir `/settings` en ancho de escritorio y a 375 px. Ordenar por cada columna, filtrar por estado y activar/desactivar sin recarga completa. La grilla se desplaza en horizontal en móvil y se lee en tema claro y oscuro.
- **Prueba manual del usuario (2), Jira real:** con `JIRA_PROJECT` definido en su archivo de entorno, pulsar **Sincronizar personas desde Jira** y confirmar que:
  - aparecen las personas asignables del proyecto como inactivas, sin bots ni cuentas de cliente;
  - repetir no cambia nada;
  - una clave de proyecto inexistente muestra un error en español sin el token.

  Si el endpoint no responde como supone la decisión 4, se registra en la Bitácora y se abre una corrección (ver Riesgos).

**Nota (2026-11-21) — las pruebas manuales se completan en la etapa 16.** La prueba manual (2) mostró que la fuente de la decisión 4 trae casi todo el sitio. No es un defecto de esta etapa: los revisores la aprobaron y no se reabre. La corrección va en las etapas 15 y 16 (decisión 9). Las dos pruebas manuales de arriba (la visual y la de Jira real) se hacen una sola vez, en la etapa 16, y su resultado cuenta para esta etapa y para aquella. El criterio "El usuario aprueba la revisión visual y la prueba de Sincronizar" de esta etapa se da por cumplido cuando se cumple el de la etapa 16.

**Lista para aprobar cuando:**
- La grilla ordena por las tres columnas, filtra por estado y activa/desactiva con HTMX, conservando filtro y orden.
- Parámetros fuera de la lista responden `400` y ninguna acción que cambia datos usa `GET`.
- El usuario aprueba la revisión visual y la prueba de Sincronizar contra su Jira.
- Documentación al día: `README.md` ("Uso") explica la grilla y `AGENTS.md` ("Estructura" e "Interfaz") nombra `settings_people.html` y el patrón HTMX.

### Etapa 15 — Personas asignadas del proyecto en `jira/` (JQL y método de lectura)
**Estado:** ✅ Aprobada
**Tanda:** 11

**Qué vamos a hacer:** agregamos la fuente nueva de la decisión 9, sin conectarla todavía a la pantalla. En `jira/jql.py` creamos `PROJECT_PEOPLE_WINDOW_DAYS` y `build_project_assignees_jql`, con la regla de seguridad de la clave. En `jira/client.py` agregamos `list_project_assignees`, que reutiliza la paginación de `search_issues`, y renombramos `AssignableUsers` a `ProjectUsers`. `list_assignable_users` sigue existiendo y la ruta sigue usándola: se retira en la etapa 16, así esta etapa deja la app igual que antes.

**Archivos que se tocan:**
- `src/radar_equipo/jira/jql.py` — `PROJECT_PEOPLE_WINDOW_DAYS = 90`, plantilla `PROJECT_ASSIGNEES_JQL` (constante de módulo, `R-07`) y `build_project_assignees_jql(project_key)`. El docstring del módulo suma la clave validada a la lista de lo que se interpola.
- `src/radar_equipo/jira/client.py` — `ProjectUsers` (renombre de `AssignableUsers`; `list_assignable_users` pasa a devolverlo), `ASSIGNEE_FIELDS = ["assignee"]`, helper privado de paginación compartido con `search_issues` y el método `list_project_assignees`.
- `tests/unit/test_jql.py` — casos nuevos.
- `tests/unit/test_jira_client.py` — casos nuevos y `PUBLIC_METHODS` con `list_project_assignees`.
- `AGENTS.md`, `docs/architecture/radar-equipo.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Jira": la regla de JQL pasa a decir que `jql.py` interpola valores del enum, fechas parseadas, un campo de fecha de la lista cerrada **y la clave `JIRA_PROJECT`, solo en `build_project_assignees_jql`, validada otra vez con `PROJECT_KEY_PATTERN` y entre comillas dobles**. El cliente expone también `list_project_assignees` (lectura). "Configuración": el bullet de `JIRA_PROJECT` deja de decir "nunca entra en una JQL" y remite a la regla de "Jira".
- `docs/architecture/radar-equipo.md`:
  - "Composición segura de la JQL" (`:115-135`): un párrafo con la JQL de Sincronizar, la ventana de 90 días y la regla de la clave.
  - "Mapeo persona ↔ Jira" (`:145`): la fuente pasa a ser las personas asignadas a tickets del proyecto actualizados en los últimos 90 días, buscadas con `POST /rest/api/3/search/jql`.
  - "Solo lectura por diseño" (`:162`): `listar_asignados_del_proyecto()` en lugar de `listar_usuarios_asignables()`.
  - "A verificar" (`:348`): la hipótesis de `user/assignable/search` se marca como descartada el 2026-11-21, con el motivo (devuelve a quien *puede* recibir tickets, casi todo el sitio).
  - La arquitectura describe el diseño que fija la decisión 9. El método viejo sigue en el código solo hasta la etapa 16 del mismo plan, por eso esta etapa ya no lo nombra. Así la etapa 16 cabe en el tope de 8 archivos.
- `README.md` — sin cambios de documentación: el comportamiento visible cambia en la etapa 16.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias; las del cliente con `httpx.MockTransport` (lista blanca de rutas) y `sleep` inyectado. No se llama a Jira real.
- Crítica: no. La clave viene de la configuración, no del navegador, y ya se valida al arrancar. Las pruebas de inyección de abajo cubren la regla nueva sin necesidad de mutación.
- Casos de prueba (se escriben primero):
  - JQL:
    - `build_project_assignees_jql("LLT")` → exactamente `project = "LLT" AND assignee IS NOT EMPTY AND updated >= -90d`.
    - `PROJECT_PEOPLE_WINDOW_DAYS == 90` y la JQL contiene `-{PROJECT_PEOPLE_WINDOW_DAYS}d` (la ventana sale de la constante).
    - Clave válida que es palabra reservada: `"OR"` → `project = "OR" AND …` (va entre comillas).
    - Claves inválidas → `ValueError` con `INVALID_PROJECT_KEY_MESSAGE` (parametrizada): `llt`, `LLT" OR "1"="1`, `LLT) OR (1=1`, `LLT OR project = X`, `A`, `ABCDEFGHIJK`, `""`, `" LLT"`, `"LLT\n"`.
    - La JQL no contiene `ORDER BY` ni la JQL base.
  - Cliente:
    - Una página con tres tickets (Ana `atlassian` con email, Bea `atlassian` sin email, uno sin asignado) → `users` = Ana y Bea, `truncated=False`. Ana trae su email y Bea `email=None`. La única petición es `POST` a `SEARCH_PATH` con `jql == build_project_assignees_jql("LLT")` y `fields == ["assignee"]`.
    - Ana asignada en tres tickets repartidos en dos páginas (`nextPageToken`) → aparece una sola vez, y la segunda petición lleva el token.
    - Asignado con `accountType` `app` o `customer` → se ignora. Asignado sin `accountType` → se ignora (decisión 9).
    - Sin tickets (`issues: []`) → `users == []`, `truncated=False`.
    - `MAX_PAGES` páginas con token → se detiene en el tope y devuelve `truncated=True`. Token repetido → `truncated=True`.
    - Ticket sin `fields`, o asignado `atlassian` sin `accountId` → `JiraUnavailableError`.
    - `400` de Jira (proyecto inexistente) → `JiraQueryError` con los mensajes de Jira.
    - `401` → `JiraAuthError`. `503` dos veces → `JiraUnavailableError` con un solo `sleep`.
    - `list_project_assignees("llt")` y `list_project_assignees('LLT" OR "1"="1')` → `ValueError` y cero peticiones.
    - `PUBLIC_METHODS == {"search_issues", "validate_jql", "list_assignable_users", "list_project_assignees"}` (falla en el rojo porque el método no existe).
    - El token no aparece en el `repr` de ningún error del método nuevo (prueba existente, extendida).
    - Las pruebas existentes de `search_issues` y `list_assignable_users` pasan sin cambios (protegen la extracción del helper de paginación y el renombre).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `grep -n "JIRA_PROJECT\|project_key" src/radar_equipo/jira/jql.py` → la clave solo aparece en `build_project_assignees_jql`.

**Lista para aprobar cuando:**
- `build_project_assignees_jql` devuelve la JQL de la decisión 9, con la clave entre comillas dobles y la ventana tomada de `PROJECT_PEOPLE_WINDOW_DAYS`.
- Una clave que no cumple `PROJECT_KEY_PATTERN` nunca llega a una JQL ni a una petición: `ValueError` antes de componer.
- `list_project_assignees` solo hace `POST` a `SEARCH_PATH` con `fields=["assignee"]`, ignora tickets sin asignado y cuentas que no son `atlassian`, quita duplicados por `accountId` y marca `truncated` con las mismas reglas que `search_issues`.
- La paginación vive en un solo helper que usan `search_issues` y `list_project_assignees` (`R-10`), y las pruebas existentes de `search_issues` siguen en verde.
- La app se comporta igual que antes: la ruta Sincronizar todavía no cambia.
- Documentación al día: `AGENTS.md` ("Jira" y "Configuración") describe la regla nueva de la clave en la JQL y el método. La arquitectura describe la fuente nueva y marca como descartada la hipótesis de asignables.

### Etapa 16 — Sincronizar usa las personas asignadas y se retira la fuente vieja (con prueba manual)
**Estado:** ✅ Aprobada
**Tanda:** 12
**Depende de:** etapa 15 aprobada (usa `list_project_assignees`).

**Qué vamos a hacer:** la ruta `POST /settings/jira/sync` pasa a llamar a `client.list_project_assignees(settings.jira_project)`. Los avisos, conteos, errores y el aviso de truncado no cambian. Después retiramos lo que queda sin uso: `list_assignable_users`, `ASSIGNABLE_USERS_PATH`, `ASSIGNABLE_PAGE_SIZE`, `MAX_USER_PAGES` y la ruta de asignables en la lista blanca de los fakes. Cerramos con la prueba manual del usuario contra `LLT`, que también completa las pruebas manuales de la etapa 14.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_settings.py` — `sync_jira_people` llama a `list_project_assignees`; docstring actualizado ("personas asignadas a tickets recientes del proyecto").
- `src/radar_equipo/jira/client.py` — fuera `list_assignable_users`, `ASSIGNABLE_USERS_PATH`, `ASSIGNABLE_PAGE_SIZE` y `MAX_USER_PAGES` (cada uno se confirma sin uso con `grep`).
- `tests/unit/test_jira_client.py` — se borran las pruebas de `list_assignable_users` y `ASSIGNABLE_PATH`; `PUBLIC_METHODS` vuelve a tener tres métodos.
- `tests/jira_fakes.py` — fuera `ASSIGNABLE_USERS_PATH` de `JIRA_ROUTES` y los atributos `assignable_*` de `FakeJira`. `issue_json` gana `account_type: str | None = "atlassian"` y `email: str | None = None` para el asignado; `_parse_issue` los ignora, así que las pruebas de incidencias no cambian.
- `tests/web/test_settings_jira_web.py` — las pruebas de Sincronizar pasan a armar `search_body` / `search_pages` con tickets; casos nuevos.
- `README.md`, `AGENTS.md`, `.env.example` — ver Documentación.

**Documentación (R-09):**
- `README.md`:
  - "Sincronizar personas" (`:155-159`): lee las personas asignadas a tickets del proyecto `JIRA_PROJECT` actualizados en los últimos 90 días (solo lectura: `POST /rest/api/3/search/jql`), en vez de los usuarios asignables. Agregar que quien no tuvo tickets en esa ventana no llega, y que las personas ya existentes nunca se borran.
  - Tabla de "Configuración" (`:35`): `JIRA_PROJECT` = "Clave del proyecto de Jira cuyas personas asignadas a tickets recientes se sincronizan…".
- `.env.example` (`:13-14`): el comentario de `JIRA_PROJECT` dice "people assigned to issues updated in the last 90 days" en vez de "assignable people".
- `AGENTS.md` — "Jira": `JiraClient` expone únicamente `search_issues`, `validate_jql` y `list_project_assignees`.
- `docs/architecture/radar-equipo.md` — sin cambios en esta etapa: ya la dejó al día la etapa 15 (ver allí por qué).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient` + `FakeJira` sobre `httpx.MockTransport`) y unitarias del cliente. Prueba manual del usuario contra su Jira real.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Con `JIRA_PROJECT=OPS` y una búsqueda que devuelve tickets de Ana (dos tickets), Bea, un bot `app` y uno sin asignado → `200`, el aviso dice "2 nuevas" y, al recargar `/settings`, Ana y Bea aparecen como **Inactiva** y el bot no aparece.
  - La sincronización hace exactamente una petición a `SEARCH_PATH` (`fake_jira.count`), y `fake_jira.jqls()[-1] == 'project = "OPS" AND assignee IS NOT EMPTY AND updated >= -90d'` con `fields == ["assignee"]`. Así se comprueba que la clave enviada es la de la configuración.
  - Repetir la sincronización → "0 nuevas" y "2 sin cambios".
  - Sin Jira configurado o sin `JIRA_PROJECT` → `422` con el aviso de hoy y ninguna petición a `SEARCH_PATH` (pruebas existentes, adaptadas a la ruta nueva).
  - `400` de la búsqueda (proyecto inexistente, `errorMessages: ["The value 'OPS' does not exist for the field 'project'."]`) → `422`, el texto de `JIRA_STATE_INVALID_JQL` con el detalle de Jira, sin el token y sin cambios en `person`.
  - `401` → `JIRA_AUTH_TEXT`; `503` dos veces → `JIRA_UNAVAILABLE_TEXT`. En los dos casos sin cambios en `person`.
  - `MAX_PAGES` páginas con token → el aviso incluye `SYNC_TRUNCATED_TEXT`.
  - `POST /settings/jira/sync` sin `Origin` → `403` y ninguna petición; `GET` → `405` (pruebas existentes).
  - `not hasattr(JiraClient, "list_assignable_users")` y `not hasattr(client_module, "ASSIGNABLE_USERS_PATH")` (parametrizada); `PUBLIC_METHODS == {"search_issues", "validate_jql", "list_project_assignees"}`.
  - `FakeJira` ante una petición a `/rest/api/3/user/assignable/search` → `AssertionError` por la lista blanca (caso explícito con `pytest.raises`).
  - Las pruebas de incidencias, Estadísticas y resumen que usan `issue_json` siguen pasando sin cambios.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes; `grep -rn "assignable" src tests` no devuelve nada.
- **Prueba manual del usuario (1), Jira real.** Con `JIRA_PROJECT=LLT` en su archivo de entorno, pulsar **Sincronizar personas desde Jira** y confirmar:
  - la suma de nuevas, actualizadas, sin cambios y omitidas es cercana a 5 (las personas que hoy trabajan en `LLT`). Si la sincronización fallida ya las creó, saldrán como "sin cambios" o "actualizadas", no como nuevas;
  - no aparecen bots ni cuentas de cliente;
  - repetir no cambia nada;
  - con una clave de proyecto inexistente (válida en formato, por ejemplo `ZZZ`), se muestra un error en español sin el token.
- **Prueba manual del usuario (2), visual** (pendiente de la etapa 14). `uv run radar-equipo` y abrir `/settings` en ancho de escritorio y a 375 px. Ordenar por cada columna, filtrar por estado y activar/desactivar sin recarga completa. La grilla se desplaza en horizontal en móvil y se lee en tema claro y oscuro.
- Si en (1) llegan 0 personas, revisar primero si el asignado trae `accountType` (decisión 9) y registrarlo en la Bitácora.

**Lista para aprobar cuando:**
- Sincronizar arma la JQL solo con `JIRA_PROJECT` de la configuración y busca con `POST /rest/api/3/search/jql`; ninguna petición va a `user/assignable/search`.
- No quedan `list_assignable_users`, `ASSIGNABLE_USERS_PATH`, `ASSIGNABLE_PAGE_SIZE`, `MAX_USER_PAGES` ni la ruta de asignables en `JIRA_ROUTES`. El cliente tiene tres métodos públicos, todos de lectura.
- Las reglas de `sync_people` (decisión 5) no cambian: `domain/people_sync.py` no aparece en el diff.
- El usuario aprueba la prueba manual contra `LLT` (unas 5 personas) y la revisión visual de la grilla. Con eso se cierran las pruebas manuales de la etapa 14.
- Documentación al día: `README.md` ("Sincronizar personas" y la fila `JIRA_PROJECT`), `.env.example` y `AGENTS.md` ("Jira") describen la fuente nueva y los tres métodos.

### Etapa 17 — Sección Jira de Configuración sin estado ni "Probar conexión" (con revisión visual)
**Estado:** ✅ Aprobada
**Tanda:** 13
**Depende de:** etapa 16 aprobada (toca el mismo `routes_settings.py` y las mismas pruebas web).

**Qué vamos a hacer:** dejamos la sección Jira de Configuración con el título, el botón **Sincronizar** y sus avisos (decisión 10). Quitamos el párrafo de estado y el botón **Probar conexión**, y borramos la ruta `POST /settings/jira/test`. "Jira no está configurado." se queda solo cuando no hay cliente de Jira. El chequeo al arrancar sigue corriendo en esta etapa, pero ya no se muestra en ningún lado: lo retira la etapa 18.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/settings.html` — la sección Jira queda con `<h2>`, `{% if not jira_configured %}<p>{{ ui.JIRA_NOT_CONFIGURED_TEXT }}</p>{% endif %}` y el formulario de Sincronizar. Fuera el párrafo de estado y el formulario de `/settings/jira/test`.
- `src/radar_equipo/web/routes_settings.py` — fuera `test_jira_connection` y el import de `check_connection` y `ConnectionState`. `_render_settings` pasa `jira_configured` (`request.app.state.jira_client is not None`) en vez de `jira` y `states`; docstring al día.
- `src/radar_equipo/web/ui_messages.py` — fuera `JIRA_STATE_UNCHECKED`, `JIRA_STATE_VALID` y `TEST_CONNECTION_BUTTON` (cada una se confirma sin uso con `grep`). `JIRA_STATE_INVALID_JQL` se queda (la usa `error_text`).
- `tests/web/test_settings_jira_web.py` — se borran las pruebas que miran el estado en Configuración (`..._shows_unchecked`, los `test_lifespan_with_...` que buscan textos en `/settings` y los dos `test_test_connection_*` que esperan `303`); casos nuevos.
- `tests/web/test_incidents_web.py` — `test_lifespan_with_an_invalid_jql_still_serves_the_app` ya no espera el error en `/settings`: espera que no aparezca.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — sección de Jira (`:131-134`): fuera los estados (*Sin verificar*, *JQL válida*, el error) y el botón **Probar conexión**. Queda: "Al arrancar, la aplicación valida la JQL base con Jira; si falla, sigue funcionando. Si faltan las variables de Jira, la sección **Jira** de **Configuración** lo indica." (la primera frase la quita la etapa 18).
- `AGENTS.md` — sin cambios de documentación: no menciona el estado, el botón ni la ruta; "Al arrancar se valida la JQL base" y `connection.py (estado de la conexión)` siguen siendo ciertos hasta la etapa 18.
- `docs/architecture/radar-equipo.md` — sin cambios: no describe la pantalla de estado ni el botón (`grep "Probar\|Sin verificar"` vacío).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient` + `FakeJira` sobre `httpx.MockTransport`). Revisión visual manual del usuario.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /settings` con Jira configurado → `200`, contiene `<h2>Jira</h2>` y el formulario `SYNC_FORM`; **no** contiene "Sin verificar", "JQL válida", "Probar conexión", `action="/settings/jira/test"` ni "Jira no está configurado.".
  - `GET /settings` dentro del `lifespan` (`with new_jira_client() as client`), parametrizada por la respuesta de `jql/parse`: válida, con errores (`JQL_ERROR_TEXT`), `401` y `503` → `200` y la página no contiene "JQL válida", "La JQL no es válida", `JQL_ERROR_TEXT`, `AUTH_TEXT`, `UNAVAILABLE_TEXT` ni el token.
  - `GET /settings` sin Jira configurado → `200`, "Jira no está configurado." aparece **una vez** y el formulario de Sincronizar sigue ahí.
  - `POST /settings/jira/test` con `Origin` válido → `404`, `fake_jira.requests == []` y la tabla `person` sin cambios (mismo `catalog.list_people` antes y después).
  - `POST /settings/jira/test` sin `Origin` → `403` y ninguna petición (la prueba existente `test_test_connection_without_origin_is_forbidden` se conserva tal cual: es de caracterización del middleware y pasa desde el inicio).
  - `GET /settings/jira/test` → `404` (no queda ninguna ruta en ese camino).
  - Sincronizar sigue igual: todas las pruebas `test_sync_*` existentes pasan sin cambios. Caso nuevo: tras un `POST /settings/jira/sync` correcto, la respuesta tiene el aviso `role="status"` y no contiene "JQL válida" ni "Sin verificar".
  - Incidencias: con `jql/parse` devolviendo errores, dentro del `lifespan`, `/settings` y `/records/new` responden `200` y `/settings` **no** contiene `JQL_ERROR_TEXT`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- `grep -rn "JIRA_STATE_UNCHECKED\|JIRA_STATE_VALID\|TEST_CONNECTION_BUTTON\|jira/test\|test_jira_connection" src` no devuelve nada.
- **Revisión visual manual del usuario (final).** Se hace al aprobarse esta etapa, **en la misma sesión** que la prueba manual de la etapa 16 (Sincronizar contra `LLT` y revisión visual de la grilla), para no pedirle dos sesiones. `uv run radar-equipo`, abrir `/settings` en escritorio y a 375 px, en tema claro y oscuro: la sección Jira muestra solo el título y **Sincronizar personas desde Jira**; al pulsarlo aparece el aviso de resultado. Con las variables de Jira vacías, aparece "Jira no está configurado." sobre el botón.

**Lista para aprobar cuando:**
- `/settings` no muestra el estado de la conexión ni el botón **Probar conexión** en ningún caso (configurado, no configurado, JQL válida o con error al arrancar).
- "Jira no está configurado." aparece solo sin cliente de Jira y una sola vez en un `GET`.
- `POST /settings/jira/test` responde `404` sin peticiones a Jira ni cambios en la base; sin `Origin`, `403`. `HostOriginMiddleware` y `security.py` no aparecen en el diff.
- Las pruebas de Sincronizar existentes pasan sin cambios.
- No quedan `JIRA_STATE_UNCHECKED`, `JIRA_STATE_VALID`, `TEST_CONNECTION_BUTTON` ni `test_jira_connection` en `src`.
- El usuario aprueba la revisión visual (sección Jira y grilla), junto con la prueba manual de la etapa 16.
- Documentación al día: `README.md` ya no menciona *Sin verificar*, *JQL válida* ni **Probar conexión**; `AGENTS.md` y la arquitectura, sin cambios de documentación (no describían esa pantalla).

### Etapa 18 — Fuera el chequeo de Jira al arrancar
**Estado:** ✅ Aprobada
**Tanda:** 14
**Depende de:** etapa 17 aprobada (retira lo que la 17 deja sin consumidor).

**Qué vamos a hacer:** quitamos el chequeo de la JQL base al arrancar, que tras la etapa 17 ya no se ve en ningún lado (decisión 10). `create_app` deja de tener `lifespan` y `app.state.jira_connection`, y al arrancar no hace ninguna petición a Jira. De `jira/connection.py` queda solo `error_text`, que usan Incidencias, Estadísticas y Sincronizar. `JiraClient.validate_jql` no se toca: la retira la etapa 19.

**Archivos que se tocan:**
- `src/radar_equipo/app.py` — fuera `lifespan`, `asynccontextmanager`, `AsyncIterator`, `run_in_threadpool`, el import de `jira.connection` y `app.state.jira_connection`. Docstring de `create_app` sin "On startup… the base JQL is validated".
- `src/radar_equipo/jira/connection.py` — fuera `ConnectionState`, `JiraConnection`, `initial_connection`, `check_connection`, `ERROR_SEPARATOR` y los imports que quedan sin uso (`StrEnum`, `BaseModel`, `Settings`, `JiraClient`, `JiraError`, `JiraQueryError`, `classify_error`, `failure_message`), cada uno confirmado con `grep`. Docstring del módulo: "Spanish texts shown for Jira failures."
- `tests/web/test_settings_jira_web.py` — la prueba parametrizada de la etapa 17 sobre el `lifespan` pasa a comprobar cero peticiones; fuera las constantes que quedan sin uso (`PARSE_PATH`, `VALID_TEXT`, `UNCHECKED_TEXT`, etc.).
- `tests/web/test_incidents_web.py` — `test_lifespan_with_an_invalid_jql_still_serves_the_app` pasa a "el arranque no llama a Jira": `fake_jira.count(PARSE_PATH) == 0`.
- `README.md`, `AGENTS.md`, `docs/architecture/radar-equipo.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — sección de Jira (`:131`): se cambia "Al arrancar, la aplicación valida la JQL base con Jira…" por "La aplicación no consulta Jira al arrancar. Si la JQL base tiene un error, **Incidencias Jira** y **Estadísticas** muestran el detalle de Jira; el resto sigue funcionando."
- `AGENTS.md`:
  - "Estructura": `connection.py (estado de la conexión)` → `connection.py (texto de los fallos de Jira)`.
  - "Jira": "Al arrancar se valida la JQL base; un fallo no detiene la app." → "El arranque no llama a Jira (sin `lifespan`); un error de la JQL base se muestra al consultarla (`connection.error_text`)." Líneas de 100 columnas como máximo.
- `docs/architecture/radar-equipo.md`:
  - `:125`: "Además, la valida contra Jira…" → no se valida contra Jira al arrancar; un error de la JQL base aparece al consultarla, con el detalle de Jira, en Incidencias y Estadísticas, y el resto de la app sigue funcionando.
  - `:311` (Riesgos): "Validación al arrancar, rechazo de `ORDER BY`…" → "Rechazo de `ORDER BY` al arrancar, error de Jira visible al consultar y tope de páginas con aviso."
  - `:163` (`validar_jql()`) y `:347` (endpoint `jql/parse`) los cambia la etapa 19.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web y unitarias (atributos del módulo y de `app.state`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Con Jira configurado, `with new_jira_client() as client: client.get("/settings")` → `fake_jira.requests == []` (cero peticiones al crear la app y al correr el arranque). Parametrizada con `jql/parse` válida, con errores, `401` y `503`: en los cuatro casos, cero peticiones y `200`.
  - Incidencias: con `jql/parse` devolviendo errores, dentro del arranque, `/settings` y `/records/new` responden `200` y `fake_jira.count(PARSE_PATH) == 0`.
  - `create_app(...)` con Jira configurado → `not hasattr(app.state, "jira_connection")`.
  - `jira.connection` no tiene `ConnectionState`, `JiraConnection`, `initial_connection`, `check_connection` ni `ERROR_SEPARATOR` (parametrizada con `hasattr`); `error_text` sigue existiendo.
  - `error_text` sin cambios: las pruebas existentes de Incidencias (`La JQL no es válida: …`, "Jira rechazó la consulta sin dar detalles."), Estadísticas y Sincronizar (`401`, `400`, `503`) siguen pasando y cubren sus tres ramas.
  - Sin Jira configurado: el arranque no hace peticiones (prueba existente `test_lifespan_without_jira_makes_no_request`, se conserva).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas; `connection.py` sigue al 100 % solo con las pruebas de Incidencias, Estadísticas y Sincronizar.

**Cómo lo comprobamos:**
- Comandos comunes.
- `grep -rn "check_connection\|initial_connection\|ConnectionState\|JiraConnection\|jira_connection\|lifespan" src` no devuelve nada.
- `grep -rn "validate_jql" src` muestra solo la definición en `jira/client.py` (la retira la etapa 19).

**Lista para aprobar cuando:**
- Crear la app y correr su arranque con Jira configurado no hace ninguna petición a Jira (`fake_jira.requests == []`).
- `jira/connection.py` contiene solo `error_text` (y sus imports); Incidencias, Estadísticas y Sincronizar muestran los mismos textos de error que antes.
- `app.py` no tiene `lifespan` ni `app.state.jira_connection`; el resto de `create_app` (middleware, routers, cliente real si Jira está configurado) no cambia. `security.py` no aparece en el diff.
- `JiraClient` no cambia en esta etapa (`jira/client.py` no aparece en el diff).
- Documentación al día: `README.md` (Jira), `AGENTS.md` ("Estructura" y "Jira") y la arquitectura (`:125`, `:311`) dicen que el arranque no llama a Jira y que el error de la JQL base se ve al consultarla.

### Etapa 19 — Fuera `JiraClient.validate_jql` y lo que solo usaba ella
**Estado:** ✅ Aprobada
**Tanda:** 15
**Depende de:** etapa 18 aprobada (es la que deja `validate_jql` sin llamadas en `src`).

**Qué vamos a hacer:** retiramos del cliente de Jira la validación de JQL, que tras la etapa 18 ya nadie usa (decisión 10). Sale `validate_jql` con todo lo que solo existía para ella. `JiraClient` queda con dos métodos públicos de lectura, `search_issues` y `list_project_assignees`. Los dobles de prueba dejan de aceptar `jql/parse`.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — fuera `validate_jql`, `_validate_by_search`, `JqlValidation`, `PARSE_PATH`, `FALLBACK_PARSE_STATUSES`, `VALIDATION_MODE`, `PROBE_FIELDS` y `PROBE_PAGE_SIZE`. `_request` pierde el parámetro `accepted` (solo lo pasaba `validate_jql`): la condición queda en `response.is_success` y el docstring se actualiza. Antes de borrar cada símbolo se confirma con `grep -rn <símbolo> src` que su único uso es el que se retira. Docstring del módulo/clase al día si nombra la validación.
- `tests/unit/test_jira_client.py` — fuera las 6 pruebas `test_validate_jql_*`, `PARSE_PATH` y `("POST", PARSE_PATH)` de `ALLOWED`; `PUBLIC_METHODS = {"search_issues", "list_project_assignees"}`; casos nuevos.
- `tests/jira_fakes.py` — fuera `PARSE_PATH` de `JIRA_ROUTES` (queda solo `SEARCH_PATH`), `VALID_PARSE_BODY`, `parse_status` y `parse_body`. `FakeJira.__call__` responde solo a la búsqueda.
- `tests/web/test_settings_jira_web.py` — la prueba de arranque sin peticiones de la etapa 18 deja de parametrizarse por respuestas de `jql/parse`; fuera las constantes que quedan sin uso.
- `tests/web/test_incidents_web.py` — fuera `PARSE_PATH` y los `parse_*`; la prueba de arranque comprueba `fake_jira.requests == []` y `test_screens_work_when_jira_is_down` solo configura `search_status`.
- `AGENTS.md`, `docs/architecture/radar-equipo.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Jira": "`JiraClient` expone únicamente `search_issues`, `validate_jql` y `list_project_assignees`" → "expone únicamente `search_issues` y `list_project_assignees`" (líneas de 100 columnas como máximo).
- `docs/architecture/radar-equipo.md`:
  - `:163` ("Solo lectura por diseño"): "El cliente expone solo `buscar_tickets()` y `listar_asignados_del_proyecto()`".
  - `:347` (preguntas abiertas): fuera "Endpoint de validación de JQL de Jira Cloud (`/rest/api/3/jql/parse`)…", porque la app ya no lo usa.
- `README.md` — sin cambios de documentación: no menciona `validate_jql` ni `jql/parse` (`grep -n "parse\|validate" README.md` vacío); lo que dice del arranque ya lo dejó al día la etapa 18.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias del cliente y funcionales web (`TestClient` + `FakeJira`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `PUBLIC_METHODS == {"search_issues", "list_project_assignees"}`, comparado con los métodos públicos reales de `JiraClient` (prueba existente, con el conjunto nuevo; falla en el rojo porque `validate_jql` existe).
  - `not hasattr(JiraClient, name)` para `validate_jql` y `_validate_by_search`, y `not hasattr(client_module, name)` para `JqlValidation`, `PARSE_PATH`, `FALLBACK_PARSE_STATUSES`, `VALIDATION_MODE`, `PROBE_FIELDS` y `PROBE_PAGE_SIZE` (parametrizada; un id por símbolo).
  - `"accepted" not in inspect.signature(JiraClient._request).parameters`.
  - `FakeJira` (de `tests/jira_fakes.py`) ante una petición a `/rest/api/3/jql/parse` → `AssertionError` por la lista blanca (`pytest.raises`).
  - El `FakeJira` de `test_jira_client.py` ante `POST /rest/api/3/jql/parse` → falla por la lista `ALLOWED` (mismo patrón que la prueba existente de rutas no permitidas).
  - Sin cambio de comportamiento en la búsqueda: las pruebas existentes de `search_issues` y `list_project_assignees` (`404` → `JiraUnavailableError`, `400` → `JiraQueryError`, `401`, `429`, `5xx`, paginación) pasan sin tocarse. Sirven de caracterización del `_request` sin `accepted`.
  - Arranque con Jira configurado → `fake_jira.requests == []` (sin configurar `parse_*`); Incidencias, Estadísticas y Sincronizar siguen pasando.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas; la global se mantiene en 100 %.

**Cómo lo comprobamos:**
- Comandos comunes.
- `grep -rn "validate_jql\|_validate_by_search\|JqlValidation\|PARSE_PATH\|jql/parse\|FALLBACK_PARSE\|VALIDATION_MODE\|PROBE_\|parse_status\|parse_body\|accepted" src tests` no devuelve nada.
- `grep -n "validate_jql\|validar_jql\|jql/parse" AGENTS.md README.md docs/architecture/radar-equipo.md` no devuelve nada.

**Lista para aprobar cuando:**
- `JiraClient` tiene exactamente dos métodos públicos, `search_issues` y `list_project_assignees`, los dos de lectura; no se agregó ningún método.
- No quedan en `src` ni en `tests` `validate_jql`, `_validate_by_search`, `JqlValidation`, `PARSE_PATH`, `FALLBACK_PARSE_STATUSES`, `VALIDATION_MODE`, `PROBE_FIELDS`, `PROBE_PAGE_SIZE`, el parámetro `accepted` de `_request` ni la ruta `jql/parse` en `JIRA_ROUTES` o `ALLOWED`.
- Las pruebas de `search_issues` y `list_project_assignees` pasan sin modificarse (`git diff` no las toca), así que la búsqueda, los reintentos y los errores no cambian.
- `JiraQueryError`, `error_text` y los textos de error de Incidencias, Estadísticas y Sincronizar no cambian.
- `security.py`, `app.py` y `routes_*.py` no aparecen en el diff.
- Documentación al día: `AGENTS.md` ("Jira") y la arquitectura ("Solo lectura por diseño" y preguntas abiertas) nombran solo los dos métodos y ya no mencionan `jql/parse`; `README.md`, sin cambios de documentación (no lo mencionaba).

## Riesgos y cosas a vigilar

- **Cambio del contrato de la fase 2** (`PeriodSummary` sin `stats.areas` ni `records[].area`) → la etapa 2 actualiza la arquitectura, `AGENTS.md` y el README en la misma revisión. Hoy no hay consumidores en el código (la fase 2 no existe), pero un JSON descargado antes ya no coincide con el nuevo. Lo dejamos dicho en la arquitectura.
- **Pérdida de datos de áreas** → ninguna migración nueva; desde la etapa 4 el ORM deja de escribir `area_id` y en la etapa 6 deja de mapearlo. Pruebas con SQL directo demuestran que el dato sobrevive a crear, editar y borrar lógicamente. Si algún día se quiere recuperar, los datos siguen ahí.
- **Hipótesis del endpoint de asignables** (`/rest/api/3/user/assignable/search`, paginación sin total, permisos "Browse projects"/"Assignable user") → se verifica en la prueba manual de la etapa 14. Si falla, las alternativas son `GET /rest/api/3/user/assignable/multiProjectSearch?projectKeys=<KEY>` o `GET /rest/api/3/user/search/query?query=…`. El cambio queda acotado a `client.py` y sus pruebas. Si se prefiere detectarlo antes, el usuario puede probar el botón al aprobarse la tanda 8.
  - **Resultado (2026-11-21):** la hipótesis falló por significado, no por formato. El endpoint trae a todos los que *pueden* recibir tickets, que en el sitio del usuario es casi todo el sitio. Las alternativas de arriba tienen el mismo problema, porque también se basan en permisos. Se reemplaza por la decisión 9 (personas asignadas a tickets recientes), etapas 15 y 16.
- **La clave del proyecto entra en una JQL** (cambio de la regla de la decisión 3 y de `AGENTS.md`) → la clave solo sale de la configuración, se valida dos veces con `PROJECT_KEY_PATTERN` (al arrancar y en `build_project_assignees_jql`) y va entre comillas dobles. Hay pruebas de inyección (`LLT" OR "1"="1`, `LLT) OR (1=1`, palabras reservadas). La etapa 15 cambia la regla de forma explícita en `AGENTS.md` y en la arquitectura, para que nadie la generalice a valores del navegador. Si algún día se amplía `PROJECT_KEY_PATTERN`, hay que revisar que siga sin admitir comillas ni barras invertidas.
- **La ventana de 90 días deja fuera a alguien del equipo** (vacaciones largas, licencia, alguien que solo comenta y no se asigna tickets) → no se pierde nada: las personas existentes nunca se borran ni se desactivan (decisión 5). Si hace falta, se ajusta `PROJECT_PEOPLE_WINDOW_DAYS` en un solo lugar.
- **Personas que la sincronización fallida ya creó** (casi todo el sitio, inactivas, en la base local del usuario) → la fuente nueva no las borra, porque la decisión 5 prohíbe borrar. Quedan inactivas y el filtro "Activas" de la grilla las oculta. Ver la ❓ decisión pendiente de abajo.
- **❓ Decisión pendiente — limpiar las personas creadas por error.** Opciones: (a) dejarlas inactivas y usar el filtro de la grilla; (b) un plan aparte con una acción explícita para borrar personas **inactivas y sin registros** que no vinieron en la última sincronización; (c) que el usuario borre esas filas a mano en su base. **Recomendación: (a) en este plan**, y (b) como trabajo aparte solo si la grilla molesta. No se agrega aquí porque contradice la regla "no se borra a nadie" de la decisión 5 y merece su propia revisión.
- **Proyecto con mucho movimiento** → la búsqueda trae como máximo `MAX_PAGES × PAGE_SIZE` (2000) tickets de los últimos 90 días; si se alcanza, el aviso de truncado lo dice. Con `fields=["assignee"]` cada página es liviana. Para `LLT` (5 personas) no es un problema.
- **Asignados sin `accountType`** → `_parse_user` los ignora (decisión 9). Jira Cloud siempre lo envía, pero si la prueba manual trae 0 personas, es lo primero que se revisa.
- **Cuentas desactivadas en Jira** que tuvieron tickets en la ventana → llegan como personas nuevas **inactivas**, igual que el resto, así que no aparecen en los formularios hasta que alguien las active. No filtramos por `active` de Jira: no lo pidió el usuario y no hace daño.
- **Proyecto inexistente** → Jira responde `400` y el aviso usa el texto actual "La JQL no es válida: <detalle de Jira>". Es comprensible porque el detalle nombra el proyecto, pero habla de "JQL" aunque el usuario no escribió ninguna. Si molesta, se agrega un texto propio de Sincronizar en `ui_messages.py` (una constante más y un caso de prueba); no se incluye para no pasar el tope de archivos de la etapa 16.
- **Email oculto por privacidad** → `email` queda `None` y la grilla muestra el `accountId`. Ordenar por cuenta sigue siendo determinista.
- **Personas nuevas inactivas** → no aparecen en los formularios de Registros hasta activarlas. El README lo dice y el aviso de sincronización muestra cuántas son nuevas.
- **Personas que salen del proyecto** → no se tocan y pueden seguir activas; el usuario las desactiva en la grilla. Es lo pedido: no se borra por la FK con registros.
- **Regla de choques de nombre** → produce nombres con sufijo como `"Ana Gómez (abc123)"`. Es estable entre sincronizaciones, pero si el nombre base se libera, la siguiente sincronización quita el sufijo. Lo aceptamos: el `accountId` es la identidad y el nombre es solo una etiqueta.
- **Clave de proyecto de más de 10 caracteres** → Jira Cloud limita la clave a 10. Si el sitio del usuario tuviera una más larga, se amplía `PROJECT_KEY_PATTERN` en un solo lugar.
- **Un error de la JQL base ya no avisa al arrancar** (etapas 17 y 18) → se ve recién al abrir Incidencias o Estadísticas, que ya muestran el detalle de Jira en español. Es lo que pidió el usuario: el aviso en Configuración no le servía. El rechazo de `ORDER BY` al arrancar no cambia.
- **`_request` sin `accepted`** (etapa 19) → es un cambio en el camino común de todas las peticiones. Lo cubren sin cambios las pruebas existentes de la búsqueda (`404`, `400`, `401`, `429`, `5xx`); el revisor comprueba que esas pruebas no aparecen en el diff.
- **Cobertura de `error_text` al borrar las pruebas del arranque** (etapa 18) → sus tres ramas (credenciales, consulta con y sin detalle, Jira caído) ya las cubren las pruebas de Incidencias, Estadísticas y Sincronizar. El `test-reviewer` lo confirma con el reporte de cobertura de `connection.py`.
- **"Jira no está configurado." dos veces tras un Sincronizar sin Jira** (el aviso `role="alert"` y la nota de la sección) → pasa también hoy. Lo aceptamos: es la misma frase y el `422` la explica. Si molesta en la revisión visual, la nota se oculta cuando hay `error`.
- **Rama sobre un PR sin merge** (`feature/mejoras-visuales`, PR #2) → si el PR #2 cambia antes del merge, se trae con `git merge` (sin `rebase`, para no reescribir los commits 🔴/🟢). Recomendamos hacer el merge del PR #2 a `main` antes de abrir el PR de esta rama y apuntarlo a `main`.
- **Tamaño del trabajo** (14 etapas, 10 tandas; desde el 2026-11-21, 16 etapas y 12 tandas) → el orden permite cortar después de la tanda 5 (áreas fuera) o de la 8 (sincronización funcionando) con la app sana. Tras la prueba manual de la etapa 14, la sincronización solo queda útil al aprobarse la tanda 12. Desde el pedido de la etapa 17: 19 etapas y 15 tandas.

## Fuera de alcance

- Borrar la tabla `area` o la columna `record.area_id`, o migrar sus datos a otro lado.
- Sincronización automática o periódica; solo el botón manual.
- Desactivar o borrar automáticamente a quienes salen del proyecto.
- Fusionar personas duplicadas o reasignar registros de una persona a otra.
- Editar nombre, email o `accountId` desde la app.
- Escribir en Jira de cualquier forma.
- Paginación de la grilla (son decenas de filas) y búsqueda por texto.
- Pruebas end-to-end con navegador y pruebas de carga (app local de un usuario).
- Hacer configurable la ventana de 90 días por variable de entorno (es una constante; se cambia en el código si hace falta).
- Borrar o limpiar las personas que creó la sincronización con la fuente vieja (ver la decisión pendiente en Riesgos).
- Filtrar por cuentas desactivadas en Jira o sumar a quienes solo comentan o reportan tickets.
- Reemplazar "Probar conexión" por otra verificación de Jira en Configuración.
- Renombrar `jira/connection.py` o `JIRA_STATE_INVALID_JQL` (etapas 17 y 18): solo cambiaría nombres.
- Validar la JQL base contra Jira por otro camino (al arrancar o con un botón); tras la etapa 19 no hay código que lo haga.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261121_configuracion-jira.md`.
- Tanda 1 (E1) · base `9658a0c` · E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: línea de 121 caracteres en README (Estadísticas); prueba de ausencia de "Support" depende de la fixture.
- Tanda 2 (E2) · base `761a1f0` · E2 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: la arquitectura no advierte que un JSON descargado antes ya no coincide; el problema de negocio aún menciona "qué área las origina".
- Tanda 3 (E3) · base `4b50fd9` · E3 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Incluye el menor de E2 (`628b566`). Nota: el mensaje de `12f8257` dice "pasan antes y después", pero esas dos pruebas fallan hasta el 🟢. Menor: aserciones `"Área" not in` podrían ser más precisas (`<th>Área</th>`).
- Tanda 4 (E4) · base `0574741` · E4 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: `tests/area_sql.py:30` devuelve `Any` (tipar `int | None`); línea de 111 caracteres en README (Registrar); sin prueba que combine registro inexistente con formulario inválido (404 antes de 422).
- Tanda 5 (E5) · base `9a6ff3d` · E5 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E4 (`862417d`, `58c103f`). Menores: `CatalogEntry = Person` y helpers genéricos con una sola instancia (simplificar en E12); aserción `'Áreas' not in` sensible a mayúsculas; `GONE_ROUTE_STATUSES` podría reutilizar `NOT_FOUND_STATUS`.
- Tanda 6 (E6, E7) · base `c0316ee` · E6 APROBADA (reviewer 0.92, test-reviewer 0.95) · E7 APROBADA (reviewer 0.93, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: E7 sin casos `OPs` ni `_OPS`; E8 debe reutilizar `PROJECT_KEY_PATTERN` de `config.py` (R-10).
- Tanda 7 (E8, E9) · base `5efc5e4` · 2 iteraciones · E8 APROBADA tras 1 rechazo (R-07; final reviewer 0.93, test-reviewer 0.93) · E9 APROBADA tras 1 rechazo (T-01, T-02; final reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Incluye el menor de E7 (`28d4788`). Menores: líneas de AGENTS.md "Jira" de más de 100 columnas; un nombre liberado en la misma sincronización se usa recién en la siguiente.
- Tanda 8 (E10, E11) · base `1dfb2d0` · E10 APROBADA (reviewer 0.88, test-reviewer 0.93) · E11 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 100 % · tiempos en el reporte. Incluye el menor de E8 (`a1b3028`). Menores: `SYNC_RESULT_TEXT` sin concordancia con 1 ("1 nuevas"); frases repetidas en README "Uso"; las pruebas web no verifican el proyecto enviado ni los conteos `updated`/`skipped` en el texto; `jira_sync_ready` sin uso en `src`.
- Tanda 9 (E12, E13) · base `7ba8458` · E12 APROBADA (reviewer 0.88, test-reviewer 0.93) · E13 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E10 (`f4fe5fc`, `40f211a`, `9676258`, `17916c1`). Desvíos aceptados respecto del plan: E12 borró `Settings.jira_sync_ready` (descrita en la etapa 7; quedó sin uso porque la ruta da dos avisos distintos) y quitó los helpers genéricos de `catalog.py` (`_get_entry` → `_get_person`, sin `_list_entries` ni `_ensure_name_is_free`). Menores: mutantes sobrevivientes en `people_grid` (sin `casefold` en `_account_key`; sin el orden previo por nombre); docstring de desempate por id en `desc`.
- Tanda 10 (E14) · base `baac74b` · 2 iteraciones · E14 APROBADA tras 1 rechazo (T-02/T-04; final reviewer 0.92, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E13 (`2edba11`, `d5f8d35`, `e0e517f`). Prueba manual del usuario: Sincronizar trajo casi todos los usuarios del sitio (hipótesis de la decisión 4 descartada); se agregaron E15 y E16 (`f637833`). Menor pendiente: `hx-push-url` + parcial con `HX-History-Restore-Request` (preexistente, a revisar en la prueba visual).
- Tanda 11 (E15) · base `409d366` · E15 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: sin prueba de "primera aparición gana" ni de `maxResults` en `list_project_assignees`; `_search_pages` sin `Raises:`; el 90 repetido en AGENTS y arquitectura; línea 58 de AGENTS larga.
- Tanda 12 (E16) · base `158d8bd` · E16 APROBADA por revisores (reviewer 0.90, test-reviewer 0.95); prueba manual contra LLT pendiente, junto con la revisión visual tras E17 · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E15 (`92f385c`, `2e174b1`). Menores: línea de 131 columnas en `.env.example`; el criterio "grep assignable vacío en tests" contradice las pruebas de ausencia que pide el mismo plan. Plan extendido con E17, E18 y E19 a pedido del usuario.
- Tanda 13 (E17) · base `bc5a389` · E17 APROBADA por revisores (reviewer 0.92, test-reviewer 0.95); revisión visual del usuario pendiente (junto con la prueba de E16) · cobertura global 100 % · tiempos en el reporte. Incluye el menor de E16 (`7aa99a8`). Menor para E18: `docs/architecture/radar-equipo.md:89` aún dice que Configuración muestra el estado de la conexión.
- Tanda 14 (E18) · base `92f9ed7` · E18 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menor: I001 preexistente en `tests/web/conftest.py`.
- Tanda 15 (E19) · base `68097e9` · E19 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores pendientes: parámetro `params` sin uso en `_request`/`_send`; sin prueba de reintento con `500` exacto (mutante `>=`→`>` sobrevive); riesgo preexistente de `hx-push-url` con `HX-History-Restore-Request`. Pruebas manuales del usuario (Sincronizar contra LLT y revisión visual de la grilla) pendientes.
- Pruebas manuales del usuario (2026-11-21): Sincronizar contra LLT trajo las 5 personas esperadas y la grilla funciona bien. Plan completado. Menores pendientes para un trabajo posterior: `params` sin uso en `_request`/`_send`; sin prueba de reintento con `500` exacto; riesgo de `hx-push-url` con `HX-History-Restore-Request` no confirmado.
