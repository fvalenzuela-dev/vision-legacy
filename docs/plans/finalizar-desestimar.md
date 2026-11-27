# finalizar-desestimar — Finalizar o desestimar tickets desde Incidencias Jira

**Rama sugerida:** `feature/finalizar-desestimar` (ya creada desde `main`)
**Fecha:** 2026-11-26
**Estado:** 🟡 Implementado — falta la prueba manual del usuario (etapa 6)

## ¿Qué queremos lograr?

Hoy, para cerrar un ticket hay que salir de la app e ir a Jira. Queremos que en **Incidencias Jira** (`/incidents`)
cada fila tenga dos acciones: **Finalizar** (solo si el ticket está en «En Deploy») y **Desestimar**. Cada una abre
un pop up de confirmación con una observación (opcional al finalizar, obligatoria al desestimar). La observación
se agrega como comentario en Jira y después el ticket pasa al estado «Finalizado» o «Desestimado», todo a nombre
del token configurado.

## Lo que sabemos hoy

- **Escritura en Jira.** `JiraClient` (`src/radar_equipo/jira/client.py:429`) tiene una sola escritura,
  `set_label` (`client.py:638`, `PUT /rest/api/3/issue/{clave}`), y `AGENTS.md` («Jira») dice «no se agregan otras
  escrituras». La arquitectura (`docs/architecture/radar-equipo.md`, líneas 19, 40, 53, 66, 102, 163, 165, 202 y el
  riesgo de la 313) repite «lectura y una escritura acotada». **Decisión del usuario (2026-11-26):** se amplía a
  comentar y transicionar, con el mínimo de operaciones acotadas.
- **Peticiones.** `_request` (`client.py:475`) reintenta una vez ante red, `5xx` y `429` (`MAX_ATTEMPTS = 2`).
  `401` → `JiraAuthError`, `403` → `JiraForbiddenError`, `404` → `JiraNotFoundError`, `400` → `JiraQueryError` con los
  detalles de Jira. `_send` no admite `params`: la ruta lleva su query fija.
- **Validación.** `ISSUE_KEY_PATTERN` (`config.py:36`) ya valida claves; `set_label` lo usa antes de armar la URL.
- **Patrón de la prioridad (a reutilizar).** `IncidentService.set_priority` (`jira/incidents.py:609`): «not
  configured» sin llamar a Jira, pertenencia a `all_tickets` de la vista del filtro con `hide_dismissed=True`,
  resultado cerrado `PriorityOutcome` (`incidents.py:342`) con `classify_priority_error` (`incidents.py:371`), parche
  de snapshots (`_patch_snapshots`, `incidents.py:658`) y `cache_updated` falso si la base falla.
  `POST /incidents/{clave}/priority` (`web/routes_incidents.py:303`) valida en orden 404 → 400 → 404, responde
  `200` con alerta ante fallos de Jira, `303` sin HTMX y página con éxito con HTMX. Textos en
  `jira/connection.py:priority_error_text` y `web/ui_messages.py:155-172`.
- **Estados.** `team_summary.DEPLOY_STATUS_NAMES` (`team_summary.py:30`) es `{"en deploy", "deploy"}` y
  `team_summary` importa de `incidents.py` (no al revés: importar `team_summary` desde `incidents` haría un ciclo).
  `is_dismissed_status` (`incidents.py:98`) reconoce «desestimado» y «rechazado», y la vista de Incidencias los
  oculta. `JiraIssue` trae `status` y `status_category` (`new`/`indeterminate`/`done`).
- **Caché.** `JiraSnapshot` (`models.py:101`) guarda `final_jql`. El filtro `open` usa `OPEN_CLAUSE =
  "statusCategory != Done"` (`jql.py:24`) y comparte snapshot con `tickets_open` del resumen de Estadísticas.
- **Pantalla.** `incidents.html` dibuja `ticket_rows` (8 columnas, 9 con Prioridad). `div#incidents-refresh` refresca
  cada 60 s solo `#incident-results` con `hx-sync="closest .c-card-stack:drop"`; el filtro y la prioridad usan
  `replace`. La pestaña viaja como el radio `incidents-tab` dentro de `#incident-results`. Hay `textarea` en
  `forms.field(control="textarea")` y no hay ningún `<dialog>` ni CSS de modal. htmx es la 2.0.11.
- **Seguridad.** `HostOriginMiddleware` exige `Origin`/`Referer` propio en todo `POST`. En modo red no hay login
  (decisión del usuario).

## Decisiones de diseño (fijan el diseño para todas las etapas)

> **Decisiones del usuario tras el plan (2026-11-26) — prevalecen sobre lo que diga abajo:**
> - **Ticket que cambió con el pop up abierto:** cuando la petición viene de HTMX, la ruta responde **200 con una alerta visible dentro del pop up** (por ejemplo, «el ticket ya no está disponible» o «ya no está en En Deploy»), en lugar de `404`/`409` silenciosos; sin HTMX se mantienen los códigos (`404`/`409`). Aplica a la etapa 5 (rutas) y a la 6 (dónde se dibuja la alerta).
> - **Sin interruptor:** las acciones aparecen siempre que Jira esté configurado (no se agrega `JIRA_TICKET_ACTIONS`).
> - **Finalizar solo desde «En Deploy»** (no «Deploy» a secas).
> - **Resolución obligatoria en la pantalla de transición:** fuera de alcance; si Jira la pide, la app avisa y no escribe (se comprueba en la prueba manual).


1. **Tres operaciones nuevas en el cliente, todas con la clave validada por `ISSUE_KEY_PATTERN` antes de armar la URL
   (`ValueError`, sin petición):**
   - `get_transitions(issue_key) -> tuple[JiraTransition, ...]`: **lectura**, `GET
     /rest/api/3/issue/{clave}/transitions?expand=transitions.fields` (query fija en la constante de ruta).
     `JiraTransition` guarda `transition_id`, `to_name`, `to_category` y `required_fields` (nombres de los campos con
     `required: true` y sin `hasDefaultValue`). Una transición sin `id` válido (`TRANSITION_ID_PATTERN`, `[0-9]{1,10}`)
     o sin `to.name` se omite; `transitions` que no es lista → `JiraUnavailableError`. Usa el reintento normal.
   - `add_comment(issue_key, text) -> None`: `POST /rest/api/3/issue/{clave}/comment` con cuerpo ADF de texto plano:
     `{"body": {"type": "doc", "version": 1, "content": [párrafos]}}`, un `paragraph` por línea y, si la línea no
     está vacía, un único nodo `{"type": "text", "text": línea}` sin `marks`. Así el texto nunca se interpreta como
     marcado (ni wiki ni ADF). Sin `visibility` ni `notifyUsers`.
   - `transition_issue(issue_key, transition_id) -> None`: `POST /rest/api/3/issue/{clave}/transitions` con
     `{"transition": {"id": transition_id}}` y nada más (sin `fields`, sin `update`). `transition_id` se valida con
     `TRANSITION_ID_PATTERN`.
   - **Sin reintento en las dos escrituras nuevas** (`_request(..., retry=False)`): un comentario repetido queda
     duplicado y una transición repetida falla con un `400` engañoso. Ante red o `5xx` no se sabe si Jira aplicó el
     cambio, así que la app lo dice («revise el ticket antes de reintentar») en vez de repetir. `set_label` y las
     lecturas conservan su reintento.
