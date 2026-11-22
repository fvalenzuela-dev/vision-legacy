# migrar-incidencias — Pasar la pantalla Incidencias de Pico a Tailwind

**Rama sugerida:** `feature/migrar-incidencias` (ya existe y está activa, creada desde `main` en `815c4b7`)
**Fecha:** 2026-11-22
**Estado:** 🟡 En curso

## ¿Qué queremos lograr?

Incidencias (`/incidents`) es la última pantalla con datos que sigue en Pico, junto con Estadísticas. La pasamos a Tailwind (`layout.html`) para que se vea como Registros y Configuración: tarjetas, la tabla de la macro `tables.table`, botones `c-btn` y alertas `c-alert`. Para quien la usa no cambia nada: las mismas columnas, el mismo filtro con HTMX, Refrescar con `POST` nativo, las pestañas sin JavaScript, la insignia "Nuevo", el extracto y "Ver completo", Origen y Enlazados con `<details>` y los enlaces a Jira en otra pestaña. Al final quitamos de `components.css` lo que solo usaba Incidencias, sin tocar nada de Estadísticas.

Este plan reemplaza la etapa 11 de `docs/plans/migracion-tailwind.md` (sigue en ⬜ Pendiente). Las decisiones de aquel plan siguen vigentes (sello del CSS, tokens, convivencia, pruebas sobre el compilado).

## Lo que sabemos hoy

- `src/radar_equipo/web/templates/incidents.html:1` extiende `base.html` (Pico + `components.css`). Estructura actual:
  - `:4-55` macro `ticket_rows(tickets)`: `<div class="overflow-auto"><table class="c-ticket-table">` escrita a mano, 9 columnas; el `th` y el `td` del resumen llevan `c-ticket-summary`; las celdas cortas llevan `c-nowrap`; Comentario es `td.c-comment-cell` con `<strong class="c-badge">`, `p.c-comment-excerpt` y `details.c-comment-full` > `p.c-comment-full-text`; Origen es `td.c-nowrap.c-origin-cell` > `ul.c-origin-list`; Enlazados es `details.c-links` > `ul`. Sin tickets: `<p>{{ ui.NO_TICKETS_TEXT }}</p>`.
  - `:57` `h1`; `:60-72` formulario `GET` con `hx-get`, `hx-trigger="change"`, `hx-target`/`hx-select="#incident-results"`, `hx-swap="outerHTML"`, `hx-push-url="true"`; dentro, `field_row("toolbar")` con el `select` y `actions()` con `<noscript><button>Filtrar</button></noscript>` y Refrescar (`class="secondary outline"`, `formmethod="post"`, `formaction="{{ refresh_path }}"`), este último solo si `not not_configured`.
  - `:74-93` `div#incident-results`: error en `<p class="error" role="alert">`, "Jira no configurado" en `<p>`, avisos de la vista en `<p class="error" role="alert">`, y `forms.tabs(...)`; en la pestaña `outside`, un `<h2>` por grupo y su tabla.
- `src/radar_equipo/web/static/components.css`: reglas que solo usa Incidencias:
  - `:141` `.c-ticket-summary`, `:144-145` `.c-ticket-table th, td` (fondo `--c-table-background`), `:148-151` `.c-comment-*`, `:153-160` `.c-origin-list` y `.c-links`, `:163-172` `.c-badge` (variables de Pico), `:342-410` `.c-tabs*`.
  - `--c-table-background` en los tres bloques de Palette (`:470`, `:531`, `:592`). Solo lo usa `.c-ticket-table`.
- Estadísticas (`stats.html`, `stats_member.html`) sigue en Pico y usa de `components.css`: `c-nowrap`, `c-form`, `c-form--toolbar`, `c-row`, `c-row--toolbar`, `c-field`, `c-actions`, `error`, `inactive`, `overflow-auto` y `grid` (estas tres últimas, de Pico), y el menú y el tema de `base.html`. No usa `c-tabs`, `c-badge`, `c-links` ni `details`.
- `src/radar_equipo/web/styles/app.css` ya trae lo genérico:
  - `c-card`, `c-card-stack` y `c-card-header` (`:715-765`), `c-table-wrap` y `c-table` (`:666-713`, fondo `surface`, franjas y hover), `c-badge` (`:623`, por defecto sólida `bg-primary text-primary-foreground`), `c-alert--*` (`:591-620`), `c-btn--*` (`:222-306`), `c-nowrap` (`:416`) y `c-tabs*` (`:767-838`), ya probadas en `tests/web/test_app_css.py:448-533`.
  - La capa `base` (`:51-95`) ya da `summary { cursor: pointer }` y el foco global `:focus-visible` con `--c-focus`. El preflight de Tailwind deja `ul` y `p` sin márgenes ni viñetas y conserva el triángulo de `summary`.
  - Hoy no define ninguna clase propia de Incidencias.
- Referencias ya migradas:
  - `records_list.html`: `h1`, alerta arriba, `c-card-stack` con dos `section.c-card` (`aria-labelledby` ↔ `h2`), filtros con `hx-trigger="change"` y Filtrar en `<noscript>`.
  - `records_table.html`: `tables.table`, `c-card-header`, `c-btn` con íconos.
  - `settings.html`: tarjetas; "Jira no configurado" en `<p>`.
