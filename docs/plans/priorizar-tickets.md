# priorizar-tickets — Marcar tickets priorizados desde Incidencias Jira

**Rama sugerida:** `feature/priorizar-tickets` (ya creada desde `main`)
**Fecha:** 2026-11-26
**Estado:** ✋ Esperando usuario (prueba manual con Jira real)

## ¿Qué queremos lograr?

Hoy un ticket se prioriza poniéndole a mano, en Jira, la etiqueta `JIRA_PRIORITY_LABEL` (por ejemplo
`LLT_Priorizado`), y Estadísticas ya la cuenta. Queremos que en **Incidencias Jira** (`/incidents`) se vea
qué tickets están priorizados y que, con un botón por fila, se pueda marcar o desmarcar un ticket sin
salir de la app. La marca vive solo en Jira: la app agrega o quita esa etiqueta y no guarda nada propio.

## Lo que sabemos hoy

- **Regla de solo lectura.** `JiraClient` (`src/radar_equipo/jira/client.py:404`, docstring «Read-only client»)
  solo expone `search_issues`, `current_account_id` y `list_project_assignees`. `AGENTS.md` («Jira»: «`jira/client.py`
  es de solo lectura por diseño…») y `docs/architecture/radar-equipo.md` (líneas 19, 40, 53, 66, 102, 163 y el
  riesgo de la línea 311) lo repiten. **Decisión del usuario (2026-11-26):** se rompe esa regla con **una sola**
  operación de escritura acotada: agregar o quitar la etiqueta `JIRA_PRIORITY_LABEL` de un ticket.
- **Peticiones.** `_request` (`client.py:450`) hace como máximo un reintento ante error de red, `5xx` y `429`
  (`MAX_ATTEMPTS = 2`); `401`/`403` → `JiraAuthError`, `400` → `JiraQueryError`, otro código → `JiraUnavailableError`
  sin reintento. Los mensajes viven en `messages.py` y nunca llevan el token.
- **Etiqueta.** `Settings.jira_priority_label` (`config.py:85`) se valida con `LABEL_PATTERN` (`\S{1,255}`);
  `PROJECT_KEY_PATTERN` (`config.py:35`) es `[A-Z][A-Z0-9_]{1,9}`. `JiraIssue.labels` ya llega en la búsqueda
  (`PAYLOAD_VERSION` 7). La comparación «priorizado» vive hoy en `team_summary._has_label` (`team_summary.py:186`),
  con `strip()`/`casefold()` e igualdad exacta.
- **Caché.** `IncidentService._cached_payload` (`incidents.py:586`) guarda un `_Payload` por JQL final en
  `jira_snapshot` (`models.py:101`, como mucho `MAX_CACHED_KEYS = 20` filas). El filtro `open` de Incidencias
  comparte snapshot con `tickets_open` del resumen de Estadísticas. `IncidentTicket` (`incidents.py:135`) se arma
  en `_ticket` y `all_tickets(view)` (`incidents.py:288`) aplana unassigned, personas y `outside`.
- **Pantalla.** `incidents.html` dibuja 8 columnas con `ticket_rows`; `key_cell` y `comment_cell` de
  `components/jira_issues.html` los comparte Historias. El refresco cada 60 s (`div#incidents-refresh`) usa
  `hx-sync="closest .c-card-stack:drop"` y el filtro `hx-sync="closest .c-card-stack:replace"`; la pestaña viaja
  como el radio `incidents-tab` dentro de `#incident-results`. `GET /incidents` responde 200 con
  `forms.alert("danger")` cuando Jira falla (no usa 5xx para eso).
- **Seguridad.** `HostOriginMiddleware` rechaza con `403` un `POST` cuyo `Origin` (o `Referer`) no sea la app.
  En modo red (Docker, `RADAR_HOST=0.0.0.0`) no hay login: decisión del usuario.
- **Patrón sin JS.** La grilla de personas responde `303` a `/settings?...` cuando el `POST` no viene de HTMX
  (`routes_settings.py:152`).

## Decisiones de diseño (fijan el diseño para todas las etapas)

> **Ajustes del usuario (2026-11-26) — prevalecen sobre lo que diga abajo:**
> - Acepta que el cambio quede a nombre del token y con los avisos normales de Jira.
> - Escritura limitada a los tickets visibles en Incidencias (sin exigir `JIRA_PROJECT`). Se puede marcar y desmarcar.
> - **Ubicación y forma de la marca:** la columna va **entre «Estado» y «Creación»** (no en segundo lugar) y muestra **solo una marca: un check bonito**, bien visible, que diga «está priorizado». Nada de insignia de texto ni botones de texto «Priorizar»/«Quitar prioridad».
>   - E1: se agrega el ícono `check` al conjunto cerrado de `icons.html` (con su regla: nombre en la tupla y una rama; sin colores fijos, `currentColor`). La celda dibuja el check en color de éxito (token existente) con texto accesible («Priorizado», por `aria-label`/`title` o texto visualmente oculto con una clase `c-*`) solo en los priorizados; en los demás, la celda queda vacía a la vista. El encabezado de la columna es corto (por ejemplo «Prioridad» o un texto accesible). Solo aparece con Jira y `JIRA_PRIORITY_LABEL`.
>   - E4: **el propio check es el control**: un botón de solo ícono en la misma celda (`c-btn` pequeño o una clase `c-*` nueva solo con tokens), con el check lleno/color de éxito si está priorizado (`aria-label`/`title` «Quitar prioridad», `aria-pressed="true"`) y un check atenuado o de contorno si no lo está (`aria-label`/`title` «Priorizar», `aria-pressed="false"`). Sigue enviando el estado explícito `prioritized=on|off`. El color no es la única pista: el estado va en `aria-pressed` y en el texto accesible.


