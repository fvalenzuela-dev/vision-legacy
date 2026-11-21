# pestanas-incidencias — Pestañas por persona en Incidencias Jira

**Rama sugerida:** `feature/pestanas-incidencias` (ya existe, creada desde `main` en `495d4c1`)
**Fecha:** 2026-11-21
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Hoy, en **Incidencias Jira** (`/incidents`), los tickets se apilan en secciones largas: una por persona, luego "Sin asignar" y luego los de fuera del catálogo. Con varias personas hay que desplazarse mucho para encontrar a alguien. Las secciones pasan a ser **pestañas**: una por persona, luego "Sin asignar" y, si hay tickets fuera del catálogo, "Otros". Cada pestaña muestra cuántos tickets tiene ("Ana Gómez (3)"). Todo sigue sin JavaScript: son radios reales estilizados con CSS, como `segmented` y `chips`.

Además (etapa 4), el filtro de Incidencias se simplifica a **Incidencias abiertas**, **Mes en curso** y **Año en curso**, sin tocar Estadísticas.

Por último (etapas 5 a 8), cada ticket de Incidencias muestra dos datos nuevos. El primero son sus **tickets enlazados**: un resumen ("3 · 2 abiertos") que se despliega con la lista completa, con relación, clave, resumen y estado. El segundo es su **último comentario**, marcado como **Nuevo** si lo escribió otra persona. Así el usuario ve de un vistazo qué le bloquea y quién le respondió. La app sigue sin escribir en Jira y sin guardar estado de lectura.

## Lo que sabemos hoy

