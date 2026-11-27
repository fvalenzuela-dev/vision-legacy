# desestimar-comentario-en-transicion — La observación viaja dentro del cambio de estado

**Rama sugerida:** `fix/desestimar-comentario-en-transicion` (ya creada desde `main`, SHA `c94fd01`)
**Fecha:** 2026-11-27
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Hoy no se puede desestimar un ticket de LLT desde Incidencias: Jira rechaza el cambio de estado y queda
un comentario suelto en el ticket. La causa es que la transición «Desestimado» exige que el comentario
llegue **en la misma petición** que el cambio de estado, y nosotros lo mandamos antes, por separado.
Vamos a enviar la observación dentro de la transición, en una sola petición, al finalizar y al
desestimar: o quedan el comentario y el estado, o no queda nada.

## Lo que sabemos hoy
- Verificado en Jira real: la transición «Desestimado» (id `111` en LLT) tiene `hasScreen: true`,
  `fields: {}` y un validador que exige un comentario enviado en la propia transición. Por eso
  `get_transitions` no ve ningún campo obligatorio y el `POST` de la transición responde `400`.
- `IncidentService.close_ticket` (`src/radar_equipo/jira/incidents.py:791-882`) lee las transiciones,
  llama a `client.add_comment` (`incidents.py:869`) y después a `client.transition_issue`
  (`incidents.py:872`). Si la transición falla, devuelve `comment_added=True` y
  `failed_step=ActionStep.TRANSITION`.
- `ActionStep` (`incidents.py:438`) tiene `TRANSITIONS`, `COMMENT` y `TRANSITION`;
  `TicketActionOutcome.comment_added` (`incidents.py:465`) y `classify_action_error`
  (`incidents.py:476`) existen solo por el flujo de dos escrituras.
- `jira/connection.py:78-147`: `WRITE_STEPS`, las ramas `ActionStep.COMMENT` de `_action_body_text` y
  los prefijos «El comentario se agregó…» de `action_error_text`. Los textos viven en
  `web/ui_messages.py:186-202` (`ACTION_COMMENT_FORBIDDEN_TEXT`, `ACTION_COMMENT_UNKNOWN_TEXT`,
  `ACTION_COMMENT_ADDED_PREFIX`, `ACTION_COMMENT_ADDED_UNKNOWN_PREFIX`).
- `JiraClient.transition_issue` (`jira/client.py:847-880`) manda solo `{"transition": {"id"}}`, sin
  reintento. `JiraClient.add_comment` (`client.py:816-845`) valida el texto (no vacío e igual a
  `clean_comment_text(text)`) y arma el cuerpo con `plain_text_adf`; solo lo usa `close_ticket`.
  `ISSUE_COMMENT_PATH` (`client.py:53`) solo lo usa `add_comment`. `INVALID_COMMENT_MESSAGE`
  (`messages.py:31`) se sigue usando.
- Doble de Jira: `tests/jira_fakes.py` (`FakeJira`) ya guarda el cuerpo de cada `POST` de
  transición en `transition_requests` y tiene una ruta de comentarios (`COMMENT_ROUTE`,
  `comment_requests`).
- Decisión del encargo: el cuerpo nuevo es
  `{"transition": {"id": id}, "update": {"comment": [{"add": {"body": plain_text_adf(texto)}}]}}`;
  sin observación (solo posible al finalizar) sigue siendo solo `transition`. Sin reintento.
- Decisión de este plan: `JiraClient.add_comment` se elimina (con sus pruebas, `ISSUE_COMMENT_PATH` y la
  ruta de comentarios del doble). Las escrituras del cliente pasan a ser `set_label` y
  `transition_issue`. `plain_text_adf` y `clean_comment_text` se quedan.
- El plan anterior de este flujo (`docs/plans/finalizar-desestimar.md`, `campos-obligatorios-llenos.md`)
  marcó `close_ticket` como lógica crítica; seguimos ese criterio.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: las etapas 1 y 2 juntas tocan 10 archivos distintos (tope: 8). |
| 2 | 2 | Va sola: es crítica (`T-11`, mutación sobre `close_ticket` y `action_error_text`). |
| 3 | 3 | Va sola: es un refactor puro (borrar código muerto) y no sería la primera de su tanda. |

Nota: el encargo prefería una sola tanda; las reglas de agrupación lo impiden (tope de archivos, etapa
crítica y refactor puro). Las tres etapas son chicas y la 1 y la 3 se revisan rápido.

## Etapas