2. **Texto de la observación** (`jira/comment_text.py`, funciones puras): `clean_comment_text(raw)` cambia `\r\n` y
   `\r` por `\n`, recorta espacios al inicio y al final y devuelve `""` si queda vacío. Rechaza con
   `InvalidCommentError(ValueError)` y su `reason` (`CommentProblem`: `too_long`, `control_character`) un texto de más de
   `MAX_COMMENT_LENGTH = 2000` caracteres (tras limpiar) o con caracteres de control (C0 salvo `\n` y `\t`, `DEL` y C1).
   `add_comment` exige un texto ya limpio y no vacío (si `clean_comment_text(text) != text` o está vacío →
   `ValueError`, sin petición). Por qué 2000: es una observación, no un informe; el `textarea` lleva `maxlength`.
3. **Reglas del negocio** (`jira/ticket_actions.py`, funciones puras, sin importar `incidents.py`):
   - `TicketAction` (`StrEnum`: `finish`, `dismiss`) y `TARGET_STATUS_NAMES`: `finish` → «Finalizado», `dismiss` →
     «Desestimado» (estados fijos de LLT; constantes, no variables de entorno).
   - `can_finish(status)`: el nombre, tras `strip()`/`casefold()`, está en `FINISHABLE_STATUS_NAMES = {"en deploy"}`.
     La constante `EN_DEPLOY_STATUS_NAME = "en deploy"` vive aquí y `team_summary.DEPLOY_STATUS_NAMES` la reutiliza
     (`R-10`), sin cambiar su contenido. No usamos todo `DEPLOY_STATUS_NAMES` porque incluye «deploy» y el usuario fijó
     «En Deploy» (ver ❓ 3).
   - `can_dismiss(status_category)`: la categoría no es `done` (`DONE_CATEGORY_KEY`). Una categoría vacía cuenta como
     abierta (si el flujo no lo permite, Jira no ofrece la transición). Los desestimados ya no se ven.
   - `find_transition(transitions, action)`: la primera transición (orden de Jira) cuyo `to_name` normalizado es el
     destino de la acción, o `None`.
   - `require_observation(action, cleaned)`: con `dismiss` y texto vacío → `InvalidCommentError(EMPTY)`.
   - `IncidentTicket` gana `can_finish` y `can_dismiss` (calculados en `_ticket`, nunca guardados: `PAYLOAD_VERSION`
     sigue en 7).
4. **Servicio** `IncidentService.close_ticket(issue_key, action, observation, jira_filter) -> TicketActionOutcome`,
   un solo método con el `StrEnum` cerrado (los dos caminos solo difieren en la precondición y el destino). Orden:
   1. Sin Jira o sin `JIRA_JQL` → `not_configured`, sin llamar a Jira.
   2. Pertenencia: la clave está en la vista de Incidencias del filtro (`hide_dismissed=True`). Extraemos
      `_find_in_view(issue_key, jira_filter)` y lo usan `set_priority` y `close_ticket` (`R-10`). Vista caída sin dato
      previo → `view_error`; clave ausente → `not_in_view`.
   3. Precondición en el servidor: `finish` exige `ticket.can_finish` y `dismiss` `ticket.can_dismiss`; si no →
      `not_allowed`. La UI no es la única barrera.
   4. Observación: `clean_comment_text` + `require_observation` (la ruta ya validó; aquí se fija el contrato:
      `InvalidCommentError` se propaga).
   5. `get_transitions` → `find_transition`. Sin transición al destino → `transition_unavailable`; con campos
      obligatorios → `needs_fields` con sus nombres. **En ambos casos no se escribe nada**: por eso se lee antes de
      comentar.
   6. Si hay observación, `add_comment`; si falla, se detiene sin transicionar (`failed_step=comment`).
   7. `transition_issue`; si falla tras comentar, el resultado lleva `comment_added=True` (`failed_step=transition`).
   8. Éxito → parche de la caché (decisión 5); si la base falla, `rollback` y `cache_updated=False`.
   `TicketActionOutcome` (dataclass congelada, en `incidents.py` junto a `PriorityOutcome`): `error_kind`
   (`TicketActionErrorKind`: `not_configured`, `not_in_view`, `view_error`, `not_allowed`, `transition_unavailable`,
   `needs_fields`, `auth`, `forbidden`, `not_found`, `rejected`, `unavailable`; `None` si salió bien; `ok` lo resume),
   `failed_step` (`ActionStep`: `transitions`, `comment`, `transition`, o `None`), `error_message` (solo detalles de Jira,
   solo con `rejected`), `required_fields`, `comment_added`, `target_status` (el `to_name` de Jira), `cache_updated` y
   `view_error_kind`/`view_error_message`. Los errores de Jira se clasifican con la misma tabla que la prioridad:
   extraemos un ayudante común (`jira_write_error_kind`) que usan `classify_priority_error` y el nuevo clasificador.
5. **Caché: se parchea, no se borra** (mismo motivo que la prioridad: la búsqueda de Jira tarda en reflejar cambios,
   borrar perdería el respaldo de dato viejo y no cuesta búsquedas). En cada snapshot exitoso de `PAYLOAD_VERSION`
   que trae la clave:
   - si la categoría destino es `done` y `OPEN_CLAUSE` está en `snapshot.final_jql`, **se quita el issue** (Jira ya no
     lo devolvería en esa búsqueda);
   - si no, se cambian `status` por `target_status` y `status_category` por la categoría destino.
   Sin tocar `fetched_at`, `truncated` ni otros issues; snapshots fallidos o de otra versión intactos. Efecto:
   - Incidencias: con `open` el ticket desaparece; con `current_month`/`current_year` un finalizado queda con estado
     «Finalizado» y sin botones, y un desestimado desaparece (`hide_dismissed`).
   - Estadísticas: «Tickets pendientes» baja al instante (comparte el snapshot de `open`). «Tickets resueltos» y
     «Tickets desestimados» suben cuando vence la caché de resueltos (no inventamos `resolutiondate`). Historias no cambia.
   - El último comentario de la fila no se parchea: se ve al vencer la caché.
6. **Rutas** `POST /incidents/{clave}/finish` y `POST /incidents/{clave}/dismiss` (dos rutas fijas, no
   `/{action}`, para no chocar con `/priority` ni cambiar su `405` por `GET`). Campos: `observation`, `filter` e
   `incidents-tab`. Orden y códigos (como la prioridad):
   - Sin Jira → `404`, sin llamar a Jira.
   - Clave fuera de `ISSUE_KEY_PATTERN`, filtro fuera de `INCIDENT_FILTERS` u observación inválida (vacía al desestimar,
     larga, con control) → `400`, sin llamar a Jira.
   - `not_in_view` → `404`; `not_allowed` → `409` (ver ❓ 2).
   - `view_error` → `200` con la página y el error, sin escribir.
   - Cualquier fallo de Jira → `200` con `forms.alert("danger")`: el texto dice el paso y si quedó el comentario.
   - Éxito con HTMX → `200`, página con `forms.alert("success")` y el pop up cerrado; sin HTMX → `303` a
     `/incidents?filter=…&incidents-tab=…` (pestaña solo si es clave de la vista). `cache_updated` falso → página con
     éxito y aviso, siempre.