- **Reparto de tickets:** `IncidentService._distribute` (`src/radar_equipo/jira/incidents.py:331-357`) separa sin asignar, personas del catálogo (activas, más las inactivas con tickets, ordenadas por `name.casefold()`) y responsables fuera del catálogo (`OutsideAssignee`, ordenados por nombre). Los resultados quedan en `IncidentsView.unassigned`, `.people` (`PersonIncidents` con `person_id`, `name`, `active`, `tickets`) y `.outside` (`incidents.py:61-90`).
- **Totales:** `all_tickets` y `ticket_total` (`incidents.py:93-107`) alimentan Estadísticas; `routes_stats.py:180-182` cuenta "Sin asignar" y `OUTSIDE_COUNT_LABEL` ("Fuera del catálogo"). Nada de eso se toca.
- **Pantalla:** `src/radar_equipo/web/templates/incidents.html:64-77` imprime un `<h2>` por persona, `<h2>` "Sin asignar" y `<h2>` `OUTSIDE_HEADING` con un `<h3>` por responsable. La macro local `ticket_rows` (`:4-34`) dibuja la tabla o "Sin tickets.". La barra de estado y Refrescar (`:52-62`), los avisos (`:50`), "Jira no configurado" (`:48`) y los errores (`:37`) se quedan igual.
- **Ruta:** `routes_incidents._render` (`src/radar_equipo/web/routes_incidents.py:113-150`) arma el contexto; la plantilla recibe `view` y `ui`.
- **Textos:** `ui_messages.py:159-160` (`UNASSIGNED_HEADING = "Sin asignar"`, `OUTSIDE_HEADING`); `OUTSIDE_HEADING` solo se usa en `incidents.html:72`.
- **Macros:** `components/forms.html` (no leen el contexto, textos por parámetro, sin `|safe`). `segmented` (`:35-45`) es el modelo: radios reales ocultos con `opacity: 0` y `position: absolute` (`components.css:186-193`), resaltado con `:has(:checked)` y foco con `:has(:focus-visible)` (`:195-204`).
- **Paleta:** `--c-selected-color` sobre `--c-selected-background` ya está en `CONTRAST_PAIRS` (`tests/web/test_palette_css.py:67-79`), igual que `--pico-primary` sobre el fondo. El menú usa esos tokens y una barra inferior de 2 px en `--pico-primary` (`components.css:15-22`). Las pestañas los reutilizan, así que **no hace falta tocar la paleta**.
- **Pruebas afectadas:** `tests/web/test_incidents_web.py:53-66` afirma `OUTSIDE_HEADING` en el HTML; cambia en el rojo de la etapa 3. Las demás buscan textos que siguen presentes, porque los paneles ocultos están en el HTML.
- **Documentación:** `README.md:141-144` describe las secciones; `AGENTS.md` "Interfaz" y "Dominio".
- Lenguaje: Python (skill `lang-python`). Comandos comunes:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`
  - Revisión visual: `uv run radar-equipo` y abrir `/incidents`.

### Decisiones de diseño que fija este plan

1. **Las pestañas salen del dominio, no de la plantilla.** Agregamos en `jira/incidents.py` una función pura `incident_tabs(view: IncidentsView) -> list[IncidentTab]`. No cambia `IncidentsView`, `PeriodSummary`, `all_tickets` ni `ticket_total`.
   - `IncidentTabKind(StrEnum)`: `PERSON`, `UNASSIGNED`, `OUTSIDE`.
   - `IncidentTab(BaseModel)`: `key: str`, `kind: IncidentTabKind`, `name: str` (el de la persona; vacío en las otras dos), `count: int`, `tickets: list[IncidentTicket]` (persona y sin asignar) y `groups: list[OutsideAssignee]` (solo "Otros").
   - Orden: una pestaña por cada `view.people` en el orden en que ya vienen (`_distribute` ordena), luego `UNASSIGNED` siempre y luego `OUTSIDE` **solo si `view.outside` no está vacío**.
   - `key`: `person-<person_id>`, `unassigned` y `outside`. Solo enteros y constantes: ningún texto libre llega a un `id` ni a un `name`.
   - `count`: `len(tickets)`, o la suma de los tickets de todos los grupos en "Otros". Se calcula aquí porque la plantilla no suma cifras (`AGENTS.md`, "Dominio").
   - Si la vista no está en `OK`, devuelve `[]`.
2. **La etiqueta la arma la ruta.** `routes_incidents` agrega `tab_label(tab)`: el nombre de la persona, `ui_messages.UNASSIGNED_HEADING` o `ui_messages.OTHERS_TAB_LABEL` ("Otros"), formateado con `ui_messages.TAB_LABEL_TEXT = "{name} ({count})"`. El contexto suma `tab_items = [(tab.key, tab_label(tab), tab) ...]`. Por qué en la ruta: el dominio no conoce los textos de la pantalla de pestañas y la plantilla no compara tipos.
3. **Macro `tabs(legend, name, items)` en `components/forms.html`**, con `{% call(payload) %}`. `items` son triples `(key, label, payload)` y la macro llama `caller(payload)` para dibujar cada panel. Así no lee el contexto ni recibe HTML (nada de `|safe`). HTML que produce, en este orden:

   ```html
   <fieldset class="c-tabs">
   <legend>{legend}</legend>
   <input type="radio" class="c-tabs__radio" name="{name}" id="{name}-{key}" value="{key}" checked>  <!-- checked solo en el primero -->
   <label class="c-tabs__tab" id="{name}-{key}-tab" for="{name}-{key}">{label}</label>
   <div class="c-tabs__panel" role="region" aria-labelledby="{name}-{key}-tab">{caller(payload)}</div>
   ...
   </fieldset>
   ```

   - Con `items` vacío no se dibuja nada (ni el `fieldset`).
   - El `fieldset` y su `legend` le dan al grupo de radios un nombre accesible. Las flechas cambian de radio de forma nativa porque comparten `name`. Los radios no están dentro de ningún `<form>`, así que no se envían.
4. **CSS con selectores de hermano, en `components.css`.** Usamos `.c-tabs__radio:checked + .c-tabs__tab + .c-tabs__panel { display: block; }` en vez de `:has()`. Cumple el mismo principio (sin JS, solo CSS, todos los paneles en el HTML) y no obliga a escribir una regla por pestaña.
   - `.c-tabs`: `display: flex; flex-wrap: wrap; position: relative; min-width: 0`, sin borde ni relleno. `min-width: 0` evita que una tabla ancha estire la página; las tablas ya van en `.overflow-auto`.
   - `.c-tabs__radio`: oculto como en `segmented` (`opacity: 0`, absoluto, 1 px), pero sigue siendo enfocable.
   - `.c-tabs__tab`: `order: 0`, `cursor: pointer`, relleno compacto, sin salto de línea dentro de la etiqueta. La barra **se envuelve** en varias filas cuando hay muchas personas, también en móvil.
   - `.c-tabs__panel`: `order: 1; flex-basis: 100%; display: none; min-width: 0`. Todos los paneles van debajo de todas las etiquetas.
   - Seleccionada: `--c-selected-background`, `--c-selected-color`, `font-weight: 600` y barra inferior de 2 px en `--pico-primary`, como el enlace activo del menú. Hover: `--c-selected-background`.
   - Foco: `.c-tabs__radio:focus-visible + .c-tabs__tab { outline: 2px solid var(--pico-primary); outline-offset: 2px; }`.
   - Solo variables, sin colores fijos. Los pares ya cumplen AA en `test_palette_css.py`.
5. **"Otros" mantiene la agrupación por responsable**, con un `<h2>` por grupo dentro del panel. El `<h2>` sustituye al `<h3>` de hoy porque desaparecen los `<h2>` de sección, y así se respeta `h1 > h2`. `OUTSIDE_HEADING` se elimina porque queda sin uso. `OUTSIDE_COUNT_LABEL` de Estadísticas se queda.

### Enlazados y último comentario (etapas 5 a 8)

#### Lo que sabemos hoy

- **Búsqueda:** `JiraClient.search_issues` (`src/radar_equipo/jira/client.py:316-334`) hace un solo `POST /rest/api/3/search/jql` por página, con `SEARCH_FIELDS` (`:32-40`: `summary`, `status`, `assignee`, `priority`, `created`, `updated`, `resolutiondate`). `_search_pages` (`:336-370`) sigue `nextPageToken` hasta `MAX_PAGES` (20) páginas de `PAGE_SIZE` (100). Por eso `MAX_TICKETS` vale 2000 (`incidents.py:37`).
- **Parseo:** `_parse_issue` (`client.py:167-185`) convierte cada issue en `JiraIssue` (`:91-104`, `frozen`, sin valores por defecto). Si falta algo obligatorio, lanza `JiraUnavailableError` con `JIRA_MALFORMED_REASON` y la búsqueda entera falla.
- **Métodos del cliente:** solo `search_issues` y `list_project_assignees`, ambos de lectura (`AGENTS.md`, "Jira"). El cliente se crea una sola vez en `create_app` (`app.py:49-50`) y vive lo que vive el proceso. `IncidentService` se crea por request (`web/deps.py:48-55`) con ese cliente compartido.
- **Caché:** `_Payload` (`incidents.py:189-193`: `truncated` e `issues: list[JiraIssue]`) se guarda como JSON en `jira_snapshot.issues_json`, una columna de texto. Si el JSON no valida, `_load_payload` (`:214-221`) devuelve `None`. Entonces la app consulta Jira y, si Jira falla, no queda nada viejo que mostrar. La clave de la caché es el SHA-256 de la JQL final (`get_incidents`, `:292-315`). Si la JQL no cambia, un snapshot guardado antes de este trabajo se sigue leyendo con la misma clave.
- **Ticket de pantalla:** `IncidentTicket(JiraIssue)` agrega `url` (`incidents.py:59-62`), que arma `_ticket` (`:404-408`) con `BROWSE_URL` (`:35`).
- **Tabla:** la macro `ticket_rows` (`incidents.html:4-33`) dibuja Clave (enlace con `target="_blank"` y `rel="noopener noreferrer"`), Resumen (`c-ticket-summary`, `min-width: 24rem`), Estado, Prioridad, Creación y Actualización. Las fechas pasan por `format_date`, que es `routes_incidents.format_ticket_date` (`routes_incidents.py:68-77`). La tabla va dentro de `.overflow-auto`. Las pestañas de persona, Sin asignar y Otros comparten la macro.
- **Lo que no depende de estos campos:** `SummaryTicket` copia campo a campo (`domain/summary.py:44-55` y `:110-126`), así que `PeriodSummary` no ve campos nuevos de `JiraIssue`. La tabla "Tickets" de Estadísticas solo cuenta tickets (`routes_stats.py:179-191`). `SummaryRecord` no tiene que ver con Jira. `jira/jql.py` no se toca. No hace falta migración, porque `issues_json` ya es texto.
- **Usuario de la app:** `Settings.jira_email` (`config.py:59`) es el usuario de la autenticación básica. No hay ningún `accountId` configurado.
- **Dobles de prueba:** el `FakeJira` web (`tests/jira_fakes.py:55-87`) solo acepta las rutas de `JIRA_ROUTES` (`:17`, hoy solo la búsqueda). El de integración (`tests/integration/test_incidents.py:73-89`) solo acepta `POST` a la búsqueda, y muchas pruebas afirman `len(fake.requests) == N`. El del cliente (`tests/unit/test_jira_client.py:67-86`) tiene la lista blanca `ALLOWED`.
- **Paleta:** el par `--pico-primary-inverse` sobre `--pico-primary-background` ya cumple AA en `CONTRAST_PAIRS` (`tests/web/test_palette_css.py:67-79`). No hace falta tocar la paleta.

#### Decisiones de diseño (etapas 5 a 8)

Estas decisiones fijan la API de las cuatro etapas. Así las etapas 5 y 6, que tocan los mismos archivos en partes distintas, se revisan por separado sin depender una de otra.

A. **Una sola búsqueda, más campos.** `SEARCH_FIELDS` suma `issuelinks` (etapa 5) y `comment` (etapa 6). No agregamos llamadas por ticket: con hasta 2000 tickets serían 2000 requests. Por la misma razón descartamos `GET /rest/api/3/issue/{key}/comment`. La JQL no cambia.

B. **Modelos nuevos en `client.py`, con valores por defecto:**
   - `LinkedIssue` (`frozen`): `relation: str`, `issue_key: str`, `summary: str`, `status: str` y `done: bool`.
   - `LastComment` (`frozen`): `author_account_id: str | None`, `author_name: str | None` y `created: str | None`.
   - `JiraIssue` gana `links: tuple[LinkedIssue, ...] = ()`, `last_comment: LastComment | None = None` y `comments_incomplete: bool = False`. Con estos valores por defecto, un JSON viejo sin esos campos sigue validando, y `_load_payload` no lo descarta por `ValidationError`.

C. **Reglas de `issuelinks` (etapa 5):**
   - Cada enlace trae `outwardIssue` o `inwardIssue`.
   - Con `outwardIssue`, la relación es `type.outward` (por ejemplo "blocks"). Con `inwardIssue`, es `type.inward` (por ejemplo "is blocked by"). Si falta ese texto, se usa `type.name`.
   - Del ticket enlazado se leen `key`, `fields.summary` y `fields.status.name`. `done` es `fields.status.statusCategory.key == DONE_CATEGORY_KEY` (`"done"`) y nunca sale del nombre del estado.
   - Si `issuelinks` falta, es `null` o viene vacío, el resultado es `()`. Si no es una lista, el error es `JiraUnavailableError` (formato inesperado, igual que hoy). Un enlace inutilizable, sin `key` o sin ningún lado, se omite y los demás se conservan. Si falta el resumen o el estado del enlazado, queda `""` y `done=False`.
   - Por qué tolerar: el enlace es un dato secundario y no debe tumbar toda la pantalla. Que la lista venga mal sí indica una respuesta rota.

D. **Reglas de `comment` (etapa 6): solo se guarda el último autor y la fecha.**
   - `fields.comment` trae `comments`, `total`, `startAt` y `maxResults`. Jira entrega los comentarios del más antiguo al más nuevo, así que tomamos el último de la lista.
   - El cuerpo (`body`, en ADF) **nunca se lee ni se guarda**. `LastComment` solo tiene autor y fecha, así que la caché crece unos 100 bytes por ticket, no el texto de los comentarios. El peso de la red no cambia; ver los riesgos.
   - Se saltan los comentarios cuyo autor tiene `accountType == APP_ACCOUNT_TYPE` (`"app"`: automatizaciones y bots). Ver la ❓ 1; mientras no se responda, se aplica esta recomendación.
   - Si `total > startAt + len(comments)`, la lista llegó cortada y su último elemento no sería el más nuevo. Entonces `last_comment=None` y `comments_incomplete=True`. Preferimos decir "no sé" a marcar un comentario equivocado.
   - Si falta `comment`, es `null` o no tiene comentarios utilizables, `last_comment` vale `None`. Si falta el autor (cuenta borrada), `author_account_id` y `author_name` valen `None`.

E. **"Mi usuario" = `accountId` de `GET /rest/api/3/myself` (etapa 6).**
   - `JiraClient` gana `current_account_id() -> str`, un método de **lectura** con la misma autenticación, los mismos reintentos (`_request`) y los mismos errores.
   - El resultado se memoriza en la instancia: es una llamada por proceso. Si la llamada falla, no se memoriza y se reintenta en la próxima consulta.
   - `IncidentService` lo llama justo antes de `search_issues`, dentro del mismo `try`, solo cuando va a pedir datos frescos. Un fallo se trata igual que un fallo de la búsqueda: muestra lo viejo con aviso o el error.
   - Por qué un método nuevo: `accountId` es el identificador estable y sin ambigüedad de Jira Cloud. Descartamos comparar con `JIRA_EMAIL` porque el `emailAddress` del autor de cada comentario sale oculto según la privacidad del perfil de cada persona, y además puede diferir en mayúsculas o cambiar.
   - Descartamos también una variable `JIRA_ACCOUNT_ID`: suma configuración manual y puede desalinearse del token.
   - El método no escribe nada, así que respeta la regla de solo lectura. `AGENTS.md` ("Jira") lo nombra como la tercera lectura permitida.

F. **Caché versionada y compatible.**
   - `_Payload` gana `version: int = 1` (lo que tienen los snapshots viejos sin el campo) y `viewer_account_id: str | None = None`.
   - Una constante `PAYLOAD_VERSION` sube en cada etapa que agrega datos al payload: vale 2 en la etapa 5 y 3 en la etapa 6.
   - `get_incidents` reutiliza un snapshot dentro del TTL **solo si `payload.version == PAYLOAD_VERSION`**. Si la versión no coincide, consulta Jira como en un fallo de caché.
   - `_handle_failure` sigue sirviendo como dato viejo un snapshot de cualquier versión, porque es mejor que nada. En ese caso, los enlazados y el comentario salen vacíos y el aviso de datos viejos está visible.
   - Por qué: sin versión, un snapshot de hace 4 minutos mostraría "—" en Enlazados como si no hubiera enlaces.

G. **Dominio (`jira/incidents.py`):**
   - Una función `browse_url(base_url, issue_key)` arma la URL del ticket y de cada enlazado, para no repetir `BROWSE_URL.format` (`R-10`).
   - `IncidentLink(LinkedIssue)` agrega `url`. `IncidentTicket` gana `links: tuple[IncidentLink, ...]`, `linked_total: int`, `linked_open: int` (los no `done`) y `comment_unseen: bool`. Si `mypy --strict` rechaza redefinir `links` con el subtipo, el campo con URL se llama `linked` y el revisor lo acepta.
   - `_ticket(issue, viewer_account_id)` ordena los enlazados con los abiertos primero y conserva el orden de Jira dentro de cada grupo (orden estable).
   - `comment_unseen = last_comment is not None and viewer_account_id is not None and last_comment.author_account_id != viewer_account_id`. Un autor sin cuenta cuenta como "otra persona".
   - Los conteos salen de aquí: la plantilla no cuenta ni compara cifras.

H. **Pantalla:**
   - Orden de columnas: Clave · Resumen · Estado · Prioridad · Creación · Actualización · Comentario · Enlazados. Enlazados va al final porque es lo único que crece al desplegarse.
   - **`<details>` dentro de la celda** de Enlazados. Su `<summary>` es el resumen ("3 · 2 abiertos") y lo arma `routes_incidents.links_summary(ticket)` con textos de `ui_messages`, en singular o plural ("1 abierto" o "2 abiertos"). Al desplegarse, una `<ul>` muestra un `<li>` por enlazado: relación, clave como enlace (`target="_blank"` y `rel="noopener noreferrer"`), resumen y estado.
   - Por qué en la celda y no en una fila extra: `<details>` dentro de un `<td>` es HTML válido y nativo, el lector de pantalla anuncia "contraído" o "expandido", el teclado lo abre con Enter o Espacio y no hace falta JS. Una fila extra a todo el ancho exigiría un checkbox con `:has()` sin `aria-expanded`, o duplicar el control.
   - La lista se ve "bajo" el resumen dentro de la misma fila. La celda abierta toma un ancho mínimo (`.c-links[open]`) y la tabla ya se desplaza hacia el lado.
   - Sin enlaces, la celda muestra `ui_messages.EMPTY_CELL_TEXT` ("—"), sin `<details>`.
   - La celda **Comentario** muestra, si hay comentario, la insignia "Nuevo" (`<strong class="c-badge">`, solo si `comment_unseen`), luego el autor y la fecha con `format_date`. Si `comments_incomplete`, muestra `COMMENT_UNKNOWN_TEXT` ("Sin datos"). Si no hay comentarios, muestra "—". Ver la ❓ 3.
   - `.c-badge` usa `--pico-primary-inverse` sobre `--pico-primary-background` (par AA ya probado), sin colores fijos.

I. **No cambian:** `PeriodSummary`, `SummaryTicket` y `domain/summary.py`, la pantalla y el selector de Estadísticas, `ticket_total`, `all_tickets`, `_distribute`, `incident_tabs`, `jira/jql.py`, las migraciones y `list_project_assignees`.

#### ❓ Decisiones pendientes (etapas 5 a 8)

**Respuestas del usuario (2026-11-21):** 1 → no cuentan (se saltan las cuentas `app`); 2 → se muestran tal como vienen de Jira; 3 → se aplica la recomendación (autor y fecha sin "Nuevo"); 4 → el usuario corre la verificación previa antes de la tanda 4 y pega la salida sin credenciales.

**Resultado de la verificación previa (2026-11-21, Jira real del usuario):** `/myself` devuelve `accountId` y `accountType: "atlassian"`. `issuelinks` trae `type.inward`/`type.outward` (por ejemplo "is blocked by"/"blocks") y, según el lado, `outwardIssue` o `inwardIssue` con `key`, el nombre del estado (en español: "En curso", "Rechazado") y la clave de su categoría (`indeterminate`, `done`). `comment.total` coincidió con los comentarios recibidos (4 de 4), vienen del más antiguo al más nuevo, con `author.accountType: "atlassian"` y `created` con desfase (`2026-11-19T12:21:54.473-0300`). No hubo comentarios de cuentas `app` en la muestra. Las decisiones C a E se mantienen.

1. **¿Los comentarios de automatizaciones o bots (`accountType` `app`) cuentan como "último comentario"?** Recomendación: **no**, se saltan. Un aviso automático de SLA o de transición no es alguien que le respondió y llenaría la columna de "Nuevo". Los clientes de un portal de servicio (`customer`) sí cuentan. La etapa 6 aplica la recomendación si no hay respuesta.
2. **Texto de la relación de los enlazados.** Jira entrega `type.inward` y `type.outward` tal como los define el administrador, a menudo en inglés ("is blocked by", "relates to"). Recomendación: **mostrarlos tal cual**, porque son datos del sitio y el administrador puede haberlos personalizado. Si el usuario los quiere en español, agregamos en una revisión de la etapa 7 un mapa de los tipos por defecto de Jira, con el texto original como respaldo.
3. **Celda Comentario cuando el último comentario es del propio usuario.** Recomendación: **mostrar autor y fecha sin "Nuevo"**. Da contexto ("le respondí ayer") y la insignia sigue destacando lo pendiente. El guion queda solo para tickets sin comentarios. La alternativa es mostrar el guion siempre que no haya "Nuevo".
4. **Verificación previa contra el Jira real (opcional, recomendada, antes de la tanda 4).** Las formas de `issuelinks`, `comment` y `/myself` vienen de la documentación pública de Jira Cloud y se prueban con `httpx.MockTransport`. Conviene que el usuario las confirme en 2 minutos, en su terminal y con su propio archivo de entorno (los agentes no lo leen):

   ```bash
   curl -s -u "$JIRA_EMAIL:$JIRA_API_TOKEN" "$JIRA_BASE_URL/rest/api/3/myself" | python3 -m json.tool | grep -E '"accountId"|"accountType"'
   curl -s -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Content-Type: application/json" -X POST \
     "$JIRA_BASE_URL/rest/api/3/search/jql" \
     -d '{"jql":"key = <CLAVE con enlaces y muchos comentarios>","fields":["issuelinks","comment"],"maxResults":1}' \
     | python3 -m json.tool | less
   ```

   Qué mirar:
   - `issuelinks[].type.inward` y `.outward`, y `inwardIssue` u `outwardIssue` con `fields.status.statusCategory.key`.
   - `comment.total` frente a la cantidad de `comment.comments`: ¿llegan todos o se corta, por ejemplo en 20?
   - El orden de los comentarios, del más antiguo al más nuevo.
   - `author.accountType` de un comentario automático.
   - Si algo difiere, el planner ajusta las decisiones C a E antes de implementar.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Piezas independientes con la API fijada en las decisiones 1, 3 y 4: la función de dominio y la macro con su CSS, sin tocar la pantalla. Son 6 archivos y unas 350 líneas, sin prueba manual. |
| 2 | 3 | Va sola: incluye la revisión visual del usuario en claro, oscuro y móvil. |
| 3 | 4 | Va sola: termina con una revisión visual breve del usuario. Toca 9 archivos (uno más que el tope de 8) con unas 250 líneas; se mantiene en una etapa porque los valores nuevos de `JiraFilter` y el cierre de Estadísticas tienen que entrar juntos (si no, el selector de Estadísticas los mostraría) y dos de los 9 son `README.md` y `AGENTS.md` con pocas líneas. |
| 4 | 5, 6 | Solo backend, sin cambio visible ni prueba manual. Las dos etapas leen campos nuevos en el cliente y los llevan al dominio y a la caché, con la API fijada en las decisiones B a G, así que se juzgan por separado aunque compartan archivos. Son 7 archivos (`client.py`, `incidents.py`, `test_jira_client.py`, `tests/integration/test_incidents.py`, `test_summary.py`, `jira_fakes.py` y `AGENTS.md`) y unas 550 líneas, dentro del tope pedido de 600. |
| 5 | 7 | Va sola: la única etapa que podría acompañarla es la 8, que lleva la revisión visual y por eso va sola. Son 7 u 8 archivos y unas 300 líneas. |
| 6 | 8 | Va sola: termina con la revisión visual del usuario contra su Jira real (las dos columnas, claro, oscuro, 375 px y teclado). |

## Etapas

### Etapa 1 — Pestañas calculadas en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `IncidentTabKind`, `IncidentTab` e `incident_tabs(view)` en `jira/incidents.py`, según la decisión 1. Es una función pura sobre una `IncidentsView` ya repartida: no consulta la base ni Jira. La pantalla aún no la usa.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — enum, modelo y función nuevos.
- `tests/unit/test_incident_tabs.py` — se crea; arma `IncidentsView` a mano.
- `AGENTS.md` — "Dominio".

**Documentación (R-09):**
- `AGENTS.md`, "Dominio": una línea que diga que las pestañas de Incidencias salen de `incident_tabs` (`jira/incidents.py`), con su orden, sus claves seguras y la cifra por pestaña, y que no cambian `IncidentsView` ni `ticket_total`.
- `README.md`: sin cambios de documentación — todavía no hay comportamiento visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Vista con Ana (2 tickets), Bruno (0), 1 sin asignar y 2 responsables fuera (1 y 2 tickets) → claves `person-<id Ana>`, `person-<id Bruno>`, `unassigned`, `outside`, en ese orden; cifras 2, 0, 1 y 3.
  - Se conserva el orden de `view.people` tal como llega (no se reordena).
  - Sin tickets fuera del catálogo → no hay pestaña `outside`; `unassigned` está igual, aunque tenga 0.
  - Sin personas → la primera pestaña es `unassigned`.
  - La pestaña de persona trae `kind=PERSON`, su `name` y sus mismos tickets; `unassigned` y `outside` traen `name` vacío.
  - La pestaña `outside` trae los `groups` en el mismo orden de `view.outside` y `tickets` vacío.
  - Vista en `NOT_CONFIGURED` o `ERROR` → `[]`.
  - Las claves solo contienen `[a-z0-9-]`, aunque el nombre de la persona tenga espacios, comillas o `<script>`.
  - `incident_tabs` no cambia `ticket_total(view)` ni `all_tickets(view)` (la suma de las cifras de las pestañas es igual a `ticket_total`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_incident_tabs.py` y la suite completa con cobertura.
