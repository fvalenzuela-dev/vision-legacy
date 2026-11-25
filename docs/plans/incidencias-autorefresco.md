# incidencias-autorefresco — Incidencias Jira se recarga sola cada minuto

**Rama sugerida:** `feature/incidencias-autorefresco`
**Fecha:** 2026-11-25
**Estado:** ✋ Esperando usuario (prueba manual en el navegador)

## ¿Qué queremos lograr?
Que la pantalla **Incidencias Jira** (`/incidents`) se recargue sola cada minuto mientras está abierta, sin que el usuario pierda el filtro ni la pestaña de persona que estaba mirando. No cambia la caché de Jira: los datos nuevos aparecen cuando la caché vence (`JIRA_CACHE_TTL_MIN`), igual que hoy; el refresco solo vuelve a pedir la pantalla.

## Lo que sabemos hoy
- `incidents.html:46-48`: el formulario del filtro ya usa HTMX (`hx-get`, `hx-trigger="change"`, `hx-target`/`hx-select="#incident-results"`, `hx-swap="outerHTML"`, `hx-push-url="true"`). `/incidents` no tiene parcial: responde la página completa y `hx-select` toma solo `#incident-results`.
- `components/forms.html:63-75`: la macro `tabs(legend, name, items)` marca siempre el **primer** radio (`loop.first`). Por eso, al reemplazar `#incident-results`, se pierde la pestaña elegida. La usan Incidencias y Historias a través de `jira_issues.results` (`components/jira_issues.html:18-26`).
- `routes_incidents.py`: `TABS_NAME = "incidents-tab"` (nombre de los radios), `issues_page_context` arma `tab_items` con `incident_tabs(view)`; `show_incidents` valida el filtro con `parse_offered_filter` y responde `400` con otro valor. `routes_history.py` reutiliza `issues_page_context` con `TABS_NAME = "history-tab"`.
- Claves de pestaña cerradas (`jira/incidents.py:45-47`): `person-<id>` (solo personas activas), `unassigned` (siempre) y `outside` (solo si hay tickets fuera del catálogo o de inactivas). Sin vista `OK` no hay pestañas.
- `static/htmx.min.js` es htmx `2.0.11` con `allowEval:true` por defecto, y no hay CSP en la app (`grep` de `Content-Security`/`csp` en `src/` sin resultados): htmx puede evaluar filtros de disparador `[...]`.
- htmx 2 no intercambia respuestas `4xx`/`5xx` (`responseHandling` por defecto: `[45]..` con `swap:false`) ni errores de red (`htmx:sendError`): el contenido anterior se queda.
- `layout.html` fija `historyRestoreAsHxRequest: false` en `htmx-config`.
- Las pruebas web viven en `tests/web/test_incidents_web.py` (ya prueba los radios: línea ~627, "solo el primero marcado"), `tests/web/test_history_web.py` y `tests/web/test_components_web.py` (macros).
- Seguridad: `/incidents` es `GET` detrás de `HostOriginMiddleware`; ningún texto del navegador entra en la JQL (`jira/jql.py`).

## Decisiones de diseño
Fijadas aquí para que las dos etapas las apliquen sin reabrirlas.

1. **Solo HTMX, sin JavaScript propio.** Un `div` oculto (`hidden`) dentro de la tarjeta "Tickets de Jira" pero **fuera** de `#incident-results` (así no se reemplaza a sí mismo ni reinicia su temporizador) lleva:
   - `hx-get="{{ incidents_path }}"`
   - `hx-trigger="every {{ refresh_seconds }}s [document.visibilityState === 'visible']"`
   - `hx-include="#incidents-filter-form, #incident-results"` (filtro elegido y radio marcado)
   - `hx-target="#incident-results"`, `hx-select="#incident-results"`, `hx-swap="outerHTML"`
   - `hx-push-url="false"` explícito: el refresco no toca el historial (y no hereda nada aunque alguien mueva el `div`).
   - `hx-sync="closest .c-card-stack:drop"`.
   Por qué un `div` aparte y no `change, every 60s` en el formulario: el formulario hace `hx-push-url="true"` y ensuciaría el historial en cada refresco.