7. **Pop up sin JavaScript propio.** `GET /incidents/{clave}/finish` y `GET /incidents/{clave}/dismiss` (lectura,
   mismas validaciones: 404 sin Jira, 400, 404 fuera de la vista, 409 sin la precondición) devuelven la página completa
   de Incidencias con el pop up abierto en `div#incident-dialog`, que vive **dentro de `.c-card-stack` y fuera de
   `#incident-results`**: el refresco cada minuto solo reemplaza `#incident-results`, así que no cierra ni borra el pop up
   mientras se escribe.
   - En la fila, cada acción es un enlace `<a class="c-btn c-btn--success-soft|danger-soft c-btn--sm">` con `href` a esa
     URL (sin JS navega y la página llega con el pop up abierto) y `hx-get` igual, `hx-target`/`hx-select="#incident-dialog"`,
     `hx-swap="outerHTML"`, `hx-push-url="false"` y `hx-include="#incident-results input[name='incidents-tab']:checked"`.
   - El pop up es un `<dialog open class="c-dialog" aria-labelledby="incident-dialog-heading">` (no modal: sin
     `aria-modal`, porque abrirlo modal exige `showModal()` en JS) con `h2`, clave y resumen del ticket, el `textarea`
     `observation` (`forms.field`, `maxlength` 2000, `autofocus`, `required` solo al desestimar) y el aviso «se agregará
     como comentario en Jira a nombre de la cuenta configurada».
   - El formulario: `method="post"`, `action`/`hx-post` a la ruta, `hx-target`/`hx-select="#incident-results"`,
     `hx-select-oob="#incident-dialog"` (la respuesta trae `#incident-dialog` vacío y el pop up se cierra),
     `hx-swap="outerHTML"`, `hx-push-url="false"`, `hx-include` del radio marcado y `hx-sync="closest .c-card-stack:replace"`
     (cancela un refresco en vuelo; el refresco, con `drop`, se descarta mientras se envía). Campo oculto `filter`.
   - **Cancelar** es un botón `type="submit" form="incident-dialog-cancel"` que envía un `<form method="dialog"
     id="incident-dialog-cancel">` vacío y sin `hx-*`: el navegador cierra el `<dialog>` sin JS y htmx no lo intercepta.
   - CSS nuevo en `styles/app.css` (bloque «Incidents: action dialog», solo `var(--c-*)` y `rem`): `.c-dialog` fijo y
     centrado, `z-index` sobre el menú (10), `surface`, `border`, `--c-shadow` y ancho máximo. Sin fondo oscurecido (no
     hay token para eso y la página detrás sigue usable). Sin íconos nuevos.
   - Tras cualquier respuesta del `POST` el pop up se cierra; si falló, la alerta dice si se escribió algo.
8. **Botones en la grilla.** Columna **Acciones** al final (tras Comentario), solo con Jira (`actions_enabled`),
   encabezado y celda con `c-cell-center`. «Finalizar» solo si `ticket.can_finish`; «Desestimar» si
   `ticket.can_dismiss`; si no hay ninguna, `EMPTY_CELL_TEXT`. «Finalizar» no se muestra deshabilitado: con muchas
   filas sería ruido y la regla ya se explica en el README. Cada enlace lleva `aria-label` con la clave («Finalizar
   OPS-1»). Historias no cambia.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: la etapa 2 es crítica y no puede compartir tanda; juntarlas haría crecer la crítica. |
| 2 | 2 | Va sola: crítica (nuevas escrituras en Jira, `T-11`). |
| 3 | 3 | Va sola: crítica (regla que autoriza la escritura, `T-11`). |
| 4 | 4 | Va sola: crítica (orden de escrituras, fallos parciales y caché, `T-11`). |
| 5 | 5 | Va sola: crítica (rutas que escriben y protección `Origin`, `T-11`). |
| 6 | 6 | Va sola: trae la prueba manual del usuario con Jira real. |

## Etapas

### Etapa 1 — Cliente: leer las transiciones de un ticket
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `JiraClient.get_transitions` y el modelo `JiraTransition` (decisión 1). Es una
lectura: no rompe la regla de escrituras. El doble `FakeJira` aprende a responder solo esa ruta y método.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — `ISSUE_TRANSITIONS_PATH`, `TRANSITIONS_QUERY` (`expand=transitions.fields`),
  `TRANSITION_ID_PATTERN`, `JiraTransition`, `_parse_transition`, `get_transitions`.
- `tests/jira_fakes.py` — `FakeJira` acepta `GET /rest/api/3/issue/<clave>/transitions` con esa query exacta, guarda
  `transition_list_requests` y responde `transitions_status`/`transitions_body` configurables. Todo lo demás sigue fallando.
- `tests/unit/test_jira_client.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Jira»: la lista de métodos de `JiraClient` suma `get_transitions` (lectura, campos obligatorios sin
  valor por defecto, transiciones inválidas omitidas).
- `README.md` — sin cambios de documentación — no hay comportamiento visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias con `httpx.MockTransport` (lista blanca de método y ruta) y `sleep` inyectado.
- Crítica: no (lectura).
- Casos de prueba (se escriben primero), una aserción por valor fijado:
  - `get_transitions("OPS-1")` → una petición `GET`, ruta `/rest/api/3/issue/OPS-1/transitions`, query exacta
    `expand=transitions.fields`, sin cuerpo.
  - Respuesta con dos transiciones → `transition_id`, `to_name` y `to_category` de cada una, en el orden de Jira.
  - Campo `resolution` con `required: true` y `hasDefaultValue: false` → `required_fields == ("Resolución",)` (el `name`);
    con `hasDefaultValue: true` → `()`; con `required: false` → `()`; sin `fields` → `()`.
  - Transición sin `id`, con `id` no numérico (`"31a"`), sin `to` o con `to.name` vacío → se omite.
  - `transitions` que no es lista o cuerpo que no es JSON → `JiraUnavailableError` con `JIRA_MALFORMED_REASON`.
  - Lista vacía → `()`.
  - Clave inválida (`"ops-1"`, `"OPS-1/../x"`, `"OPS-1?x=1"`, `""`) → `ValueError` con `INVALID_ISSUE_KEY_MESSAGE` y cero
    peticiones (un caso por clave).
  - `503` y luego `200` → éxito con dos peticiones (lectura: reintenta). `404` → `JiraNotFoundError`; `401` → `JiraAuthError`.
  - `FakeJira` rechaza `GET` de transiciones sin la query y un `DELETE` a esa ruta (la prueba falla).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`.

**Lista para aprobar cuando:**
- `get_transitions` hace un único `GET` a la ruta fija con `expand=transitions.fields` y devuelve las transiciones
  válidas con sus campos obligatorios sin valor por defecto.
- Una clave inválida no genera peticiones.
- `JiraClient` sigue teniendo una sola escritura (`set_label`).
- Documentación al día: `AGENTS.md` («Jira») describe `get_transitions`; `README.md` sin cambios de documentación — no hay
  comportamiento visible.

### Etapa 2 — Cliente: comentar y transicionar, sin reintento
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** agregamos `add_comment` y `transition_issue` (decisión 1), el texto de la observación
(decisión 2) y el parámetro `retry` de `_request`. Actualizamos la regla de escrituras en `AGENTS.md` y la arquitectura.

**Archivos que se tocan:**
- `src/radar_equipo/jira/comment_text.py` (nuevo) — `MAX_COMMENT_LENGTH`, `CommentProblem`, `InvalidCommentError`,
  `clean_comment_text`, `plain_text_adf`.
- `src/radar_equipo/jira/client.py` — `ISSUE_COMMENT_PATH`, `_request(..., retry: bool = True)`, `add_comment`,
  `transition_issue`; docstring de la clase: «reads, plus three bounded writes».
- `src/radar_equipo/messages.py` — `INVALID_TRANSITION_ID_MESSAGE`, `INVALID_COMMENT_MESSAGE`,
  `COMMENT_TOO_LONG_MESSAGE`, `COMMENT_CONTROL_CHARACTER_MESSAGE` (inglés, sin datos).