- `uv run mypy src`, `uv run ruff check`, `uv run ruff format --check`.

**Lista para aprobar cuando:**
- `incident_tabs` devuelve las pestañas en el orden y con las claves y cifras de la decisión 1, comprobado por las pruebas de arriba.
- "Otros" (`outside`) solo aparece si `view.outside` tiene grupos; "Sin asignar" aparece siempre que la vista esté en `OK`.
- `IncidentsView`, `PeriodSummary`, `all_tickets`, `ticket_total` y `_distribute` no cambian (`git diff` lo muestra).
- Ninguna clave se arma con texto libre: solo `person_id` (entero) y constantes de módulo (`R-05`, `R-07`).
- Documentación al día: `AGENTS.md`, "Dominio", describe `incident_tabs`.

### Etapa 2 — Macro `tabs` y sus estilos
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos la macro `tabs(legend, name, items)` a `components/forms.html` (decisión 3) y las clases `c-tabs`, `c-tabs__radio`, `c-tabs__tab` y `c-tabs__panel` a `components.css` (decisión 4), antes del bloque "Palette". Es reutilizable: no sabe nada de Jira.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/forms.html` — macro nueva.
- `src/radar_equipo/web/static/components.css` — reglas nuevas, solo con variables.
- `tests/web/test_components_web.py` — pruebas de la macro y del CSS.
- `AGENTS.md` — "Interfaz".

**Documentación (R-09):**
- `AGENTS.md`, "Interfaz": en el párrafo de `segmented` y `chips`, sumar `tabs`: radios reales con `fieldset`/`legend`, un panel por radio, visibles con `:checked + label + panel` (sin JS), `{% call(payload) %}` para el contenido, ids `<name>-<key>` con claves seguras y la barra que se envuelve.
- `README.md`: sin cambios de documentación — componente interno, sin cambio visible todavía.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (renderizado de la macro sobre el entorno Jinja real, como el resto de `test_components_web.py`) y pruebas del CSS servido.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Tres items `("a", "Uno", "p1")`, `("b", "Dos", "p2")`, `("c", "Tres", "p3")` con `name="t"` → un `<fieldset class="c-tabs">` con `<legend>`, y por item un radio `name="t" id="t-<key>" value="<key>"`, un `<label for="t-<key>" id="t-<key>-tab">` y un `div.c-tabs__panel` con `role="region"`, `aria-labelledby="t-<key>-tab"` y el texto del `caller` (`p1`, `p2`, `p3`), en el orden radio → label → panel.
  - Solo el primer radio lleva `checked`.
  - Un solo item → ese radio va `checked`.
  - `items` vacío → no se dibuja nada (ni `fieldset`).
  - `legend`, `label` y `key` con `<script>`/comillas → salen escapados; un `payload` con `<script>` que el `caller` imprime con `{{ }}` sale escapado.
  - El HTML de la macro no contiene `onclick`, `<script>` ni `hx-`.
  - CSS: existen `.c-tabs`, `.c-tabs__radio`, `.c-tabs__tab` y `.c-tabs__panel`; `.c-tabs__panel` tiene `display: none`; la regla `.c-tabs__radio:checked + .c-tabs__tab + .c-tabs__panel` lo muestra; `.c-tabs` tiene `flex-wrap: wrap` y `min-width: 0`.
  - CSS: la pestaña marcada usa `--c-selected-background` y `--c-selected-color` (par ya probado AA), y el foco se ve con `.c-tabs__radio:focus-visible + .c-tabs__tab` con `outline`.
  - Las pruebas existentes de "sin colores fijos" y "prefijo `c-`" siguen en verde con las clases nuevas.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (diff-cover no mide Jinja ni CSS; la calidad la sostienen estas pruebas de renderizado).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_components_web.py tests/web/test_palette_css.py tests/web/test_density_css.py` y la suite completa.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- La macro produce exactamente la estructura de la decisión 3 y solo marca el primer radio.
- La macro no lee el contexto, no usa `|safe` ni `Markup` y escapa todo lo que recibe.
- `components.css` tiene las cuatro clases `c-tabs*` con solo variables `--pico-*`/`--c-*`, fuera del bloque "Palette", y el bloque "Palette" no cambia.
- Los paneles se muestran con selectores de hermano, sin JS; el foco del radio se ve en su etiqueta.
- Documentación al día: `AGENTS.md`, "Interfaz", describe `tabs`.

### Etapa 3 — Incidencias en pestañas
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** cambiamos las secciones apiladas de `incidents.html` por `forms.tabs`. La ruta pasa `tab_items` (decisión 2). El panel de persona y el de "Sin asignar" usan `ticket_rows(tab.tickets)`; el de "Otros" dibuja un `<h2>` y su tabla por grupo (decisión 5). La barra de estado, Refrescar, los avisos, "Jira no configurado" y los errores no cambian. Cerramos con una revisión visual del usuario.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `tab_label` y `tab_items` en el contexto.
- `src/radar_equipo/web/ui_messages.py` — `OTHERS_TAB_LABEL = "Otros"`, `TAB_LABEL_TEXT = "{name} ({count})"`, `INCIDENT_TABS_LEGEND = "Responsable"`; se elimina `OUTSIDE_HEADING`.
- `src/radar_equipo/web/templates/incidents.html` — pestañas en vez de secciones.
- `tests/web/test_incidents_web.py` — pruebas nuevas y ajuste de `test_incidents_default_shows_the_three_sections_with_links` (cuenta como nueva, `T-12`).
- `README.md` — descripción de la pantalla.
- `AGENTS.md` — "Interfaz", línea de Incidencias.