1. **Operación de escritura única.** `JiraClient.set_label(issue_key, label, present)` hace
   `PUT /rest/api/3/issue/{issue_key}` con `{"update": {"labels": [{"add": label}]}}` o `{"remove": label}`.
   Sin `notifyUsers=false` (Jira exige permiso de administrador para ese parámetro y daría `403`).
   Antes de armar la URL valida `issue_key` con un patrón cerrado nuevo `ISSUE_KEY_PATTERN`
   (`[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}`, en `config.py` junto a `PROJECT_KEY_PATTERN`) y `label` con
   `LABEL_PATTERN`; si no cumplen, `ValueError` sin llamar a Jira. Ningún otro método escribe.
2. **Reintento.** Se reutiliza `_request` con su único reintento: `add`/`remove` de una etiqueta es idempotente
   (agregar una que ya está o quitar una que no está no cambia nada), así que repetir tras un `5xx`, `429` o
   corte de red no puede dejar un estado distinto del pedido. Por eso no hace falta un camino sin reintento.
3. **Errores nuevos sin cambiar las lecturas.** `403` lanza `JiraForbiddenError(JiraAuthError)` y `404` lanza
   `JiraNotFoundError(JiraUnavailableError)`: son subclases, así que las lecturas siguen clasificándose igual.
   La pantalla distingue: 401 credenciales, 403 «sin permiso para editar el ticket», 404 «el ticket no existe o
   no es visible», 400 «Jira rechazó el cambio» (con los mensajes de Jira, como hoy la JQL), red/5xx «Jira no
   está disponible». Nunca se muestra el cuerpo crudo ni el token.
4. **Caché: se parchea, no se borra.** Tras un `PUT` exitoso, el servicio recorre los snapshots exitosos de la
   versión actual (`PAYLOAD_VERSION`, como mucho 20) y, en cada `JiraIssue` con esa clave, agrega o quita la
   etiqueta en `labels`, sin cambiar `fetched_at`. Por qué: (a) la búsqueda `/search/jql` de Jira es de
   consistencia eventual, así que volver a buscar justo después del `PUT` podría traer la etiqueta vieja;
   (b) borrar el snapshot perdería el respaldo de «dato viejo» si Jira cae; (c) no cuesta búsquedas extra; y
   (d) Estadísticas (que comparte la tabla) refleja el cambio en la tarjeta «Tickets priorizados» al instante
   si el ticket está en sus snapshots; si no, cuando su caché venza. `PAYLOAD_VERSION` no cambia.
5. **Ruta.** `POST /incidents/{issue_key}/priority` con los campos de formulario `prioritized`
   (`PriorityState`: `on`/`off`, estado deseado, no «alternar»: dos clics seguidos no se anulan), `filter` e
   `incidents-tab`. Orden de validación y códigos:
   - Sin Jira o sin `JIRA_PRIORITY_LABEL` → `404` (la acción no existe en esa configuración, igual que las rutas
     quitadas como `POST /incidents/refresh`), sin llamar a Jira.
   - Clave que no cumple `ISSUE_KEY_PATTERN`, `prioritized` u `filter` inválidos → `400`, sin llamar a Jira.
   - **Pertenencia:** la clave debe estar en `all_tickets` de la vista de Incidencias del filtro enviado
     (`get_incidents(..., hide_dismissed=True)`, normalmente desde la caché). Si no está → `404`. Así no se puede
     etiquetar por URL un ticket de otro proyecto o fuera de `JIRA_JQL`. Si la vista no se puede armar (Jira caído
     sin dato previo) → página con el error, sin escribir.
   - Fallo de Jira en el `PUT` → página `200` con `forms.alert("danger")` en `#incident-results`, como `GET`
     cuando Jira falla (htmx no intercambia 4xx/5xx y el usuario no vería el aviso).
   - Éxito con HTMX → página completa `200` (htmx toma `#incident-results`) con un `forms.alert("success")`;
     sin HTMX → `303` a `/incidents?filter=…&incidents-tab=…` (solo valores ya validados: filtro del enum y
     pestaña solo si es una clave de la vista).