- `tests/jira_fakes.py` — lista blanca suma `POST …/transitions` (`transition_requests`) y `POST …/comment`
  (`comment_requests`), con estado y cuerpo configurables.
- `tests/unit/test_comment_text.py` (nuevo), `tests/unit/test_jira_client.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Jira»: la viñeta «solo lectura salvo `set_label`… no se agregan otras escrituras» pasa a «tres
  escrituras acotadas: `set_label`, `add_comment` y `transition_issue` (decisión del usuario, 2026-11-26, para
  finalizar y desestimar desde Incidencias); no se agregan otras», con rutas, cuerpos exactos, validaciones, ADF de
  texto plano y por qué las dos nuevas no reintentan.
- `docs/architecture/radar-equipo.md` — líneas 19, 40, 53, 66, 102, 163, 202 y riesgo de la 313: «una escritura
  acotada» pasa a «escrituras acotadas (etiqueta, comentario y transición)»; nota fechada 2026-11-26 junto a la de la
  línea 165 con el motivo; el riesgo del token nombra los tres endpoints y los permisos («Editar», «Agregar comentarios»,
  «Transicionar issues»).
- `README.md` — sin cambios de documentación — aún no hay comportamiento visible (llega en la etapa 6).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias con `httpx.MockTransport` y `sleep` inyectado; mutación.
- Crítica: **sí** (escritura en Jira). Mutación ≥ 70 % sobre `comment_text.py` y las funciones tocadas de `client.py`
  (`_request`, `add_comment`, `transition_issue`), solo con `tests/unit/test_comment_text.py` y
  `tests/unit/test_jira_client.py`.
- Casos de prueba (se escriben primero), una aserción por valor fijado:
  - `clean_comment_text("  hola  ")` → `"hola"`; `"a\r\nb\rc"` → `"a\nb\nc"`; `"   "` → `""`; con `\t` interno → se conserva.
  - 2000 caracteres → aceptado; 2001 → `InvalidCommentError` con `reason == too_long`; 2001 con espacios al borde que
    quedan en 2000 → aceptado (se cuenta tras limpiar).
  - `"a\x00b"`, `"a\x1bb"`, `"a\x7fb"`, `"a\x85b"` → `control_character` (un caso por carácter).
  - `plain_text_adf("uno\n\ndos")` → exactamente `{"type": "doc", "version": 1, "content": [{"type": "paragraph",
    "content": [{"type": "text", "text": "uno"}]}, {"type": "paragraph", "content": []}, {"type": "paragraph",
    "content": [{"type": "text", "text": "dos"}]}]}`; `"*negrita* {code} <b>"` → un solo nodo `text` con ese texto literal y
    sin `marks`.
  - `add_comment("OPS-1", "Listo")` → una petición `POST`, ruta `/rest/api/3/issue/OPS-1/comment`, sin query, cuerpo
    exacto `{"body": plain_text_adf("Listo")}`, `Authorization` Basic; `201` → `None`.
  - `add_comment` con `""`, `" x"` (sin limpiar) o 2001 caracteres → `ValueError` y cero peticiones.
  - `transition_issue("OPS-1", "31")` → una petición `POST`, ruta `/rest/api/3/issue/OPS-1/transitions`, cuerpo exacto
    `{"transition": {"id": "31"}}`; `204` → `None`.
  - `transition_issue` con id `""`, `"31a"`, `"1/../2"`, 11 dígitos → `ValueError` con `INVALID_TRANSITION_ID_MESSAGE` y
    cero peticiones. Clave inválida en ambas → `ValueError` y cero peticiones.
  - Sin reintento: `503` en `add_comment` → `JiraUnavailableError`, **una** petición y cero `sleep`; red → igual; `429` →
    igual. Lo mismo en `transition_issue`.
  - `set_label` y `search_issues` siguen reintentando una vez ante `503` (regresión del parámetro `retry`).
  - `403` → `JiraForbiddenError`; `404` → `JiraNotFoundError`; `400` con `errorMessages` → `JiraQueryError` con los
    detalles; `401` → `JiraAuthError`. Ningún `str(error)` contiene el token ni el texto del comentario.
  - `FakeJira` rechaza `PUT …/comment`, `GET …/comment` y `POST /rest/api/3/issue/OPS-1` (la prueba falla).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1.
- Mutación en una copia del scratchpad (`PY-07`): `git archive HEAD | tar -x -C <scratchpad>/mut`, y en esa carpeta
  `uvx --from 'mutmut<3' mutmut run --paths-to-mutate src/radar_equipo/jira/comment_text.py,src/radar_equipo/jira/client.py
  --runner "env PYTHONPATH=src /Users/kuroro/dev/vision-legacy/.venv/bin/python -m pytest -x -q tests/unit/test_comment_text.py
  tests/unit/test_jira_client.py"` (`PYTHONPATH=src` para que importe la copia y no el paquete instalado del repo). Sin
  `*.bak`, `.mutmut-cache` ni cambios en el árbol al terminar.

**Lista para aprobar cuando:**
- `JiraClient` tiene exactamente tres escrituras (`set_label`, `add_comment`, `transition_issue`) con rutas y cuerpos fijos.
- Clave, id de transición y texto se validan antes de cualquier petición.
- Las dos escrituras nuevas hacen una sola petición ante red, `429` o `5xx`; lo existente sigue reintentando.
- El ADF lleva el texto literal, sin marcas.
- Mutación ≥ 70 % en lo tocado.
- Documentación al día: `AGENTS.md` («Jira») y `docs/architecture/radar-equipo.md` describen las tres escrituras con fecha
  y motivo; `README.md` sin cambios de documentación — aún no hay comportamiento visible.

### Etapa 3 — Reglas: qué ticket se puede finalizar o desestimar
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** creamos `jira/ticket_actions.py` (decisión 3) y agregamos `can_finish`/`can_dismiss` a
`IncidentTicket`. Solo lectura: todavía no hay botones.

**Archivos que se tocan:**
- `src/radar_equipo/jira/ticket_actions.py` (nuevo) — `TicketAction`, `TARGET_STATUS_NAMES`, `EN_DEPLOY_STATUS_NAME`,
  `FINISHABLE_STATUS_NAMES`, `can_finish`, `can_dismiss`, `find_transition`, `require_observation`.