### Etapa 1 — `transition_issue` acepta la observación
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos a `JiraClient.transition_issue` un parámetro keyword-only
`comment: str | None = None`. Con texto, el cuerpo suma `update.comment` con el ADF de
`plain_text_adf`; con `None`, el cuerpo queda igual que hoy. El texto se valida como hoy en
`add_comment` (no vacío y ya limpio con `clean_comment_text`), y esa validación se extrae a un ayudante
privado que usan ambos métodos (`R-10`; `add_comment` muere en la etapa 3). Orden de validación: clave,
id de transición, comentario, todo antes de cualquier petición. Sigue sin reintento. Es un cambio
aditivo: `close_ticket` todavía no lo usa.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — parámetro `comment`, ayudante de validación compartido, docstring.
- `tests/unit/test_jira_client.py` — pruebas nuevas de `transition_issue` con comentario.
- `AGENTS.md` — viñeta de `transition_issue` en «Jira».

**Documentación (R-09):**
- `AGENTS.md` — sección «Jira», viñeta de `transition_issue`: el `comment` opcional, el cuerpo con
  `update.comment` y la validación.
- `README.md` — sin cambios de documentación: es un detalle interno del cliente, sin efecto visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (cliente sobre `httpx.MockTransport`).
- Crítica: no (cambio aditivo del armado del cuerpo; la lógica de negocio se prueba con mutación en la etapa 2).
- Casos de prueba (se escriben primero):
  - `transition_issue("OPS-12", "111", comment="Duplicado de OPS-3")` → un solo `POST` a
    `/rest/api/3/issue/OPS-12/transitions` sin query, con cuerpo exacto
    `{"transition": {"id": "111"}, "update": {"comment": [{"add": {"body": <ADF del texto>}}]}}` y nada más.
  - Sin `comment` (y con `comment=None`) → cuerpo exacto `{"transition": {"id": "111"}}` (las pruebas
    actuales siguen verdes).
  - Comentario `"uno\n\ndos"` → un párrafo por línea, el vacío sin contenido.
  - Comentario con marcado (`*negrita* [x|http://a]`) → un solo nodo `text` literal, sin `marks`.
  - Comentario de 2000 caracteres → se envía.
  - `comment=""` → `ValueError` con `INVALID_COMMENT_MESSAGE`, sin petición.
  - `comment=" x"` (sin limpiar) → `ValueError` con `INVALID_COMMENT_MESSAGE`, sin petición.
  - Comentario de 2001 caracteres → `InvalidCommentError` con `too_long`, sin petición.
  - Comentario con `\x00` → `InvalidCommentError` con `control_character`, sin petición.
  - Clave inválida con comentario inválido → el error es el de la clave; id inválido con comentario
    inválido → el error es el del id.
  - Con comentario, red caída, `429` o `5xx` → una sola petición y ninguna espera (sin reintento).
  - Con comentario, `400` con `errorMessages` → `JiraQueryError` con los detalles de Jira.
  - Con comentario, cualquier error → el mensaje no trae el token, el cuerpo de Jira ni el texto del comentario.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_jira_client.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=c94fd01 --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`

**Lista para aprobar cuando:**
- `transition_issue` con `comment` envía exactamente `transition` + `update.comment[0].add.body` con el
  ADF de `plain_text_adf`, y sin `comment` envía solo `transition`.
- Un comentario vacío, sin limpiar, largo o con caracteres de control falla antes de cualquier petición.
- La validación del texto existe en un solo lugar, usado por `add_comment` y `transition_issue`.
- `transition_issue` sigue con `retry=False`.
- Hay un commit 🔴 con solo pruebas antes del 🟢; la suite completa pasa.
- Documentación al día: `AGENTS.md` («Jira») describe el `comment` opcional de `transition_issue`.

### Etapa 2 — `close_ticket` comenta dentro de la transición
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** `close_ticket` deja de llamar a `add_comment` y hace una sola escritura:
`client.transition_issue(issue_key, transition.transition_id, comment=text or None)`. Como ya no existe
el estado «comentario escrito pero estado sin cambiar», quitamos lo que queda muerto:
`ActionStep.COMMENT`, `TicketActionOutcome.comment_added` (y su argumento en `classify_action_error`),
`WRITE_STEPS` (pasa a comparar con `ActionStep.TRANSITION`), las ramas `ActionStep.COMMENT` de
`_action_body_text`, el bloque `if outcome.comment_added` de `action_error_text` y las constantes
`ACTION_COMMENT_FORBIDDEN_TEXT`, `ACTION_COMMENT_UNKNOWN_TEXT`, `ACTION_COMMENT_ADDED_PREFIX` y
`ACTION_COMMENT_ADDED_UNKNOWN_PREFIX`. Un fallo de la transición ahora dice «No se hizo ningún cambio
en Jira.» (o, si Jira no respondió, que hay que revisar el ticket antes de reintentar). Se actualizan las
docstrings. Es la corrección del bug.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — `close_ticket`, `ActionStep`, `TicketActionOutcome`, `classify_action_error`.
- `src/radar_equipo/jira/connection.py` — `WRITE_STEPS`, `_action_body_text`, `action_error_text`.
- `src/radar_equipo/web/ui_messages.py` — se quitan las cuatro constantes `ACTION_COMMENT_*`.
- `tests/integration/test_ticket_actions_service.py` — orden de peticiones, cuerpos y resultados sin `comment_added`.
- `tests/unit/test_action_error_text.py` — casos sin paso `comment` ni prefijos.
- `tests/web/test_incidents_actions_web.py` — regresión del rechazo y del éxito al desestimar.
- `README.md` — párrafo «Finalizar o desestimar un ticket».
- `AGENTS.md` — «Dominio», «Interfaz», «Seguridad» y la prueba manual.

**Documentación (R-09):**
- `README.md` — «Finalizar o desestimar un ticket»: la observación va con el cambio de estado en un
  solo paso (ya no «agrega … y después cambia»); se quita «si el comentario ya quedó escrito pero el
  estado no cambió»; queda que, si Jira no respondió, hay que revisar el ticket antes de reintentar.
- `AGENTS.md` — «Dominio», viñeta de `close_ticket`: pasos (6) y (7) se funden en una sola transición
  con `update.comment`; `failed_step` solo `transitions` o `transition`; sin `comment_added`.
  «Interfaz», viñeta de las rutas `POST .../finish|dismiss`: `action_error_text` sin la frase «El
  comentario se agregó…». «Seguridad»: el comentario y el cambio de estado van en una sola petición.
  Se agrega la prueba manual pendiente del usuario (ver abajo) junto a la de finalizar y desestimar.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`action_error_text`, `ActionStep`, `TicketActionOutcome`), integración con
  base (servicio con SQLite temporal y `FakeJira`), funcionales de API (rutas `POST` con `TestClient`),
  regresión (`T-05`) y mutación (`T-11`).
- Crítica: sí — escribe en Jira y decide qué se le dice al usuario cuando falla. Mutación con `mutmut`
  sobre `close_ticket` (`incidents.py`) y `connection.py`, en copia en el scratchpad (`PY-07`), ≥ 70 %.
- Casos de prueba (se escriben primero):
  - Desestimar con observación (transición destino «Desestimado», id `111`) → orden de peticiones
    `GET .../transitions` y luego un solo `POST .../transitions`; ningún `POST .../comment`; el cuerpo
    trae `transition.id = "111"` y `update.comment[0].add.body` con el ADF de la observación; resultado
    `ok` con `target_status` «Desestimado» (regresión del bug).
  - Finalizar con observación → igual, con la transición de «Finalizado».
  - Finalizar sin observación → un solo `POST .../transitions` con cuerpo `{"transition": {"id": …}}`
    (sin `update`) y ningún comentario.
  - Observación con `\r\n` y bordes en blanco → el ADF del cuerpo trae el texto ya limpio.
  - Transición `400` con `errorMessages` → `REJECTED`, `failed_step=transition`, `error_message` con los
    detalles; ningún comentario; caché intacta.
  - Transición `403` → `FORBIDDEN`; texto «El usuario de Jira no tiene permiso para cambiar el estado de
    este ticket. No se hizo ningún cambio en Jira.»
  - Transición `5xx` o red caída → `UNAVAILABLE`, `failed_step=transition`; texto «Jira no respondió al
    cambiar el estado; revise el ticket antes de reintentar.» sin sufijo ni prefijo.
  - `action_error_text` de `REJECTED` en `transition` → «Jira rechazó el cambio: <detalles> No se hizo
    ningún cambio en Jira.»; ningún texto contiene «El comentario se agregó».
  - `ActionStep` tiene exactamente `transitions` y `transition`; `TicketActionOutcome` no tiene el campo
    `comment_added`; `ui_messages` ya no tiene las cuatro constantes `ACTION_COMMENT_*`.
  - Ruta web `POST /incidents/OPS-1/dismiss` con observación y transición rechazada (`400`), con
    `HX-Request` → `200` con una sola alerta `danger` «Jira rechazó el cambio: … No se hizo ningún cambio
    en Jira.», `fake_jira.comment_requests == []`, sin el token.
  - Ruta web `POST /incidents/OPS-1/dismiss` con observación y éxito → alerta `success` y el cuerpo de la
    única transición trae la observación en `update.comment`.
  - Los casos existentes que no cambian (validación previa, `not_in_view`, `not_allowed`,
    `needs_fields`, lectura de campos fallida, caché parcheada, `cache_updated=False`) siguen verdes.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/integration/test_ticket_actions_service.py tests/unit/test_action_error_text.py tests/web/test_incidents_actions_web.py`