6. **UI.** Columna nueva **Prioridad**, segunda (tras Clave), solo en Incidencias y solo con
   `JIRA_PRIORITY_LABEL` y Jira configurados (si no, la tabla sigue con 8 columnas). Contiene la insignia de texto
   `c-badge c-badge--caution` «Priorizado» en los marcados (texto visible, no solo color) y, en la etapa 4, un
   `form` con `forms.button` `sm` («Priorizar» → `success-soft`, «Quitar prioridad» → `danger-soft`) y un
   `aria-label` con la clave. Sin íconos nuevos (el conjunto de `icons.html` no cambia). `key_cell` y Historias
   no cambian.
7. **HTMX del botón.** El `form` lleva `hx-post`, `hx-target`/`hx-select="#incident-results"`,
   `hx-swap="outerHTML"`, `hx-push-url="false"`, `hx-include="#incident-results input[name='incidents-tab']:checked"`
   (solo el radio marcado: incluir todo `#incident-results` arrastraría los campos de todas las filas) y
   `hx-sync="closest .c-card-stack:replace"` (cancela un refresco en vuelo; el refresco, con `drop`, se descarta
   mientras el `POST` está en curso). El `filter` va como campo oculto con `selected_filter` de la respuesta.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: es la base de lectura; las etapas siguientes son críticas y no pueden compartir tanda. |
| 2 | 2 | Va sola: crítica (escritura en Jira, `T-11`). |
| 3 | 3 | Va sola: crítica (escritura en Jira y consistencia de la caché, `T-11`). |
| 4 | 4 | Va sola: crítica (autorización de la ruta y `Origin`, `T-11`) y trae prueba manual del usuario. |

## Etapas

### Etapa 1 — Marca «Priorizado» en la grilla de Incidencias
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** movemos la comparación de etiquetas a una función pública compartida y la usamos para
que cada `IncidentTicket` sepa si está priorizado. La grilla muestra la columna Prioridad con la insignia. Solo
lectura: todavía no hay botón.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — función pública `has_label(labels, label) -> bool` (`strip()`/`casefold()`,
  igualdad exacta, como `is_dismissed_status`); `IncidentTicket.prioritized: bool = False`, que `_ticket` calcula
  con `settings.jira_priority_label` (`False` sin etiqueta). No se guarda: `PAYLOAD_VERSION` sigue en 7.
- `src/radar_equipo/jira/team_summary.py` — `_has_label` usa `has_label` (R-10), sin cambiar su comportamiento.
- `src/radar_equipo/web/routes_incidents.py` — publica `priority_enabled` (Jira y etiqueta configurados).
- `src/radar_equipo/web/templates/incidents.html` — columna Prioridad (encabezado y celda `c-nowrap`) solo con
  `priority_enabled`; insignia `c-badge c-badge--caution` con `ui.PRIORITIZED_BADGE_TEXT`; sin marca, `EMPTY_CELL_TEXT`.
- `src/radar_equipo/web/ui_messages.py` — `PRIORITY_HEADING` («Prioridad»), `PRIORITIZED_BADGE_TEXT` («Priorizado»).
- `src/radar_equipo/web/static/app.css` — recompilado (cambia el sello por la plantilla).
- Pruebas: `tests/unit/test_team_summary.py` (sin cambios de comportamiento; solo si hace falta), pruebas nuevas en
  `tests/integration/test_incidents.py` y `tests/web/test_incidents_web.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Interfaz» (párrafo de la tabla de Incidencias: 9 columnas con etiqueta, la columna Prioridad y su
  insignia) y «Dominio» (`IncidentTicket.prioritized`, `has_label` compartida por `team_summary`).
- `README.md` — sección de **Incidencias Jira**: los tickets con `JIRA_PRIORITY_LABEL` muestran «Priorizado»; fila
  de `JIRA_PRIORITY_LABEL` en la tabla de variables menciona también Incidencias.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`has_label`), integración con base SQLite temporal (servicio con caché), componente
  web (`TestClient`, HTML con `tests/html_tree.py`).
- Crítica: no (solo lectura y presentación).
- Casos de prueba (se escriben primero):
  - `has_label(("LLT_Priorizado",), "LLT_Priorizado")` → `True`.
  - `has_label((" llt_priorizado ",), "LLT_Priorizado")` → `True` (normaliza ambos lados).
  - `has_label(("LLT_Priorizado_viejo",), "LLT_Priorizado")` → `False` (nunca subcadena).
  - `has_label((), "LLT_Priorizado")` → `False`.
  - Servicio con etiqueta configurada y un issue con `labels=["LLT_Priorizado"]` → `ticket.prioritized is True`;
    otro sin la etiqueta → `False`.
  - Servicio sin `JIRA_PRIORITY_LABEL` y issue con la etiqueta → `prioritized is False`.
  - Ticket priorizado en la pestaña `outside` → también `prioritized is True`.
  - Web con etiqueta: la tabla tiene 9 `th`, el segundo es «Prioridad»; la fila priorizada tiene
    `span.c-badge.c-badge--caution` con texto exacto «Priorizado»; la no priorizada muestra `EMPTY_CELL_TEXT`.
  - Web sin etiqueta: 8 `th`, sin «Prioridad» ni `c-badge--caution` en la página.
  - Web sin Jira: sin columna (sigue el texto de no configurado).
  - `/history` con etiqueta configurada y una historia etiquetada: sin columna Prioridad ni insignia (Historias no cambia).
  - Estadísticas: la prueba existente de «Tickets priorizados» sigue verde (caracterización tras el cambio de `_has_label`).
  - `test_build_css.py` y `test_template_classes.py` verdes (sello y clases permitidas).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`.