- `src/radar_equipo/jira/incidents.py` — `IncidentTicket.can_finish`/`can_dismiss`, calculados en `_ticket`.
- `src/radar_equipo/jira/team_summary.py` — `DEPLOY_STATUS_NAMES` usa `EN_DEPLOY_STATUS_NAME` (mismo contenido).
- `tests/unit/test_ticket_actions.py` (nuevo), `tests/integration/test_incidents.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Dominio»: las reglas (`can_finish` solo con «En Deploy» normalizado, `can_dismiss` con categoría distinta
  de `done`, destinos fijos «Finalizado»/«Desestimado», `find_transition` por `to.name`, observación obligatoria al
  desestimar) y los dos campos de `IncidentTicket` (no se guardan; `PAYLOAD_VERSION` sigue en 7).
- `README.md` — sin cambios de documentación — no hay comportamiento visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias; integración con SQLite temporal (servicio arma los campos); mutación.
- Crítica: **sí** (la regla autoriza una escritura en Jira). Mutación ≥ 70 % sobre `ticket_actions.py`, con
  `tests/unit/test_ticket_actions.py`.
- Casos de prueba (se escriben primero):
  - `can_finish("En Deploy")`, `" en deploy "`, `"EN DEPLOY"` → `True`; `"Deploy"`, `"En Deploy QA"`, `"En QA"`, `""` → `False`.
  - `can_dismiss("new")`, `"indeterminate"`, `""` → `True`; `"done"` → `False`.
  - `find_transition` con destinos «En curso» y « finalizado » → para `finish` devuelve la segunda; para `dismiss` →
    `None`; con dos transiciones a «Desestimado» → la primera; lista vacía → `None`.
  - `require_observation(dismiss, "")` → `InvalidCommentError` con `reason == empty`; `(dismiss, "x")` → `"x"`;
    `(finish, "")` → `""`.
  - `TARGET_STATUS_NAMES[finish] == "Finalizado"` y `[dismiss] == "Desestimado"` (una aserción cada una).
  - Servicio: ticket en «En Deploy»/`indeterminate` → `can_finish is True`, `can_dismiss is True`; en «En curso» →
    `can_finish is False`; en «Finalizado»/`done` (filtro `current_month`) → ambos `False`; en la pestaña `outside` →
    también calculado.
  - `team_summary`: las pruebas existentes de pendientes en deploy siguen verdes (caracterización).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1; mutación como en la etapa 2 con `--paths-to-mutate src/radar_equipo/jira/ticket_actions.py` y
  el runner `tests/unit/test_ticket_actions.py`.

**Lista para aprobar cuando:**
- Solo un estado «En Deploy» (normalizado) permite finalizar y solo una categoría distinta de `done` permite desestimar.
- `find_transition` elige por el estado destino, nunca por el nombre de la transición.
- `IncidentTicket` trae los dos campos y `PAYLOAD_VERSION` no cambia.
- Mutación ≥ 70 %.
- Documentación al día: `AGENTS.md` («Dominio») describe las reglas; `README.md` sin cambios de documentación — no hay
  comportamiento visible.

### Etapa 4 — Servicio: comentar, transicionar y parchear la caché
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapas 1, 2 y 3.

**Qué vamos a hacer:** agregamos `IncidentService.close_ticket` con el orden y los fallos parciales de la decisión 4 y
el parche de la decisión 5. Extraemos `_find_in_view` y el clasificador común de errores de escritura, sin cambiar el
comportamiento de `set_priority`.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — `TicketActionErrorKind`, `ActionStep`, `TicketActionOutcome`,
  `jira_write_error_kind` (lo usan `classify_priority_error` y `classify_action_error`), `_find_in_view`, `close_ticket`,
  `_patch_closed_ticket`.
- `tests/integration/test_ticket_actions_service.py` (nuevo); `tests/integration/test_priority.py` solo si hace falta
  (sus pruebas deben pasar sin cambios).

**Documentación (R-09):**
- `AGENTS.md` — «Dominio»: `close_ticket` (orden, lectura de transiciones antes de escribir, fallos parciales,
  `TicketActionOutcome`), el parche (quitar de los snapshots con `OPEN_CLAUSE` si el destino es `done`; si no, cambiar
  estado y categoría) y cómo se refleja en Incidencias y Estadísticas.
- `README.md` — sin cambios de documentación — aún no hay botón.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con SQLite temporal (`tmp_path`) y `FakeJira`; mutación.
- Crítica: **sí**. Mutación ≥ 70 % sobre `close_ticket`, `_patch_closed_ticket`, `_find_in_view` y
  `classify_action_error`, con estas pruebas y `tests/integration/test_priority.py`.
- Casos de prueba (se escriben primero), un caso por estado degradado:
  - Feliz `finish` con observación: ticket «En Deploy» en snapshot `open`; transiciones con destino «Finalizado»/`done` id
    `31` → peticiones en orden exacto: `GET` transiciones, `POST` comentario, `POST` transición con id `31`; resultado
    `ok`, `comment_added is True`, `target_status == "Finalizado"`.
  - `finish` sin observación → sin `POST` de comentario; `comment_added is False`.
  - `dismiss` con observación → comentario y transición a «Desestimado».
  - Caché tras `finish` (`done`): `get_incidents(OPEN)` sin búsquedas nuevas ya no trae la clave; snapshot
    `current_month` con la clave → `status == "Finalizado"`, `status_category == "done"` y mismo `fetched_at`; snapshot sin
    la clave → `issues_json` idéntico byte a byte; snapshot fallido y de versión 6 → intactos.
  - Caché tras `dismiss` con destino de categoría `indeterminate` → en `open` se cambia el estado (no se quita) y la vista
    lo oculta por `hide_dismissed`.
  - `get_summary_issues` tras `finish`: `tickets_open` ya no tiene la clave sin buscar.
  - `not_configured` sin Jira y sin `JIRA_JQL`: cero peticiones (un caso cada uno).
  - `not_in_view`: clave de otro proyecto y ticket desestimado → cero escrituras (un caso cada uno).
  - `view_error`: Jira caído sin snapshot → cero escrituras, `view_error_kind` fijado.
  - `not_allowed`: `finish` en «En curso» y `dismiss` en `done` (`current_month`) → cero peticiones de transiciones.
  - `transition_unavailable`: transiciones sin destino «Finalizado» → solo el `GET`, cero escrituras.
  - `needs_fields`: destino con `resolution` obligatoria → `required_fields == ("Resolución",)`, cero escrituras.
  - Fallo al leer transiciones (`404`, `401`, red) → `failed_step == transitions`, cero escrituras (un caso cada uno).
  - Fallo del comentario: `403` → `forbidden`; `400` → `rejected` con detalles; `503` → `unavailable` con **una** petición;
    en todos `failed_step == comment`, `comment_added is False` y **cero** `POST` de transición (un caso cada uno).
  - Fallo de la transición tras comentar: `400` → `rejected`, `comment_added is True`, `failed_step == transition`; `503` →
    `unavailable`, una petición de transición (un caso cada uno).
  - En todo fallo, la caché queda igual (bytes de `issues_json` y `fetched_at`).
  - Base que falla al parchear tras el éxito → `ok`, `cache_updated is False` y `rollback` (la sesión sigue usable).
  - Observación inválida (`dismiss` vacía, 2001 caracteres) → `InvalidCommentError` y cero peticiones (contrato).
  - `set_priority`: sus pruebas siguen verdes tras extraer `_find_in_view` y `jira_write_error_kind`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1; mutación como en la etapa 2 con `--paths-to-mutate src/radar_equipo/jira/incidents.py` y el runner
  `tests/integration/test_ticket_actions_service.py tests/integration/test_priority.py` (integración con SQLite temporal:
  es la única forma de probar la caché; el runner se limita a esos dos archivos para que sea rápido).

**Lista para aprobar cuando:**
- El orden es transiciones → comentario (si hay) → transición, y nada se escribe si la transición no existe o pide campos.
- Si el comentario falla no hay transición; si la transición falla tras comentar, el resultado lo dice (`comment_added`).
- Las escrituras nuevas no se repiten ante red o `5xx`.
- Tras el éxito, la caché refleja el estado sin búsquedas ni cambio de `fetched_at`; un fallo no la toca.
- `set_priority` no cambia de comportamiento.
- Mutación ≥ 70 %.
- Documentación al día: `AGENTS.md` («Dominio») describe `close_ticket` y el parche; `README.md` sin cambios de
  documentación — aún no hay botón.

### Etapa 5 — Rutas `POST` de finalizar y desestimar
**Estado:** ✅ Aprobada
**Tanda:** 5
**Depende de:** etapa 4.

**Qué vamos a hacer:** agregamos `POST /incidents/{clave}/finish` y `POST /incidents/{clave}/dismiss` (decisión 6),
con los textos en español de cada resultado. Todavía sin botones ni pop up.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `FINISH_PATH`, `DISMISS_PATH`, `action_path(issue_key, action)`,
  `_actions_enabled(settings)`, validación (`_validated_action_request`, reutiliza la de clave y filtro de la prioridad:
  `R-10`), un manejador común `_close_ticket_response` y las dos rutas, `303` sin HTMX, página con alerta con HTMX.
- `src/radar_equipo/jira/connection.py` — `action_error_text(outcome, action)`: texto por tipo de error y paso, con la
  frase «El comentario se agregó, pero…» cuando `comment_added`, y «No se hizo ningún cambio en Jira.» cuando nada se
  escribió.
- `src/radar_equipo/web/ui_messages.py` — `TICKET_FINISHED_TEXT`, `TICKET_DISMISSED_TEXT`, `ACTION_*` (no disponible, no
  está en la vista, no permitido para cada acción, transición inexistente, campos obligatorios, sin permiso, no existe,
  rechazado, sin respuesta con «revise el ticket antes de reintentar», caché vieja), `INVALID_OBSERVATION_*`
  (vacía, larga, caracteres no permitidos).
- `tests/web/test_incidents_actions_web.py` (nuevo), `tests/web/test_security_middleware.py`,
  `tests/unit/test_action_error_text.py` (nuevo).

**Documentación (R-09):**
- `AGENTS.md` — «Seguridad»: las dos rutas escriben en Jira (comentario y estado, a nombre del token), detrás de
  `HostOriginMiddleware`, con clave validada, pertenencia a la vista y precondición en el servidor; en modo red cualquiera
  puede finalizar o desestimar tickets de la vista. «Interfaz»: párrafo de las rutas (orden de validación, códigos,
  `303`, alertas, `cache_updated`).
- `README.md` — sin cambios de documentación — aún no hay botón (llega en la etapa 6).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`), unitarias del texto de error; mutación.
- Crítica: **sí** (autoriza qué ticket se escribe y protege con `Origin`). Mutación ≥ 70 % sobre las funciones nuevas de
  `routes_incidents.py` y `action_error_text`, con `tests/web/test_incidents_actions_web.py` y
  `tests/unit/test_action_error_text.py`.
