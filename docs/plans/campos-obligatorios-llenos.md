# campos-obligatorios-llenos — Finalizar aunque la transición marque como obligatorio un campo que el ticket ya tiene

**Rama sugerida:** `feature/finalizar-desestimar` (ya activa, con PR abierto; se sigue en ella por decisión del orquestador. Si se
separara, sería `fix/campos-obligatorios-llenos`).
**Fecha:** 2026-11-27
**Estado:** ✅ Completado (prueba manual del usuario OK, 2026-11-27)

## ¿Qué queremos lograr?
Hoy, al pulsar Finalizar sobre un ticket en «En Deploy», la app responde «Jira pide completar campos para pasar este ticket a
«Finalizado» (Resumen), y la aplicación no puede enviarlos» y no hace nada. «Resumen» ya tiene valor: Jira solo exige los
campos obligatorios **vacíos**. Queremos que la app lea del ticket los valores de los campos obligatorios de la transición y
bloquee solo por los que están vacíos. Si todos están llenos, comenta y transiciona como siempre.

## Lo que sabemos hoy
- `_parse_required_fields` (`src/radar_equipo/jira/client.py:454-464`) guarda el **nombre** (o la clave, si no hay nombre)
  de todo campo de la pantalla de transición con `required: true` y sin `hasDefaultValue`. La clave se pierde.
- `JiraTransition.required_fields` es `tuple[str, ...]` (`client.py:204-216`).
- `IncidentService.close_ticket` (`src/radar_equipo/jira/incidents.py:788-874`) devuelve `NEEDS_FIELDS` si la transición
  trae cualquier campo obligatorio (`incidents.py:844-849`), sin escribir nada.
- `get_transitions` es una lectura con reintento normal (`client.py:731-760`); `ISSUE_PATH` (`client.py:49`) ya existe para
  el `PUT` de `set_label`. Las claves de issue se validan con `ISSUE_KEY_PATTERN` (`config.py:36`) y los ids de transición
  con `TRANSITION_ID_PATTERN` (`client.py:53`).
- `action_error_text` (`src/radar_equipo/jira/connection.py:86-150`): un fallo con `failed_step=TRANSITIONS` (paso de
  lectura, fuera de `WRITE_STEPS`) ya agrega «No se hizo ningún cambio en Jira.»; `NEEDS_FIELDS` lista
  `outcome.required_fields` separados por `ACTION_FIELDS_SEPARATOR`.
- `FakeJira` (`tests/jira_fakes.py:85-160`) solo acepta `PUT` en `/rest/api/3/issue/{clave}`: un `GET` hace fallar la prueba.
- Pruebas existentes: `tests/unit/test_jira_client.py:1784-1842` (campos obligatorios de `get_transitions`),
  `tests/integration/test_ticket_actions_service.py:550` (transición con campos obligatorios).

## Decisiones fijadas

1. **Clave y nombre.** Agregamos `JiraRequiredField` (`key`, `name`; frozen) en `client.py`, y
   `JiraTransition.required_fields` pasa a ser `tuple[JiraRequiredField, ...]`. `name` sigue siendo el nombre o, sin él, la
   clave. Así no hay dos tuplas paralelas que se puedan desalinear.
2. **Lectura nueva.** `JiraClient.get_issue_fields(issue_key, field_keys) -> dict[str, Any]`:
   `GET /rest/api/3/issue/{clave}?fields=<k1>,<k2>` (`ISSUE_FIELDS_PATH`). Valida la clave con `ISSUE_KEY_PATTERN` y cada
   clave de campo con `FIELD_KEY_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")` (`fullmatch`) **antes** de armar la
   URL; una lista vacía o cualquier clave inválida → `ValueError` (`INVALID_FIELD_KEY_MESSAGE` en `messages.py`) sin
   petición. Reintento normal de lectura. Devuelve solo las claves pedidas que vengan en `fields` (las ausentes quedan
   ausentes). `fields` ausente o que no es objeto → `JiraUnavailableError` (formato inesperado). Ningún texto del navegador
   llega aquí: las claves salen de la respuesta de transiciones de Jira.