2. **Intervalo fijo** `INCIDENTS_REFRESH_SECONDS = 60` en `routes_incidents.py`, publicado como `refresh_seconds` en el contexto. Sin variable de entorno.
3. **Pausa con la pestaña del navegador oculta** mediante el filtro `[document.visibilityState === 'visible']`. Por qué: no gastar peticiones con la ventana en segundo plano; htmx lo evalúa (allowEval activo, sin CSP). Al volver, el siguiente tic (≤ 60 s) recarga. No agregamos el disparador `visibilitychange` para mantenerlo mínimo.
4. **Sin peticiones encimadas.** El refresco usa `hx-sync="closest .c-card-stack:drop"` (si hay una petición en curso en ese ámbito, el tic se descarta) y el formulario del filtro pasa a `hx-sync="closest .c-card-stack:replace"` (si el usuario filtra durante un refresco, gana el filtro y se aborta el refresco). Ambos comparten el `div.c-card-stack` como ámbito.
5. **Errores no reemplazan nada.** Nos apoyamos en el comportamiento por defecto de htmx 2 (no intercambia `4xx`/`5xx` ni errores de red); no cambiamos `responseHandling`. Jira caído responde `200` con el aviso de dato viejo o el error, como hoy: eso sí se intercambia y es correcto.
6. **Conservar la pestaña con el parámetro `incidents-tab`.** Se usa el **nombre actual de los radios** (`TABS_NAME`) como nombre del parámetro en lugar de `tab`: así `hx-include` envía el radio marcado tal cual, sin renombrar radios ni ids (que ya prueban las pruebas y el CSS de pestañas). El servidor lo lee con `Query(alias=TABS_NAME)` y una función pura `selected_tab_key(tab_items, raw_tab)` devuelve la clave si está entre las claves de `tab_items` de **esta** respuesta, y si no, la primera (o `None` sin pestañas). Nunca `400` por la pestaña. El valor crudo no se escribe en la página ni entra en la JQL ni en la clave de caché: solo se compara con claves generadas por el servidor.
7. **La macro `tabs` gana `selected=none`.** Con `none` marca el primero (Historias no cambia); con una clave, marca ese radio. `jira_issues.results` gana `selected_tab=none` al final y lo pasa a `tabs`. Historias no lo envía.
8. **El filtro también conserva la pestaña:** el formulario agrega `hx-include="#incident-results"`. Como el formulario hace `hx-push-url`, la URL queda con `?filter=…&incidents-tab=…` y una recarga del navegador vuelve a esa pestaña (si sigue existiendo). Hacer clic en otra pestaña no cambia la URL (sigue sin JS); se documenta.
9. **Se dibuja siempre**, también sin Jira, con Jira caído y con filtro inválido (`400`): el formulario solo reemplaza `#incident-results`, así que si el `div` faltara en la primera carga nunca aparecería. Con `400` los tics reciben `400` y htmx no intercambia: inocuo.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: la etapa 2 se apoya en el parámetro de pestaña que crea esta y su revisión depende de que esté aprobada. |
| 2 | 2 | Va sola: necesita una prueba manual en el navegador (las pruebas no ejecutan JavaScript). |

## Etapas

### Etapa 1 — Conservar la pestaña elegida al recargar el resultado
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos el parámetro `incidents-tab` a `/incidents`, lo validamos contra las pestañas de la respuesta y marcamos esa pestaña. Extendemos `tabs` y `results` con un argumento opcional que Historias no usa. El formulario del filtro incluye el radio marcado (`hx-include`), así filtrar no devuelve a la primera pestaña. Es la base del refresco de la etapa 2 y ya mejora el filtro por sí sola.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `selected_tab_key`, parámetro `Query(alias=TABS_NAME)` en `show_incidents` (también en la rama de filtro inválido), `selected_tab` en el contexto de `_render`.
- `src/radar_equipo/web/templates/components/forms.html` — `tabs(..., selected=none)`.
- `src/radar_equipo/web/templates/components/jira_issues.html` — `results(..., selected_tab=none)` lo pasa a `tabs`.
- `src/radar_equipo/web/templates/incidents.html` — pasa `selected_tab` a `results`; el formulario gana `id="incidents-filter-form"` y `hx-include="#incident-results"`.
- `src/radar_equipo/web/static/app.css` — recompilado (cambia el sello `inputs` porque cambian plantillas).
- `tests/unit/` (nuevo `test_selected_tab.py` o junto a `test_incident_tabs.py`), `tests/web/test_incidents_web.py`, `tests/web/test_components_web.py`, `tests/web/test_history_web.py` — pruebas.