- Casos de prueba (se escriben primero), un caso por estado degradado:
  - Feliz `finish` con HTMX (`observation=Desplegado`, `filter=open`, `incidents-tab=unassigned`, `HX-Request`, `Origin`
    propio) → `200`; `#incident-results` con `c-alert--success` y el texto exacto `TICKET_FINISHED_TEXT` con la clave; la
    fila ya no está; la pestaña `unassigned` marcada; la página trae `div#incident-dialog` vacío.
  - Feliz sin HTMX → `303` con `Location` exacto `/incidents?filter=open&incidents-tab=unassigned`; pestaña desconocida →
    `Location` sin `incidents-tab`.
  - Feliz `dismiss` → texto `TICKET_DISMISSED_TEXT`.
  - Sin Jira → `404`, cero peticiones (las dos rutas).
  - Clave inválida (`ops-1`, `OPS-1%2F..`) → `400`; `filter=week` → `400`; `dismiss` sin observación o solo espacios →
    `400`; observación de 2001 caracteres → `400`; con `\x00` → `400`; todas sin peticiones a Jira (un caso cada una).
  - `finish` sin observación → `303`, sin `POST` de comentario.
  - Clave válida fuera de la vista y ticket desestimado → `404`, cero escrituras.
  - `finish` de un ticket «En curso» → `409`, cero escrituras.
  - Jira caído sin snapshot → `200` con el error de Jira, cero escrituras.
  - `transition_unavailable` y `needs_fields` → `200` con `c-alert--danger`, el texto exacto (el segundo con «Resolución») y
    «No se hizo ningún cambio en Jira.».
  - Comentario `403` → texto exacto de permiso para comentar; transición `400` tras comentar → texto con «El comentario se
    agregó, pero» y el detalle de Jira; transición `503` → texto con «revise el ticket antes de reintentar». La página nunca
    contiene el token.
  - Base que falla al parchear → `200` con éxito y `c-alert--warning` también con HTMX y sin HTMX.
  - `Origin` ajeno → `403` sin peticiones a Jira; sin `Origin` ni `Referer` → `403` (las dos rutas).
  - `POST /incidents/OPS-1/priority` sigue igual (regresión) y `GET /incidents/OPS-1/priority` sigue en `405`.
  - `action_error_text`: un caso por `TicketActionErrorKind` y paso, con el texto exacto.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1; mutación como en la etapa 2 con `--paths-to-mutate
  src/radar_equipo/web/routes_incidents.py,src/radar_equipo/jira/connection.py` y el runner de los dos archivos de la etapa.

**Lista para aprobar cuando:**
- Las rutas escriben en Jira solo con Jira configurado, clave, filtro y observación válidos, ticket en la vista y
  precondición cumplida; cada degradado responde el código y el texto fijados, sin escribir.
- `Origin` ajeno → `403` sin escribir.
- Con HTMX la grilla se actualiza conservando filtro y pestaña y `#incident-dialog` viene vacío; sin HTMX, `303`.
- Los fallos se ven en español, dicen si quedó el comentario y nunca muestran el token ni el cuerpo crudo.
- Mutación ≥ 70 %.
- Documentación al día: `AGENTS.md` («Seguridad» e «Interfaz») describe las rutas y el riesgo del modo red; `README.md` sin
  cambios de documentación — aún no hay botón.

### Etapa 6 — Botones en la grilla y pop up de confirmación
**Estado:** ✅ Aprobada (prueba manual pendiente del usuario)
**Tanda:** 6
**Depende de:** etapa 5.

**Qué vamos a hacer:** agregamos la columna Acciones (decisión 8), las rutas `GET` del pop up y el `<dialog>`
(decisión 7), con su CSS. Cerramos con la prueba manual del usuario.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `GET` de `FINISH_PATH` y `DISMISS_PATH` (mismas validaciones que el
  `POST`, sin escribir), contexto `actions_enabled`, `action_path` y `dialog` (acción, ticket, filtro).
- `src/radar_equipo/web/templates/incidents.html` — columna Acciones, `div#incident-dialog` dentro de `.c-card-stack` y
  fuera de `#incident-results`, macro del pop up con el formulario y Cancelar.
- `src/radar_equipo/web/ui_messages.py` — `ACTIONS_HEADING`, `FINISH_BUTTON`, `DISMISS_BUTTON`, `FINISH_BUTTON_LABEL`/
  `DISMISS_BUTTON_LABEL` (con la clave), títulos del pop up, `OBSERVATION_OPTIONAL_LABEL`, `OBSERVATION_REQUIRED_LABEL`,
  `OBSERVATION_HINT`, `CONFIRM_FINISH_BUTTON`, `CONFIRM_DISMISS_BUTTON`, `CANCEL_BUTTON`.
- `src/radar_equipo/web/styles/app.css` — bloque «Incidents: action dialog» (`.c-dialog` y su fila de acciones).
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_incidents_actions_web.py`, `tests/web/test_app_css.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Interfaz»: columna Acciones, enlaces con `hx-get`, `div#incident-dialog` fuera de `#incident-results`, el
  `<dialog open>` no modal, Cancelar con `method="dialog"`, `hx-select-oob`, convivencia con el refresco y la pestaña, y la
  prueba manual pendiente del usuario.