- Suite completa con cobertura y `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda 2> --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`
- Mutación con `mutmut` en copia del scratchpad, runner solo con las pruebas unitarias e integración del servicio.

**Lista para aprobar cuando:**
- `close_ticket` ya no llama a `add_comment`; con observación hace un solo `POST .../transitions` cuyo
  cuerpo trae `update.comment` con el ADF de la observación limpia, y sin observación manda solo `transition`.
- Ninguna prueba del flujo registra un `POST .../comment`.
- No quedan en `src/` `ActionStep.COMMENT`, `comment_added`, `ACTION_COMMENT_FORBIDDEN_TEXT`,
  `ACTION_COMMENT_UNKNOWN_TEXT`, `ACTION_COMMENT_ADDED_PREFIX` ni `ACTION_COMMENT_ADDED_UNKNOWN_PREFIX`
  (`grep` vacío).
- Una transición rechazada muestra «… No se hizo ningún cambio en Jira.» y nunca «El comentario se agregó».
- La caché solo cambia tras una transición aceptada.
- Hay 🔴 antes del 🟢; la prueba de regresión del cuerpo falla sin la corrección; mutación ≥ 70 %.
- Documentación al día: `README.md` describe el envío en un solo paso sin el caso «comentario escrito y
  estado sin cambiar»; `AGENTS.md` («Dominio», «Interfaz», «Seguridad») describe el flujo nuevo y trae la
  prueba manual pendiente.