**Documentación (R-09):**
- `README.md` — sección de **Incidencias Jira**: reemplazar "La pestaña elegida no se guarda en la URL: al recargar la página o filtrar vuelve a la primera" por: al filtrar se conserva la pestaña; la URL lleva `incidents-tab`; una pestaña que ya no existe vuelve a la primera.
- `AGENTS.md` — Interfaz: firma `tabs(legend, name, items, selected=none)`, `results(..., selected_tab=none)`, el parámetro `incidents-tab` de `/incidents` (validado con `selected_tab_key` contra `tab_items`, nunca `400`, nunca en la JQL) y el `hx-include` del formulario.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`selected_tab_key`), funcionales de la ruta con `TestClient` (respuesta y atributos), componente (macro `tabs`).
- Crítica: no (no toca dinero, reglas de negocio centrales ni autorización).
- Casos de prueba (se escriben primero):
  - `selected_tab_key(items, "unassigned")` → `"unassigned"`.
  - `selected_tab_key(items, "person-<id activo>")` → esa clave.
  - `selected_tab_key(items, "desconocida")` → primera clave.
  - `selected_tab_key(items, "")` → primera clave.
  - `selected_tab_key([], "unassigned")` → `None`.
  - Macro `tabs` sin `selected` → solo el primer radio `checked` (comportamiento actual).
  - Macro `tabs` con `selected="b"` → solo el radio `b` `checked`.
  - `GET /incidents?incidents-tab=unassigned` con datos → solo el radio `incidents-tab-unassigned` `checked`.
  - `GET /incidents?incidents-tab=person-<id>` (persona activa) → ese radio marcado.
  - `GET /incidents?incidents-tab=outside` con grupo `outside` → ese radio marcado.
  - Pestaña desconocida (`incidents-tab=foo`) → `200` y la primera marcada.
  - Pestaña de persona **inactiva** (`person-<id inactivo>`) → `200` y la primera marcada.
  - `outside` **ausente** (sin tickets fuera) con `incidents-tab=outside` → `200` y la primera marcada.
  - Valor con marcado (`incidents-tab=<script>`) → `200`, el texto no aparece en la página.
  - **Sin Jira** con `incidents-tab=unassigned` → `200`, texto "no configurado", sin radios.
  - **Jira caído sin datos** con `incidents-tab=unassigned` → `200`, alerta de error, sin radios.
  - **Jira caído con dato viejo** con `incidents-tab=unassigned` → `200`, aviso `warning` y la pestaña `unassigned` marcada.
  - **Filtro inválido** (`filter=week&incidents-tab=unassigned`) → `400` con el error del filtro.
  - La JQL enviada al doble de Jira no contiene el valor de `incidents-tab`, y dos pedidos con pestañas distintas hacen una sola búsqueda (la caché no depende de la pestaña).
  - El formulario lleva `id="incidents-filter-form"` y `hx-include="#incident-results"` (una aserción por valor); sus atributos actuales no cambian (`hx-push-url="true"`, etc.).
  - Historias: `GET /history` sigue marcando solo el primer radio y `history-tab=unassigned` en la URL no cambia nada (Historias no lee el parámetro).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`
- `uv run python tools/build_css.py` y `tests/unit/test_build_css.py` en verde.

**Lista para aprobar cuando:**
- `GET /incidents?incidents-tab=<clave válida>` marca solo ese radio; cualquier otra clave (desconocida, persona inactiva, `outside` ausente, vacía) marca el primero y responde `200`.
- El filtro inválido sigue respondiendo `400` aunque venga `incidents-tab`.
- Sin Jira y con Jira caído la respuesta no falla por el parámetro.
- El valor de `incidents-tab` no aparece en la JQL, no cambia la clave de caché y no se escribe en la página.
- `tabs` sin `selected` se comporta igual que antes; Historias sigue marcando el primer radio.
- El formulario del filtro incluye `#incident-results` y conserva sus `hx-*` actuales.
- `static/app.css` recompilado y `test_build_css.py` en verde.
- Documentación al día: `README.md` (Incidencias Jira) describe que filtrar conserva la pestaña y el parámetro `incidents-tab`; `AGENTS.md` (Interfaz) describe las firmas nuevas de `tabs` y `results` y la validación del parámetro.