- `README.md` — **Incidencias Jira**: «Finalizar o desestimar un ticket» (cuándo aparece cada botón, observación opcional u
  obligatoria, que se agrega como comentario a nombre de la cuenta del token antes de cambiar el estado, permisos
  necesarios, qué pasa si falla a medias, cómo se refleja en Estadísticas). **Docker en la red local**: cualquiera en la red
  puede finalizar o desestimar tickets y comentar a nombre del token.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML con `tests/html_tree.py`), funcionales de API para los `GET`.
- Crítica: no (los `GET` no escriben; la autorización de la escritura quedó en la etapa 5).
- Casos de prueba (se escriben primero), una aserción por atributo fijado:
  - Fila «En Deploy»: celda Acciones con dos enlaces; «Finalizar» con `class` `c-btn c-btn--success-soft c-btn--sm`,
    `href` exacto `/incidents/OPS-1/finish?filter=open`, `hx-get` igual, `hx-target` y `hx-select` `#incident-dialog`,
    `hx-swap="outerHTML"`, `hx-push-url="false"`, `hx-include` del radio marcado y `aria-label` «Finalizar OPS-1»;
    «Desestimar» igual con `c-btn--danger-soft` y `/dismiss`.
  - Fila «En curso» → solo «Desestimar». Fila «Finalizado» (`current_month`) → `EMPTY_CELL_TEXT`.
  - Encabezado «Acciones» es el último `th`, con `c-cell-center`; con Prioridad la tabla tiene 10 columnas y sin ella 9.
  - `/history` no tiene la columna ni enlaces de acción.
  - `GET /incidents/OPS-1/finish?filter=open&incidents-tab=unassigned` → `200`; `div#incident-dialog` contiene
    `dialog[open].c-dialog` con `aria-labelledby` apuntando a su `h2`, sin `aria-modal`; formulario con `method="post"`,
    `action` y `hx-post` `/incidents/OPS-1/finish`, `hx-target`/`hx-select="#incident-results"`,
    `hx-select-oob="#incident-dialog"`, `hx-swap="outerHTML"`, `hx-push-url="false"`, `hx-include` del radio y
    `hx-sync="closest .c-card-stack:replace"`; campo oculto `filter=open`; `textarea[name=observation]` con
    `maxlength="2000"` y `autofocus`, **sin** `required`; botón Cancelar con `form="incident-dialog-cancel"` y
    `form#incident-dialog-cancel[method=dialog]` sin atributos `hx-*`. La pestaña `unassigned` sigue marcada.
  - `GET …/dismiss` → el `textarea` lleva `required` y el botón de confirmar es `c-btn--danger`.
  - `div#incident-dialog` está dentro de `.c-card-stack` y fuera de `#incident-results`; en `GET /incidents` existe y está
    vacío.
  - `GET` degradados: sin Jira `404`; clave inválida `400`; fuera de la vista `404`; `finish` en «En curso» `409`; Jira caído
    sin snapshot `200` con error y sin `dialog`. Ningún `GET` hace escrituras en Jira.
  - `div#incidents-refresh` sigue con sus atributos (regresión del refresco).
  - `test_app_css.py`: `.c-dialog` existe en el compilado, usa solo `var(--c-*)` y `rem`, `position: fixed` y `z-index`
    mayor que el del menú.
  - `test_template_classes.py` y `test_build_css.py` en verde.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1; `uv run python tools/build_css.py` sin diferencias tras compilar.
- **Prueba manual del usuario** (`uv run radar-equipo`, Jira real con tickets de prueba de LLT, `JIRA_CACHE_TTL_MIN` corto):
  1. Abrir `/incidents`, elegir la pestaña de una persona. Un ticket en «En Deploy» muestra «Finalizar» y «Desestimar»;
     uno en otro estado abierto, solo «Desestimar».
  2. Pulsar «Finalizar»: se abre el pop up con el cursor en la observación. Esperar más de un minuto escribiendo: el refresco
     no lo cierra ni borra el texto.
  3. «Cancelar» lo cierra sin cambios en Jira.
  4. Finalizar con observación: aviso de éxito, el ticket sale de la tabla (filtro «Abiertos»), la pestaña no cambia. En
     Jira: un comentario con el texto literal (probar `*negrita*` y un salto de línea) a nombre del token y el estado
     «Finalizado».
  5. Finalizar sin observación: no aparece comentario nuevo en Jira.
  6. Desestimar sin observación: el navegador no deja enviar. Con observación: comentario y estado «Desestimado».
  7. Si la transición pide «Resolución»: aparece el aviso de campos obligatorios y Jira no tiene comentario nuevo.
  8. Abrir `/stats`: «Tickets pendientes» ya bajó; resueltos y desestimados suben al vencer la caché.
  9. Con JavaScript desactivado: «Finalizar» abre la página con el pop up; confirmar vuelve a `/incidents` con el filtro.
  10. Tema oscuro: el pop up se lee bien.

**Lista para aprobar cuando:**
- La columna Acciones muestra «Finalizar» solo en «En Deploy» y «Desestimar» solo en tickets no finalizados; sin Jira no hay
  tabla ni botones; Historias no cambia.
- El pop up abre con HTMX y sin JS, se cancela sin JS propio, sobrevive al refresco y conserva filtro y pestaña al confirmar.
- `static/app.css` recompilado, con su prueba de sello en verde y solo tokens.
- Prueba manual del usuario hecha.
- Documentación al día: `AGENTS.md` («Interfaz») y `README.md` (Incidencias Jira y Docker en la red local) describen los
  botones, el pop up, el comentario y el riesgo del modo red.

## Riesgos y cosas a vigilar

- **Se amplían las escrituras en Jira** → tres operaciones con rutas y cuerpos fijos, clave e id validados, prueba de que no
  hay otras y regla fechada en `AGENTS.md` y la arquitectura.
- **Fallo a medias (comentario sí, estado no)** → se leen las transiciones antes de comentar (si no hay destino o pide
  campos, no se escribe nada) y el aviso dice que el comentario quedó.
- **Red o `5xx` en una escritura** → sin reintento; el aviso pide revisar el ticket antes de reintentar.
- **La transición pide `resolution` u otros campos** → se detecta antes de comentar y se avisa; completarlos queda fuera de
  alcance (ver ❓ 4).
- **Modo red sin login** → cualquiera que alcance la app puede finalizar o desestimar tickets de la vista y comentar a nombre
  del token. Se documenta en el README; la pertenencia a la vista limita el alcance a tickets del equipo (ver ❓ 1).
- **CSRF** → `HostOriginMiddleware` exige `Origin`/`Referer` propio; la escritura nunca va por `GET`.
- **Inyección** → la clave entra a la URL solo tras `ISSUE_KEY_PATTERN`, el id de transición tras `TRANSITION_ID_PATTERN` y el
  texto va como nodo `text` de ADF (JSON), nunca como marcado. Jinja escapa todo lo que se dibuja.
- **Cuerpos grandes** → la observación se corta en 2000 caracteres en el servidor (`400`) y en el `textarea` (`maxlength`).
- **Carrera con el refresco u otra persona** → el estado se revalida en el servidor contra la vista; si cambió, `404`/`409`
  (ver ❓ 2).
- **Consistencia eventual de la búsqueda** → el parche evita que el ticket «vuelva»; al vencer el TTL podría verse unos segundos
  el estado viejo si Jira no indexó.
- **Notificaciones de Jira** → comentar y transicionar notifica a los observadores; se documenta.
- **Pop up no modal** → la página detrás sigue usable y `Esc` no lo cierra; Cancelar sí. Se acepta para no escribir JS.
- **Texto perdido si falla** → el pop up se cierra con cualquier respuesta; si nada se escribió, el aviso lo dice y se puede
  volver a abrir.