**Prueba manual pendiente del usuario** (se deja escrita en `AGENTS.md`; no bloquea la aprobación):
`uv run radar-equipo` con Jira real y un ticket de prueba de LLT: (1) desestimar un ticket con
observación: en Jira queda un comentario con el texto literal y el estado «Desestimado», y la app
muestra el aviso de éxito; (2) finalizar un ticket en «En Deploy» con observación: comentario y estado
«Finalizado»; (3) finalizar sin observación: estado «Finalizado» y ningún comentario nuevo.

### Etapa 3 — Quitar `add_comment`
**Estado:** ✅ Aprobada
**Tanda:** 3
**Depende de:** etapa 2 (hasta entonces `close_ticket` usa `add_comment`).

**Qué vamos a hacer:** borramos `JiraClient.add_comment`, `ISSUE_COMMENT_PATH` y sus pruebas, y la ruta
de comentarios del doble (`COMMENT_ROUTE`, `comment_requests`, `comment_status`, `comment_body`). Desde
ahora, un `POST .../comment` contra `FakeJira` hace fallar la prueba, lo que protege contra volver al flujo
de dos pasos. Las pruebas que sumaban `comment_requests` en sus ayudantes (`write_count`, `comment_texts`,
conteos de escrituras) pasan a leer solo `transition_requests`. Actualizamos el docstring del módulo
`client.py` (dos escrituras: `set_label` y `transition_issue`). Es un refactor puro: no cambia ningún
comportamiento de producción.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — se borran `add_comment` e `ISSUE_COMMENT_PATH`; docstring del módulo.
- `tests/unit/test_jira_client.py` — se borran las pruebas de `add_comment` y se ajustan las del doble compartido.
- `tests/jira_fakes.py` — se quita la ruta de comentarios.
- `tests/integration/test_ticket_actions_service.py` — ayudantes sin `comment_requests`.
- `tests/web/test_incidents_actions_web.py` — ayudantes sin `comment_requests`.
- `tests/web/test_incidents_dialog_web.py` — conteo de escrituras sin `comment_requests`.
- `AGENTS.md` — «Jira».

**Documentación (R-09):**
- `AGENTS.md` — «Jira»: «solo lectura salvo dos escrituras acotadas: `set_label` y `transition_issue`»;
  se quita la viñeta de `add_comment` y su descripción de `jira/comment_text.py` (ADF, limpieza,
  `InvalidCommentError`, `MAX_COMMENT_LENGTH`) pasa a la viñeta de `transition_issue`; la nota de «no
  reintentan» queda solo para `transition_issue`. La lista de `JiraClient` en esa sección se ajusta.