- Macros:
  - `components/tables.html`: `table(headers, caption, attrs)`; un encabezado mapa `{"text", "class"}` dibuja `th` con clase; un `class` en `attrs` se une tras `c-table`. Sin `attrs`, dibuja exactamente `<table class="c-table">`.
  - `forms.button(text, variant, type, size, attrs, icon)`.
  - `forms.alert(kind, text)`.
  - `forms.tabs` (`components/forms.html:76-90`): la usa solo Incidencias.
  - `icons.icon(name)`: conjunto cerrado de 8 nombres (`components/icons.html`); la lista de prueba está en `tests/web/test_components_web.py:578`.
- Textos (`web/ui_messages.py`):
  - `RECORDS_FILTERS_HEADING = "Filtros"` (`:78`, solo lo usa `records_list.html:13`).
  - `JIRA_TICKETS_CARD_TITLE = "Tickets de Jira"` (`:134`), `REFRESH_BUTTON`, `FILTER_BUTTON`, `NO_TICKETS_TEXT`, `JIRA_NOT_CONFIGURED_TEXT`.
  - El contexto de la vista sale de `routes_incidents.py:158-170` (`incidents_path`, `refresh_path`, `not_configured`…). No se toca ningún `.py` de rutas.
- Pruebas que dependen del HTML o del CSS actual de Incidencias:
  - `tests/web/test_incidents_web.py`:
    - `:59-62`: `SUMMARY_CLASS`, `TABLE_CLASS = "c-ticket-table"`, `TICKET_TABLE_TAG`, `CSS_PATH` a `components.css`.
    - `:609-629`: `overflow-auto`. `:632`: CSS del resumen en `components.css`.
    - `:661`: Refrescar `"secondary outline"`.
    - `:771-782`: `<h2>` por grupo y `"<h3>" not in html`.
    - `:1024`: `TABLE_PATTERN` con `c-ticket-table`.
    - `:1433-1441`: `.c-badge` con variables de Pico. `:1517-1527`: `.c-comment-cell` en `components.css`.
  - `tests/web/test_components_web.py:400-408, 504-516`: `css_body` y pruebas de `.c-links` sobre `components.css`.
  - `tests/web/test_palette_css.py`:
    - `:60`, `:72`, `:87-89`: `--c-table-background` en variables, valores y pares AA.
    - `:264-273`: `test_ticket_table_cells_are_painted_with_the_table_token`.
  - `tests/web/test_template_classes.py:16-28`: `MIGRATED_TEMPLATES`, `COLOR_CHECKED_TEMPLATES`, `MIGRATED_PAGES`. `:114`: páginas renderizadas. `:174`: tablas dibujadas por la macro.
  - `tests/web/test_layout_web.py:368-417` ya acepta `c-table-wrap` como envoltorio y `STYLE_SETS` (`:21`) detecta solo el juego de estilos: no hay que tocarlo.
- `README.md:132` dice "Hasta ahora ninguna página enlaza ese archivo" (desactualizado). `README.md:152-189` describe Incidencias sin hablar de su aspecto; "Refrescar, a la derecha del selector" se mantiene.
- Lenguaje: Python (skill `lang-python`). Comandos de todas las etapas:
  - Antes de cada 🔴, sobre los archivos de prueba tocados: `uv run ruff check <pruebas>`, `uv run ruff format --check <pruebas>` y `uv run python -m py_compile <pruebas>` (el rojo debe fallar por aserción o por el símbolo nuevo, nunca por sintaxis).
  - `uv run python tools/build_css.py` en toda etapa que toque una plantilla o `styles/app.css`. El compilado `static/app.css` va en el mismo commit que la fuente: en el 🟢, o en el 🔴 si la plantilla cambia ahí. Si no, `test_build_css.py` falla.
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src` y `uv run mypy tools`

### Decisiones de diseño que fija este plan

Todas las etapas las respetan. Por eso las etapas 1 y 2, que las aplican en archivos distintos, no dependen entre sí para revisarse.

1. **Estructura de la página, como Registros.**
   - Arriba, `h1` y, debajo, `div.c-card-stack` con dos tarjetas:
     - `section.c-card[aria-labelledby="incidents-filters-heading"]`: `h2#incidents-filters-heading` "Filtros" y el formulario del filtro.
     - `section.c-card[aria-labelledby="incidents-tickets-heading"]`: `h2#incidents-tickets-heading` "Tickets de Jira" (`ui.JIRA_TICKETS_CARD_TITLE`, que ya existe) y, dentro, el mismo `div#incident-results`.
   - Por qué `#incident-results` queda dentro de la tarjeta y sigue siendo `div`: `hx-select` reemplaza ese bloque y la tarjeta no se mueve. Las pruebas buscan un `div` con ese id.
   - Los errores y avisos quedan dentro de `#incident-results`, arriba de las pestañas. A diferencia de Registros, dependen del filtro y deben cambiar con él.
   - "Filtros" pasa a ser un texto compartido: `RECORDS_FILTERS_HEADING` se renombra a `FILTERS_HEADING` (`R-07`, sin duplicar el valor) y `records_list.html` lo usa.
2. **Títulos `h1 > h2 > h3`.**
   - En la pestaña `outside`, cada grupo pasa de `<h2>` a `<div class="c-ticket-group"><h3>{{ group.name }}</h3>…tabla…</div>`.
   - Por qué: ahora el `h2` es el título de la tarjeta. Es el único cambio de marcado visible fuera del estilo. El texto y el orden no cambian.
