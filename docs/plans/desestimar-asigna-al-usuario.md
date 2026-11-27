# desestimar-asigna-al-usuario — Al desestimar un ticket sin asignar, se asigna a la cuenta del token

**Rama sugerida:** `feature/desestimar-asigna-al-usuario` (ya creada encima de `fix/desestimar-comentario-en-transicion`, PR #24 abierto; base `a33132d`)
**Fecha:** 2026-11-27
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Cuando alguien desestima un ticket desde Incidencias y el ticket no tiene a nadie asignado, la app
lo asigna a la cuenta del token de Jira (la del usuario) antes de cambiarle el estado. Así cada
ticket desestimado queda con un responsable. Un ticket que ya tiene asignado no cambia de asignado y
finalizar sigue igual que hoy.

## Lo que sabemos hoy
- `IncidentService.close_ticket` (`src/radar_equipo/jira/incidents.py:786-869`) valida la
  observación, la configuración, la vista y la precondición; lee las transiciones
  (`client.get_transitions`, `incidents.py:839`), lee los campos obligatorios solo si la transición
  los pide (`client.get_issue_fields`, `incidents.py:849-859`) y hace **una sola escritura**:
  `client.transition_issue(..., comment=...)` (`incidents.py:861`), sin reintento. Tras el éxito
  parchea la caché con `_patch_closed_ticket` (`incidents.py:880`).
- `ActionStep` (`incidents.py:438`) tiene `TRANSITIONS` y `TRANSITION`; `TicketActionOutcome`
  (`incidents.py:446`) no tiene un campo que diga si algo quedó escrito antes de fallar (el plan
  anterior quitó `comment_added`). `classify_action_error` (`incidents.py:474`) arma el resultado de
  un fallo de Jira con `jira_write_error_kind`.
- `action_error_text` y `_action_body_text` (`src/radar_equipo/jira/connection.py:107-134` y las
  líneas previas) arman el aviso: hoy, si hay `failed_step` y no es un `UNAVAILABLE` de la
  transición, agregan `ACTION_NOTHING_WRITTEN_SUFFIX`. Los textos viven en
  `src/radar_equipo/web/ui_messages.py:174-196`.
- `JiraClient` (`src/radar_equipo/jira/client.py:517`) tiene dos escrituras: `set_label` (`PUT`,
  reintento normal, `client.py:729`) y `transition_issue` (`POST`, sin reintento, `client.py:829`).
  `current_account_id()` (`client.py:679`) devuelve el `accountId` del token con `GET /myself`,
  memorizado por instancia. `ASSIGNEE_FIELDS = ["assignee"]` ya existe (`client.py:72`).
- Verificado en Jira real (LLT): la transición «Desestimado» (id `111`) tiene `hasScreen: true` pero
  `fields: {}`; `assignee` no está en su pantalla, así que no se puede asignar dentro de la
  transición. Hace falta una escritura aparte: `PUT /rest/api/3/issue/{clave}/assignee` con
  `{"accountId": "<id>"}` (responde `204`).
- Criterio de "sin asignar" en el código: `_is_unassigned` (`jira/team_summary.py:238`) y
  `_distribute` (`incidents.py:1170`) miran `assignee_account_id`. Para el valor crudo de un campo de
  Jira ya existe `is_empty_field_value` (`jira/ticket_actions.py:103`): `None`, ausente o `{}` es
  vacío. Lo reutilizamos.
- Doble de Jira: `tests/jira_fakes.py` (`FakeJira`) acepta en `/rest/api/3/issue/{clave}` solo
  `GET ?fields=` y `PUT` (etiqueta), y la ruta de transiciones; cualquier otra ruta falla la prueba.
  Las pruebas de servicio (`tests/integration/test_ticket_actions_service.py`) y web
  (`tests/web/test_incidents_actions_web.py`) lo usan; la web desestima `OPS-2`, que no tiene
  asignado.
- Los planes anteriores de este flujo (`finalizar-desestimar.md`, `campos-obligatorios-llenos.md`,
  `desestimar-comentario-en-transicion.md`) marcaron `close_ticket` y `action_error_text` como
  lógica crítica; seguimos ese criterio.

### Decisiones de diseño (fijas para las dos etapas)
- **Escritura nueva del cliente** (decisión del usuario, 2026-11-27): `JiraClient.assign_issue(issue_key, account_id)`
  hace `PUT /rest/api/3/issue/{clave}/assignee` (constante `ISSUE_ASSIGNEE_PATH`) con el cuerpo
  `{"accountId": account_id}` y nada más. Valida la clave con `ISSUE_KEY_PATTERN` y el id con un
  patrón nuevo `ACCOUNT_ID_PATTERN` (`[A-Za-z0-9:_-]{1,128}`, `fullmatch`; cubre los formatos
  `5b10ac8d…` y `557058:f581…`) **antes** de armar la URL (`ValueError` con
  `INVALID_ACCOUNT_ID_MESSAGE` de `messages.py`, sin petición). Usa el reintento normal: asignar a la
  misma cuenta dos veces deja el mismo estado. El `accountId` sale siempre de `current_account_id()`,
  nunca del navegador.
- **Solo al desestimar.** Finalizar no lee el asignado ni asigna.
- **El asignado se lee fresco de Jira**, no de la caché: la vista puede tener hasta
  `JIRA_CACHE_TTL_MIN` de antigüedad y alguien pudo tomar el ticket entretanto; asignar con un dato
  viejo pisaría a esa persona. Al desestimar, la lectura de campos (`get_issue_fields`) pide siempre
  `assignee` (`ASSIGNEE_FIELDS`), junto con las claves obligatorias de la transición si las hay: una
  sola lectura, nunca dos. El ticket está sin asignar si `is_empty_field_value(values.get("assignee"))`.
  Un fallo de esa lectura o de `current_account_id()` es `failed_step=TRANSITIONS` (lecturas
  previas) y no se escribe nada.
- **Orden al desestimar:** (1) transiciones, (2) lectura de campos (asignado + obligatorios),
  (3) `needs_fields` / `transition_unavailable` como hoy, sin escribir, (4) si está sin asignar:
  `current_account_id()` y `assign_issue`, (5) `transition_issue`. Se asigna **antes** de
  transicionar porque asignar es inocuo si después la transición falla, y así un reintento ya ve el
  ticket asignado y no vuelve a asignar.
- **Resultado:** `ActionStep` suma `ASSIGN`; `TicketActionOutcome` suma `assigned: bool = False`
  (verdadero si esta llamada asignó el ticket, también en el éxito). Si falla la asignación:
  `failed_step=ASSIGN`, `assigned=False` y no se transiciona. Si falla la transición tras asignar:
  `failed_step=TRANSITION` y `assigned=True`.
- **Avisos** (`connection.action_error_text`, textos en `ui_messages.py`):
  - Asignación con `403`: `ACTION_ASSIGN_FORBIDDEN_TEXT` («El usuario de Jira no tiene permiso para
    asignarse este ticket.») + «No se hizo ningún cambio en Jira.».
  - Asignación rechazada (`400`, por ejemplo cuenta no asignable), `401` o `404`: los textos de hoy +
    «No se hizo ningún cambio en Jira.».
  - Asignación sin respuesta (`UNAVAILABLE` tras el reintento): `ACTION_ASSIGN_UNKNOWN_TEXT` («Jira no
    respondió al asignar el ticket; su estado no cambió. Revise el ticket antes de reintentar.»), sin
    el sufijo de "ningún cambio".
  - Transición fallida con `assigned=True`: el texto de hoy de la transición + `ACTION_ASSIGNED_SUFFIX`
    («El ticket quedó asignado a la cuenta del token.») en lugar de «No se hizo ningún cambio en
    Jira.». Nunca el token, la observación ni el cuerpo crudo.
- **Caché:** no se parchea el asignado. Un desestimado ya se oculta en Incidencias e Historias
  (`hide_dismissed=True`) y Estadísticas solo lo cuenta, así que el asignado nuevo no se ve en ninguna
  pantalla; `_patch_closed_ticket` sigue igual. Si la transición falla tras asignar, la tabla lo
  mostrará asignado al vencer la caché (el aviso ya lo dice).
- **❓ Decisión pendiente — aviso de éxito.** Recomendación: dejar `TICKET_DISMISSED_TEXT` como está
  («El ticket {key} se desestimó en Jira.»). Mencionar la asignación en el éxito toca la ruta y sus
  pruebas y obliga a una tercera tanda (el tope de 8 archivos no deja sumarlo a la etapa 2). Si el
  usuario lo quiere, se agrega una etapa 3 (`routes_incidents.py`, `ui_messages.py` y su prueba web)
  con `TICKET_DISMISSED_ASSIGNED_TEXT` cuando `outcome.assigned`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: la etapa 2 es crítica y no puede compartir tanda. |
| 2 | 2 | Va sola: es crítica (`T-11`, mutación sobre `close_ticket` y `action_error_text`). |

Nota: el encargo prefería las menos tandas posibles; dos es el mínimo, porque la etapa crítica va
sola. La etapa 1 es chica y se revisa rápido.

## Etapas

### Etapa 1 — `JiraClient.assign_issue` y su ruta en el doble
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos la tercera escritura acotada del cliente, `assign_issue`, con su
validación previa, y enseñamos a `FakeJira` a responder `PUT .../assignee`. Nadie la llama todavía.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — `ISSUE_ASSIGNEE_PATH`, `ACCOUNT_ID_PATTERN`, método
  `assign_issue` (docstring Google con `Raises`), docstring de la clase ("three bounded writes").
- `src/radar_equipo/messages.py` — `INVALID_ACCOUNT_ID_MESSAGE` (inglés).
- `tests/jira_fakes.py` — ruta `ASSIGNEE_ROUTE` (`/rest/api/3/issue/<clave>/assignee`, solo `PUT`,
  sin query), `assignee_requests`, `assignee_status` (por defecto `204`); docstring de `FakeJira`.
- `tests/unit/test_jira_client.py` — pruebas de `assign_issue`.
- `AGENTS.md` — sección «Jira».

**Documentación (R-09):**
- `AGENTS.md` «Jira»: la lista de escrituras de `jira/client.py` pasa a `set_label`, `transition_issue`
  y `assign_issue` (decisión del usuario, 2026-11-27), con su ruta, cuerpo, validaciones
  (`ISSUE_KEY_PATTERN`, `ACCOUNT_ID_PATTERN`), reintento normal y que el id sale de `/myself`.
- `README.md`: sin cambios de documentación — el método todavía no tiene efecto visible (lo documenta la etapa 2).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (cliente sobre `httpx.MockTransport` con `FakeJira`, `sleep` inyectado).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `assign_issue("OPS-1", "557058:abc-123")` → un `PUT` a `/rest/api/3/issue/OPS-1/assignee`, sin
    query, cuerpo exactamente `{"accountId": "557058:abc-123"}`.
  - id con formato clásico (`5b10ac8d82e05b22cc7d4ef5`) → se acepta.
  - Clave inválida (`ops-1`, `OPS-1/../x`) → `ValueError` con `INVALID_ISSUE_KEY_MESSAGE`, cero peticiones.
  - `account_id` vacío, con espacio, con `/`, con `?` o de 129 caracteres → `ValueError` con
    `INVALID_ACCOUNT_ID_MESSAGE`, cero peticiones; 128 caracteres válidos → se acepta (borde).
  - Clave inválida y id inválido a la vez → gana el error de la clave.
  - `403` → `JiraForbiddenError`; `401` → `JiraAuthError`; `404` → `JiraNotFoundError`; `400` →
    `JiraQueryError` con los mensajes de Jira.
  - `503` y luego `204` → un reintento (dos `PUT`, `sleep` llamado una vez) y sin error; `503` dos
    veces → `JiraUnavailableError` tras dos intentos.
  - El mensaje de ningún error trae el token.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_jira_client.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=a33132d --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`

**Lista para aprobar cuando:**
- `assign_issue` hace un único `PUT /rest/api/3/issue/{clave}/assignee` con `{"accountId": id}` y nada más.
- Clave o id inválidos lanzan `ValueError` sin ninguna petición (lo prueba un conteo de peticiones en cero).
- Los errores `401/403/404/400` y el reintento ante `5xx` se comportan como en `set_label`.
- `FakeJira` acepta solo `PUT` en la ruta del asignado y registra el cuerpo en `assignee_requests`;
  cualquier otro método en esa ruta falla la prueba.
- `INVALID_ACCOUNT_ID_MESSAGE` vive en `messages.py` y está en inglés; `ACCOUNT_ID_PATTERN` es constante de módulo.
- Ningún código de producción llama todavía a `assign_issue`.
- Documentación al día: `AGENTS.md` «Jira» lista las tres escrituras actuales con `assign_issue`
  descrito (hoy dice «dos escrituras acotadas», `AGENTS.md:678`); `README.md` sin cambios (motivo declarado).

### Etapa 2 — Desestimar asigna el ticket sin asignar
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** en `close_ticket`, al desestimar, leemos el asignado fresco junto con los
campos obligatorios y, si está vacío, asignamos el ticket a la cuenta del token antes de
transicionar. Sumamos el paso `ASSIGN` y el campo `assigned` al resultado, y los avisos que dicen qué
quedó escrito. Seguimos las "Decisiones de diseño" de arriba.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — `ActionStep.ASSIGN`, `TicketActionOutcome.assigned`,
  `close_ticket` (lectura combinada, asignación, `assigned` en el fallo de la transición y en el
  éxito) y su docstring.
- `src/radar_equipo/jira/connection.py` — `_action_body_text` y `action_error_text`: textos del paso
  `ASSIGN` y sufijo de asignado.
- `src/radar_equipo/web/ui_messages.py` — `ACTION_ASSIGN_FORBIDDEN_TEXT`, `ACTION_ASSIGN_UNKNOWN_TEXT`,
  `ACTION_ASSIGNED_SUFFIX`.
- `tests/integration/test_ticket_actions_service.py` — casos nuevos y ajuste de los de desestimar
  que hoy cuentan lecturas o escrituras.
- `tests/unit/test_action_error_text.py` — textos nuevos.
- `tests/web/test_incidents_actions_web.py` — desestimar `OPS-2` (sin asignado) ahora asigna; un
  caso de fallo de asignación con HTMX.
- `README.md`, `AGENTS.md`.

**Documentación (R-09):**
- `README.md` «Jira» (punto 1, permisos del token): suma «Asignar issues» y que la cuenta del token
  debe ser «Usuario asignable» en el proyecto. «Finalizar o desestimar un ticket»: al desestimar un
  ticket sin asignado, la app lo asigna a la cuenta del token antes de cambiar el estado; uno ya
  asignado no cambia; finalizar no asigna; qué dicen los avisos si falla la asignación o si la
  transición falla tras asignar.
- `AGENTS.md` «Dominio» (`close_ticket`): el orden nuevo, la lectura combinada de `assignee`,
  `ActionStep.ASSIGN`, `assigned`, y que la caché no parchea el asignado (motivo). «Interfaz»
  (rutas `POST .../dismiss`): los avisos nuevos de `action_error_text` y la **prueba manual pendiente
  del usuario** (abajo). «Seguridad»: `POST .../dismiss` también asigna a la cuenta del token; el
  `accountId` sale de `/myself`, nunca del navegador; en modo red cualquiera puede provocarlo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`action_error_text`), integración de servicio con SQLite temporal y
  `FakeJira`, funcionales de API (`TestClient`), mutación.
- Crítica: **sí** (regla central de escritura en Jira, como en los planes anteriores de este flujo).
- Mutación (`T-11`, `PY-07`): `mutmut` sobre una copia en el scratchpad, limitado a `close_ticket`
  (`incidents.py`) y a `_action_body_text`/`action_error_text` (`connection.py`), con el runner
  `tests/integration/test_ticket_actions_service.py` y `tests/unit/test_action_error_text.py`
  (SQLite temporal, rápidas). Puntaje mínimo 70 %.
- Casos de prueba (se escriben primero):
  - Servicio, camino feliz:
    - Desestimar un ticket sin asignado (lectura de campos sin `assignee`) → orden de peticiones:
      `GET transitions`, un `GET ?fields=` que incluye `assignee`, `GET /myself`, `PUT .../assignee`
      con `{"accountId": LEAD_ACCOUNT}`, `POST transitions`; resultado `ok`, `assigned=True`.
    - Desestimar con `assignee: null` → asigna (igual que ausente).
    - Desestimar un ticket cuyo `assignee` fresco trae una cuenta → no hay `PUT .../assignee`,
      `assigned=False`, transiciona.
    - La caché dice "sin asignar" pero el `assignee` fresco trae una cuenta → no asigna (regresión del
      dato viejo).
    - La caché dice "asignado" pero el fresco viene vacío → asigna (manda Jira).
    - La transición pide «Resolución» (llena) → **una sola** lectura de campos con `resolution` y
      `assignee`; asigna y transiciona.
    - La transición pide un campo vacío → `needs_fields`, cero escrituras (ni asignación ni transición).
    - Sin transición a «Desestimado» → `transition_unavailable`, sin lectura de campos ni escrituras.
    - Finalizar un ticket sin asignado → ninguna lectura de `assignee`, ningún `PUT .../assignee`;
      sin campos obligatorios no hay `GET ?fields=` (igual que hoy).
  - Servicio, errores:
    - Falla la lectura de campos al desestimar (`503` dos veces) → `failed_step=TRANSITIONS`, cero escrituras.
    - Falla `GET /myself` → `failed_step=TRANSITIONS`, cero escrituras.
    - `PUT .../assignee` responde `403` → `error_kind=FORBIDDEN`, `failed_step=ASSIGN`,
      `assigned=False`, sin `POST` de transición, caché intacta.
    - `PUT .../assignee` responde `400` con detalle → `REJECTED` con `error_message` del detalle, sin transición.
    - `PUT .../assignee` `503` dos veces → `UNAVAILABLE`, `failed_step=ASSIGN`, sin transición.
    - Asignación OK y transición `400` → `failed_step=TRANSITION`, `assigned=True`, caché intacta.
    - Asignación OK, transición OK y la base falla al parchear → `ok`, `assigned=True`, `cache_updated=False`.
  - `action_error_text` (unitarias):
    - `FORBIDDEN` + `ASSIGN` → `ACTION_ASSIGN_FORBIDDEN_TEXT` + «No se hizo ningún cambio en Jira.».
    - `REJECTED` + `ASSIGN` con y sin detalle → texto de rechazo + sufijo de "ningún cambio".
    - `UNAVAILABLE` + `ASSIGN` → `ACTION_ASSIGN_UNKNOWN_TEXT` exacto, sin el sufijo de "ningún cambio".
    - `FORBIDDEN` + `TRANSITION` + `assigned=True` → texto de permiso de estado + `ACTION_ASSIGNED_SUFFIX`, sin "ningún cambio".
    - `UNAVAILABLE` + `TRANSITION` + `assigned=True` → `ACTION_TRANSITION_UNKNOWN_TEXT` + `ACTION_ASSIGNED_SUFFIX`.
    - `REJECTED` + `TRANSITION` + `assigned=False` (finalizar) → igual que hoy (regresión).
    - Ningún texto contiene el token ni la observación.
  - Web:
    - `POST /incidents/OPS-2/dismiss` con HTMX (OPS-2 sin asignado) → `200`, alerta de éxito de hoy,
      un `PUT .../assignee` y un `POST` de transición en ese orden.
    - Mismo `POST` con `PUT .../assignee` en `403` → `200`, `forms.alert("danger")` con
      `ACTION_ASSIGN_FORBIDDEN_TEXT` + "ningún cambio", sin `POST` de transición.
    - Finalizar no hace `PUT .../assignee` (regresión).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/integration/test_ticket_actions_service.py tests/unit/test_action_error_text.py tests/web/test_incidents_actions_web.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda 2> --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`
- Mutación con `mutmut` en una copia del scratchpad (ver arriba), ≥ 70 %.
- Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con tickets de prueba de
  LLT): (1) desestimar con observación un ticket sin asignado → en Jira queda asignado a la cuenta
  del token, en «Desestimado» y con el comentario; (2) desestimar uno asignado a otra persona → sigue
  asignado a esa persona; (3) finalizar uno sin asignado → sigue sin asignado; (4) con un token sin
  permiso para asignar → el aviso dice que no hay permiso para asignarse el ticket y el ticket no cambió.