3. **Qué cuenta como vacío** (`is_empty_field_value` en `ticket_actions.py`, función pura): clave ausente, `None`, texto
   que queda vacío tras `strip()`, lista vacía y objeto vacío (`{}`). Todo lo demás está lleno: un objeto con datos
   (`{"id": "10000"}` de `resolution`), una lista no vacía, números (también `0`) y booleanos (también `False`).
4. **Qué campos bloquean** (`missing_required_fields(required, values) -> tuple[str, ...]` en `ticket_actions.py`): los
   nombres, en el orden de Jira, de los obligatorios cuyo valor es vacío. Una clave que no cumple `FIELD_KEY_PATTERN` nunca
   se pide, así que no está en `values` y **cuenta como vacía** (bloquea: no se puede comprobar, así que no se escribe). El
   filtro de claves legibles (`readable_field_keys(required)`) también vive en `ticket_actions.py` y usa `FIELD_KEY_PATTERN`
   importado de `client.py`.
5. **Orden en `close_ticket`.** Tras elegir la transición: sin campos obligatorios → sigue directo (cero lecturas extra).
   Con campos: si hay claves legibles, una sola llamada a `get_issue_fields`; si no hay ninguna, no se lee. Luego
   `missing_required_fields`: si hay faltantes → `NEEDS_FIELDS` con esos nombres y nada escrito; si no, comentario y
   transición como hoy.
6. **Si la lectura falla** (`JiraError`, incluido el formato inesperado): `classify_action_error(error,
   ActionStep.TRANSITIONS, False)`, igual que un fallo de `get_transitions`. Nada se escribe y el texto termina en «No se
   hizo ningún cambio en Jira.». No agregamos un paso nuevo a `ActionStep`: para la persona es el mismo momento (preparar la
   transición) y así `action_error_text` no cambia.
7. **`TicketActionOutcome` y `action_error_text`:** sin cambios de forma. `required_fields` sigue siendo
   `tuple[str, ...]` con nombres, pero ahora trae **solo los vacíos**; se ajusta su docstring. `action_error_text` no cambia
   (código ni textos): `ACTION_NEEDS_FIELDS_TEXT` sigue siendo cierto para los campos que de verdad faltan.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: crítica (`T-11`, lectura nueva que arma una URL con datos de Jira). |
| 2 | 2 | Va sola: crítica (`T-11`, decide si se escribe en Jira) y trae la prueba manual del usuario. |

## Etapas

### Etapa 1 — Conservar la clave de los campos y leer sus valores del ticket
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** `get_transitions` conserva clave y nombre de cada campo obligatorio (`JiraRequiredField`) y
agregamos la lectura `get_issue_fields`. `close_ticket` solo se adapta para seguir pasando los nombres a
`TicketActionOutcome`: el comportamiento visible no cambia en esta etapa (sigue bloqueando por cualquier obligatorio).

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — `JiraRequiredField`, `required_fields` con pares, `FIELD_KEY_PATTERN`,
  `ISSUE_FIELDS_PATH` y `get_issue_fields`.
- `src/radar_equipo/messages.py` — `INVALID_FIELD_KEY_MESSAGE` (inglés, sin la clave recibida).
- `src/radar_equipo/jira/incidents.py` — una línea: `required_fields=tuple(field.name for field in …)`.
- `tests/jira_fakes.py` — `FakeJira` acepta `GET /rest/api/3/issue/{clave}` solo con el parámetro `fields`
  (`issue_requests`, `issue_status`, `issue_body`); el `PUT` de etiquetas sigue igual y otros métodos o consultas fallan.
- `tests/unit/test_jira_client.py` — pruebas nuevas y las de `required_fields` (líneas 1784-1842) pasan a comparar pares.
- `AGENTS.md` — sección «Jira».

**Documentación (R-09):**
- `AGENTS.md` «Jira»: en la lista de lo que expone `JiraClient` se suma `get_issue_fields` (lectura); en el párrafo de
  `get_transitions`, `required_fields` pasa a ser `JiraRequiredField` (clave y nombre); se describe `FIELD_KEY_PATTERN` y la
  ruta fija.