- `uv run python tools/build_css.py` sin diferencias tras compilar.

**Lista para aprobar cuando:**
- `IncidentTicket.prioritized` es `True` solo si una etiqueta del issue coincide con `JIRA_PRIORITY_LABEL` tras
  `strip()`/`casefold()`, y `False` sin la variable.
- `team_summary` ya no tiene su propia comparación: usa `has_label` y sus pruebas pasan sin cambios.
- Con la etiqueta, `/incidents` muestra la columna «Prioridad» en segunda posición con la insignia «Priorizado» en
  los tickets marcados; sin la etiqueta o sin Jira, la tabla queda como antes (8 columnas).
- `/history` y `/stats` no cambian.
- `static/app.css` recompilado y su prueba de sello en verde.
- Documentación al día: `AGENTS.md` («Interfaz» y «Dominio») y `README.md` (Incidencias Jira y la variable)
  describen la marca.

### Etapa 2 — Escritura acotada de la etiqueta en el cliente de Jira
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** agregamos `JiraClient.set_label` (decisiones 1 a 3), el patrón de clave de issue y las
dos subclases de error. Actualizamos la regla de solo lectura en `AGENTS.md` y en la arquitectura.

**Archivos que se tocan:**
- `src/radar_equipo/config.py` — `ISSUE_KEY_PATTERN` y `INVALID_ISSUE_KEY_MESSAGE` (junto a `PROJECT_KEY_PATTERN`).
- `src/radar_equipo/jira/client.py` — `ISSUE_PATH = "/rest/api/3/issue/{issue_key}"`, `LABEL_ADD_OPERATION`/
  `LABEL_REMOVE_OPERATION`, `FORBIDDEN_STATUS = 403`, `NOT_FOUND_STATUS = 404`, `JiraForbiddenError(JiraAuthError)`,
  `JiraNotFoundError(JiraUnavailableError)` lanzadas desde `_request`, y `set_label(issue_key, label, *, present) -> None`.
  El docstring de la clase pasa a «Jira client: reads, plus one bounded write (the priority label)».
- `src/radar_equipo/messages.py` — `JIRA_FORBIDDEN_MESSAGE`, `JIRA_NOT_FOUND_MESSAGE` (en inglés, sin datos del token).
- `tests/jira_fakes.py` — `FakeJira` acepta `PUT` solo en `/rest/api/3/issue/<clave>` (lista blanca) y registra
  `label_requests`, con estado y cuerpo de respuesta configurables; cualquier otro método o ruta sigue fallando.