**Lista para aprobar cuando:**
- Al desestimar un ticket cuyo `assignee` fresco está vacío, el `PUT .../assignee` con el
  `accountId` de `/myself` sale **antes** del `POST` de la transición (lo prueba el orden de peticiones).
- Un ticket con asignado (según la lectura fresca, aunque la caché diga otra cosa) no recibe `PUT .../assignee`.
- Al desestimar hay exactamente una lectura `GET ?fields=`, que incluye `assignee` y las claves
  obligatorias legibles; al finalizar no se pide `assignee`.
- Si falla la asignación no hay `POST` de transición y el resultado trae `failed_step=ASSIGN`,
  `assigned=False`; si falla la transición tras asignar, `assigned=True`.
- `needs_fields`, `transition_unavailable` y los fallos de lectura (campos o `/myself`) no escriben nada.
- Los avisos coinciden exactamente con los textos de "Decisiones de diseño"; con `assigned=True` nunca
  aparece «No se hizo ningún cambio en Jira.».
- Finalizar se comporta igual que antes (pruebas existentes de finalizar sin cambios de expectativa).
- La caché solo cambia por `_patch_closed_ticket`, como hoy; ningún fallo la toca.
- Puntaje de mutación ≥ 70 % sobre `close_ticket` y `action_error_text`.
- Documentación al día: `README.md` lista los permisos «Asignar issues» y «Usuario asignable» y
  explica la asignación al desestimar; `AGENTS.md` describe el paso en «Dominio», los avisos y la
  prueba manual pendiente en «Interfaz» y la escritura nueva en «Seguridad».