3. **La tabla usa `tables.table`, sin clase ni fondo propios.**
   - `ticket_rows` llama a `{% call tables.table(headers) %}`. Los encabezados son textos, salvo el resumen: `{"text": ui.SUMMARY_HEADING, "class": "c-ticket-summary"}`.
   - Se va `c-ticket-table`: la tabla queda `c-table` (fondo `surface`, franjas y hover), igual que en Registros y Configuración. Así se cumple la regla de `AGENTS.md`: "toda tabla de las pantallas migradas usa la macro" y "una tabla nueva no escribe `<table>`".
   - `--c-table-background` deja de usarse y se borra en la etapa 4.
   - Las celdas conservan `c-nowrap`, `c-ticket-summary`, `c-comment-cell` y `c-nowrap c-origin-cell`.
4. **Pestañas sin cambios de marcado.** Se sigue usando `forms.tabs` y las reglas `c-tabs*` que ya existen y están probadas en `app.css`. No hace falta CSS nuevo.
5. **Selector, Filtrar y Refrescar.**
   - El selector queda en la tarjeta Filtros, en `field_row("toolbar")`, con `actions()` a su derecha. Todo igual que hoy, para que Refrescar siga dentro del formulario y envíe el `filter` elegido.
   - Filtrar es `forms.button(ui.FILTER_BUTTON)` (primario) dentro de `<noscript>`, dentro de `actions()`. Lo cubre la regla `.c-actions > noscript > .c-btn`, que ya existe.
   - Refrescar es `forms.button(ui.REFRESH_BUTTON, variant="secondary", icon="refresh", attrs={"formmethod": "post", "formaction": refresh_path})`, en tamaño normal para alinearse con el `select` (2.4rem).
   - Refrescar lleva un ícono nuevo, `refresh` (dos flechas en círculo), porque en Registros Exportar CSV, Editar y Eliminar ya llevan ícono. Se suma al conjunto cerrado de `icons.html` (etapa 1).
6. **Insignia "Nuevo".**
   - Queda `<strong class="c-badge">` (por defecto, `primary` sólido: `bg-primary text-primary-foreground`).
   - Por qué sólida y no `c-badge--primary` (suave): es la que más destaca en una tabla con franjas, se parece a la de hoy y su par (`primary-foreground` sobre `primary`) ya está probado AA en `test_tokens_css.py`. El texto "Nuevo" sigue presente: no depende solo del color.
7. **Alertas.**
   - El error va con `forms.alert("danger", error)`. Cada aviso de la vista (dato viejo, tope de tickets) va con `forms.alert("warning", warning)`.
   - "Jira no está configurado." y "Sin tickets." quedan en `<p>`, como en Configuración.
8. **CSS propio de Incidencias en `styles/app.css`.**
   - Va en un bloque `@layer components` comentado como "Incidents", antes del bloque Palette. Solo usa `var(--c-*)` y medidas en `rem`, sin colores fijos ni media queries. Si alguna hiciera falta, se escribe `theme(--breakpoint-sm)`, nunca `36rem` (`R-07`).
   - No se repite lo que el preflight o `c-table` ya hacen (márgenes y viñetas de `ul`/`p`, `vertical-align`, `padding`).
   - Ninguna regla nueva fija una propiedad que ya fijen `.c-table th` o `.c-table td` (`padding`, `border-bottom`, `vertical-align`, fondo). Si hiciera falta, el selector debe ser `.c-table .c-…` para ganar en especificidad.
   - Reglas:
     - `.c-ticket-summary { min-width: 24rem }`: el resumen no se comprime y la tabla se desplaza dentro de `c-table-wrap`.
     - `.c-comment-cell { min-width: 14rem; max-width: 24rem }`.
     - `.c-comment-excerpt { margin-top: .25rem }`: separa el extracto de "autor · fecha".
     - `.c-comment-full { margin-top: .25rem }`.
     - `.c-comment-full-text { margin-top: .5rem; white-space: pre-line }`.
     - `.c-origin-cell .c-origin-list { display: flex; flex-direction: column; gap: .25rem }`: un origen por línea. El selector compuesto le da regla a las dos clases, que la prueba de `test_template_classes.py` exige.
     - `.c-links[open] { min-width: 20rem }`.
     - `.c-links ul { display: flex; flex-direction: column; gap: .5rem; margin-top: .5rem }`.
     - `.c-links summary, .c-comment-full summary { color: var(--c-primary); white-space: nowrap }`: se ven como enlaces. `primary` ya está probado AA sobre `surface`, `table-stripe` y `table-hover`.
     - `.c-ticket-group + .c-ticket-group { margin-top: 1.5rem }`.
   - Sin regla de foco propia: usan el `:focus-visible` global con `--c-focus`, como el menú.