- `README.md` — sin cambios de documentación: no menciona `add_comment` y el permiso de comentar del token sigue siendo necesario.

**Pruebas:**
- TDD: no — refactor puro (`T-12`, «Refactor puro»): la suite pasa antes y después; el «antes» es la
  etapa 2 aprobada. Commit `refactor(desestimar-comentario-en-transicion-E3): 🔵 …`.
- Tipos exigidos: los existentes; se ajusta el caso del doble compartido para que `POST .../comment`
  esté fuera de su lista blanca (falla con `AssertionError`).
- Crítica: no.
- Casos de prueba que deben quedar:
  - `FakeJira` ante `POST /rest/api/3/issue/OPS-12/comment` → `AssertionError` (lista blanca).
  - El doble compartido sirve `transition_issue` con comentario de punta a punta (reemplaza la prueba
    que usaba `add_comment`).
  - Todas las pruebas de `transition_issue` con comentario de la etapa 1 siguen verdes.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (la cobertura global no baja).

**Cómo lo comprobamos:**
- `grep -rn "add_comment\|ISSUE_COMMENT_PATH\|COMMENT_ROUTE\|comment_requests" src tests` → vacío.
- Suite completa, `ruff`, `mypy src`, `diff-cover` contra el SHA base de la tanda 3.

**Lista para aprobar cuando:**
- No existen `JiraClient.add_comment`, `ISSUE_COMMENT_PATH` ni la ruta de comentarios del doble (`grep` vacío).
- Un `POST .../comment` contra `FakeJira` falla la prueba.
- `plain_text_adf`, `clean_comment_text` e `INVALID_COMMENT_MESSAGE` siguen en uso por `transition_issue`.
- La validación del comentario sigue en un solo lugar.
- El único commit de código es `refactor(...-E3): 🔵`, con la suite verde.
- Documentación al día: `AGENTS.md` («Jira») habla de dos escrituras (`set_label` y `transition_issue`) y
  describe el comentario dentro de `transition_issue`.

## Riesgos y cosas a vigilar
- La transición «Finalizado» podría no tener pantalla y Jira podría rechazar `update.comment` en ella →
  la prueba manual (2) lo cubre; si falla, se abre un ajuste aparte (comentar en la transición solo cuando
  `hasScreen`), sin volver al flujo de dos pasos.
- Un `403` ahora puede venir de la falta de permiso para comentar o para transicionar → se mantiene el
  texto «no tiene permiso para cambiar el estado de este ticket»; el README ya pide ambos permisos.
- Un `5xx` o corte de red con la transición en vuelo sigue sin saberse si se aplicó → se mantiene «revise
  el ticket antes de reintentar» y no se reintenta.
- Borrar `comment_added` rompe pruebas que lo leían → se ajustan en la etapa 2, en el commit 🔴.

## Fuera de alcance
- Detectar validadores de Jira por adelantado (no se exponen en la API de transiciones).
- Cambiar los textos de permiso, el pop up o las rutas.
- Reintentos automáticos.
- La etiqueta de prioridad (`set_label`).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261127_desestimar-comentario-en-transicion.md`.
- Dato verificado en Jira real (LLT): «Desestimado» (id 111) y «Finalizado Deploy» (id 181) tienen `hasScreen: true`; el riesgo de «Finalizado sin pantalla» queda descartado.
- Tanda 1 (E1): base `e4d91e9` · E1 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. Menores: `AGENTS.md` «Aún no la usa `close_ticket`» en `get_issue_fields` y «el aviso al usuario llega en etapas posteriores» son textos viejos, se limpian en E2/E3.
- Tanda 2 (E2): base `ecbd8fb` · E2 APROBADA (reviewer 0.88, test-reviewer 0.93; mutación 47/48) · cobertura global 99,87 % · tiempos en el reporte. Menores: docstring de `_close_ticket_response` (`routes_incidents.py`) aún habla de «whether the comment stayed» (se corrige en E3); `test_the_failed_steps_are_only_reading_and_transitioning` repetida en unit e integración; `assert "update" in body` redundante en ayudantes de `test_ticket_actions_service.py`; mutante sobreviviente preexistente `values = {}` → `None` en `close_ticket`.
- Tanda 3 (E3): base `2a02a66` · E3 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. Incluye los menores de E2 (`ca645f4`, `93144f6`). Pendiente: prueba manual del usuario en Jira real (ver AGENTS.md).