- `README.md`: sin cambios de documentación — no cambia nada visible para la persona en esta etapa.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias con `httpx.MockTransport` y `sleep` inyectado; mutación.
- Crítica: sí.
- Casos de prueba (se escriben primero):
  - `get_transitions` con `resolution` (`name` «Resolución», `required: true`) → `required_fields ==
    (JiraRequiredField(key="resolution", name="Resolución"),)`.
  - Campo obligatorio sin `name` (`customfield_9`) → par con clave y nombre `customfield_9`.
  - `required: true` con `hasDefaultValue: true`, o `required: false` → no aparece (las pruebas actuales, con pares).
  - `get_issue_fields("OPS-1", ["summary", "resolution"])` → un solo `GET` a `/rest/api/3/issue/OPS-1` con
    `fields` = `summary,resolution` (sin cuerpo) y devuelve `{"summary": "Algo", "resolution": None}` de la respuesta.
  - Respuesta con claves extra en `fields` → solo vuelven las pedidas; clave pedida ausente → ausente en el resultado.
  - Clave de campo inválida (`"summary,labels"`, `"a b"`, `"../x"`, `"1abc"`, una de 65 caracteres) → `ValueError` y
    **cero peticiones** (`FakeJira` sin `issue_requests`).
  - Lista de claves vacía → `ValueError`, cero peticiones.
  - Clave de issue inválida (`"ops-1"`, `"OPS-1/../x"`) → `ValueError`, cero peticiones.
  - Respuesta sin `fields` o con `fields` que no es objeto → `JiraUnavailableError`.
  - `503` y luego `200` → reintenta una vez y devuelve los valores (reintento normal de lectura); `401`, `403`, `404` →
    `JiraAuthError`, `JiraForbiddenError`, `JiraNotFoundError`.
  - `close_ticket` con un obligatorio sigue respondiendo `NEEDS_FIELDS` con el nombre (la prueba de integración de la línea
    550 sigue verde sin tocarla).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=<base de la tanda> --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`
- Mutación en una copia del scratchpad (`PY-07`): `git archive HEAD | tar -x -C <scratchpad>/mut` y, en esa carpeta,
  `uvx --from 'mutmut<3' mutmut run --paths-to-mutate src/radar_equipo/jira/client.py --runner "env PYTHONPATH=src
  /Users/kuroro/dev/vision-legacy/.venv/bin/python -m pytest -x -q tests/unit/test_jira_client.py"`. El puntaje se mide
  sobre los mutantes de lo nuevo (`_parse_required_fields`, `get_issue_fields`, `FIELD_KEY_PATTERN`). Sin `*.bak`,
  `.mutmut-cache` ni cambios en el árbol al terminar.

**Lista para aprobar cuando:**
- `JiraTransition.required_fields` trae `JiraRequiredField` con `key` y `name`, en el orden de Jira.
- `get_issue_fields` hace exactamente un `GET` a `/rest/api/3/issue/{clave}` con solo el parámetro `fields`, y ninguna
  clave inválida (de issue o de campo) ni una lista vacía genera petición alguna.
- `JiraClient` sigue teniendo exactamente tres escrituras (`set_label`, `add_comment`, `transition_issue`).
- El comportamiento de `close_ticket` no cambia en esta etapa (las pruebas de integración existentes siguen verdes sin
  modificarlas).
- Mutación ≥ 70 % sobre lo nuevo de `client.py`.
- Documentación al día: `AGENTS.md` «Jira» lista `get_issue_fields` entre las lecturas y describe `JiraRequiredField` y
  `FIELD_KEY_PATTERN`; `README.md` sin cambios — nada visible cambia.

### Etapa 2 — Bloquear solo por los campos obligatorios vacíos
**Estado:** ✅ Aprobada (prueba manual del usuario OK)
**Tanda:** 2

**Qué vamos a hacer:** agregamos las reglas puras de «vacío» y de «qué campos faltan» en `ticket_actions.py`, y
`close_ticket` lee los valores antes de decidir `NEEDS_FIELDS` (decisiones 3 a 7). Es la corrección del bug: lleva su
prueba de regresión (`T-05`). Commits con tipo `fix(campos-obligatorios-llenos-E2): 🟢 …`.

**Archivos que se tocan:**
- `src/radar_equipo/jira/ticket_actions.py` — `is_empty_field_value`, `readable_field_keys`, `missing_required_fields`.
- `src/radar_equipo/jira/incidents.py` — bloque de campos en `close_ticket` y docstrings de `close_ticket` y
  `TicketActionOutcome`.