### Etapa 2 — Refresco automático cada minuto
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapa 1 (usa el parámetro `incidents-tab` para conservar la pestaña).

**Qué vamos a hacer:** agregamos la constante `INCIDENTS_REFRESH_SECONDS = 60`, la publicamos como `refresh_seconds` y dibujamos en `incidents.html` el `div` oculto del refresco con los atributos de la decisión 1. El formulario del filtro gana `hx-sync="closest .c-card-stack:replace"` para no chocar con el refresco.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — `INCIDENTS_REFRESH_SECONDS` y `refresh_seconds` en el contexto de `_render`.
- `src/radar_equipo/web/templates/incidents.html` — `div` del refresco (con un `id`, por ejemplo `incidents-refresh`, para las pruebas) y `hx-sync` en el formulario.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_incidents_web.py` y `tests/web/test_history_web.py` — pruebas.

**Documentación (R-09):**
- `README.md` — sección de **Incidencias Jira**: la pantalla se recarga sola cada minuto mientras la pestaña del navegador está visible, conserva filtro y pestaña, no cambia la caché (los datos cambian al vencer `JIRA_CACHE_TTL_MIN`) y, si la recarga falla, se queda lo que se veía.
- `AGENTS.md` — Interfaz (párrafo de `incidents.html`): el `div#incidents-refresh` con sus `hx-*`, la constante `INCIDENTS_REFRESH_SECONDS`, el `hx-sync` compartido con el filtro y que no se usa JavaScript propio.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de la ruta con `TestClient` (atributos del HTML). No hay end-to-end en el proyecto: el comportamiento en el navegador se cubre con la prueba manual.
- Crítica: no.
- Casos de prueba (se escriben primero), una aserción por valor fijado:
  - `INCIDENTS_REFRESH_SECONDS == 60`.
  - `div#incidents-refresh` tiene `hx-trigger="every 60s [document.visibilityState === 'visible']"` (el `60` sale de la constante: con la constante parcheada a otro valor el atributo cambia).
  - `hx-get="/incidents"`.
  - `hx-include="#incidents-filter-form, #incident-results"`.
  - `hx-target="#incident-results"`.
  - `hx-select="#incident-results"`.
  - `hx-swap="outerHTML"`.
  - `hx-push-url="false"`.
  - `hx-sync="closest .c-card-stack:drop"`.
  - Lleva `hidden`, está dentro de `div.c-card-stack` y **fuera** de `#incident-results`.
  - Formulario del filtro: `hx-sync="closest .c-card-stack:replace"` y conserva `hx-push-url="true"`.
  - Una petición con `HX-Request: true`, `filter=current_month` e `incidents-tab=unassigned` (lo que envía el refresco) → `200`, página completa con `#incident-results` y `unassigned` marcada.
  - Estados degradados, uno por caso, todos con el `div` del refresco presente: **sin Jira** (`200`), **Jira caído sin datos** (`200` con alerta), **Jira caído con dato viejo** (`200` con aviso), **pestaña desconocida** (`200`, primera marcada), **filtro inválido** (`400`, el `div` sigue presente; htmx no intercambia el `400`).
  - Caché intacta: dos pedidos seguidos dentro del TTL hacen una sola búsqueda a Jira.
  - Historias (`/history`) no tiene `div#incidents-refresh` ni ningún `hx-trigger` con `every`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Los mismos comandos de la etapa 1 (pruebas con cobertura, `diff-cover`, `ruff`, `mypy`, `build_css.py`).