## Fuera de alcance

- Enviar `resolution` u otros campos de la pantalla de transición.
- Otras transiciones, asignar, editar campos o borrar comentarios.
- Parchear el último comentario en la caché.
- Acciones desde Historias, Estadísticas o el correo.
- Pop up modal con JavaScript propio o fondo oscurecido (requeriría un token nuevo).
- Login, roles o un interruptor para apagar las acciones en modo red (salvo que el usuario lo pida en ❓ 1).

## Decisiones pendientes

- ❓ **1. ¿Interruptor para las acciones?** Hoy aparecen siempre que Jira está configurado. Se podría exigir una variable
  (por ejemplo `JIRA_TICKET_ACTIONS=true`, apagada por defecto) para no exponerlas en Docker. **Recomendación:** no agregarla
  ahora (usted ya aceptó el riesgo del modo red para la prioridad); si la quiere, entra en la etapa 5 (`404` sin la variable).
- ❓ **2. Respuesta cuando el ticket cambió mientras el pop up estaba abierto.** Con `404`/`409` htmx no intercambia la
  respuesta: el pop up queda abierto sin aviso. **Recomendación:** con `HX-Request`, responder `200` con un
  `forms.alert("danger")` («El ticket ya no está en esta vista» / «ya no está en "En Deploy"») y el pop up cerrado; sin HTMX,
  mantener `404`/`409`. El plan usa por defecto los mismos códigos que la prioridad hasta que usted decida.
- ❓ **3. ¿«Deploy» a secas también permite finalizar?** `DEPLOY_STATUS_NAMES` incluye «deploy». **Recomendación:** solo
  «En Deploy», como usted lo pidió.
- ❓ **4. ¿La transición a «Finalizado» o «Desestimado» de LLT pide «Resolución» en su pantalla?** Si la pide, la app avisará
  y no cambiará el estado. **Recomendación:** confirmarlo en la prueba manual; si ocurre, un plan aparte agrega la resolución
  con un valor fijo por acción.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261126_finalizar-desestimar.md`.
- Tanda 1 (E1) — base `98815e4`. E1 APROBADA (reviewer 0.88, test-reviewer 0.95). Cobertura global 99.85 %. Menores: la lista de métodos de `JiraClient` en AGENTS.md («solo lectura salvo…») no nombra `get_transitions` (sumar en E2 al reescribir esa regla); el doble compartido cambió en el 🟢 (en las próximas etapas, en el 🔴); `TRANSITIONS_ROUTE` repite el patrón de clave; sin prueba de `required` no booleano. Tiempos en el reporte.
  - SHA base de la tanda 2: `2994f46`.
- Tanda 2 (E2, crítica) — base `2994f46`. E2 APROBADA (reviewer 0.88, test-reviewer 0.93). Cobertura global 99.85 %. Mutación 58/59. Menores: la guarda de `ISSUE_KEY_PATTERN` está repetida en cuatro métodos y en la ruta de prioridad (extraer `_validate_issue_key` en una próxima etapa); «2000» y «1 to 10 digits» escritos a mano en `messages.py` (atar a las constantes y fijarlo con una prueba); el riesgo «Timeout, un reintento» de la arquitectura no aclara que comentar y transicionar no reintentan; README dice «la aplicación solo lee» (corregir en E6 con los permisos del token). Tiempos en el reporte.
  - SHA base de la tanda 3: `2a11509`.
- Tanda 3 (E3, crítica) — base `2a11509`. E3 APROBADA (reviewer 0.90, test-reviewer 0.95). Cobertura global 99.85 %. Mutación 31/35 (los 4 sobrevivientes son los valores por defecto `False` de `can_finish`/`can_dismiss`, equivalentes en producción). Menores: `_normalized` repetido en `ticket_actions` y `team_summary`; «Estructura» de AGENTS.md no lista `comment_text.py` ni `ticket_actions.py`; AGENTS.md («Jira») no menciona `CommentProblem.EMPTY`; prueba de valores por defecto de `IncidentTicket`; prueba duplicada de «ya desestimado». Tiempos en el reporte.
  - SHA base de la tanda 4: `d910ff2`.
- Tanda 4 (E4, crítica) — base `d910ff2`. E4 APROBADA (reviewer 0.90, test-reviewer 0.96). Incluye menores de E3. Cobertura global 99.86 %. Mutación 105/111 (6 equivalentes en anotaciones). Menores: docstrings sin `Args:`/`Returns:` en ayudantes privados; la decisión 4 del plan pone la validación de la observación después de la pertenencia, pero el código (y el caso «cero peticiones») la hace primero; `_find_in_view(view, issue_key)` difiere de la firma del plan; `make_service_outcome` definido después de su uso. Tiempos en el reporte.
- **Pausa pedida por el usuario tras la tanda 4** (contexto de la sesión). Para seguir: retomar este plan desde la **tanda 5** (etapa 5, rutas `POST`), con SHA base el commit de aprobación de la etapa 4 (abajo).
  - SHA base de la tanda 5: `f3ecc17`.
- Tanda 5 (E5, crítica) — base `f3ecc17`. E5 APROBADA (reviewer 0.88, test-reviewer 0.93). Cobertura global 99.86 %. Mutación 70/74 (2 falsos sobrevivientes por import roto, 2 equivalentes en el valor por defecto de `tab`). Con HTMX, `not_in_view` y `not_allowed` responden `200` con alerta (decisión del usuario). Menores: con `UNAVAILABLE` en la transición tras comentar, el prefijo «…pero el estado del ticket no cambió.» contradice el «no se sabe» (usar un prefijo neutro); `INVALID_OBSERVATION_TOO_LONG_TEXT` repite «2000» a mano; renombrar `PRIORITY_CACHE_STALE_TEXT` a un nombre neutro (lo usan tres rutas); la prueba de `%2F` acepta `400` o `404` y no comprueba `requests == []`; «sin token en la página» solo en 4 pruebas (centralizar en el ayudante). Tiempos en el reporte.
  - SHA base de la tanda 6: `1a150a0`.
- Tanda 6 (E6) — base `1a150a0`. E6 APROBADA tras 1 rechazo (ronda 1: reviewer RECHAZADA 0.85 por `R-10` —búsqueda del ticket y precondición repetidas en el `GET` del pop up— y botones pegados; test-reviewer APROBADA 0.93. Ronda 2: reviewer 0.90, test-reviewer 0.94). Incluye los menores de E5 y E2. Cobertura global 99.87 %. Menores: línea en blanco sobrante al cerrar el `@layer` del bloque del pop up; el comentario del bloque y `AGENTS.md` dicen «solo `var(--c-*)` y `rem`» pero `.c-dialog` usa `100vh` en `max-height` (nombrar la excepción); `.c-cell-center > .c-row-actions` también centra Editar/Eliminar en Registros (mirarlo en la prueba manual); con HTMX y la vista caída sin dato previo, pulsar Finalizar/Desestimar no muestra nada (se podría mostrar el error en el pop up); el regex de una prueba de CSS se corrigió en el 🟢. **Pendiente:** la prueba manual del usuario con Jira real (pasos en la etapa 6). Tiempos y retrospectiva en el reporte.
- Prueba manual del usuario (2026-11-27), parcial: Finalizar con Jira real funciona tras la corrección de `campos-obligatorios-llenos`. Los demás pasos de la etapa 6 no se informaron.