- `tests/unit/test_ticket_actions.py` — reglas puras.
- `tests/integration/test_ticket_actions_service.py` — servicio contra `FakeJira` y SQLite temporal.
- `AGENTS.md` — «Dominio» (párrafo de `close_ticket`, paso 5) y la prueba manual pendiente.
- `README.md` — párrafo «Finalizar o desestimar un ticket».

**Documentación (R-09):**
- `AGENTS.md` «Dominio», párrafo de `IncidentService.close_ticket`: en el paso (5), `needs_fields` solo si la transición
  pide campos obligatorios que **el ticket tiene vacíos** (leídos con `get_issue_fields`, sin lectura extra si no hay
  obligatorios; clave inválida cuenta como vacía; qué es vacío); un fallo de esa lectura es `failed_step=transitions` sin
  escribir. En la prueba manual pendiente del pop up se agrega el caso de esta etapa.
- `README.md`, «Finalizar o desestimar un ticket»: «Si el flujo de Jira pide campos obligatorios en esa transición que el
  ticket tiene vacíos (por ejemplo «Resolución»), la app no puede enviarlos: avisa cuáles son y no cambia nada. Los campos
  que el ticket ya tiene completos (como el resumen) no bloquean.»

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (reglas puras); integración con SQLite temporal (`tmp_path`) y `FakeJira`; regresión; mutación.
- Crítica: sí.
- Casos de prueba (se escriben primero):
  - Unitarias de `is_empty_field_value`: `None`, `""`, `"   "`, `[]`, `{}` → vacío; `"Algo"`, `{"id": "10000"}`,
    `["v1"]`, `0`, `False` → lleno.
  - `missing_required_fields` con `summary` y `resolution` obligatorios y valores `{"summary": "Algo", "resolution":
    None}` → `("Resolución",)`; con ambos llenos → `()`; con la clave ausente de los valores → bloquea; conserva el orden
    de Jira con varios vacíos.
  - `readable_field_keys` con una clave inválida (`"a b"`) → la omite y deja las válidas en orden.
  - **Regresión:** `summary` obligatorio (nombre «Resumen») y lleno en el ticket → un `GET` de campos, comentario (si hay
    observación) y transición; resultado `ok`; la caché se parchea como hoy. Falla sin la corrección (hoy da
    `NEEDS_FIELDS`).
  - `resolution` obligatorio y vacío (`null`) → `NEEDS_FIELDS`, `required_fields == ("Resolución",)`, cero comentarios
    y cero transiciones; caché intacta.
  - Mezcla `summary` lleno + `resolution` vacío → `NEEDS_FIELDS` con solo `("Resolución",)`; el `GET` pidió
    `fields=summary,resolution` en una sola llamada.
  - Lectura fallida (`503` dos veces, `403`, `404`, respuesta sin `fields`) → `failed_step=transitions`,
    `comment_added=False`, `error_kind` según el fallo, cero comentarios y cero transiciones; `action_error_text` termina en
    «No se hizo ningún cambio en Jira.».
  - Sin campos obligatorios → **cero** `GET` de campos (`FakeJira.issue_requests` vacío) y el flujo de siempre.
  - Clave de campo inválida en la respuesta de transiciones (`"a b"`, obligatorio y sin default) → nunca aparece en ninguna
    URL pedida; `NEEDS_FIELDS` con su nombre. Si es la única obligatoria → cero `GET` de campos. Si va junto a `summary`
    lleno → el `GET` pide solo `summary` y igual responde `NEEDS_FIELDS` con el nombre del campo inválido.
  - Orden de las peticiones en el éxito: transiciones → campos → comentario → transición.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1 (pruebas, `diff-cover`, `ruff`, `mypy`).
- Mutación como en la etapa 1, en dos corridas sobre la copia: `--paths-to-mutate src/radar_equipo/jira/ticket_actions.py`
  con el runner `tests/unit/test_ticket_actions.py`, y `--paths-to-mutate src/radar_equipo/jira/incidents.py` con el runner
  `tests/integration/test_ticket_actions_service.py` (SQLite temporal, sin `subprocess`: es la única forma de probar el
  servicio y el runner se limita a ese archivo). El puntaje se mide sobre los mutantes de lo nuevo.