9. **Limpieza de `components.css` (etapa 4).**
   - Se borran las reglas que solo usaba Incidencias: `.c-ticket-summary`, `.c-ticket-table th/td`, `.c-comment-cell`, `.c-comment-excerpt`, `.c-comment-full`, `.c-comment-full-text`, `.c-origin-list`, `.c-origin-list li`, `.c-links*`, `.c-links summary, .c-comment-full summary` (y su `:focus-visible`), `.c-badge` y todo `.c-tabs*`. También se borra `--c-table-background` de los tres bloques de Palette.
   - Se conserva todo lo que usa Estadísticas: `c-nowrap`, `c-form`, `c-form--toolbar`, `c-row`, `c-row--toolbar`, `c-field`, `c-actions`, `.error`, `.inactive`, menú, tema y densidad.
   - Se conserva `--c-selected-background`, que también usan `c-chip` y `c-segmented`.
   - Por qué no se borra más: las reglas que dejaron sin uso migraciones anteriores (chips, segmented, `c-row-actions`, `.notice`…) se van cuando se borre Pico (etapa 13 de `migracion-tailwind.md`). Hacerlo aquí mezclaría trabajos.
   - Una prueba de guarda impide romper Estadísticas.
10. **Verificación con Chrome sin interfaz (etapas 2 y 3).**
    - El revisor arma en el scratchpad una página HTML que enlaza una copia de `static/app.css`. En la etapa 2 es una página de prueba con el marcado de la decisión 8. En la etapa 3 es el HTML real de `/incidents`, obtenido con `TestClient` y el doble de Jira de `tests/jira_fakes.py`, con el `href` cambiado a la copia local.
    - La página lleva un `<script>` que escribe en el DOM los `getComputedStyle` y los `getBoundingClientRect` pedidos.
    - Se lee con `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --window-size=<ancho>,900 --dump-dom file://<ruta>`.
    - Se corre una vez con `<html data-theme="light">` y otra con `data-theme="dark"`, a 1280 y 375 px.
    - Nada de eso se guarda en el repo.
    - Valores esperados (letra base de 15 px):
      - `24rem` = 360px, `14rem` = 210px, `20rem` = 300px, `1.5rem` = 22.5px.
      - `primary`: claro `rgb(180, 83, 9)`, oscuro `rgb(245, 158, 11)`.
      - `primary-foreground`: claro `rgb(255, 255, 255)`, oscuro `rgb(28, 25, 23)`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Las dos solo agregan piezas que ninguna pantalla usa todavía (un ícono y las reglas de Incidencias en `app.css`), con el diseño fijado en las decisiones 5 y 8. Suman 6 archivos y unas 250 líneas sin contar el CSS compilado. |
| 2 | 3 | Va sola: pide revisión visual manual del usuario (escritorio y 375 px, claro y oscuro) y depende de que el ícono y el CSS de la tanda 1 estén aprobados. |
| 3 | 4 | Va sola: borra CSS de Pico, y eso solo se puede juzgar con la etapa 3 aprobada (Incidencias ya no lo usa). |

## Etapas

### Etapa 1 — Ícono `refresh` en el conjunto cerrado
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `refresh` (dos flechas en círculo) a la tupla de nombres y una rama en `components/icons.html`, con el mismo formato que los demás: `stroke="currentColor"`, `fill="none"`, al menos un `<path>`, sin colores fijos. Ninguna pantalla lo usa todavía; lo usa Refrescar en la etapa 3.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/icons.html` — nombre nuevo y su rama.
- `src/radar_equipo/web/static/app.css` — recompilado: cambia el sello porque cambió una plantilla.
- `tests/web/test_components_web.py` — `ICON_NAMES` suma `"refresh"`.
- `AGENTS.md` — lista de íconos.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", viñeta de `icons.html`: el conjunto cerrado suma `refresh`.
- `README.md` — sin cambios de documentación: el README no describe los íconos.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (render de la macro).
- Crítica: no.
- Antes del 🔴: `ruff check`, `ruff format --check` y `py_compile` sobre `tests/web/test_components_web.py`.
- Casos de prueba (se escriben primero; el cambio de `ICON_NAMES` va en el 🔴):
  - `icons.icon("refresh")` → un `svg.c-icon` con `data-icon="refresh"`, `viewBox="0 0 24 24"`, `aria-hidden="true"`, `focusable="false"`, `stroke="currentColor"` y al menos un `<path>`. Lo cubren las pruebas parametrizadas por `ICON_NAMES`.
  - El dibujo de `refresh` es distinto del de los otros 8 (prueba existente de dibujos distintos, con la lista nueva).
  - Un nombre desconocido sigue sin dibujar nada (prueba existente, caracterización).
  - La plantilla de íconos sigue sin colores fijos ni `|safe` (`COLOR_CHECKED_TEMPLATES`, caracterización).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_components_web.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.

**Lista para aprobar cuando:**
- `icons.icon("refresh")` dibuja un SVG con `data-icon="refresh"` y el mismo formato que los demás. Un nombre desconocido sigue sin dibujar nada.
- `ICON_NAMES` de la prueba tiene 9 nombres y todas sus pruebas pasan.
- `static/app.css` está recompilado y `test_build_css.py` pasa.
- Documentación al día: `AGENTS.md` lista `refresh` en el conjunto cerrado de `icons.html`.

### Etapa 2 — Componentes de Incidencias en `app.css`
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos a `styles/app.css` el bloque "Incidents" de la decisión 8 y recompilamos. Ninguna página lo usa todavía, así que nada cambia en pantalla. Las pruebas leen el compilado con `tests/css_rules.py`. Las pruebas viejas sobre `components.css` siguen intactas: esas reglas se borran en la etapa 4.

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — bloque `@layer components` "Incidents".
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_app_css.py` — pruebas de las reglas nuevas.
- `AGENTS.md` — componentes de `styles/app.css`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", viñeta "También en `styles/app.css`": suma las clases de Incidencias (`c-ticket-summary`, `c-comment-*`, `c-origin-cell .c-origin-list`, `c-links`, `c-ticket-group`), cada una con lo que hace en una línea, y la regla de especificidad respecto de `.c-table td`.
- `README.md` — sin cambios de documentación: no cambia nada visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias sobre el CSS compilado.
- Crítica: no.
- Antes del 🔴: `ruff check`, `ruff format --check` y `py_compile` sobre `tests/web/test_app_css.py`.
- Antes de escribir los selectores esperados, el implementer confirma en el compilado actual cómo quedan las reglas de `+` y `[open]` tras minificar (por ejemplo `.c-tabs__radio:checked+.c-tabs__tab`).
- Casos de prueba (se escriben primero):
  - `.c-ticket-summary` → `min-width:24rem`.
  - `.c-comment-cell` → `min-width:14rem` y `max-width:24rem`, en `rem`.
  - `.c-comment-excerpt` y `.c-comment-full` → `margin-top` en `rem`.
  - `.c-comment-full-text` → `white-space:pre-line` y `margin-top` en `rem`.
  - `.c-origin-cell .c-origin-list` → `display:flex` y `flex-direction:column`, con `gap`.
  - `.c-links[open]` → `min-width:20rem`.
  - `.c-links ul` → `flex-direction:column`, `gap` y `margin-top`.
  - `.c-links summary` y `.c-comment-full summary` → `color:var(--c-primary)` y `white-space:nowrap`. Ninguna de las dos reglas declara `outline:none` ni `outline:0`: el foco sigue siendo el global.
  - `.c-ticket-group+.c-ticket-group` → `margin-top:1.5rem`.
  - Borde: ninguna regla de este bloque contiene `#` hexadecimal, `rgb(`, `hsl(` ni `px`. Ninguna declara `padding`, `border-bottom`, `vertical-align` ni `background`: no compiten con `.c-table td`.
  - Borde: las clases nuevas no aparecen dentro de una `@media`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (las pruebas son de CSS; `diff-cover` mide `tools/` y `src/` si se tocan).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_app_css.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.