**Documentación (R-09):**
- `README.md`, párrafo de **Incidencias Jira** (`README.md:141-144`): pestañas por persona (activas e inactivas con tickets, en el orden de Configuración), **Sin asignar** y **Otros** (solo si hay tickets fuera del catálogo, agrupados por responsable), con la cantidad de tickets en cada pestaña; la pestaña elegida no se guarda en la URL y al refrescar vuelve a la primera.
- `AGENTS.md`, "Interfaz": junto a la línea de `.c-status-bar`, que los tickets de Incidencias se muestran con `forms.tabs` alimentado por `incident_tabs` y que las etiquetas las arma `routes_incidents.tab_label`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (request → HTML renderizado con `TestClient` y el `FakeJira` de `tests/jira_fakes.py`), más la revisión visual manual del usuario.
- Crítica: no.
- Casos de prueba (se escriben primero; usar `parse_elements`/`without_theme_form` de `tests/html_tree.py` cuando se mire el texto de toda la página):
  - Datos del fake por defecto con Ana mapeada → hay un `fieldset.c-tabs` con legend "Responsable" y etiquetas, en orden, "Ana Gómez (n)", "Sin asignar (n)" y "Otros (n)", con las cifras de `incident_tabs`.
  - El primer radio (el de Ana) va `checked` y es el único.
  - Ids y `name` de los radios: `incidents-tab-person-<id>`, `incidents-tab-unassigned` e `incidents-tab-outside`; ninguno contiene el nombre de la persona.
  - Cada clave `OPS-1`, `OPS-2`, `OPS-3` aparece con su enlace dentro del panel que le corresponde (persona, sin asignar, otros).
  - El panel "Otros" tiene un `<h2>` por responsable (por ejemplo "Zoe") y su tabla; ya no hay `<h3>` ni el texto "Asignadas a personas fuera del catálogo".
  - Sin tickets fuera del catálogo → no hay pestaña "Otros"; "Sin asignar (0)" sigue y su panel dice "Sin tickets.".
  - Persona activa sin tickets → su pestaña dice "(0)" y su panel "Sin tickets.".
  - Persona inactiva con tickets → tiene pestaña; inactiva sin tickets → no.
  - Dos personas → las pestañas siguen el orden por nombre sin distinguir mayúsculas.
  - Nombre de persona con `<script>` → la etiqueta sale escapada.
  - Jira no configurado, error de autenticación y error de consulta → no hay `c-tabs`; se mantienen los textos actuales (las pruebas existentes siguen en verde).
  - Datos viejos con Jira caído (`stale`) → se ven el aviso y las pestañas.
  - `POST /incidents/refresh` → responde con pestañas y la primera marcada.
  - La barra `.c-status-bar` y el formulario Refrescar siguen antes de las pestañas y sin cambios (las pruebas existentes siguen en verde).
  - Unitaria de `tab_label`: persona → "Ana Gómez (2)"; `UNASSIGNED` → "Sin asignar (0)"; `OUTSIDE` → "Otros (3)".
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_incidents_web.py` y la suite completa con cobertura y diff-cover contra la base de la tanda.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- **Revisión visual del usuario** con `uv run radar-equipo` y Jira configurado, en `/incidents`:
  - en escritorio, tema claro y tema oscuro (botón de tema del menú): la pestaña marcada se distingue y la barra inferior se ve;
  - a 375 px de ancho: la barra de pestañas se envuelve sin desplazamiento horizontal de la página (solo las tablas se desplazan);
  - con el teclado: Tab llega al grupo, el foco se ve en la pestaña y las flechas cambian de pestaña y de panel;
  - "Otros" aparece solo cuando hay tickets fuera del catálogo.

**Lista para aprobar cuando:**
- `/incidents` con datos muestra una pestaña por persona, "Sin asignar" y, solo si hay tickets fuera del catálogo, "Otros", cada una con su cifra, y solo el panel de la pestaña marcada visible (por defecto, la primera).
- Las cifras salen de `incident_tabs`; la plantilla no suma ni cuenta (`|length`, `sum`) tickets.
- Ids y `name` de los radios solo usan `person_id` o constantes.
- La barra de estado, Refrescar, los avisos, "Jira no configurado" y los errores siguen como antes, y las pruebas existentes de esos casos pasan sin cambios.
- `OUTSIDE_HEADING` desaparece de `ui_messages.py` y de las plantillas; Estadísticas sigue usando `OUTSIDE_COUNT_LABEL` sin cambios.
- El usuario aprueba la revisión visual (claro, oscuro, 375 px y teclado).
- Documentación al día: `README.md` describe las pestañas de Incidencias y `AGENTS.md`, "Interfaz", dice de dónde salen.

**Cambios pedidos en la revisión visual (2026-11-21, revisión 1):**
- **Nombre corto en las pestañas de personas:** solo nombre y apellido. Regla: con 4 o más palabras, la primera y la penúltima; con 3, la primera y la segunda (nombre + dos apellidos); con 2 o menos, tal cual. Solo en las etiquetas de pestañas de personas; "Sin asignar", "Otros", los `<h2>` de "Otros" y el resto de la app no cambian. La regla es una función pura con pruebas unitarias, no lógica en la plantilla.
- **Sin rango de fechas en Incidencias:** el filtro ofrece solo "Incidencias abiertas", "Últimos 7 días", "Últimos 30 días" y "Últimos 365 días". Se quitan de la pantalla los campos "Desde"/"Hasta", la opción de rango y los ocultos `from`/`to` de Refrescar. `filter=range` en `/incidents` o en Refrescar responde `400` (no se ofrece). `JiraFilter.RANGE` se queda en el dominio: lo usan Estadísticas y el resumen del período, que no cambian.

**Cambio pedido en la segunda revisión visual (2026-11-21, revisión 3):**
- **Solo personas activas con pestaña** (reemplaza la decisión 1 del usuario): una persona inactiva nunca tiene pestaña propia, aunque tenga tickets. Sus tickets no se pierden: van a la pestaña "Otros" como un grupo más, con su nombre, junto a los responsables fuera del catálogo y ordenados por nombre. "Otros" aparece si hay tickets fuera del catálogo **o** de personas inactivas, y su cifra los incluye. El cambio vive en `incident_tabs` (dominio); `IncidentsView`, `_distribute`, `all_tickets`, `ticket_total`, `PeriodSummary` y Estadísticas no cambian.

### Etapa 4 — Filtros "Mes en curso" y "Año en curso" en Incidencias
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** el filtro de Incidencias pasa a ofrecer solo **Incidencias abiertas** (`open`), **Mes en curso** (`current_month`) y **Año en curso** (`current_year`). Agregamos esos dos valores al enum cerrado `JiraFilter`; su cláusula usa las funciones de Jira `startOfMonth()` y `startOfYear()` sobre el campo de fecha configurado. `week`, `month`, `year` y `range` se quedan en el enum para Estadísticas, pero Incidencias responde `400` si llegan. Estadísticas y el resumen JSON no cambian: siguen ofreciendo y aceptando exactamente lo de hoy, y rechazan los dos valores nuevos.

**Lo que sabemos hoy (etapa 4):**
- `jira/jql.py`: `JiraFilter` tiene `open`, `week`, `month`, `year` y `range`. `build_filter_clause` devuelve `OPEN_CLAUSE`, `RANGE_CLAUSE` o, para el resto, `RELATIVE_CLAUSE` con `RELATIVE_DAYS[jira_filter]` (último `return`, sin rama propia). `LABELS` tiene las cuatro etiquetas sin rango y `filter_label` la usa; esa etiqueta se guarda en el snapshot y la pantalla la muestra en `.c-status-bar` como "<etiqueta> · Actualizado a las HH:MM" (`incidents.html:55`).
- `cache_key` es el SHA-256 de la JQL final, así que cada cláusula distinta ya tiene su propia caché. Con `startOfMonth()` la JQL no lleva fechas de la app: la clave es la misma todos los días.
- `routes_incidents.py`: `INCIDENT_FILTERS = tuple(LABELS)` (las cuatro sin rango); `parse_jira_filter` acepta cualquier valor del enum y `parse_incidents_filter` lo limita a `INCIDENT_FILTERS`. La plantilla arma el `<select>` desde `filters` y `filter_labels`, así que **no hay que tocar `incidents.html`**.
- `routes_stats.py`: `FILTER_OPTION_LABELS = {**LABELS, RANGE: ...}` y el contexto pasa `jira_filters: list(JiraFilter)`; `stats.html:9` hace `filter_labels[item]` por cada miembro del enum. **Si solo agregáramos los valores al enum, Estadísticas fallaría al renderizar (falta la etiqueta) o, si los agregamos a `LABELS`, los mostraría en su selector.** `_jira_filter` usa `parse_jira_filter`, así que hoy aceptaría `current_month` en `/stats` y en `/stats/summary.json`.
- `domain/summary.py`: `SummaryMeta.jira_filter` es un `JiraFilter`; el resumen se alimenta de `_jira_filter` de Estadísticas.
- El campo de fecha se configura con `JIRA_CAMPO_FECHA` (`config.py:63`, lista cerrada `created`, `updated`, `resolutiondate`).
- `tests/jira_fakes.py`: `FakeJira.jqls()` devuelve las JQL recibidas y `count(path)` las llamadas; sirven para afirmar la JQL exacta y el uso de la caché.

**Decisiones de esta etapa:**
1. **Estadísticas rechaza los valores nuevos (`400`).** Recomendación aplicada: Estadísticas declara su propia lista `STATS_FILTERS = (OPEN, WEEK, MONTH, YEAR, RANGE)`. Su selector se arma solo con esa lista (el contexto deja de usar `list(JiraFilter)`) y `_jira_filter` solo acepta esos valores. Por qué: el usuario pidió que Estadísticas y el resumen no cambien. Aceptar valores que el selector no ofrece sería un comportamiento oculto nuevo. Además, `meta.jira_filter` de `PeriodSummary` podría tomar valores nuevos, y eso es un cambio de contrato que obliga a actualizar la arquitectura de la fase 2 (`AGENTS.md`, "Dominio").
2. **Una sola función para "filtro ofrecido por la pantalla" (`R-10`).** En vez de dos validaciones parecidas, `routes_incidents` expone `parse_offered_filter(raw_filter, offered)`: el vacío vale `open` y cualquier valor fuera de `offered` lanza `JiraRequestError` con `INVALID_INCIDENTS_FILTER_ERROR`. Incidencias la llama con `INCIDENT_FILTERS` y Estadísticas con `STATS_FILTERS`. Si `parse_jira_filter` o `parse_incidents_filter` quedan sin otro uso, se eliminan (en la tanda 2 hubo un rechazo por código muerto, `T-01`).
3. **`INCIDENT_FILTERS` se declara explícito:** `(JiraFilter.OPEN, JiraFilter.CURRENT_MONTH, JiraFilter.CURRENT_YEAR)`, ya no `tuple(LABELS)`, porque `LABELS` ahora incluye etiquetas que Incidencias no ofrece.
4. **Cláusula de calendario con constantes de módulo** en `jql.py`: por ejemplo `CALENDAR_CLAUSE = "{field} >= {start}"` y `CALENDAR_STARTS = {CURRENT_MONTH: "startOfMonth()", CURRENT_YEAR: "startOfYear()"}`. Solo se interpolan el campo de la lista cerrada (ya validado por `_check_date_field`) y esas constantes, y la regla de "Jira" de `AGENTS.md` se mantiene. Como `open`, el filtro ignora `date_from` y `date_to`. `build_filter_clause` gana una rama explícita y deja de caer en `RELATIVE_DAYS` por descarte.
5. **Etiquetas:** `ui_messages.FILTER_LABEL_CURRENT_MONTH = "Mes en curso"` y `FILTER_LABEL_CURRENT_YEAR = "Año en curso"`, agregadas a `LABELS`. La barra de estado queda, por ejemplo, "Mes en curso · Actualizado a las 10:42", sin cambiar la plantilla. Las etiquetas de `week`, `month` y `year` se quedan porque las usa Estadísticas.

**Archivos que se tocan:**
- `src/radar_equipo/jira/jql.py` — `CURRENT_MONTH` y `CURRENT_YEAR` en `JiraFilter`, constantes de la cláusula de calendario, rama en `build_filter_clause`, etiquetas en `LABELS`. Se actualizan el docstring del módulo y el de `JiraFilter`, que hoy dice "offered by the incidents screen".
- `src/radar_equipo/web/ui_messages.py` — dos etiquetas nuevas.
- `src/radar_equipo/web/routes_incidents.py` — `INCIDENT_FILTERS` explícito y `parse_offered_filter`.
- `src/radar_equipo/web/routes_stats.py` — `STATS_FILTERS`, `FILTER_OPTION_LABELS` solo con esa lista, `jira_filters` del contexto y `_jira_filter` con `parse_offered_filter`.
- `tests/unit/test_jql.py` — JQL, etiquetas y caché de los filtros nuevos; ajuste de `test_filter_enum_values`.
- `tests/web/test_incidents_web.py` — selector, JQL enviada, `400` y ajuste de las pruebas que hoy usan `week` (`WEEK_PARAMS`, `FILTER_VALUES`, `test_incidents_filter_offers_only_the_four_filters_and_no_date_fields`): pasan a `current_month` y a tres opciones, y cuentan como nuevas (`T-12`).
- `tests/web/test_stats_summary_web.py` — Estadísticas y resumen sin cambios y con `400` para los valores nuevos (ya tiene las pruebas del selector de Jira de Estadísticas).
- `README.md` y `AGENTS.md` — ver abajo.

**Documentación (R-09):**
- `README.md`, tabla de filtros de **Incidencias Jira** (`README.md:152-157`): las filas pasan a `open` (por defecto), `current_month` ("Mes en curso": del campo `JIRA_CAMPO_FECHA` desde el primer día del mes) y `current_year` ("Año en curso": desde el 1 de enero). La frase del `400` nombra `week`, `month`, `year` y `range` como filtros que Incidencias no ofrece. Una línea aclara que Jira calcula el inicio del mes y del año con la zona horaria de la cuenta configurada. El párrafo de Estadísticas (`README.md:104`) no cambia.
- `AGENTS.md`, "Jira": `jql.py` también interpola las funciones constantes `startOfMonth()`/`startOfYear()`, solo para `current_month`/`current_year` y siempre sobre el campo de la lista cerrada.
- `AGENTS.md`, "Interfaz", párrafo de Incidencias (`AGENTS.md:101-107`): `INCIDENT_FILTERS` es `open`, `current_month` y `current_year`. Las dos pantallas validan con `parse_offered_filter`: Incidencias responde `400` ante `week`, `month`, `year` y `range`, y Estadísticas, que ofrece `STATS_FILTERS`, ante `current_month` y `current_year`. Se quita la mención a `parse_jira_filter` si desaparece.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`jql.py`) y funcionales web (`TestClient` con `FakeJira`), más la revisión visual breve del usuario.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - **JQL exacta (unitaria):** `build_filter_clause(CURRENT_MONTH, "created", None, None)` → `created >= startOfMonth()`; `CURRENT_YEAR` → `created >= startOfYear()`.
  - **Campo configurado:** con `updated` y con `resolutiondate` → `updated >= startOfMonth()` y `resolutiondate >= startOfYear()`.
  - **Sin fechas de la app:** con `date_from`/`date_to` dados, la cláusula es la misma que sin ellos y no contiene `20` ni comillas.
  - **Campo fuera de la lista** (`summary`, `created OR 1=1`) con los filtros nuevos → `InvalidDateFieldError`. La prueba parametrizada existente sobre `list(JiraFilter)` ya los incluye al existir los valores.
  - **JQL final:** `build_final_jql(BASE_JQL, clause(CURRENT_MONTH), "created")` → `(project = A OR project = B) AND created >= startOfMonth() ORDER BY priority DESC, created DESC`.
  - **Caché:** las claves de `open`, `current_month`, `current_year` y `week` sobre la misma base son las cuatro distintas; la de `current_month` es igual al SHA-256 del texto fijo de arriba (no depende del día).
  - **Etiquetas:** `filter_label(CURRENT_MONTH, None, None) == "Mes en curso"` y `filter_label(CURRENT_YEAR, None, None) == "Año en curso"`; las de `week`, `month` y `year` no cambian.
  - **Enum:** `[m.value for m in JiraFilter]` incluye `current_month` y `current_year` además de los cinco de hoy (prueba modificada).
  - **Selector de Incidencias (web):** `GET /incidents` → las opciones son, en orden, `open`, `current_month` y `current_year`, con los textos "Incidencias abiertas", "Mes en curso" y "Año en curso"; sin `week`, `month`, `year` ni `range`.
  - **JQL enviada:** `GET /incidents?filter=current_month` → `200`, la última JQL de `FakeJira.jqls()` termina en `AND created >= startOfMonth() ORDER BY priority DESC, created DESC`, la opción `current_month` sale `selected` y el campo oculto de Refrescar vale `current_month`.
  - **Barra de estado:** con `filter=current_year`, `.c-status-bar` dice "Año en curso · Actualizado a las …".
  - **Refrescar:** `POST /incidents/refresh` con `filter=current_year` → `200`, llama otra vez a Jira aunque haya caché, con `startOfYear()`.
  - **Caché en la pantalla:** `GET` de `current_month` dos veces → una sola llamada a Jira; luego `current_year` → una llamada más (dos en total).
  - **`400` en `GET`:** `filter=week`, `month`, `year`, `range` y `foo` → `400` con "El filtro elegido no existe." y ninguna llamada a Jira.
  - **`400` en Refrescar:** `POST /incidents/refresh` con los mismos valores → `400` y ninguna llamada a Jira.
  - **Sin filtro:** `GET /incidents` → sigue usando `open`.
  - **Estadísticas sin cambios:** `GET /stats` → el selector "Filtro de Jira" tiene exactamente `open`, `week`, `month`, `year` y `range`, con los mismos textos de hoy. Es de caracterización: pasa en el rojo y protege el verde.
  - **Estadísticas rechaza los nuevos:** `GET /stats?jira_filter=current_month` y `GET /stats/summary.json?jira_filter=current_year` → `400` y ninguna llamada a Jira. Es de caracterización: hoy ya responden `400` porque el valor no existe, y debe seguir así con el valor en el enum.
  - **Estadísticas sigue aceptando lo suyo:** `GET /stats?jira_filter=week` y `range` → `200`; las pruebas existentes siguen en verde.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_jql.py tests/web/test_incidents_web.py tests/web/test_stats_summary_web.py tests/web/test_stats_web.py` y la suite completa con cobertura; `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda 3> --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- `grep -n "startOf" src/` solo encuentra constantes de `jql.py`.
- **Revisión visual breve del usuario** con `uv run radar-equipo` y Jira configurado, en `/incidents`:
  - el selector muestra solo "Incidencias abiertas", "Mes en curso" y "Año en curso";
  - con "Mes en curso", la barra dice "Mes en curso · Actualizado a las …" y los tickets son los del mes (contrastar con el mismo filtro en Jira);
  - "Año en curso" carga (si pasa de 2000 tickets, aparece el aviso de tope);
  - en `/stats`, el selector de Jira sigue como antes.

**Lista para aprobar cuando:**
- `JiraFilter` tiene `current_month` y `current_year`, cuyas cláusulas son exactamente `<campo> >= startOfMonth()` y `<campo> >= startOfYear()`. Solo interpolan el campo de la lista cerrada y constantes de módulo (`R-05`, `R-07`), y en `jql.py` no entra ningún valor del navegador.
- `/incidents` ofrece solo `open`, `current_month` y `current_year`, con "Incidencias abiertas", "Mes en curso" y "Año en curso". `week`, `month`, `year` y `range` responden `400` en `GET` y en Refrescar, sin llamar a Jira.
- La barra de estado muestra "Mes en curso" o "Año en curso" antes de "· Actualizado …", sin cambios en `incidents.html`.
- Cada filtro tiene su propia clave de caché, y la de los filtros de calendario no cambia con el día.
- Estadísticas ofrece exactamente los mismos cinco filtros con los mismos textos, y `/stats` y `/stats/summary.json` responden `400` ante `current_month` y `current_year`. `PeriodSummary`, `domain/summary.py` y `stats.html` no cambian (`git diff`).
- La lectura del filtro ofrecido vive en una sola función (`parse_offered_filter`) que usan las dos pantallas (`R-10`), y no queda código sin uso.
- Los textos nuevos viven en `ui_messages.py` (`R-06`, `R-07`).
- El usuario aprueba la revisión visual breve.
- Documentación al día: `README.md` describe los tres filtros de Incidencias y la zona horaria de Jira, y `AGENTS.md` ("Jira" e "Interfaz") describe las funciones de calendario, `INCIDENT_FILTERS`, `STATS_FILTERS` y `parse_offered_filter`.

**Cambio pedido en la revisión visual (2026-11-21, revisión 1):**
- **Filtrar al cambiar el selector, sin botón "Filtrar" visible:** el formulario del filtro de Incidencias usa HTMX como Registros y Configuración (`hx-get` a `/incidents`, `hx-trigger="change"`, `hx-push-url="true"`), sin JavaScript propio. Como `/incidents` no tiene parcial, la respuesta es la página completa y se toma solo la zona de resultados (por ejemplo, un contenedor con id fijo como `hx-target` y el mismo id en `hx-select`); la barra de estado, los avisos, los errores y las pestañas se reemplazan, el selector no. El botón "Filtrar" se quita de la vista; para que la pantalla siga funcionando sin JavaScript queda dentro de `<noscript>` (recomendación del orquestador). Refrescar, la URL (`?filter=…`) y los `400` siguen igual.
- **Lista para aprobar (adicional):** el selector lleva `hx-get`, `hx-trigger="change"` y `hx-push-url="true"`; no hay botón "Filtrar" fuera de `<noscript>`; un `GET` con o sin `HX-Request` responde la misma página completa; `AGENTS.md` ("Interfaz") y `README.md` lo describen.

**Cambio pedido en la revisión visual (2026-11-21, revisión 2):**
- **Refrescar al lado del selector:** el botón Refrescar (`secondary outline`) pasa a la fila del filtro, a la derecha del selector, en el hueco que dejó "Filtrar" (`c-actions`). La barra de estado queda solo con el texto "<filtro> · Actualizado …". Como no se anidan formularios, el botón va dentro del formulario del filtro con `formmethod="post"` y `formaction` a la ruta de Refrescar: así envía el `filter` elegido en el selector, siempre al día aunque el selector haya cambiado por HTMX. El `POST /incidents/refresh`, su `HostOriginMiddleware` y su respuesta no cambian. Refrescar solo se muestra cuando hoy se muestra (vista con datos); si con eso queda desfasado tras un cambio por HTMX, se acepta mostrarlo siempre que Jira esté configurado. "Filtrar" sigue en `<noscript>`.
- **Lista para aprobar (adicional):** Refrescar está en la misma fila que el selector y fuera de `.c-status-bar`; envía `POST` a la ruta de Refrescar con el `filter` del selector; las pruebas existentes de Refrescar pasan o se ajustan solo en la ubicación; `README.md` y `AGENTS.md` ("Interfaz", que hoy dice que Refrescar comparte `.c-status-bar`) al día.

**Cambio pedido en la revisión visual (2026-11-21, revisión 3):**
- **Enlace del ticket en otra pestaña:** la clave del ticket (por ejemplo `LLT-123`) abre Jira en una pestaña nueva: `target="_blank"` con `rel="noopener noreferrer"`. Aplica a todas las tablas de tickets de Incidencias (personas, Sin asignar y Otros), que comparten la macro `ticket_rows`.
- **Grilla con desplazamiento horizontal:** la tabla de tickets se desplaza horizontalmente dentro de su contenedor (`overflow-auto` de Pico) en lugar de apretar columnas; la página nunca se desplaza hacia el lado. El resumen deja de comprimirse hasta ilegible (por ejemplo, un ancho mínimo para la columna de resumen o para la tabla, con una clase `c-` nueva en `components.css`, solo con variables o unidades relativas). El usuario agregará más columnas más adelante: la solución no debe depender del número de columnas.
- **Lista para aprobar (adicional):** cada enlace de clave lleva `target="_blank"` y `rel="noopener noreferrer"`; la tabla está dentro de un contenedor con desplazamiento horizontal y tiene la regla de ancho mínimo; `README.md` y `AGENTS.md` ("Interfaz") al día.

### Etapa 5 — Enlazados: lectura, caché y conteos
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** el cliente pide `issuelinks` y convierte cada enlace en `LinkedIssue` según las decisiones B y C. El dominio arma `IncidentLink` con su URL, ordena los abiertos primero y calcula `linked_total` y `linked_open` (decisión G). La caché pasa a la versión 2 (decisión F). La pantalla aún no lo muestra.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — `issuelinks` en `SEARCH_FIELDS`, `LinkedIssue`, `links` en `JiraIssue` con valor por defecto, `_parse_links` (llamado desde `_parse_issue`) y las constantes `DONE_CATEGORY_KEY`.
- `src/radar_equipo/jira/incidents.py` — `browse_url`, `IncidentLink`, los campos nuevos de `IncidentTicket`, `version` en `_Payload`, `PAYLOAD_VERSION = 2` y la regla de reutilización en `get_incidents`.
- `tests/unit/test_jira_client.py` — parseo de enlaces y `EXPECTED_FIELDS` (prueba modificada: cuenta como nueva, `T-12`).
- `tests/integration/test_incidents.py` — URL, orden y conteos de los enlazados, y compatibilidad con snapshots viejos.
- `AGENTS.md` — "Jira" y "Dominio".

**Documentación (R-09):**
- `AGENTS.md`, "Jira": la búsqueda también pide `issuelinks`. La relación sale de `type.inward` o `type.outward` según el lado, y "abierto o resuelto" sale de `statusCategory.key`, nunca del nombre. Un enlace inutilizable se omite.
- `AGENTS.md`, "Dominio": `IncidentTicket` trae `links` (con URL, los abiertos primero), `linked_total` y `linked_open`. `_Payload` lleva `version` y `PAYLOAD_VERSION` sube cada vez que el payload gana datos. Un snapshot de otra versión no se reutiliza dentro del TTL, pero sí se sirve como dato viejo si Jira falla.
- `README.md`: sin cambios de documentación — todavía no hay cambio visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (cliente sobre `httpx.MockTransport`) e integración con base (servicio sobre SQLite temporal en `tmp_path`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Enlace con `outwardIssue` de tipo Blocks (`inward` "is blocked by", `outward` "blocks") → `LinkedIssue(relation="blocks", issue_key="OPS-9", summary=…, status="In Progress", done=False)`.
  - Enlace con `inwardIssue` del mismo tipo → `relation="is blocked by"`.
  - `statusCategory.key` `"done"` → `done=True`. Con `"new"` o `"indeterminate"` → `False`.
  - Estado llamado "Done" con categoría `"indeterminate"` → `done=False` (prueba que manda la categoría).
  - Tipo sin texto `inward` ni `outward` → la relación es `type.name`.
  - `issuelinks` ausente, `null` o `[]` → `links == ()`.
  - `issuelinks` que no es lista (por ejemplo `"x"`) → `JiraUnavailableError`.
  - Lista con un enlace sin `key`, otro sin ningún lado y uno válido → solo queda el válido.
  - Enlazado sin `fields.status` → `status == ""` y `done=False`. Sin `summary` → `""`.
  - El cuerpo del request lleva `fields` con los siete campos de hoy más `issuelinks` (prueba existente modificada).
  - Un resumen enlazado con `<script>` se guarda tal cual (se escapa en la plantilla).
  - **Servicio:** un ticket con 3 enlaces (uno resuelto en el medio) → `links` con los dos abiertos primero en el orden de Jira y luego el resuelto, cada uno con `url == "https://acme.atlassian.net/browse/<clave>"`, `linked_total == 3` y `linked_open == 2`.
  - Ticket sin enlaces → `links == ()`, `linked_total == 0` y `linked_open == 0`.
  - Los enlaces sobreviven a la caché: dos `get_incidents` dentro del TTL → una sola búsqueda y los mismos `links`.
  - **Snapshot viejo** (JSON con `truncated` e `issues` del formato de hoy, sin `version` ni `links`, guardado hace 1 minuto) → no se reutiliza: hay una búsqueda y el snapshot queda con `"version": 2`.
  - Snapshot viejo y Jira caído (`503` dos veces, `sleep` inyectado) → vista `OK`, `stale=True`, aviso de datos viejos, tickets con `links == ()`, sin excepción.
  - Snapshot con JSON roto → igual que hoy (prueba existente en verde).
  - `ticket_total` y `all_tickets` dan las mismas cifras con y sin enlaces.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_jira_client.py tests/integration/test_incidents.py` y la suite completa con cobertura; `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda 4> --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`.