- `tests/unit/test_jira_client.py`, `tests/unit/test_config.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Jira»: la viñeta «`jira/client.py` es de solo lectura por diseño» pasa a «solo lectura salvo
  `set_label`, única escritura (decisión del usuario, 2026-11-26): solo agrega o quita `JIRA_PRIORITY_LABEL`; no se
  agregan otras escrituras», con la validación de clave y etiqueta, la idempotencia del reintento y los errores.
- `docs/architecture/radar-equipo.md` — líneas 19, 40, 53, 66, 102, 163 y el riesgo de la 311: «solo lectura» pasa
  a «lectura y una escritura acotada (etiqueta de prioridad)», con una nota fechada 2026-11-26 y el motivo (marcar
  priorizados desde Incidencias); el riesgo del token pasa a «el código solo usa endpoints de lectura y un `PUT` de
  etiquetas validado».
- `README.md` — sin cambios en esta etapa: todavía no hay comportamiento visible (llega en la etapa 4).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias con `httpx.MockTransport` (lista blanca de rutas y método `PUT` explícito) y `sleep`
  inyectado; mutación.
- Crítica: **sí** (escritura en Jira). Mutación con `mutmut` sobre una copia en el scratchpad (`PY-07`), ≥ 70 % en
  `client.py` (las funciones tocadas) y `config.py` (el patrón), solo con `tests/unit/test_jira_client.py` y
  `tests/unit/test_config.py`.
- Casos de prueba (se escriben primero), una aserción por valor fijado:
  - `set_label("OPS-12", "LLT_Priorizado", present=True)` → una petición: método `PUT`, ruta
    `/rest/api/3/issue/OPS-12`, cuerpo exacto `{"update": {"labels": [{"add": "LLT_Priorizado"}]}}`, sin query string
    (sin `notifyUsers`), cabecera `Authorization` Basic con las credenciales de la configuración.
  - `present=False` → cuerpo exacto `{"update": {"labels": [{"remove": "LLT_Priorizado"}]}}`.
  - Respuesta `204` → devuelve `None` y no hay más peticiones (ni `/myself`, ni búsquedas).
  - Clave inválida (`"ops-1"`, `"OPS-0"`, `"OPS-1/../x"`, `"OPS-1?x=1"`, `""`, `"A-1"`, `"ABCDEFGHIJK-1"`) → `ValueError`
    con `INVALID_ISSUE_KEY_MESSAGE` y **cero** peticiones (un caso parametrizado por clave).
  - Borde de clave válida: `"AB-1"` y `"ABCDEFGHIJ-9999999999"` → aceptadas.
  - Etiqueta inválida (`"con espacio"`, `""`, 256 caracteres) → `ValueError` con `INVALID_PRIORITY_LABEL_MESSAGE` y cero peticiones.
  - `401` → `JiraAuthError` (no `JiraForbiddenError`), sin reintento.
  - `403` → `JiraForbiddenError` con `JIRA_FORBIDDEN_MESSAGE`, que además es `JiraAuthError`; una sola petición.
  - `404` → `JiraNotFoundError` con `JIRA_NOT_FOUND_MESSAGE`, que además es `JiraUnavailableError`; una sola petición.
  - `400` con `errorMessages`/`errors` → `JiraQueryError` con esos detalles; una sola petición.
  - Error de red dos veces → `JiraUnavailableError` con `JIRA_NETWORK_REASON`, dos peticiones y un `sleep`.
  - `503` y luego `204` → éxito con dos peticiones (reintento idempotente).
  - `429` con `Retry-After: 5` y luego `204` → `sleep(5)` y éxito.
  - Ningún mensaje de error contiene el token ni el cuerpo de la respuesta (aserción sobre `str(error)`).
  - Lecturas: `search_issues` ante `403` sigue lanzando una `JiraAuthError` y ante `404` una `JiraUnavailableError`
    (regresión de las subclases).
  - `FakeJira` rechaza un `PUT` a otra ruta y un `DELETE`/`POST` a la ruta del issue (la prueba falla).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Los comandos de la etapa 1 (pytest con cobertura, `diff-cover`, `ruff`, `mypy`).
- `mutmut` sobre la copia en el scratchpad, sin dejar `*.bak`, `.mutmut-cache` ni cambios en el árbol.

**Lista para aprobar cuando:**
- `JiraClient` tiene exactamente un método que escribe (`set_label`) y solo usa `PUT /rest/api/3/issue/{clave}`
  con el cuerpo `update.labels` de una sola operación.
- Una clave o etiqueta inválida lanza `ValueError` antes de cualquier petición.
- `403`, `404`, `400`, `401` y red dan los errores descritos; las lecturas se clasifican igual que antes.
- Ningún mensaje expone el token ni el cuerpo de Jira.
- Mutación ≥ 70 % en lo tocado.
- Documentación al día: `AGENTS.md` («Jira») y `docs/architecture/radar-equipo.md` describen la única escritura,
  con fecha y motivo; `README.md` sin cambios de documentación — aún no hay comportamiento visible.

### Etapa 3 — Servicio: marcar en Jira y parchear la caché
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** agregamos `IncidentService.set_priority(issue_key, prioritized) -> PriorityOutcome` que llama
a `set_label` con `JIRA_PRIORITY_LABEL` y, si Jira acepta, parchea los snapshots (decisión 4). Devuelve un resultado
cerrado (`ok` o el tipo de error), sin excepciones hacia la web.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — `PriorityErrorKind` (`StrEnum`: `not_configured`, `auth`, `forbidden`,
  `not_found`, `rejected`, `unavailable`), `PriorityOutcome` (dataclass: `error_kind`, `error_message` con solo los
  detalles de Jira para `rejected`), `set_priority` y `_patch_snapshots(issue_key, label, present)`. Usa `has_label`
  para quitar todas las variantes normalizadas y para no duplicar al agregar.
- `tests/integration/test_incidents.py` (o un archivo nuevo `tests/integration/test_priority.py`).

**Documentación (R-09):**
- `AGENTS.md` — «Dominio»: `set_priority`, el parche de la caché (solo snapshots exitosos de `PAYLOAD_VERSION`, sin
  tocar `fetched_at`, también los del resumen de Estadísticas) y por qué no se invalida (consistencia eventual de
  la búsqueda, respaldo de dato viejo).
- `README.md` — sin cambios de documentación — todavía no hay botón (llega en la etapa 4).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con SQLite temporal (`tmp_path`) y `FakeJira`; mutación.
- Crítica: **sí** (escritura en Jira y consistencia de lo que ve el usuario). Mutación ≥ 70 % sobre `set_priority` y
  `_patch_snapshots`, con estas pruebas.
- Casos de prueba (se escriben primero):
  - Snapshot `open` con `OPS-1` sin etiqueta; `set_priority("OPS-1", True)` → un `PUT` con `add`; luego
    `get_incidents(OPEN)` **sin nuevas búsquedas** devuelve `OPS-1` con `prioritized is True` y el mismo `fetched_at`.
  - Snapshot con `labels=["llt_priorizado", "otra"]`; `set_priority(..., False)` → `labels == ["otra"]` (quita la
    variante normalizada y conserva el resto en su orden).
  - Agregar cuando ya está (`["LLT_Priorizado"]`) → la lista no se duplica.
  - Dos snapshots que contienen `OPS-1` (filtro `open` y `current_month`) → ambos parcheados; un tercero sin
    `OPS-1` → `issues_json` idéntico byte a byte.
  - Snapshot de `tickets_open` del resumen (misma JQL que `open`) → `get_summary_issues` cuenta el ticket como
    priorizado sin buscar (la tarjeta de Estadísticas lo refleja).
  - Snapshot fallido (`success=False`) y snapshot de otra versión (`version=6`) → sin cambios.
  - Sin Jira (`client=None`) → `not_configured`, cero peticiones; sin `JIRA_PRIORITY_LABEL` → `not_configured`, cero peticiones.
  - Jira `403` → `forbidden`; `401` → `auth`; `404` → `not_found`; `400` → `rejected` con los detalles; red → `unavailable`.
    En todos, la caché queda igual (bytes de `issues_json` y `fetched_at`).
  - Clave inválida → el `ValueError` del cliente se propaga (la ruta valida antes; aquí se fija el contrato).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1; `mutmut` en copia del scratchpad.

**Lista para aprobar cuando:**
- Tras un `PUT` exitoso, todos los snapshots exitosos de la versión actual que contienen la clave reflejan la
  etiqueta pedida, sin búsquedas nuevas ni cambio de `fetched_at`; los demás quedan intactos.
- Un fallo de Jira no toca la caché y devuelve el tipo de error correcto.
- Sin Jira o sin etiqueta no se llama a Jira.
- Mutación ≥ 70 %.
- Documentación al día: `AGENTS.md` («Dominio») describe `set_priority` y el parche; `README.md` sin cambios de
  documentación — aún no hay botón.

### Etapa 4 — Ruta `POST` y botón por fila en Incidencias
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapas 1, 2 y 3.

**Qué vamos a hacer:** agregamos la ruta (decisión 5) y el botón en la celda Prioridad (decisiones 6 y 7), con
mensajes en español para cada error.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `PRIORITY_PATH = "/incidents/{issue_key}/priority"`, `PriorityState`
  (`StrEnum` `on`/`off`), `set_ticket_priority` (validación en el orden de la decisión 5, `303` sin `HX-Request`,
  página con alerta con HTMX), `priority_form_attrs`/contexto para el botón (`priority_path(ticket)`).
- `src/radar_equipo/jira/connection.py` — `priority_error_text(outcome)`: texto en español por `PriorityErrorKind`.
- `src/radar_equipo/web/ui_messages.py` — `PRIORITIZE_BUTTON` («Priorizar»), `UNPRIORITIZE_BUTTON` («Quitar
  prioridad»), `PRIORITY_BUTTON_LABEL` («Priorizar {key}» / «Quitar prioridad de {key}»), `PRIORITY_SAVED_TEXT`,
  `PRIORITY_FORBIDDEN_TEXT`, `PRIORITY_NOT_FOUND_TEXT`, `PRIORITY_REJECTED_TEXT`, `PRIORITY_UNAVAILABLE_TEXT`,
  `PRIORITY_NOT_AVAILABLE_TEXT`, `PRIORITY_TICKET_NOT_IN_VIEW_TEXT`, `INVALID_ISSUE_KEY_TEXT`.
- `src/radar_equipo/web/templates/incidents.html` — en la celda Prioridad, un `form.c-inline-form` con
  `forms.hidden_fields` (`filter`, `prioritized`) y `forms.button(..., size="sm")`; alerta de éxito o error dentro
  de `#incident-results`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_incidents_web.py` (o `tests/web/test_incidents_priority_web.py`), `tests/web/test_security_middleware.py`.