- **Prueba manual del usuario** (`uv run radar-equipo`, Jira real): (1) abrir `/incidents`, buscar el ticket en «En
  Deploy» que falló y pulsar Finalizar; (2) confirmar con y sin observación (en otro ticket de prueba): sale el aviso de
  éxito, el ticket deja la tabla y en Jira queda en «Finalizado» (con el comentario si hubo observación); (3) si algún flujo
  tiene un obligatorio realmente vacío (por ejemplo «Resolución»), el aviso nombra solo ese campo y Jira no cambia.

**Lista para aprobar cuando:**
- Un ticket cuya transición marca `summary` como obligatorio, con resumen lleno, se finaliza (comentario y transición) y la
  caché se parchea.
- Con un obligatorio vacío, `NEEDS_FIELDS` nombra solo los vacíos y no hay ningún `POST` a Jira.
- Sin obligatorios no hay `GET` de campos; con obligatorios hay exactamente uno, después de leer las transiciones y antes de
  cualquier escritura.
- Una clave de campo inválida nunca aparece en una URL y bloquea la acción.
- Un fallo de la lectura de campos responde `failed_step=transitions` sin escribir nada.
- `TicketActionOutcome` y `action_error_text` no cambian de forma ni de textos.
- Mutación ≥ 70 % sobre lo nuevo de `ticket_actions.py` y del bloque de `close_ticket`.
- La prueba manual del usuario pasa (la etapa queda en ✋ hasta entonces).
- Documentación al día: `AGENTS.md` «Dominio» describe la lectura de campos, qué es vacío y el fallo de lectura, y suma el
  caso a la prueba manual; `README.md` dice que solo bloquean los obligatorios vacíos.

## Riesgos y cosas a vigilar
- Un campo de valor raro (por ejemplo un objeto de texto enriquecido ADF vacío, `{"type": "doc", "content": []}`) contaría
  como lleno y Jira rechazaría la transición con un `400`. → No escribimos nada antes de transicionar salvo el comentario:
  en ese caso el aviso ya dice «El comentario se agregó, pero el estado del ticket no cambió» con los detalles de Jira.
  Aceptable y poco probable en campos de pantalla de transición.
- Una clave de campo de Jira con un carácter fuera de `FIELD_KEY_PATTERN` bloquearía siempre. → Es lo seguro (no se escribe
  sin comprobar); el aviso nombra el campo, así que se detectaría y se ampliaría el patrón.
- Una lectura más antes de escribir agrega latencia solo cuando hay obligatorios; sin ellos no cambia nada.

## Fuera de alcance
- Enviar valores de campos en la transición (por ejemplo elegir «Resolución»): la app sigue sin poder hacerlo.
- Cambiar textos de `ui_messages.py` o la forma del pop up.
- Extraer la validación repetida de `ISSUE_KEY_PATTERN` en el cliente (menor pendiente del plan anterior).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261127_campos-obligatorios-llenos.md`.
- Tanda 1 (E1, crítica) — base `22ad838`. E1 APROBADA (reviewer 0.90, test-reviewer 0.93). Cobertura global 99.87 %. Mutación: 0 sobrevivientes en lo nuevo. Menores: el bloque que extrae `data["fields"]` repite el patrón de `get_transitions` (`R-10`; unificar si aparece un tercer caso); `get_issue_fields` debe llamarse siempre con una lista. Tiempos en el reporte.
  - SHA base de la tanda 2: `2f26f09`.
- Tanda 2 (E2, crítica) — base `2f26f09`. E2 APROBADA (reviewer 0.90, test-reviewer 0.95). Cobertura global 99.87 %. Mutación 100 % sobre lo nuevo (un equivalente). Menores: falta un caso de texto lleno con espacios alrededor en `test_a_filled_value_is_not_empty`; `FIELDS_UNAVAILABLE_TEXT` y `required_transitions` declarados a mitad del archivo de integración; `readable_field_keys` se calcula dos veces (costo mínimo). **Pendiente:** la prueba manual del usuario (repetir Finalizar sobre el ticket que falló). Tiempos y retrospectiva en el reporte.
- Prueba manual del usuario (2026-11-27): Finalizar sobre el ticket que antes fallaba por «Resumen» ahora funciona; el ticket quedó «Finalizado».