- Chrome sin interfaz (decisión 10) sobre una página de prueba con el marcado de una fila real (comentario largo con `details` abierto, dos orígenes, enlazados abierto, dos grupos), en claro y oscuro:
  - `th.c-ticket-summary` mide al menos 360px de ancho.
  - `td.c-comment-cell`: `min-width` 210px y `max-width` 360px.
  - `p.c-comment-full-text`: `white-space` es `pre-line`.
  - `ul.c-origin-list`: `display` es `flex` y `flex-direction` es `column`.
  - `details.c-links[open]`: `min-width` 300px.
  - El `color` de `summary` es `primary` en cada tema (claro `rgb(180, 83, 9)`, oscuro `rgb(245, 158, 11)`) y `display` es `list-item` (conserva el triángulo).
  - El segundo `.c-ticket-group` tiene `margin-top` de 22.5px.
  - `strong.c-badge`: fondo `primary` y texto `primary-foreground` en cada tema.

**Lista para aprobar cuando:**
- El compilado tiene cada regla de la decisión 8 con los valores indicados, solo con `var(--c-*)` y `rem`, sin `px` ni colores fijos, y sin `36rem` literal.
- Ninguna regla nueva fija una propiedad que ya fije `.c-table td` o `.c-table th`.
- La verificación con Chrome sin interfaz da los valores esperados en claro y oscuro.
- `static/app.css` está recompilado y `test_build_css.py` pasa.
- Documentación al día: `AGENTS.md` describe las clases de Incidencias en `styles/app.css`.

### Etapa 3 — Incidencias extiende `layout.html`
**Estado:** ⬜ Pendiente
**Tanda:** 2

**Qué vamos a hacer:** cambiamos `incidents.html` a `{% extends "layout.html" %}` y armamos la página según las decisiones 1 a 7:
- tarjetas;
- `tables.table`;
- `forms.button` para Filtrar y Refrescar;
- `forms.alert`;
- `h3` por grupo;
- la insignia sin cambios.

Renombramos `RECORDS_FILTERS_HEADING` a `FILTERS_HEADING`. La plantilla entra en `MIGRATED_TEMPLATES` y `/incidents` en `MIGRATED_PAGES`. No cambian rutas, contexto, textos visibles (salvo los títulos de las tarjetas), atributos `hx-*` ni enlaces.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/incidents.html` — la migración.
- `src/radar_equipo/web/ui_messages.py` — `RECORDS_FILTERS_HEADING` → `FILTERS_HEADING`.
- `src/radar_equipo/web/templates/records_list.html` — usa `ui.FILTERS_HEADING`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_incidents_web.py` — pruebas nuevas y las que hay que ajustar.
- `tests/web/test_template_classes.py` — `incidents.html` en `MIGRATED_TEMPLATES`, `/incidents` en `MIGRATED_PAGES`, páginas renderizadas y tablas por macro.
- `AGENTS.md` — viñetas de Incidencias.
- `README.md` — sección "Estilos".

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz":
  - La viñeta de tablas pasa a "Configuración, Registros e Incidencias ya la usan; Estadísticas migra después".
  - Las viñetas de Incidencias se reescriben con:
    - `layout.html`;
    - las dos tarjetas y `#incident-results` dentro de la de tickets;
    - `c-table-wrap` > `c-table` por la macro, en lugar de `.overflow-auto`, `c-ticket-table` y `--c-table-background`;
    - Refrescar con `forms.button` `secondary` e ícono `refresh`, y Filtrar `primary` en `<noscript>`;
    - `.c-badge` sólida con `primary`/`primary-foreground`, en lugar de las variables de Pico;
    - error → `danger`, avisos → `warning`;
    - grupos de `outside` en `div.c-ticket-group` con `h3`.
  - La viñeta de `MIGRATED_TEMPLATES` suma `incidents.html` y menciona `FILTERS_HEADING` compartido.
