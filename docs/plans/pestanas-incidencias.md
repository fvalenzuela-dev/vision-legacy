# pestanas-incidencias — Pestañas por persona en Incidencias Jira

**Rama sugerida:** `feature/pestanas-incidencias` (ya existe, creada desde `main` en `495d4c1`)
**Fecha:** 2026-11-21
**Estado:** 🟡 En curso

## ¿Qué queremos lograr?

Hoy, en **Incidencias Jira** (`/incidents`), los tickets se apilan en secciones largas: una por persona, luego "Sin asignar" y luego los de fuera del catálogo. Con varias personas hay que desplazarse mucho para encontrar a alguien. Las secciones pasan a ser **pestañas**: una por persona, luego "Sin asignar" y, si hay tickets fuera del catálogo, "Otros". Cada pestaña muestra cuántos tickets tiene ("Ana Gómez (3)"). Todo sigue sin JavaScript: son radios reales estilizados con CSS, como `segmented` y `chips`.

Además (etapa 4), el filtro de Incidencias se simplifica a **Incidencias abiertas**, **Mes en curso** y **Año en curso**, sin tocar Estadísticas.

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

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Piezas independientes con la API fijada en las decisiones 1, 3 y 4: la función de dominio y la macro con su CSS, sin tocar la pantalla. Son 6 archivos y unas 350 líneas, sin prueba manual. |
| 2 | 3 | Va sola: incluye la revisión visual del usuario en claro, oscuro y móvil. |
| 3 | 4 | Va sola: termina con una revisión visual breve del usuario. Toca 9 archivos (uno más que el tope de 8) con unas 250 líneas; se mantiene en una etapa porque los valores nuevos de `JiraFilter` y el cierre de Estadísticas tienen que entrar juntos (si no, el selector de Estadísticas los mostraría) y dos de los 9 son `README.md` y `AGENTS.md` con pocas líneas. |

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
**Estado:** ⬜ Pendiente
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

## Fuera de alcance

- Guardar la pestaña elegida en la URL, en una cookie o en HTMX.
- Cambiar el reparto de `_distribute`, `IncidentsView`, `PeriodSummary`, `ticket_total` o la tabla "Tickets" de Estadísticas.
- Marcar visualmente a las personas inactivas en su pestaña.
- Usar `tabs` en otras pantallas.
- Cambiar la paleta o agregar tokens nuevos.
- Etapa 4: ofrecer "Mes en curso" o "Año en curso" en Estadísticas o en el resumen JSON, quitar `week`, `month`, `year` o `range` del enum, y cambiar `PeriodSummary`.
- Etapa 4: ordenar los grupos de "Otros" con `casefold` (menor de la tanda 2). Queda fuera para no pasar más del tope de tamaño de la tanda 3; ver la respuesta al orquestador.

## Bitácora
- Reporte de telemetría: `<dir>/vision-legacy/20261121_pestanas-incidencias.md`.
- Tanda 1 (base `4ca3621`): E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · E2 APROBADA (reviewer 0.88, test-reviewer 0.90) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: la aserción de escape `>= 3` de `tabs` es débil (mejor aserciones puntuales en `legend`, `label` y panel); `UNASSIGNED_TAB_KEY`/`OUTSIDE_TAB_KEY` repiten los valores de `IncidentTabKind`; `{% if items %}` es verdadero con un generador vacío; la prueba de las cuatro clases `c-tabs*` pasa por subcadena; sin pruebas de `:hover`, `order` ni `flex-basis` del panel.
- Tanda 2 (base `a588eb5`): E3 APROBADA tras 1 rechazo de revisores (R-10 lectura del filtro duplicada y T-01 código muerto con cobertura 99,90 %, al quitar el rango) y 2 devoluciones por la revisión visual del usuario (nombre corto y sin rango de fechas; sin pestaña para inactivas) · revisión final reviewer 0.90, test-reviewer 0.95 · revisión visual aprobada por el usuario (2026-11-21) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. SHA base de la tanda 3: el de este commit. Menores: los grupos de "Otros" se ordenan distinguiendo mayúsculas (las pestañas usan `casefold`) y ninguna prueba fija la regla; dos grupos con el mismo nombre (inactiva y externo) quedan separados; `parse_jira_filter` vive en un módulo de rutas y lo importa Estadísticas; `tab.kind == outside_kind` en la plantilla; líneas largas en `README.md` y `AGENTS.md:154`; ausencia de pestañas probada por la subcadena `c-tabs` y helpers con regex frágiles.