- `git diff <base> -- src/radar_equipo/domain/summary.py src/radar_equipo/jira/jql.py src/radar_equipo/web` no muestra cambios.

**Lista para aprobar cuando:**
- `SEARCH_FIELDS` incluye `issuelinks` y no hay ningún request nuevo por ticket.
- La relación y `done` siguen exactamente la decisión C, y `done` sale solo de `statusCategory.key` (constante con nombre, `R-05`).
- `JiraIssue.links` tiene valor por defecto y un JSON del formato anterior valida sin `ValidationError`.
- `get_incidents` solo reutiliza snapshots de `PAYLOAD_VERSION`, y los de otra versión siguen sirviendo como dato viejo.
- La URL de ticket y de enlazado salen de una sola función, `browse_url` (`R-10`).
- `PeriodSummary`, `jql.py` y la web no cambian.
- Documentación al día: `AGENTS.md` ("Jira" y "Dominio") describe `issuelinks`, los conteos y la versión del payload; `README.md` sin cambios, con el motivo declarado.

### Etapa 6 — Último comentario y "mi usuario"
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** el cliente pide `comment` y guarda solo el último autor y la fecha (decisión D). Además gana `current_account_id()`, que lee `GET /rest/api/3/myself` y memoriza el resultado (decisión E). El servicio guarda ese `accountId` en el payload, que pasa a la versión 3, y marca `comment_unseen` en cada ticket (decisiones F y G). Los dobles de prueba aprenden la ruta `/myself` sin cambiar lo que cuentan las pruebas de hoy. La pantalla aún no lo muestra.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — `comment` en `SEARCH_FIELDS`, `LastComment`, `last_comment` y `comments_incomplete` en `JiraIssue`, `_parse_last_comment`, `MYSELF_PATH`, `APP_ACCOUNT_TYPE` y `current_account_id` memorizado. Se actualiza el docstring del módulo ("exposes only searches").
- `src/radar_equipo/jira/incidents.py` — `viewer_account_id` en `_Payload`, `PAYLOAD_VERSION = 3`, la llamada a `current_account_id` dentro del `try` de datos frescos y `comment_unseen` en `_ticket`.
- `tests/unit/test_jira_client.py` — parseo del comentario y `current_account_id`; `/myself` (`GET`) en `ALLOWED`.
- `tests/integration/test_incidents.py` — el `FakeJira` responde `GET /rest/api/3/myself` y lo anota aparte (por ejemplo `myself_calls`), así `requests` sigue contando solo búsquedas y las aserciones `len(fake.requests) == N` de hoy no cambian. Más las pruebas nuevas del servicio.
- `tests/jira_fakes.py` — `MYSELF_PATH` en `JIRA_ROUTES`, la respuesta con `LEAD_ACCOUNT = "acc-lead"` y parámetros opcionales de `issue_json` para comentarios y enlaces (los usan las etapas 7 y 8). `count(SEARCH_PATH)` y `jqls()` siguen igual.
- `tests/integration/test_summary.py` — caracterización: `PeriodSummary` no expone los campos nuevos.
- `AGENTS.md` — "Jira" y "Dominio".