**Documentación (R-09):**
- `AGENTS.md` — «Interfaz» (botón, atributos HTMX, convivencia con el refresco y la pestaña), «Seguridad» (la ruta,
  validación de clave, pertenencia a la vista, `Origin`) y «Configuración» (sin `JIRA_PRIORITY_LABEL` no hay botón y
  la ruta responde `404`).
- `README.md` — **Incidencias Jira**: cómo priorizar y quitar prioridad, que el cambio se hace en Jira con el token
  configurado (queda a nombre de esa cuenta y Jira puede notificar a los observadores), permisos necesarios
  («Editar issues»); **Docker en la red local**: cualquiera en la red puede marcar o desmarcar tickets en Jira.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`, request → response), componente (HTML), mutación.
- Crítica: **sí** (autorización de qué ticket se puede escribir y protección `Origin`). Mutación ≥ 70 % sobre
  `set_ticket_priority` y sus ayudantes, con las pruebas web de la etapa.
- Casos de prueba (se escriben primero), un caso por estado degradado:
  - Feliz con HTMX: `POST /incidents/OPS-1/priority` (`prioritized=on`, `filter=open`, `incidents-tab=unassigned`,
    `HX-Request`, `Origin` propio) → `200`, un `PUT` con `add`, `#incident-results` contiene
    `c-alert--success` con `PRIORITY_SAVED_TEXT`, la fila `OPS-1` muestra «Priorizado» y el botón «Quitar prioridad», y
    la pestaña `unassigned` queda marcada.
  - Feliz sin HTMX → `303` con `Location` exacto `/incidents?filter=open&incidents-tab=unassigned`.
  - `prioritized=off` → `PUT` con `remove` y la insignia desaparece.
  - Sin Jira → `404` y cero peticiones. Sin `JIRA_PRIORITY_LABEL` → `404` y cero peticiones.
  - Clave inválida (`ops-1`, `OPS-1%2F..`) → `400`, cero `PUT`.
  - `prioritized=maybe` → `400`; `filter=week` → `400`; ambos sin `PUT`.
  - Clave válida que no está en la vista del filtro (`OTHER-9`) → `404`, cero `PUT`.
  - Ticket desestimado (oculto en la vista) → `404`, cero `PUT`.
  - Jira `403` → `200` con `c-alert--danger` y el texto exacto `PRIORITY_FORBIDDEN_TEXT`; `404` →
    `PRIORITY_NOT_FOUND_TEXT`; `400` → `PRIORITY_REJECTED_TEXT` con los detalles; red → `PRIORITY_UNAVAILABLE_TEXT`; en
    todos la insignia no cambia y la página no contiene el token.
  - Jira caído sin snapshot al verificar pertenencia → página con el error de Jira y cero `PUT`.
  - `Origin` ajeno → `403` del middleware y cero `PUT`; sin `Origin` ni `Referer` → `403`.
  - `GET /incidents/OPS-1/priority` → `405` (nunca escribe por `GET`).
  - HTML del botón: `form` con `method="post"`, `action` y `hx-post` exactos `/incidents/OPS-1/priority`,
    `hx-target="#incident-results"`, `hx-select="#incident-results"`, `hx-swap="outerHTML"`, `hx-push-url="false"`,
    `hx-include="#incident-results input[name='incidents-tab']:checked"`, `hx-sync="closest .c-card-stack:replace"`,
    campo oculto `filter` igual al filtro de la respuesta y `prioritized` `on`/`off` según el ticket; botón
    `c-btn--success-soft`/`c-btn--danger-soft` `c-btn--sm` con `aria-label` que incluye la clave. Una aserción por atributo.
  - Sin etiqueta: ningún `form` con `/priority` en la página.
  - `div#incidents-refresh` sigue con sus atributos sin cambios (regresión del refresco).
  - `test_template_classes.py` y `test_build_css.py` en verde.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos de la etapa 1; `mutmut` en copia del scratchpad.