- `README.md` — "Estilos": cambia "Hasta ahora ninguna página enlaza ese archivo" por "Configuración, Registros e Incidencias usan ese archivo; Estadísticas sigue con Pico". La descripción de Incidencias no cambia (el comportamiento es el mismo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML de la página vía `TestClient` con el doble de Jira) y funcionales de la ruta, que ya existen.
- Crítica: no.
- Antes del 🔴: `ruff check`, `ruff format --check` y `py_compile` sobre `tests/web/test_incidents_web.py` y `tests/web/test_template_classes.py`.
- Pruebas existentes que se ajustan **en el 🔴, nunca en el 🟢** (cuentan como nuevas y deben fallar por aserción):
  - `TABLE_CLASS` pasa a `"c-table"`, `TICKET_TABLE_TAG` a `'<table class="c-table">'` y `TABLE_PATTERN` busca `<table class="c-table">`.
  - `test_ticket_tables_scroll_sideways_…` (`:609`): el padre directo de cada tabla es `div.c-table-wrap`; ya no hay `overflow-auto`.
  - `test_refresh_button_lives_in_the_filter_form_…` (`:661`): la clase es `"c-btn c-btn--secondary"`.
  - `test_incidents_outside_panel_has_an_h2_per_group_…` (`:771`): pasa a `<h3>Zoe</h3>` dentro de `div.c-ticket-group`, y ningún `h2` dentro de los paneles.
  - No se tocan las pruebas que leen `components.css` (`:632`, `:1433`, `:1517`): siguen pasando y se van en la etapa 4.