## Riesgos y cosas a vigilar
- Asignar con un dato viejo pisaría a alguien que tomó el ticket → leemos el asignado fresco de Jira
  justo antes de escribir (una sola lectura, combinada con la de campos obligatorios).
- La cuenta del token no es «Usuario asignable» en el proyecto → Jira responde `400`; el aviso trae
  el detalle de Jira y no se cambia el estado. El README pide ese permiso.
- La asignación queda hecha y la transición falla → estado intermedio inocuo; el aviso lo dice y un
  reintento ya no vuelve a asignar.
- Jira notifica al asignado nuevo (la cuenta del token) → aceptable: es el propio usuario.
- La etapa 2 toca exactamente 8 archivos (el tope). Si hiciera falta un noveno, se parte en dos y se
  avisa al orquestador.
- Pruebas existentes de desestimar que cuentan peticiones (`write_count`, `issue_requests`) cambian
  de expectativa: se actualizan en el commit 🔴 de la etapa 2 y deben fallar por la razón correcta.

## Fuera de alcance
- Asignar al finalizar.
- Cambiar el asignado de un ticket que ya tiene uno.
- Parchear el asignado en la caché (el desestimado no se muestra en ninguna tabla).
- Elegir a quién asignar desde la pantalla: siempre es la cuenta del token.
- Mencionar la asignación en el aviso de éxito (decisión por defecto del orquestador, 2026-11-27: no se menciona; el usuario puede pedirlo como etapa 3).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261127_desestimar-asigna-al-usuario.md`.
- Tanda 1 (E1): base `fad4db1` · E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. Menores: docstring de `FakeJira` (`tests/jira_fakes.py`) aún nombra la ruta de comentarios y repite «Anything else fails the test.» (se corrige en E2); 7 pruebas del doble pasan en el 🔴 porque el doble nace en ese commit (aceptado).
- Tanda 2 (E2): base `4997097` · E2 APROBADA tras 1 rechazo (reviewer RECHAZADA 0.88 por `R-09` en `AGENTS.md`, luego APROBADA 0.93; test-reviewer 0.95; mutación 62/63) · cobertura global 99,87 % · tiempos en el reporte. Menores anotados: `ValueError` si `/myself` devolviera un accountId fuera de `ACCOUNT_ID_PATTERN` (sin riesgo práctico); si «Desestimado» exigiera `assignee` responde `needs_fields`; `test_finishing_never_assigns_the_ticket` pasa en el 🔴 como caracterización; mutante equivalente `values = {}` → `None`. Pendiente: prueba manual del usuario en Jira real (ver AGENTS.md).