- **Prueba manual del usuario** (`uv run radar-equipo`, Jira real con un ticket de prueba): (1) abrir `/incidents`,
  elegir la pestaña de una persona; (2) pulsar «Priorizar» en un ticket: aparece «Priorizado», sale el aviso de éxito
  y la pestaña no cambia; (3) en Jira, el ticket tiene `LLT_Priorizado`; (4) pulsar «Quitar prioridad»: la marca se va
  y Jira ya no tiene la etiqueta; (5) esperar un refresco (~60 s): la marca sigue coherente; (6) abrir `/stats`: la
  tarjeta «Tickets priorizados» refleja el cambio (o lo hará al vencer la caché si el ticket no estaba en ella).

**Lista para aprobar cuando:**
- `POST /incidents/{clave}/priority` escribe en Jira solo si hay Jira y etiqueta, la clave cumple
  `ISSUE_KEY_PATTERN`, el estado y el filtro son válidos y el ticket está en la vista; cada degradado responde el
  código y el texto fijados en la decisión 5, sin `PUT`.
- `Origin` ajeno → `403` sin escribir; `GET` → `405`.
- Con HTMX la grilla se actualiza en su lugar conservando filtro y pestaña; sin HTMX, `303` a la URL con filtro y pestaña.
- Los errores de Jira se ven como alerta en español sin token ni cuerpo crudo.
- Mutación ≥ 70 %; prueba manual del usuario hecha.
- Documentación al día: `AGENTS.md` («Interfaz», «Seguridad», «Configuración») y `README.md` (Incidencias Jira y
  Docker en la red local) describen el botón, la ruta y el riesgo de la red sin login.