- **Prueba manual (usuario)**, con `uv run radar-equipo` y `JIRA_CACHE_TTL_MIN` corto en el entorno local:
  1. Abrir `/incidents`, elegir "Mes en curso" y la pestaña **Sin asignar**.
  2. En las herramientas del navegador (Red), ver que cada ~60 s sale `GET /incidents?filter=current_month&incidents-tab=unassigned` y que la pestaña sigue en **Sin asignar**.
  3. La URL de la barra y el botón Atrás no cambian con los refrescos.
  4. Con otra pestaña del navegador al frente durante 2–3 minutos, no salen peticiones; al volver, la siguiente sale en ≤ 60 s.
  5. Detener el servidor: los tics fallan y la tabla sigue visible.
  6. Cambiar el filtro justo cuando sale un refresco: queda el filtro nuevo.

**Lista para aprobar cuando:**
- `div#incidents-refresh` existe, oculto, fuera de `#incident-results`, con cada atributo `hx-*` de la decisión 1 y el intervalo tomado de `INCIDENTS_REFRESH_SECONDS` (60).
- El formulario del filtro tiene `hx-sync="closest .c-card-stack:replace"` y conserva `hx-push-url="true"`.
- El `div` está presente sin Jira, con Jira caído y con filtro inválido (`400`).
- No hay JavaScript propio nuevo (ni `<script>` ni `on*` nuevos) y Historias no cambia.
- La caché de Jira y `JIRA_CACHE_TTL_MIN` no cambian (ningún archivo de `jira/` en el diff).
- `static/app.css` recompilado y `test_build_css.py` en verde.
- El usuario hizo la prueba manual y confirmó los 6 puntos (estado `✋ Esperando usuario` hasta entonces).
- Documentación al día: `README.md` (Incidencias Jira) describe el refresco de cada minuto y su relación con la caché; `AGENTS.md` (Interfaz) describe el `div` del refresco, la constante y el `hx-sync`.

## Riesgos y cosas a vigilar
- **Un refresco reinicia el desplazamiento horizontal de la tabla y quita el foco** si estaba dentro de `#incident-results` → aceptable en una pantalla de consulta; se revisa en la prueba manual. Si molesta, se ajusta después (fuera de alcance).
- **El refresco choca con un cambio de filtro** → `hx-sync` compartido: el filtro reemplaza al refresco y el refresco se descarta si hay algo en curso.
- **La URL con `incidents-tab` queda vieja** si el usuario cambia de pestaña sin filtrar después → al recargar vuelve a la pestaña de la URL, o a la primera si ya no existe. Se documenta.
- **Un futuro CSP o `allowEval:false`** rompería el filtro `[document.visibilityState === 'visible']` (htmx no dispararía) → queda escrito en `AGENTS.md` junto al `div`.
- **Carga contra Jira** → ninguna extra: dentro del TTL la respuesta sale de la caché; vencida, es la misma consulta que haría el usuario al recargar.
- **Romper Historias** → `selected` y `selected_tab` son opcionales con `none` y hay pruebas de Historias en ambas etapas.

## Fuera de alcance
- Cambiar la caché de Jira, `JIRA_CACHE_TTL_MIN` o forzar consultas a Jira.
- Hacer el intervalo configurable.
- Refresco en Historias o Estadísticas.
- Guardar en la URL la pestaña al hacer clic (requiere JavaScript).
- Un indicador de "actualizado hace…" o de refresco en curso.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261125_incidencias-autorefresco.md`.
- Tanda 1 (E1) — base `6e372ce`. E1 APROBADA (reviewer 0.90, test-reviewer 0.95). Cobertura global 99.83 %. Menores: `tabs` con `selected` inexistente no marca ningún radio (recomendado: caer a la primera); una prueba web mezcla dos casos; el envío de `incidents-tab` por htmx al filtrar queda para la prueba manual. Tiempos en el reporte.
  - SHA base de la tanda 2: `75f85c9`.
- Tanda 2 (E2) — base `75f85c9`. E2 APROBADA (reviewer 0.88, test-reviewer 0.95). Incluye el menor de E1 (`tabs` cae a la primera pestaña). Cobertura global 99.83 %. Menores: la prueba del ícono `refresh` solo detecta comillas dobles; el `div` del refresco quedó como primer hijo de `.c-card-stack` (la decisión 1 decía dentro de la tarjeta de tickets; sin efecto). Pendiente del usuario: prueba manual de 6 pasos. Tiempos en el reporte.