**Documentación (R-09):**
- `AGENTS.md`, "Jira": `JiraClient` expone `search_issues`, `list_project_assignees` y `current_account_id`. Este último es lectura (`GET /rest/api/3/myself`), se memoriza por instancia, solo se llama antes de pedir datos frescos y falla como la búsqueda. La búsqueda pide `comment`, pero solo se conservan el autor y la fecha del último comentario que no sea de una cuenta `app`. El cuerpo nunca se guarda. Si la lista llegó cortada, el dato queda como incompleto. Los dobles responden `/myself` aparte de las búsquedas.
- `AGENTS.md`, "Dominio": `comment_unseen` es verdadero si el último comentario es de otra cuenta distinta de `viewer_account_id`, y nunca se guarda estado de lectura.
- `README.md`: sin cambios de documentación — todavía no hay cambio visible, y `/myself` no pide permisos ni configuración nuevos.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (cliente sobre `httpx.MockTransport`, `sleep` inyectado) e integración con base (servicio sobre SQLite temporal).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Tres comentarios de personas → `last_comment` es el del tercero (`author_account_id`, `author_name` y `created`) y `comments_incomplete=False`.
  - El último comentario es de una cuenta `app` → se toma el anterior de una persona. Si todos son `app` → `None`.
  - Un comentario de una cuenta `customer` → cuenta como persona.
  - `comment` ausente, `null` o con `comments: []` → `last_comment is None` y `comments_incomplete=False`.
  - Comentario sin `author` → `author_account_id` y `author_name` valen `None`.
  - `total: 25`, `startAt: 0` y 20 comentarios → `last_comment is None` y `comments_incomplete=True`. Con `total` igual a la cantidad recibida → completo.
  - `JiraIssue.model_dump()` no contiene `body` ni el texto de ningún comentario.
  - El cuerpo del request lleva `issuelinks` y `comment` además de los siete campos de hoy.
  - `current_account_id` → un `GET` a `/rest/api/3/myself` y devuelve `accountId`. Una segunda llamada no hace request (memorizado).
  - `/myself` con `401` → `JiraAuthError`. Con `500` dos veces → `JiraUnavailableError`, con una espera registrada en el `sleep` falso.
  - `/myself` sin `accountId`, con `""` o con un número → `JiraUnavailableError` (formato inesperado).
  - Tras un fallo de `/myself`, la siguiente llamada vuelve a pedirlo (no se memoriza el fallo).
  - **Servicio:** datos frescos → primero `/myself` y luego la búsqueda. El snapshot queda con `"version": 3` y `"viewer_account_id": "acc-lead"`.
  - Último comentario de `acc-zoe` con usuario `acc-lead` → `comment_unseen=True`. De `acc-lead` → `False`. Sin comentarios → `False`. Autor `None` → `True`. `comments_incomplete=True` → `False`.
  - Dos servicios con el mismo cliente y dos consultas frescas (Refrescar) → un solo `/myself`.
  - Desde la caché dentro del TTL → ningún `/myself` ni búsqueda.
  - `/myself` con `401` y sin snapshot → vista `ERROR` con `AUTH`. Con un snapshot bueno → dato viejo con aviso y `stale=True`.
  - Snapshot de la versión 2 (sin `viewer_account_id`) dentro del TTL → se consulta Jira otra vez. Si Jira está caído, se sirve como dato viejo y todos los tickets quedan con `comment_unseen=False`.
  - **Resumen (caracterización):** con un ticket con enlaces y comentario, `build_period_summary(...).model_dump()` no tiene `links`, `last_comment`, `comment_unseen` ni `linked_total` en ningún ticket. Pasa en el rojo y protege el verde.
  - Las pruebas web existentes siguen en verde con la ruta `/myself` en el doble (sin cambiar sus aserciones).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_jira_client.py tests/integration/test_incidents.py tests/integration/test_summary.py tests/web` y la suite completa con cobertura; `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda 4> --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`.
- `grep -n "def " src/radar_equipo/jira/client.py` solo muestra métodos públicos de lectura (`search_issues`, `list_project_assignees` y `current_account_id`), y ningún `PUT`, `DELETE` ni `POST` fuera de la búsqueda.

**Lista para aprobar cuando:**
- `SEARCH_FIELDS` incluye `comment`, `JiraIssue` solo guarda autor y fecha del último comentario válido, y la caché no contiene cuerpos de comentarios (una prueba lo afirma).
- Una lista cortada da `comments_incomplete=True` y nunca un "último" equivocado.
- `current_account_id` hace un solo `GET /rest/api/3/myself` por instancia, no memoriza fallos y no escribe en Jira. `AGENTS.md` lo nombra como lectura permitida.
- `comment_unseen` sigue la decisión G y se calcula en el dominio.
- Los snapshots viejos no rompen nada: se vuelven a pedir dentro del TTL y sirven como dato viejo si Jira falla.
- Las pruebas existentes de integración y web pasan sin cambiar sus aserciones; solo cambian los dobles.
- `PeriodSummary` no cambia (prueba de caracterización y `git diff` de `domain/summary.py` vacío).
- Documentación al día: `AGENTS.md` ("Jira" y "Dominio") describe `current_account_id`, el campo `comment` y `comment_unseen`; `README.md` sin cambios, con el motivo declarado.

### Etapa 7 — Columna "Enlazados" en Incidencias
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** la macro `ticket_rows` suma la columna **Enlazados** al final. Si el ticket tiene enlaces, la celda lleva un `<details>` cuyo `<summary>` dice, por ejemplo, "3 · 2 abiertos", y al abrirlo muestra la lista completa (decisión H). Sin enlaces, la celda muestra "—". El texto del resumen lo arma `routes_incidents.links_summary(ticket)` con las cifras del dominio. La revisión visual se hace al final de la etapa 8.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `links_summary(ticket) -> str`, pasada al contexto como `format_date`.
- `src/radar_equipo/web/ui_messages.py` — `LINKED_HEADING = "Enlazados"`, `LINKS_SUMMARY_TEXT = "{total} · {open} {open_word}"`, `OPEN_LINK_WORD = "abierto"`, `OPEN_LINKS_WORD = "abiertos"` y `EMPTY_CELL_TEXT = "—"`.
- `src/radar_equipo/web/templates/incidents.html` — la columna en `ticket_rows`.
- `src/radar_equipo/web/static/components.css` — `.c-links` (resumen compacto dentro de la celda, sin margen extra, `cursor: pointer`), `.c-links[open]` con ancho mínimo en `rem` y la lista sin viñetas ni sangría grande. Solo variables o unidades relativas, fuera del bloque "Palette".
- `tests/web/test_incidents_web.py` — pruebas de la columna.
- `tests/web/test_components_web.py` — pruebas del CSS nuevo, junto a las de `c-tabs`.
- `README.md` y `AGENTS.md`.

**Documentación (R-09):**
- `README.md`, párrafo de **Incidencias Jira**: la columna Enlazados muestra el total y cuántos siguen abiertos (según la categoría de estado de Jira) y se despliega con la relación, la clave (abre Jira en otra pestaña), el resumen y el estado de cada uno.
- `AGENTS.md`, "Interfaz": Enlazados es un `<details>` nativo dentro de la celda (sin JS ni fila extra), su resumen sale de `routes_incidents.links_summary` y la lista ordenada viene del dominio. La plantilla no cuenta.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient` con el `FakeJira` de `tests/jira_fakes.py`), unitarias de `links_summary` y pruebas del CSS servido.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `links_summary`: 3 enlaces y 2 abiertos → "3 · 2 abiertos"; 2 y 1 → "2 · 1 abierto"; 2 y 0 → "2 · 0 abiertos".
  - El encabezado "Enlazados" es el último `<th>` de cada tabla de tickets, también en los grupos de "Otros".
  - Ticket con 3 enlaces (2 abiertos) → su fila tiene un `<details>` sin `open`, cuyo primer hijo es `<summary>` con "3 · 2 abiertos".
  - Dentro del `<details>` hay un `<li>` por enlazado, en el orden del dominio (abiertos primero). Cada uno tiene la relación, un `<a>` con `href` a `/browse/<clave>`, `target="_blank"` y `rel="noopener noreferrer"`, el resumen y el estado.
  - Ticket sin enlaces → la celda dice "—" y no hay `<details>`.
  - Resumen enlazado y relación con `<script>` → salen escapados.
  - El `<details>` está dentro de un `<td>` (HTML válido) y la página no suma `onclick`, `<script>` ni atributos `hx-` en la tabla.
  - Snapshot servido como dato viejo sin enlaces → "—" en cada fila y el aviso visible.
  - CSS: existen `.c-links` y `.c-links[open]` con ancho mínimo en `rem`. Las pruebas de "sin colores fijos" y "prefijo `c-`" siguen en verde.
  - Las pruebas existentes de la tabla (encabezados, enlace de la clave y `c-ticket-summary`) siguen en verde. Si alguna cuenta los `<th>`, se ajusta en el rojo y cuenta como nueva (`T-12`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (diff-cover no mide Jinja ni CSS; las pruebas de renderizado sostienen la calidad).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_incidents_web.py tests/web/test_components_web.py tests/web/test_palette_css.py` y la suite completa con cobertura; diff-cover contra el SHA base de la tanda 5.
- `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`.
- `grep -n "length\|count" src/radar_equipo/web/templates/incidents.html` no encuentra conteos nuevos.

**Lista para aprobar cuando:**
- Cada tabla de tickets tiene "Enlazados" como última columna, con el resumen "N · M abierto(s)" o "—".
- La lista desplegable es un `<details>` nativo dentro de la celda, cerrado por defecto, con relación, clave enlazada en otra pestaña (`target="_blank"` y `rel="noopener noreferrer"`), resumen y estado.
- Las cifras salen de `linked_total` y `linked_open` del dominio, y el texto de `links_summary` y `ui_messages` (`R-06`, `R-07`). La plantilla no cuenta ni compara cifras.
- `components.css` agrega solo reglas `c-` sin colores fijos, y el bloque "Palette" no cambia.
- Documentación al día: `README.md` describe la columna Enlazados y `AGENTS.md` ("Interfaz") dice cómo se arma.

### Etapa 8 — Columna "Comentario" y revisión visual final
**Estado:** ✅ Aprobada
**Tanda:** 6

**Qué vamos a hacer:** `ticket_rows` suma la columna **Comentario** antes de Enlazados. La celda muestra la insignia "Nuevo" si `comment_unseen`, el autor y la fecha del último comentario. Si la lista llegó cortada, muestra "Sin datos". Sin comentarios, muestra "—" (decisión H y ❓ 3). Cerramos con la revisión visual del usuario contra su Jira real, que también confirma las formas de la API de las etapas 5 y 6.

**Archivos que se tocan:**
- `src/radar_equipo/web/ui_messages.py` — `COMMENT_HEADING = "Comentario"`, `NEW_COMMENT_BADGE = "Nuevo"`, `COMMENT_CELL_TEXT = "{author} · {date}"` (si se arma en la ruta) y `COMMENT_UNKNOWN_TEXT = "Sin datos"`. Reutiliza `EMPTY_CELL_TEXT` (`R-10`).
- `src/radar_equipo/web/templates/incidents.html` — la columna en `ticket_rows`.
- `src/radar_equipo/web/routes_incidents.py` — solo si hace falta una función de formato para la celda. La fecha usa `format_ticket_date`, sin duplicarla.
- `src/radar_equipo/web/static/components.css` — `.c-badge` con `--pico-primary-inverse` sobre `--pico-primary-background`, relleno compacto y `border-radius: var(--pico-border-radius)`.
- `tests/web/test_incidents_web.py` y `tests/web/test_components_web.py`.
- `README.md` y `AGENTS.md`.

**Documentación (R-09):**
- `README.md`, párrafo de **Incidencias Jira**: la columna Comentario muestra el autor y la fecha del último comentario, y **Nuevo** cuando lo escribió otra persona distinta de la cuenta configurada en `JIRA_EMAIL`. Se ignoran los comentarios automáticos (según la ❓ 1). No se guarda qué se leyó: la marca desaparece cuando usted responde en Jira. "Sin datos" indica que Jira no entregó todos los comentarios.
- `AGENTS.md`, "Interfaz": la celda Comentario usa `comment_unseen` del dominio y `.c-badge` (par de color ya probado AA), y la plantilla no compara cuentas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient` con `FakeJira`), pruebas del CSS servido y la revisión visual manual del usuario.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Los encabezados terminan en "Actualización", "Comentario" y "Enlazados", en ese orden.
  - Último comentario de Zoe (`acc-zoe`) con usuario `acc-lead` → la celda tiene `<strong class="c-badge">Nuevo</strong>`, "Zoe" y la fecha en hora de Santiago con el formato de las otras fechas de la tabla.
  - Último comentario de `acc-lead` → autor y fecha sin "Nuevo" (❓ 3; si el usuario elige la otra opción, la celda dice "—").
  - Sin comentarios → "—".
  - Comentarios cortados (`total` mayor que los recibidos) → "Sin datos" sin "Nuevo".
  - Solo comentarios `app` → "—".
  - Autor con `<script>` → sale escapado.
  - Snapshot servido como dato viejo sin `viewer_account_id` → ninguna fila con "Nuevo".
  - CSS: `.c-badge` usa `var(--pico-primary-inverse)` y `var(--pico-primary-background)`, sin colores fijos, y el par ya está en `CONTRAST_PAIRS`.
  - Las pruebas de la etapa 7 y las existentes siguen en verde (el conteo de columnas se ajusta en el rojo, si lo hay, y cuenta como nuevo).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_incidents_web.py tests/web/test_components_web.py tests/web/test_palette_css.py` y la suite completa con cobertura; diff-cover contra el SHA base de la tanda 6.
- `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`.
- **Revisión visual del usuario** con `uv run radar-equipo`, Jira configurado y Refrescar una vez (para no ver un snapshot viejo), en `/incidents`:
  - un ticket con varios enlaces muestra "N · M abiertos" con cifras que coinciden con Jira, y al abrirlo la relación va en el sentido correcto (por ejemplo, el bloqueado dice "is blocked by" o su traducción, según la ❓ 2);
  - la clave de un enlazado abre Jira en otra pestaña;
  - un ticket donde otra persona comentó al final muestra "Nuevo" con su nombre y fecha; uno donde usted comentó al final no lo muestra; una automatización no lo dispara;
  - un ticket con muchos comentarios (más de 20) no muestra "Sin datos" o, si lo muestra, se anota para revisar la decisión D;
  - con "Año en curso", la pantalla carga en un tiempo aceptable y, si aparece el aviso de tope, se anota cuántos tickets trae (ver los riesgos);
  - en claro, oscuro, a 375 px y con el teclado (Tab llega al `<summary>` y Enter lo abre), la página no se desplaza hacia el lado; solo lo hace la tabla.

**Lista para aprobar cuando:**
- Cada tabla de tickets tiene "Comentario" antes de "Enlazados", con "Nuevo", autor y fecha, "Sin datos" o "—" según la decisión H.
- "Nuevo" sale solo de `comment_unseen`, y la plantilla no compara cuentas ni fechas.
- La fecha usa `format_ticket_date`, y los textos están en `ui_messages` (`R-06`, `R-07` y `R-10`).
- `.c-badge` usa solo variables de un par ya probado AA, y el bloque "Palette" no cambia.
- El usuario aprueba la revisión visual, incluidas las cifras de enlazados y "Nuevo" contra su Jira.
- Documentación al día: `README.md` explica la columna Comentario y qué significa "Nuevo", y `AGENTS.md` ("Interfaz") describe la celda y `.c-badge`.

**Cambio pedido en la revisión visual (2026-11-21, revisión 1):**
- **Mostrar el texto del último comentario** (reemplaza "el cuerpo nunca se lee ni se guarda" de la etapa 6 solo para el último comentario): el usuario necesita leer qué le respondieron, no solo quién. Jira (API v3) entrega `body` en formato ADF (JSON de nodos). El cliente lo convierte a **texto plano** recorriendo los nodos (`text`, `mention` → su texto, saltos entre párrafos/elementos de lista como espacio o salto de línea; imágenes, tablas y otros nodos se omiten), sin pedir `renderedFields` ni guardar HTML. `LastComment` gana `text` (con valor por defecto `""`) y se guarda en la caché solo ese texto, recortado a un máximo con nombre (por ejemplo 2000 caracteres) para acotar el tamaño. `PAYLOAD_VERSION` sube (un snapshot anterior se vuelve a pedir dentro del TTL y como dato viejo se muestra sin texto).
- **Pantalla:** bajo "Nuevo · autor · fecha" va un extracto del texto (hasta un largo con nombre, por ejemplo 140 caracteres, cortado en palabra y con "…"); si el texto es más largo, un `<details>` nativo "Ver completo" muestra el texto entero respetando los saltos de línea (CSS `white-space: pre-line`). Se escapa siempre (sin `|safe`); el recorte y el extracto los calcula Python, no la plantilla. Sin texto (comentario vacío o solo imágenes), solo autor y fecha. La celda deja de ser `c-nowrap` y tiene un ancho mínimo/máximo razonable (clase `c-`), dentro de la tabla con desplazamiento horizontal.
- **Lista para aprobar (adicional):** pruebas unitarias del ADF → texto (párrafos, menciones, listas, nodos desconocidos, `body` ausente o no dict, recorte al máximo); el extracto y el "Ver completo" en la web; escape de un `<script>` dentro del comentario; caché con la versión nueva; `README.md` (el texto del último comentario se guarda en la caché local) y `AGENTS.md` ("Jira", "Dominio", "Interfaz") al día.

**Cambio pedido en la revisión visual (2026-11-21, revisión 3):**
- **Columna "Origen":** el ticket enlazado con la relación "blocks" (el ticket actual *bloquea* a otro) es la solicitud original de la que nace la incidencia. Se muestra en una columna nueva **Origen**, antes de Enlazados: clave con enlace a Jira en otra pestaña (`target="_blank"`, `rel="noopener noreferrer"`) y su estado, por ejemplo "COP-48087 · Rechazado". Si hay más de un origen, todos, uno por línea. Sin origen, "—".
- **Cómo se reconoce:** no por el texto mostrado (lo puede traducir el administrador) sino por el tipo de enlace y el lado: tipo de nombre `Blocks` (`type.name`, constante con nombre) y el otro ticket en `outwardIssue` (lado `outward`, el que muestra `type.outward` = "blocks"). `LinkedIssue` gana lo necesario (por ejemplo `link_type` y `side`, con valores por defecto) y `PAYLOAD_VERSION` sube.
- **Enlazados sin el origen:** los orígenes salen de la lista y del resumen de Enlazados; `linked_total` y `linked_open` cuentan solo los demás. Si no quedan otros, "—". El dominio separa orígenes y demás (por ejemplo `origins` y `links`); la plantilla no filtra ni cuenta.
- **Lista para aprobar (adicional):** pruebas del reconocimiento (tipo `Blocks` outward es origen; inward "is blocked by" no; otro tipo no; tipo con nombre distinto pero texto "blocks" no), varios orígenes, sin origen, conteos de Enlazados sin el origen, escape y enlace seguro en la web, snapshot anterior; `README.md` y `AGENTS.md` al día.

## Riesgos y cosas a vigilar

- **Una tabla ancha estira la página dentro del `fieldset`** → `min-width: 0` en `.c-tabs` y `.c-tabs__panel`, y la tabla dentro de `.overflow-auto`; se mira en la revisión visual a 375 px.
- **Muchas personas** → la barra se envuelve en varias filas. Si al usuario le parece demasiado alta, se cambia a desplazamiento horizontal en la misma etapa como `revisión <k>`.
- **El `legend` dentro de un `fieldset` flexible** no participa del flex (lo dibuja el navegador). Va arriba de las pestañas, que es lo esperado; se confirma en la revisión visual.
- **La pestaña elegida se pierde al refrescar o filtrar** (vuelve a la primera). Es lo acordado: no va en la URL. Queda escrito en `README.md`.
- **Las pruebas que miran texto de toda la página** ven también los paneles ocultos → para afirmar a qué pestaña pertenece cada ticket se busca dentro del panel, no en `response.text`.
- **Etapa 4: zona horaria de `startOfMonth()`/`startOfYear()`.** Jira las calcula con la zona horaria de la cuenta usada por la app, no con la hora de Santiago, y el corte puede moverse unas horas → queda escrito en `README.md` y se contrasta en la revisión visual.
- **Etapa 4: caché al cambiar de mes.** La JQL de calendario no cambia de un día a otro, así que un snapshot del día 30 a las 23:55 puede servirse el día 1 a las 00:05, dentro de `JIRA_CACHE_TTL_MIN` → aceptable porque el TTL es corto y Refrescar ignora la caché; no se agrega lógica de fecha a la clave.
- **Etapa 4: "Año en curso" puede traer muchos tickets.** El tope de 2000 y su aviso ya existen → se mira en la revisión visual.
- **Etapa 4: valores nuevos que se cuelan en Estadísticas.** Su selector hoy recorre todo `JiraFilter` → `STATS_FILTERS` explícito y la prueba de caracterización del selector de `/stats`.
- **Etapas 5 a 8: formas de la API no confirmadas contra el Jira real.** `issuelinks` (con `type.inward`/`outward` e `inwardIssue`/`outwardIssue` con `fields.status.statusCategory`), `comment` (`comments`, `total`, `startAt`, del más antiguo al más nuevo) y `/myself` (`accountId`) siguen la documentación pública de Jira Cloud. Mitigación: los dobles con `httpx.MockTransport` fijan esas formas, la verificación previa (❓ 4) las confirma antes de la tanda 4 y la revisión visual de la etapa 8 lo hace otra vez con datos reales.
- **Etapa 6: comentarios cortados en la búsqueda.** Si `search/jql` entrega solo una parte de los comentarios de cada ticket, por ejemplo los 20 primeros, el último de la lista no es el más nuevo. Mitigación: comparamos `total` con lo recibido y mostramos "Sin datos" en vez de un "Nuevo" equivocado. Si pasa seguido, se evalúa en una etapa nueva pedir `GET /rest/api/3/issue/{key}/comment?orderBy=-created&maxResults=1` solo para esos tickets, que también es lectura.
- **Etapas 5 y 6: peso de la respuesta.** `comment` trae los cuerpos completos en ADF por la red, aunque no se guarden, y `issuelinks` suma los datos de cada enlazado. Con hasta 2000 tickets, cada página pesa más y puede acercarse a `JIRA_TIMEOUT_S` (10 s). Mitigación: de cada ticket solo se conserva el texto plano del último comentario, recortado a `MAX_COMMENT_TEXT` (revisión 1 de la etapa 8); el resto del cuerpo y los demás comentarios se descartan al parsear. En el peor caso (2000 tickets × 2000 caracteres) un snapshot crece unos 4 MB. El timeout es configurable, y Refrescar y la caché siguen igual. Se mide en la revisión visual con "Año en curso".
- **Etapas 5 y 6: Jira podría achicar la página.** Si `search/jql` devuelve menos de 100 tickets por página cuando se piden campos pesados, el tope de 20 páginas cortaría antes de 2000 tickets y el aviso de tope (que dice 2000) sería inexacto. Mitigación: la verificación previa con `maxResults: 100` y la revisión visual lo muestran. Si pasa, se ajusta el aviso o `MAX_PAGES` en una etapa nueva (fuera de alcance aquí).
- **Etapa 6: una llamada más a Jira.** `/myself` se suma a la primera consulta fresca de cada proceso y su fallo se trata como un fallo de la búsqueda. Mitigación: se memoriza, va dentro del mismo `try` y la app sigue mostrando datos viejos con aviso.
- **Etapa 6: las pruebas que cuentan requests.** Agregar `/myself` rompería las aserciones `len(fake.requests) == N`. Mitigación: los dobles anotan `/myself` aparte, así que las aserciones de hoy no cambian.
- **Etapas 5 y 6: snapshots viejos.** Sin versión, mostrarían "—" en Enlazados y nunca "Nuevo" durante el TTL. Mitigación: `PAYLOAD_VERSION` (decisión F). Como dato viejo con Jira caído siguen sirviendo, con el aviso visible.
- **Etapa 7: textos de relación en inglés.** Jira entrega los textos que definió el administrador → ❓ 2.
- **Etapas 7 y 8: más columnas.** La tabla gana dos columnas y un `<details>` que crece al abrirse. Mitigación: la tabla ya se desplaza dentro de `.overflow-auto` (etapa 4) y el ancho mínimo solo aplica al `<details>` abierto. Se mira a 375 px en la revisión visual.

## Fuera de alcance

- Guardar la pestaña elegida en la URL, en una cookie o en HTMX.
- Cambiar el reparto de `_distribute`, `IncidentsView`, `PeriodSummary`, `ticket_total` o la tabla "Tickets" de Estadísticas.
- Marcar visualmente a las personas inactivas en su pestaña.
- Usar `tabs` en otras pantallas.
- Cambiar la paleta o agregar tokens nuevos.
- Etapa 4: ofrecer "Mes en curso" o "Año en curso" en Estadísticas o en el resumen JSON, quitar `week`, `month`, `year` o `range` del enum, y cambiar `PeriodSummary`.
- Etapa 4: ordenar los grupos de "Otros" con `casefold` (menor de la tanda 2). Queda fuera para no pasar más del tope de tamaño de la tanda 3; ver la respuesta al orquestador.
- Etapas 5 a 8: guardar en local qué comentarios se leyeron, marcar como leído o cualquier migración. "No visto" significa solo "el último comentario no es mío".
- Etapas 5 a 8: escribir en Jira de cualquier forma (comentar, enlazar o cambiar estados). `JiraClient` solo suma la lectura `current_account_id`.
- Etapas 5 a 8: mostrar comentarios anteriores al último o su formato (solo el texto plano del último entra, por la revisión 1 de la etapa 8), enlaces remotos (páginas web o Confluence), subtareas o el ticket padre.
- Etapas 5 a 8: contar "Nuevo" o enlazados abiertos en las etiquetas de las pestañas, o filtrar y ordenar por esas columnas.
- Etapas 5 a 8: llevar enlazados o comentarios a Estadísticas, al resumen JSON (`PeriodSummary`) o a la exportación CSV.
- Etapas 5 a 8: pedir comentarios ticket por ticket, cambiar `MAX_PAGES` o `PAGE_SIZE`, o ajustar el aviso de tope (ver los riesgos).
- Etapas 5 a 8: traducir los tipos de relación, salvo que el usuario lo pida en la ❓ 2.

## Bitácora
- Reporte de telemetría: `<dir>/vision-legacy/20261121_pestanas-incidencias.md`.
- Tanda 1 (base `4ca3621`): E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · E2 APROBADA (reviewer 0.88, test-reviewer 0.90) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: la aserción de escape `>= 3` de `tabs` es débil (mejor aserciones puntuales en `legend`, `label` y panel); `UNASSIGNED_TAB_KEY`/`OUTSIDE_TAB_KEY` repiten los valores de `IncidentTabKind`; `{% if items %}` es verdadero con un generador vacío; la prueba de las cuatro clases `c-tabs*` pasa por subcadena; sin pruebas de `:hover`, `order` ni `flex-basis` del panel.
- Tanda 2 (base `a588eb5`): E3 APROBADA tras 1 rechazo de revisores (R-10 lectura del filtro duplicada y T-01 código muerto con cobertura 99,90 %, al quitar el rango) y 2 devoluciones por la revisión visual del usuario (nombre corto y sin rango de fechas; sin pestaña para inactivas) · revisión final reviewer 0.90, test-reviewer 0.95 · revisión visual aprobada por el usuario (2026-11-21) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. SHA base de la tanda 3: el de este commit. Menores: los grupos de "Otros" se ordenan distinguiendo mayúsculas (las pestañas usan `casefold`) y ninguna prueba fija la regla; dos grupos con el mismo nombre (inactiva y externo) quedan separados; `parse_jira_filter` vive en un módulo de rutas y lo importa Estadísticas; `tab.kind == outside_kind` en la plantilla; líneas largas en `README.md` y `AGENTS.md:154`; ausencia de pestañas probada por la subcadena `c-tabs` y helpers con regex frágiles.
- Tanda 3 (base `1f99432`): E4 APROBADA sin rechazos de revisores y con 3 devoluciones por la revisión visual del usuario (filtro al cambiar el selector sin botón Filtrar; Refrescar junto al selector; enlace del ticket en otra pestaña y tabla con desplazamiento horizontal) · revisión final reviewer 0.88, test-reviewer 0.93 · revisión visual aprobada por el usuario (2026-11-21) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Incluye el menor de la tanda 2 (`casefold` en los grupos de "Otros", ámbito E3). Etapas 5 a 8 agregadas al plan (enlazados y último comentario). Menores: `FILTER_OPTION_LABELS` usa `.get(..., FILTER_OPTION_RANGE)`; `parse_offered_filter` vive en un módulo de rutas; `INVALID_INCIDENTS_FILTER_ERROR` compartido con Estadísticas; selector desfasado al ir atrás y adelante con htmx (igual que Registros); tras Refrescar la URL queda en `/incidents/refresh`; `.c-status-bar` con flex innecesario; párrafo de HTMX mal ubicado en `AGENTS.md` y líneas largas en `README.md`; pruebas con bucles en vez de `parametrize`; un 🟢 incluyó un ajuste de prueba.
- Tanda 4 (base `4248aef`): E5 APROBADA (reviewer 0.90, test-reviewer 0.93) · E6 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Verificación previa contra el Jira real hecha por el usuario antes de la tanda. Menores: `_parse_link` elige lado por presencia de la clave aunque valga `null`; un elemento de `comments` que no es objeto cuenta como "otra persona" (debería saltarse); patrón `isinstance(x, str)` repetido en `_parse_comment`; corte de línea irregular en el docstring de `client.py`; `AGENTS.md` fija el valor de `PAYLOAD_VERSION`; falta aserción de que `issues_json` no contiene el cuerpo de un comentario.
- Tanda 5 (base `216f989`): E7 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Incluye los menores de la tanda 4 (ámbito E6: comentario que no es objeto se salta; el snapshot no guarda el cuerpo). Menores: en `README.md` "La clave abre el ticket en otra pestaña" quedó junto a la descripción de enlazados (ambigua); posible doble margen bajo `summary` abierto (`.c-links ul`); alias `comment = raw` innecesario en `_parse_comment`; `"length" not in template` es una guarda frágil; la prueba "sin handlers" no cubre `on*`; el `summary` solo dice "N · M abiertos" (contexto por la columna).
- Tanda 6 (base `d366d1b`): E8 APROBADA tras 1 rechazo de revisores (recursión sin tope en `adf_to_text`) y 2 devoluciones por la revisión visual del usuario (texto del último comentario con extracto y "Ver completo"; columna Origen con el enlace "blocks") · revisión final reviewer 0.88, test-reviewer 0.94 · revisión visual aprobada por el usuario (2026-11-21) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Incluye los menores de la tanda 5 (ámbito E7). Menores: `RecursionError` posible en `response.json()` con JSON patológico (anterior a la etapa); celda "autor · " sin fecha si falta `created`; prueba de `.c-badge` en `test_incidents_web.py`; `c-origin-cell` sin regla CSS; `is_origin` se evalúa dos veces; sin prueba de listas anidadas a profundidad ni de tipo `Blocks` con texto traducido; `comment_cells` no exige una celda por fila; líneas largas en `README.md`; el origen solo se reconoce si el tipo de enlace se llama `Blocks`.