## Riesgos y cosas a vigilar

- **Se rompe la garantía de solo lectura** → una sola escritura, con clave y etiqueta validadas por patrón,
  ruta fija, cuerpo de una sola operación y prueba de que no hay más métodos de escritura. Decisión del usuario, fechada.
- **Modo red sin login** → cualquiera que alcance la app puede marcar o desmarcar tickets (dentro de `JIRA_JQL`) a
  nombre del token. Se documenta en `README.md`; la pertenencia a la vista limita el alcance a tickets del equipo.
- **CSRF** → `HostOriginMiddleware` exige `Origin`/`Referer` propio en el `POST`; la acción nunca va por `GET`.
- **Consistencia eventual de la búsqueda de Jira** → el parche de la caché evita que la marca «salte» al instante;
  si al vencer el TTL Jira todavía no indexó, podría verse un refresco con el estado viejo unos segundos.
- **Notificaciones de Jira** → editar etiquetas puede notificar a observadores; no se usa `notifyUsers=false` porque
  exige permiso de administrador. Se documenta.
- **Token sin permiso de edición** → `403` con un mensaje claro; no rompe la lectura.
- **Doble clic o clic durante un refresco** → el estado se envía explícito (`on`/`off`), así que repetir no invierte;
  `hx-sync` con `replace` cancela el refresco en vuelo.

## Fuera de alcance

- Marcar desde Historias, Estadísticas o el correo.
- Otras escrituras en Jira (comentarios, transiciones, asignación) o editar otras etiquetas.
- Guardar la marca en la base local o un historial de quién marcó.
- Íconos nuevos en `icons.html`.
- Login o roles para el modo red.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261126_priorizar-tickets.md`.
- Tanda 1 (E1) — base `6455189`. E1 APROBADA (reviewer 0.88, test-reviewer 0.95). Cobertura global 99.83 %. Implementada según los ajustes del usuario: columna «Prioridad» entre Estado y Creación (índice 3), solo un check (`icons.html` suma `check`) con `text-success` y texto accesible `PRIORITIZED_TEXT`; **no** hay insignia `c-badge--caution` ni `EMPTY_CELL_TEXT` en la celda (el cuerpo de la E1 y la decisión 6 quedan superados por los ajustes; E4 debe partir de esto). Menores: el `th` «Prioridad» sin `c-cell-center`; `team_summary._has_label` es un envoltorio de una línea. Tiempos en el reporte.
  - SHA base de la tanda 2: `1e7f715`.
- Tanda 2 (E2, crítica) — base `1e7f715`. E2 APROBADA tras 1 rechazo (ronda 1: test-reviewer RECHAZADA 0.90 por la rama no reintentable de `_request` sin prueba; reviewer 0.88. Ronda 2: reviewer 0.90, test-reviewer 0.90). Cobertura global 99.84 %. Mutación 22/22. Menores: un 400 de `set_label` llega como `JiraQueryError` con texto de «query» (resolver en E4 si se muestra); patrón de clave repetido en el doble de pruebas; `mutmut` no está en las dependencias de desarrollo. Tiempos en el reporte.
  - SHA base de la tanda 3: `48c2fe0`.
- Tanda 3 (E3, crítica) — base `48c2fe0`. E3 APROBADA (reviewer 0.87, test-reviewer 0.90). Cobertura global 99.84 %. Mutación 36/40. Desvíos aceptados: `set_priority(issue_key, prioritized, jira_filter)`; `not_in_view` y `view_error` en `PriorityErrorKind`; una vista servida como dato viejo permite escribir. Menores: desmarcar envía `remove` solo del texto exacto de la etiqueta, pero la caché quita todas las variantes normalizadas (corregir en E4: quitar en Jira cada variante presente); falta prueba «sin Jira con etiqueta definida» (guardas `client`/`jira_jql`); parche de snapshots no atómico frente a un refresco concurrente; fallo de la base tras un `PUT` exitoso se propaga (la E4 debe mostrarlo bien). Tiempos en el reporte.
  - SHA base de la tanda 4: `d2a6eb3`.
- Tanda 4 (E4, crítica) — base `d2a6eb3`. reviewer REVISIÓN MANUAL (0.85) por ser la primera escritura en Jira sin login en modo red; el usuario aprobó el riesgo expresamente (2026-11-26). test-reviewer APROBADA (0.93). E4 APROBADA. Incluye menores de E3 (variantes al desmarcar, guardas sin Jira, `cache_updated`). Cobertura global 99.84 %. Mutación 83/92. Menores: `detail` 4xx en español (unificar criterio con `messages.py`); README dice que sin JS se conserva la pestaña si se envió (nunca se envía); «cancela y viceversa» no es simétrico en AGENTS.md; botones sin la clave en el nombre accesible; 404 sin intercambio si el ticket sale de la vista; literal `'incidents-tab'` en `hx-include`. Pendiente del usuario: prueba manual con Jira real. Tiempos en el reporte.