- Casos de prueba nuevos (se escriben primero):
  - `GET /incidents` enlaza solo `/static/app.css` (`MIGRATED_PAGES`) y `incidents.html` no tiene colores crudos, clases de Pico, `style=` ni `<style>`. Cada clase `c-*` suya existe en el compilado (`MIGRATED_TEMPLATES`).
  - `incidents.html` importa `tables` y usa `{% call tables.table(`, y no contiene `<table` (parametrize de `test_data_tables_are_drawn_by_the_tables_macro`).
  - Páginas renderizadas sin clases prohibidas:
    - `/incidents` con datos (pestañas, insignia, comentario largo, orígenes y enlazados);
    - con `HX-Request`;
    - con `filter=range` (400 con error);
    - con Jira caído sin snapshot (error);
    - con snapshot viejo (aviso);
    - sin Jira configurado.
  - Estructura: el `h1` va antes de un `div.c-card-stack` con dos `section.c-card`.
    - La primera tiene `aria-labelledby="incidents-filters-heading"`, apunta a un `h2` con ese id y texto "Filtros", y contiene el formulario `GET` y el `select`.
    - La segunda tiene `aria-labelledby="incidents-tickets-heading"`, apunta a un `h2` con texto "Tickets de Jira", y contiene el único `div#incident-results`.
  - Tabla:
    - cada `table` tiene la clase exacta `c-table`;
    - sus 9 `th` llevan `scope="col"` y solo el segundo lleva `c-ticket-summary`;
    - no aparecen `c-ticket-table` ni `overflow-auto` en la página.
  - Refrescar:
    - lleva `c-btn c-btn--secondary`;
    - su primer hijo es `svg[data-icon="refresh"]`, antes del texto "Refrescar";
    - mantiene `type="submit"`, `formmethod="post"` y `formaction="/incidents/refresh"`;
    - va dentro de `div.c-actions` en `div.c-row--toolbar`, fuera de `#incident-results`;
    - no aparece sin Jira configurado (prueba existente).
  - Filtrar: el único botón sin `formmethod` es `c-btn c-btn--primary` y su padre es `noscript`, dentro de `c-actions`.
  - Errores y avisos:
    - con credenciales rechazadas, el texto de error está en `p.c-alert.c-alert--danger[role="alert"]` dentro de `#incident-results`;
    - con snapshot viejo y con tope alcanzado, cada aviso está en `p.c-alert.c-alert--warning[role="alert"]`;
    - la página no contiene `class="error"`.
  - Insignia: un comentario de otra persona sigue mostrando `<strong class="c-badge">Nuevo</strong>`. Es la prueba existente `NEW_BADGE`, como caracterización.
  - Borde: con Jira no configurado, la tarjeta de tickets muestra "Jira no está configurado." en un `<p>` y no hay pestañas ni Refrescar. Sin tickets en una pestaña, el panel muestra "Sin tickets." y no hay `c-table-wrap` en ese panel.
  - Borde: un `group.name` con `<script>` sale escapado dentro del `h3`.
  - Registros: `/records` sigue mostrando `h2#records-filters-heading` con "Filtros". `ui_messages` ya no tiene `RECORDS_FILTERS_HEADING` y sí tiene `FILTERS_HEADING`.
  - Siguen pasando sin cambios:
    - las pruebas de `hx-*`, `hx-select` e `#incident-results` después del selector;
    - las pestañas (ids, primer radio marcado, etiquetas);
    - `target="_blank"` y `rel`;
    - `details` de enlazados y comentario;
    - orígenes, escapado y la ausencia de `|safe` y de conteos en la plantilla.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_incidents_web.py tests/web/test_template_classes.py tests/web/test_layout_web.py tests/web/test_records_list_web.py tests/unit/test_build_css.py`.
- Suite completa, `ruff` y `mypy`.
- Chrome sin interfaz (decisión 10) sobre el HTML real de `/incidents` con datos, en claro y oscuro:
  - Ninguna hoja de Pico está cargada.
  - A 375 px, `document.documentElement.scrollWidth` es como máximo 375: la página no se desplaza hacia el lado. El `.c-table-wrap` de la pestaña visible sí se desplaza: su `scrollWidth` es mayor que su `clientWidth`.
  - `th.c-ticket-summary` mide al menos 360px.
  - Refrescar y el `select` terminan a la misma altura: el `bottom` de los dos rectángulos difiere en menos de 2px. A 1280 px están en la misma fila.
  - El fondo de Refrescar es `surface`.
  - La pestaña marcada tiene el fondo `selected`.
  - La insignia tiene fondo `primary` y texto `primary-foreground`.
  - El `summary` de Enlazados tiene el color `primary`.
- Manual (usuario): con la app levantada y Jira configurado, o con los datos de prueba:
  - cambiar el filtro (solo cambia la tarjeta de tickets);
  - recorrer las pestañas con teclado y ratón;
  - abrir "Ver completo" y "Enlazados";
  - Refrescar;
  - mirar en escritorio y a 375 px, en claro y oscuro.

**Lista para aprobar cuando:**
- `incidents.html` extiende `layout.html`, está en `MIGRATED_TEMPLATES` y `/incidents` enlaza solo `app.css`.
- Cada tabla de tickets la dibuja `tables.table` (`div.c-table-wrap > table.c-table`). El resumen conserva su ancho mínimo y la página no se desplaza hacia el lado a 375 px.
- Siguen igual:
  - el filtro con `hx-get`, `hx-select="#incident-results"` y `hx-swap="outerHTML"`;
  - Refrescar con `POST` nativo y el filtro elegido;
  - Filtrar dentro de `<noscript>`;
  - las pestañas sin JavaScript;
  - "Nuevo", el extracto y "Ver completo";
  - Origen y Enlazados con `<details>`;
  - `target="_blank"` y `rel="noopener noreferrer"`.
- Refrescar es `c-btn c-btn--secondary` con el ícono `refresh`. Los errores son `c-alert--danger` y los avisos `c-alert--warning`.
- Las pruebas ajustadas están en el commit 🔴, no en el 🟢.
- La verificación con Chrome sin interfaz da los valores esperados en claro y oscuro.
- El usuario confirma la revisión visual.
- Documentación al día: `AGENTS.md` describe Incidencias en Tailwind (tarjetas, macro, botones, alertas, insignia, `h3` de grupos) y `README.md` dice qué páginas usan `app.css`.

### Etapa 4 — Quitar de `components.css` lo que solo usaba Incidencias
**Estado:** ⬜ Pendiente
**Tanda:** 3

**Qué vamos a hacer:** borramos de `components.css` las reglas y el token de la decisión 9, junto con las pruebas que las vigilaban. Agregamos una guarda: toda clase `c-*` que dibuja Estadísticas (y la franja de `base.html`) sigue definida en `components.css`. Ninguna pantalla cambia.

**Archivos que se tocan:**
- `src/radar_equipo/web/static/components.css` — se borran las reglas y `--c-table-background` de Palette.
- `tests/web/test_incidents_web.py` — se borran `CSS_PATH`, `test_components_css_sets_a_relative_minimum_width_for_the_summary_column`, `test_the_badge_uses_the_tested_color_pair_and_no_fixed_colors` y `test_the_comment_cell_css_limits_the_width_…`. Las cubre `test_app_css.py` desde la etapa 2.
- `tests/web/test_components_web.py` — se borran las pruebas de `.c-links` sobre `components.css` y `css_body`, si queda sin uso.
- `tests/web/test_palette_css.py` — se quita `--c-table-background` de las variables, valores aprobados y pares AA, y se borra `test_ticket_table_cells_are_painted_with_the_table_token`. Se agregan la prueba de reglas borradas y la guarda.
- `AGENTS.md` — viñetas de `components.css`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", viñetas de `components.css`: ya no define pestañas, insignia ni clases de Incidencias, y su Palette no tiene `--c-table-background`. Solo lo carga Estadísticas, hasta que migre.
- `README.md` — sin cambios de documentación: no cambia nada visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias sobre `components.css` y componente (HTML de `/stats`).
- Crítica: no.
- Antes del 🔴: `ruff check`, `ruff format --check` y `py_compile` sobre los tres archivos de prueba.
- Pruebas existentes que se borran o ajustan **en el 🔴, nunca en el 🟢**: las listadas en "Archivos que se tocan".
- Casos de prueba (se escriben primero):
  - `components.css`, sin comentarios, no tiene ninguna regla cuyo selector contenga `c-ticket-summary`, `c-ticket-table`, `c-comment-`, `c-origin-list`, `c-links`, `c-badge` o `c-tabs` → falla hasta borrarlas.
  - Ninguno de los cuatro contextos de tema de la Palette de `components.css` declara `--c-table-background` → falla hasta borrarlo.
  - Guarda (caracterización, pasa desde el inicio): se toman las clases `c-*` del HTML de `/stats` con datos, de `/stats` con Jira caído (alerta de error) y de un miembro (`stats_member.html` vía HTMX). Cada clase tiene al menos una regla en `components.css`. Así `c-nowrap`, `c-form--toolbar`, `c-row--toolbar`, `c-field`, `c-actions` y las del menú quedan vigiladas.
  - `--c-selected-background` sigue declarado en los cuatro contextos (prueba existente, caracterización).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `grep -nE "c-ticket|c-comment|c-origin|c-links|c-badge|c-tabs|table-background" src/radar_equipo/web/static/components.css` no devuelve nada.
- `uv run python -m pytest tests/web/test_palette_css.py tests/web/test_components_web.py tests/web/test_incidents_web.py tests/web/test_stats_web.py tests/web/test_layout_web.py`.
- Suite completa, `ruff` y `mypy`.
- Prueba de humo: `/stats` se ve igual que antes (Pico) en claro y oscuro.

**Lista para aprobar cuando:**
- `components.css` ya no tiene reglas de Incidencias ni `--c-table-background`, y conserva todo lo que dibuja Estadísticas (la guarda pasa).
- No quedan pruebas que lean de `components.css` reglas borradas.
- Las pruebas borradas o ajustadas están en el commit 🔴.
- `--c-selected-background` y las reglas de chips y segmented siguen en su lugar.
- Documentación al día: `AGENTS.md` ya no describe en `components.css` reglas de Incidencias ni `--c-table-background`.

## Riesgos y cosas a vigilar

- **Sello de `static/app.css`.** Si una plantilla cambia sin recompilar, `test_build_css.py` falla. Mitigación: recompilar en las etapas 1, 2 y 3, en el mismo commit que la fuente.
- **Especificidad frente a `.c-table td/th`.** Una regla nueva que fije `padding` o fondo perdería contra `.c-table td`, como en el rechazo del plan del menú. Mitigación: la decisión 8 lo prohíbe y la etapa 2 lo prueba. Si hiciera falta, se usa `.c-table .c-…`.
- **Literales en vez de tokens (`R-07`).** Mitigación: solo `var(--c-*)`, sin `px`, y `theme(--breakpoint-sm)` si apareciera una media query. Lo prueba la etapa 2.
- **Minificación.** Tailwind puede reescribir selectores (`+`, `[open]`) o fusionar reglas. Mitigación: el implementer mira el compilado antes de fijar los selectores esperados. Las pruebas usan `tests/css_rules.py`.
- **`hx-select` y las tarjetas.** Si `#incident-results` saliera de la tarjeta o cambiara de etiqueta, el intercambio movería la tarjeta o rompería pruebas. Mitigación: la decisión 1 lo deja como `div` dentro de la segunda tarjeta, y siguen las pruebas de `hx-*`.
- **Preflight y `details`.** El preflight podría quitar el triángulo de `summary`. Mitigación: Chrome comprueba `display: list-item` (etapa 2).
- **Tabla ancha en móvil.** Con 9 columnas y un resumen de 24rem, la tabla se desplaza dentro de `c-table-wrap`. Mitigación: Chrome comprueba que la página no se desplaza a 375 px (etapa 3).
- **Cabeceras en mayúsculas.** `.c-table th` pone mayúsculas pequeñas: es el aspecto de Registros y se acepta por coherencia. El texto de las pruebas no cambia, porque es CSS.
- **Romper Estadísticas al limpiar.** Mitigación: la guarda de la etapa 4 y el `grep` acotado a las clases de Incidencias.
- **Pruebas viejas sobre `components.css` en la etapa 3.** Siguen pasando porque el archivo no cambia hasta la etapa 4. No se tocan en la etapa 3, para no mezclar.
- **Chrome sin interfaz no disponible** o con otra ruta. Mitigación: el revisor lo dice en su reporte y pide al usuario la verificación manual equivalente, sin aprobar a ciegas.

## Fuera de alcance

- Migrar Estadísticas (`stats.html`, `stats_member.html`) a Tailwind.
- Borrar Pico, `base.html` o `components.css`, y las reglas que ya quedaron sin uso por migraciones anteriores (chips, segmented, `c-row-actions`, `.notice`…). Eso es de las etapas 12 y 13 de `migracion-tailwind.md`.
- Cambiar columnas, textos de las celdas, rutas, el contexto de `routes_incidents.py`, la JQL, la caché o el dominio.
- Guardar la pestaña elegida en la URL, agregar JavaScript o cambiar el aspecto de `c-tabs`.
- Variantes nuevas de `c-badge` o de `c-btn`, y nuevos tokens de color.
- Cambiar la descripción de Incidencias en `README.md` (el comportamiento no cambia).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Tanda 1 (E1, E2) · base `039b029` · E1: reviewer APROBADA (0.93), test-reviewer APROBADA (0.95) · E2: reviewer APROBADA (0.93), test-reviewer APROBADA (0.93); 8 guardas `test_incident_classes_are_not_inside_a_media_query` pasan en rojo como caracterización (verificadas por mutación) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_migrar-incidencias.md`.
