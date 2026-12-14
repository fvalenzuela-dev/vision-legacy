# AGENTS.md

Guía para agentes de IA. Descripción general e instalación: ver `README.md`.

## Stack

Python 3.15 (`requires-python = ">=3.15"`), gestionado con `uv`. FastAPI + Jinja2 + HTMX,
SQLAlchemy + Alembic sobre SQLite, `httpx` para Jira, `pydantic`, `pydantic-settings`,
`python-multipart` (formularios), `tzdata`.
Desarrollo: `pytest`, `pytest-cov`, `diff-cover`, `ruff`, `mypy`, `pytailwindcss` (Tailwind CSS v4 sin Node).

## Estructura

```text
src/radar_equipo/
  app.py            # create_app(): FastAPI, routers, middleware
  main.py           # entry point `radar-equipo`: migrate + uvicorn on RADAR_HOST (127.0.0.1)
  config.py         # Settings (pydantic-settings)
  security.py       # Host/Origin middleware
  messages.py       # backend message constants (R-06, R-07)
  db.py · models.py
  domain/  catalog.py · people_sync.py · records.py · stats.py · summary.py
  jira/    jql.py · client.py · incidents.py · connection.py (texto de los fallos de Jira) · team_summary.py (resumen de Jira) · comment_text.py (texto y ADF de la observación y de los comentarios; ADF a texto) · ticket_actions.py (reglas de finalizar y desestimar) · ticket_comments.py (reglas de los comentarios: menciones, resultados y parche de la caché) · write_errors.py (clasificación de los fallos de escritura en Jira)
  web/     routes_*.py (incl. `routes_history.py`, Historias) · issue_filters.py (Desde/Hasta e «Incluir cerrados» de Incidencias e Historias: lectura, parámetros y campos ocultos) · csv_export.py · downloads.py (cabecera `Content-Disposition` de las descargas) · email_style.py (estilos en línea del correo) · email_view.py (rango de fechas y barras del correo, funciones puras) · static/htmx.min.js · app.css
           email_templates/ (plantilla del correo `stats_summary.html`, fuera de `templates/`: no la escanea Tailwind ni entra en el sello del CSS)
           templates/ (incl. `layout.html`, el esqueleto de todas las páginas;
           `settings_people.html`, parcial de la grilla;
           `components/forms.html`, macros de formulario;
           `components/tables.html`, macro de tabla;
           `history.html` (pantalla Historias, `/history`);
           `components/jira_issues.html`, macros de las tablas de Jira: celdas de clave y comentario y bloque de resultados con pestañas)
           navigation.py (menú y enlace activo) · routes_theme.py (tema claro/oscuro y cookie `theme`)
           routes_dashboard.py (`/dashboard`) · dashboard_view.py (tabla por persona, ya formateada) · stats_jira_view.py (resumen de Jira y tarjetas por tipo de registro de Estadísticas, ya formateados para la plantilla)
           names.py (nombres cortos de personas) · ui_messages.py (textos de pantalla) · deps.py (dependencia de sesión)
  web/styles/app.css          # Tailwind source (stamped build input)
  web/static/app.css          # compiled, minified, stamped CSS (committed)
tools/build_css.py  # compiles Tailwind and writes the stamp
migrations/         # Alembic
tests/  unit/ · integration/ · web/
```

Los módulos se crean etapa a etapa; ver `docs/plans/radar-equipo.md`.

## Interfaz

- `static/app.css` (Tailwind v4; solo lo enlazan las páginas que extienden `layout.html`) lo genera `tools/build_css.py`
  desde `styles/app.css`: minificado y con el sello `/*! radar-css tailwind=<versión> inputs=<sha256>
  output=<sha256> */` en la primera línea. La versión sale de la constante `TAILWIND_VERSION` y se
  pasa a `pytailwindcss` con `TAILWINDCSS_VERSION` (el paquete no fija versión por sí mismo).
  `inputs` hashea la fuente, todas las plantillas y la versión; `output`, el CSS generado.
  `tests/unit/test_build_css.py` recalcula ambos hashes sin ejecutar Tailwind y falla si alguien
  tocó una plantilla o la fuente sin recompilar, o editó el compilado a mano.
  Los hashes ignoran los archivos ocultos de las plantillas (`.DS_Store`), que git no versiona.
  `.gitattributes` marca `static/app.css` como `-diff linguist-generated`: se revisa la fuente, no el
  minificado.
- Los colores de Tailwind son tokens semánticos y viven solo en el bloque "Palette" al final de
  `styles/app.css`, con los selectores de tema (`:root:not([data-theme=dark]), [data-theme=light]`,
  la media query `prefers-color-scheme: dark` con `:root:not([data-theme])` y `[data-theme=dark]`);
  cada bloque declara `color-scheme`. Por cada tipo (`primary`, `secondary`, `success`, `danger`,
  `warning`, `info`, `caution`; `caution` es el naranjo, Tailwind orange) hay `--c-<tipo>`, `-foreground`, `-soft` y `-soft-foreground`; además
  `--c-background`, `surface`, `surface-alt`, `border`, `text`, `muted`, `selected`,
  `selected-foreground`, `focus`, `shadow`, `table-stripe` y `table-hover`. La paleta se llama "Piedra y ámbar"
  (stone + amber de Tailwind). `@theme inline` los mapea a `--color-<nombre>` (clases
  `bg-primary`, `text-danger-soft-foreground`, `bg-surface`…) y `--shadow-card`; `--color-*: initial`
  y `--shadow-*: initial` quitan la paleta por defecto, y `--breakpoint-sm` vale `36rem`. Fuera de
  ese bloque no hay colores fijos. `tests/web/test_tokens_css.py` vigila que cada token exista en los
  cuatro contextos, los valores aprobados de todos los tokens, el contraste AA (4.5:1) de texto sobre fondo,
  sobre la franja y el hover de la tabla y de cada `-foreground` sobre su color, y que el compilado no traiga la paleta por defecto.
- Tokens `--c-report-*` (22, en los mismos tres bloques de la Palette y los cuatro contextos): los colores del correo para Estadísticas
  (`report-card`, `-card-label`, `-card-note`, `-primary`, `-primary-soft` (línea de los títulos de sección; corresponde a `PALETTE["primary-soft"]`, la línea del título del correo, y vale lo mismo que `-card`), `-success`, `-neutral`, `-warning`, `-warning-strong`, `-danger`, `-accent`,
  `-notice`, `-notice-text` y, por estado `development|qa|blocked`, `-soft`, `-border` y `-text`). No están en `@theme inline` (sin
  utilidades `bg-report-*`): solo los leen las clases `c-*` del bloque "Stats" con `var(--c-report-*)`. El valor claro es el de
  `email_style.PALETTE` (la prueba de `test_tokens_css.py` los compara token por token; ningún módulo de producción importa al otro) y el
  oscuro es propio, con contraste AA (3:1 en cifras grandes y relleno de barra, 4.5:1 en el resto) probado en ambos temas.
- `layout.html` es el único esqueleto de las páginas (menú, `main`, botón de tema) y enlaza solo
  `app.css`. Usa clases `c-*` y `container c-container`. `static/` solo contiene `htmx.min.js` y
  `app.css`.
- Densidad en Tailwind: la capa `base` de `styles/app.css` fija `html { font-size: 93.75% }`
  (porcentaje, nunca px, para respetar la letra del usuario) y todo el espaciado en `rem` queda
  compacto; los títulos cumplen `h1 > h2 > h3`, los enlaces usan `primary` y el foco visible usa
  `--c-focus`. El CSS de las clases de layout (`c-container`, `c-app-header`, `c-theme-toggle`) está
  en `@layer components` y solo usa tokens (`var(--c-*)`; con `@theme inline` las variables
  `--color-*` no existen en tiempo de ejecución, así que el CSS propio lee `--c-*`).
- Las macros de formulario están en `web/templates/components/forms.html` y se importan con
  `{% import "components/forms.html" as forms %}`. No leen el contexto (los textos entran por
  parámetro, desde `ui_messages.py`), los atributos extra pasan por `attrs` con `|xmlattr` y está
  prohibido usar `|safe` con datos.
- `segmented` y `chips` son radios y checkboxes reales estilizados con `:has()`, sin JS.
  `chips(..., columns=2|3|4|"auto")`: con números es una grilla de columnas iguales; con `"auto"`
  (`c-chips--auto`, lo usa el formulario de registro) es un `flex` con `flex-wrap` donde cada chip
  mide lo que su texto, en forma de píldora; el aviso de "sin personas" ocupa su propia fila.
  `button_group` usa el único `onclick` permitido: una constante que copia `data-value` al campo
  `data-target` del mismo formulario y no interpola datos; sus botones son
  `c-btn c-btn--secondary`.
- `record_form.html` (alta y edición) extiende `layout.html`: el aviso es `forms.alert("success")`,
  cada error un `forms.alert("danger")` y el formulario va en una `c-card`, con Guardar
  (`forms.button`) en `actions()`. En edición tampoco hay Eliminar: un registro
  solo se borra desde el listado (`POST /records/{id}/delete`).
- Los componentes de formulario para Tailwind viven en `styles/app.css` (`@layer components`,
  mobile-first con el corte `sm` de 36rem, solo `var(--c-*)`): `c-form`, `c-field` (`--narrow`,
  `--date`), `c-row--auto|split|inline|toolbar`, `c-actions`, `c-row-actions`, `c-segmented`,
  `c-chips`/`c-chip`, `c-button-group` y `c-btn` (`c-btn--primary|secondary|danger|success-soft|`
  `danger-soft|info-soft` y `c-btn--sm`; las variantes `soft` usan `--c-<tipo>-soft`, `-soft-foreground` y
  borde `--c-<tipo>`, con el tipo sólido en `:hover`, y comparten `min-width: 7rem` para que Activar
  y Desactivar (y Editar y Eliminar en Registros) midan igual; la grilla de personas usa `danger-soft` en Desactivar y `success-soft`
  en Activar; `c-btn--secondary` es un botón con borde sobre `surface`, con `surface-alt` y borde
  `muted` en `:hover`). Los campos usan `border`, `surface-alt` y `focus` con altura común de
  2.4rem. Las pruebas de estos estilos leen el compilado con `tests/css_rules.py`
  (`tests/web/test_app_css.py`).
- `forms.checkbox(label, name, checked=false, value="on", attrs={})` dibuja una casilla suelta como `<label class="c-chip"><input type="checkbox" …> texto</label>` (reutiliza `c-chip`; sin leer el contexto, atributos extra por `attrs` con `|xmlattr`); lo usa «Incluir cerrados».
- `forms.button(text, variant="primary", type="submit", size=none, attrs={}, icon=none)` dibuja
  `<button type=… class="c-btn c-btn--<variant>[ c-btn--sm]">` y, con `icon`, antepone ese ícono al texto; `variant` (`primary`, `secondary`,
  `danger`, `success-soft`, `danger-soft`, `info-soft`) y `size` (`sm`) vienen del código, nunca del usuario, y
  los atributos extra pasan por `attrs`.
- `web/templates/components/icons.html` define `icon(name)` (`{% import "components/icons.html" as icons %}`):
  conjunto cerrado `pencil`, `trash`, `download`, `list`, `alert`, `chart`, `gear`, `radar`, `book`, `check`, `check-circle`, `x-circle` y `message` (globo de diálogo), `dashboard` (cuatro rectángulos); un nombre desconocido no dibuja nada. Dibuja un SVG con
  `class="c-icon"`, `data-icon`, `viewBox="0 0 24 24"`, `width`/`height` de `1em`, `fill="none"` y
  `stroke="currentColor"` (toma el color del botón, también en `:hover`), `aria-hidden="true"` y
  `focusable="false"`; sin colores fijos, sin `|safe` y sin CSS propio (el `gap` de `.c-btn` lo
  separa del texto). El nombre sale del código; para sumar un ícono se agrega su nombre a la tupla y una rama. Está en
  `COLOR_CHECKED_TEMPLATES`. Editar y Eliminar del listado de Registros llevan lápiz y papelera
  y Exportar CSV el ícono de descarga, antes del texto.
- Correo: la paleta del correo es propia (los colores de la referencia visual, con grises y ámbar oscurecidos; ya no copia `styles/app.css`) y vive solo en `PALETTE` de `web/email_style.py`. `tests/unit/test_email_style.py` descubre solo las constantes de estilo y vigila el contraste AA (4.5:1 texto normal, 3:1 cifras grandes) de los pares usados (estilos con `color` y `background-color` y `CONTRAST_PAIRS`, que suma `LARGE_FIGURE_PAIRS`: las cifras de `CARD_TONES` a 3:1, los únicos pares con ese mínimo), exige que todo color de texto de un estilo tenga un par y que ningún hex quede fuera de `PALETTE`; `contrast_ratio` vive en `tests/contrast.py`. Los estilos van en `px`, con la fuente `Segoe UI, Arial, sans-serif` y sin comillas simples ni dobles; solo tema claro (`ALERT_STYLES` por tipo de alerta, con el estilo de aviso).
- Correo (ruta): `GET /stats/summary.html?date_from=&date_to=` (`routes_stats.export_summary_html`, mismas reglas de fechas que `/stats`; `400` con `HTTPException`) llama a `load_stats_page` y renderiza `email_templates/stats_summary.html` con su propio `Jinja2Templates` (`email_templates`, con `email_style` como global), descargado como `resumen_<desde>_<hasta>.html`. La plantilla solo escribe `style="{{ email_style.X }}"`: sin hex, `class`, `<link>`, `<script>`, `<style>` ni `|safe`. No está en `MIGRATED_TEMPLATES` a propósito (vive fuera de `templates/`). Define las macros `block` (una fila `tr > td` con `BLOCK_CELL` por bloque), `stat_cards`, `bar_chart`, `kind_records` y `progress_row`. Todo va dentro de una tabla `CONTAINER` de 640 px (`width="640"`, `align="center"`, `role="presentation"`, `cellpadding` y `cellspacing`: los atributos de maqueta del contenedor; en el resto del correo se permiten además `height`, `align`, `valign` y `scope`, y ninguno otro aparte de `style`) con una fila de cabecera (`HEADER_CELL`) que trae la marca `ui.EMAIL_BRAND_TEXT` («LEGACY LEGEND TEAM · LLT», `BRAND`), el `h1` con `TITLE` y el subtítulo `SUBTITLE` con `period_text` (solo el rango de `email_view.date_range_text`, sin nombre de período). Los títulos de sección (`h2`) usan `email_style.SECTION_HEADING` (salvo los de los avisos, abajo), los textos sin datos o sin Jira van en `<p>` con `NOTE`, los avisos en `ALERT_STYLES[kind]` y `DANGER_ALERT` es el estilo de la alerta de error. Las pruebas descubren solas las constantes de `email_style` (mayúsculas, sin `_` inicial ni `PALETTE`), así que una constante nueva ya cuenta como estilo permitido. Bloques, en el orden de la pantalla: Resumen de Jira, resueltos por día y por persona (barras horizontales, sin fila de encabezado: `bar_chart(rows)` dibuja el rótulo con `BAR_ROW_LABEL`, la celda que contiene la barra con `BAR_CELL` (solo `width: 100%`), la barra, una sola celda por fila con `height="16"`: `width="{{ row.ai_width }}"` y estilo `BAR_AI` (verde) en la fila del agente, o `width="{{ row.rest_width }}"` y estilo `BAR` (azul) en las demás; `BAR` y `BAR_AI` salen del ayudante `_bar_style(color)`), y la cifra con `BAR_AI_VALUE` (verde `success`) si hay `row.ai_width` (la fila «Agente») y con `BAR_VALUE` (azul) si no; las dos salen del ayudante `_bar_value_style(color)` y la plantilla ya no dibuja «· N con IA»; la ruta pasa `resolved_by_day_bars` y `resolved_by_person_bars`, armados con `email_view.bar_rows` por el ayudante `routes_stats._resolved_bars` (el mismo que usa la pantalla, con `email_view.BAR_MAX_WIDTH`), así que la plantilla no divide ni compara cantidades; `BarRow` trae además `rest_width` y `ai_width`, que calcula `email_view.bar_rows` desde `CountRow.agent` (`bool`, verdadero solo en la fila «Agente» de «por persona»; por día y las personas, falso): `_ai_width` devuelve `width` si `row.agent` y 0 si no (todo o nada, sin tramo parcial) y `rest_width = width - ai_width`; la pantalla y el correo ya los usan); desde la etapa 1 de `agente-en-resueltos-por-persona`, `CountRow` de «por persona» ya llega neto: `stats_jira_view._person_rows` resta `agent_count` a cada persona (las que quedan en 0 salen) y suma la fila «Agente» (`ui_messages.AGENT_ROW_LABEL`, con `agent=True`, así `ai_width == width` y su barra es toda verde; omitida si es 0), sin etiqueta las filas no cambian, con `JIRA_AGENT_LABEL` y `tickets_resolved` disponible (`jira_summary.show_agent_keys`, dentro del bloque `show_resolved`) la grilla «Tickets resueltos por agente» justo después de «por persona» (`h2` con `SECTION_HEADING`, `ui.AGENT_RESOLVED_KEYS_HEADING`; una tabla `TABLE` sin encabezado con una `tr` por fila de `jira_summary.agent_key_rows` (5 claves por fila, las mismas que la pantalla), cada celda `td` con `TD` (las vacías, `<td style=…></td>`, conservan la línea de la fila) y la clave como `<a href="{{ cell.url }}" style="{{ email_style.KEY_LINK }}">` sin `target`; sin claves, `<p>` con `NOTE` y «Sin datos en el período.»; `KEY_LINK` es `primary` subrayado y su par `primary` sobre `surface` ya está en `CONTRAST_PAIRS`; `href` es el único atributo nuevo del correo, además de `style`), Resumen de Historias (`story_cards`), Historias en curso (`stories`: solo el desglose, sin tarjetas de color (las cifras ya están en Resumen de Historias), con `TH` en mayúsculas, la columna Total en `TD_TOTAL` (azul), Finalizadas en `TD_FINISHED` (verde) y la fila Total en `th scope="row"` con `TH_ROW` y sus cifras de En desarrollo, En QA y Bloqueadas en negrita con `TD_TOTAL_ROW`, vía la macro `figure_cell`; todas las celdas salen del ayudante `_cell_style`; `TH` (mayúsculas, 11 px) vale para todas las tablas del correo, también las de registros; los ceros se muestran como «0» y «—» es solo sin dato; sin historias de Jira no se dibujan estas dos y la siguiente), Historias finalizadas (justo después de Historias en curso, dentro del mismo `{% if %}`: `h2` con `SECTION_HEADING` y `ui.STORIES_FINISHED_CARD_TITLE`, y una `TABLE` con encabezados `TH` Clave · Resumen · Asignado y una fila por `stories.finished_rows`, en el orden de la pantalla, con la clave como `<a href="{{ row.url }}" style="{{ email_style.KEY_LINK }}">` y celdas `TD`; `finished_problem` → `<p>` `NOTE`, `finished_alert` → `<p>` `DANGER_ALERT` y sin filas → `NOTE` con «Sin datos en el período.», como Historias en curso), Incidencias no planeadas con Warroom, Reunión y Tarea no oficial (`warroom` y `other_kind_records`, `KindRecords` ya armados: la plantilla no cuenta ni suma). Cada uno es un aviso (tabla anidada `width="100%"`, `role="presentation"` con una celda `NOTICE_STYLES[card.tone]`, sin `margin`: texto de 13 px, fondo `surface-alt` y borde izquierdo de 4 px del color del tono; `_accent_box_style` lo comparte con las alertas) con el `h2` del tipo en `NOTICE_HEADING_STYLES` (14 px negrita), la cifra en `NOTICE_TOTAL_STYLES` (20 px negrita), la tabla de registros con `NOTICE_TABLE` (celdas `TH`/`TD`), «y N más» y «Sin datos» en `NOTE`; son los únicos `h2` sin `SECTION_HEADING` (el de «Incidencias no planeadas» sí lo lleva y va antes del aviso de Warroom). `KindRecords.tone` (un `CardTone`, fijado en `stats_jira_view.KIND_CARD_TONES`: Warroom `danger`, Reunión `accent`, Tarea no oficial `warning`) lo leen el correo y la pantalla (`c-notice--<tono>`). Los textos del aviso usan el color de su tono, salvo el ámbar, que usa `warning-strong` (el borde conserva `warning`); `CONTRAST_PAIRS` suma texto sobre `surface-alt`. Las tarjetas (`stat_cards`) son una fila `CARD_ROW` (`table-layout: fixed`, sin anchos calculados) de celdas `CARD_CELL` con una tabla `CARD_BOX_STYLES[tone]` y una celda `CARD_INNER` de `height="118"`: cifra de 30 px (`CARD_VALUE_STYLES`), rótulo (`CARD_LABEL_STYLES`), nota y nota al pie (`CARD_NOTE_STYLES`); sin cifra no se dibuja su línea. El color sale de `card.tone`, nunca de la plantilla: `CARD_TONES` da por `CardTone` fondo, borde, cifra, rótulo y nota (los tonos planos `primary`, `success`, `neutral`, `warning`, `danger` y `accent` usan fondo `primary-soft` y solo cambian la cifra; `development`, `qa` y `blocked` usan su fondo, borde y texto) y la prueba exige cifra/fondo ≥ 3:1 y rótulo y nota/fondo ≥ 4.5:1 por tono. Tonos: Resumen de Jira → `primary`, `success`, `neutral`, `warning` (más `accent` para Tickets priorizados, solo con `JIRA_PRIORITY_LABEL`, y `primary` para Tickets resueltos por agentes, solo con `JIRA_AGENT_LABEL`, siempre al final: hasta seis celdas en la fila; `CARD_ROW` no cambia); Resumen de Historias → `success`, `qa`, `development`, `warning`, `blocked`. Prueba manual pendiente del usuario (listado de Historias finalizadas en el correo, noviembre de 2026; `uv run radar-equipo`, Jira real con `JIRA_JQL_HISTORY`): en `/stats` pulsar «Exportar resumen para correo», abrir el archivo en el navegador, seleccionar todo, copiar y pegar en un borrador de Gmail y otro de Outlook; comprobar que bajo «Historias en curso» sale «Historias finalizadas» con las columnas Clave, Resumen y Asignado, que cada clave abre su historia en Jira y que el orden coincide con la pantalla. Prueba manual pendiente del usuario (fila «Agente» en resueltos por persona, noviembre de 2026; `uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`; reemplaza a las pruebas del «tramo con IA» en `/stats` y en el correo): abrir `/stats` (Desde el 1 al 30 del mes en curso); en «Tickets resueltos por persona», una persona con tickets etiquetados muestra solo los suyos sin el agente en azul, la fila «Agente» tiene la barra y la cifra verdes y va siempre al final (las personas, por cantidad), y la suma de las cifras es «Tickets resueltos»; tema oscuro: verde, azul y texto se leen; ancho de móvil: la cifra no se corta; «Exportar resumen para correo», abrir en el navegador, copiar y pegar en Gmail y Outlook: lo mismo (en Outlook se aceptan esquinas cuadradas); sin `JIRA_AGENT_LABEL` y reiniciando: no hay fila «Agente» y las personas muestran su total. Prueba manual pendiente del usuario (grilla «Tickets resueltos por agente» en el correo, noviembre de 2026; `uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): en `/stats` pulsar «Exportar resumen para correo», abrir el archivo en el navegador, seleccionar todo, copiar y pegar en un borrador de Gmail y otro de Outlook; comprobar que la grilla sale bajo «Tickets resueltos por persona», con 5 claves por fila, que las casillas vacías conservan la línea de la fila y que cada clave abre su ticket en Jira. Prueba manual pendiente del usuario (rediseño del correo, noviembre de 2026): descargar el correo de un rango de un mes, abrirlo en el navegador, seleccionar todo, copiar y pegar en un borrador de Gmail y otro de Outlook; comprobar la franja azul, las tarjetas en fila con su color, las barras con su largo, el desglose legible y los avisos con borde de color (en Outlook se acepta perder las esquinas redondeadas). Prueba manual pendiente del usuario (estilo del correo en `/stats`, noviembre de 2026): abrir `/stats` (Desde el 1 al 30 del mes en curso), descargar «Exportar resumen para correo» y abrirlo al lado; comprobar los mismos colores en las tarjetas (las dos filas), las barras azules con su largo y su cifra, los avisos con borde rojo, violeta y ámbar, y el Total azul y Finalizadas verde; después cambiar al tema oscuro con el botón del menú y comprobar que todo se lee y no queda ningún bloque claro.
- `forms.alert(kind, text)` dibuja `<p class="c-alert c-alert--<kind>">`: `danger` y `warning` llevan
  `role="alert"`, `success` e `info` llevan `role="status"`, y un tipo distinto no dibuja nada. Cada tipo usa
  `--c-<tipo>-soft`, `--c-<tipo>-soft-foreground` y el borde izquierdo en `--c-<tipo>` (en oscuro, la
  variante `soft` mantiene el aspecto de `.notice`/`.error`). Errores → `danger`, avisos de Jira → `warning`,
  confirmaciones → `success`.
- También en `styles/app.css`: `c-badge` (por defecto `primary`; `c-badge--primary|success|danger|warning|info|caution`
  con los tokens `soft`, borde en el tipo y forma de píldora), `c-table-wrap` (`overflow-x: auto`, borde `border` y
  radio `.625rem`) con `c-table` (celdas compactas con línea inferior `border`; encabezado sombreado en
  `surface-alt` con texto `muted` en mayúsculas pequeñas; filas pares con `table-stripe` y `tr:hover` con
  `table-hover`, declarado después para que gane; sin línea bajo la última fila), `c-card` (`surface`, `border`, `--c-shadow` y radio `.625rem`)
  con `c-card-header` (fila `flex` con `justify-content: space-between`, `align-items: center` y `flex-wrap`; título a la izquierda y acción a la derecha) y `c-card-grid` (una columna bajo `sm`, varias desde `sm`) con su modificador `c-card-grid--compact` (desde `sm`, columnas de `minmax(9rem, 1fr)` en vez de `14rem`, para que las 6 tarjetas del Resumen de Jira queden en una fila en escritorio) y `c-tabs`: las mismas reglas de pestañas sin JS
  (`:checked + label + panel`, tabulación con contorno `:focus-visible`) pero con tokens (`selected`,
  `selected-foreground`, barra en `primary`, rótulo `muted`). `tests/web/test_density_css.py` ya no existe: sus
  pruebas viven en `tests/web/test_app_css.py`.
- Toda tabla de datos de las pantallas migradas (Configuración, Registros, Incidencias y
  Estadísticas) se dibuja con la macro `table(headers, caption, attrs)` de
  `web/templates/components/tables.html`, que se importa con `{% import "components/tables.html" as
  tables %}` y se usa como `{% call tables.table(headers) %}…filas…{% endcall %}`: dibuja
  `div.c-table-wrap > table.c-table` con `thead` (solo si hay `headers`) y deja en el `tbody` lo que
  dibuja el bloque. Un encabezado es un texto o un par `(texto, attrs)`: el par dibuja un enlace con
  `attrs` (por `|xmlattr`), salvo `aria-sort`, que va en el `th`. Un mapa `{"text": …, "class": …}`
  dibuja un `th` simple con esa clase (sin enlace); así la columna Acción usa `c-cell-center`
  (`text-align: center`) en el `th` y en sus `td`. Un `class` en el `attrs` de la tabla se une tras
  `c-table` (un solo atributo `class`). Todo se escapa y no se usa `|safe`. Una tabla nueva no
  escribe `<table>` a mano. Configuración (grilla de personas), Registros (`records_list.html`,
  `records_table.html`, sobre `layout.html`) e Incidencias ya la usan, igual que Estadísticas; el título del listado y Exportar CSV van en un `c-card-header` dentro del parcial `#records-table` (así el enlace sigue los filtros con HTMX); en Registros, Eliminar es `c-btn
  c-btn--danger-soft c-btn--sm` (conserva su `confirm`), Editar es un enlace `c-btn c-btn--info-soft c-btn--sm` y Exportar CSV
  un enlace `c-btn c-btn--success-soft c-btn--sm` (`.c-btn` fija `text-decoration: none`); la columna Acciones usa `c-cell-center`.
  `records_list.html` deja el `h1` y la alerta arriba y agrupa Filtros y Registros en dos `c-card`
  (`aria-labelledby` ↔ `h2`) dentro de `.c-card-stack`; `#records-table` va en la tarjeta del listado y el
  parcial `records_table.html` no trae tarjeta.
  Los filtros de Registros se aplican al cambiar un campo (`hx-get` con `hx-trigger="change"`); el botón
  Filtrar (`actions()` completo) queda dentro de `<noscript>` como respaldo sin JS, con el formulario en `GET`.
  El filtro de período es un `forms.field(control="select")` con `period` (`RecordPeriod`, por defecto
  `all`; otro valor responde `400`, vacío cuenta como `all`). `get_filters` calcula los extremos con
  `period_bounds` y el día de `records.santiago_today(clock)`; el router no hace aritmética de
  fechas. `RecordFilters.query_string` escribe `period` y omite `all`, así que sin filtro la URL y el
  enlace del CSV quedan sin parámetros. El CSV se nombra con las fechas reales del período
  (`registros_inicio_fin.csv` con `all`). `date_from` y `date_to` en la URL de `/records` y del CSV
  se ignoran (`200`, como período `all`).
- Incidencias también tiene sus reglas en `styles/app.css` (`@layer components`, bloque "Incidents" antes de la
  Palette; solo `var(--c-*)` y `rem`, sin media queries; si hiciera falta un corte, `theme(--breakpoint-sm)`):
  `c-ticket-summary` (`min-width: 24rem`, el resumen no se comprime y la tabla se desplaza en `c-table-wrap`),
  `c-origin-cell .c-origin-list` y `c-origin-status-cell .c-origin-list` (una columna, un origen por línea),
  `c-ticket-group` (`1.5rem` entre grupos consecutivos). Ninguna fija `padding`, `border-bottom`, `vertical-align` ni fondo, que son de
  `.c-table th/td`; si hiciera falta, el selector debe ser `.c-table .c-…` para ganarles en especificidad.
  `tests/web/test_app_css.py` lo vigila.
- Estadísticas tiene su bloque "Stats" en `styles/app.css` (`@layer components`, antes de la Palette; solo
  `var(--c-*)` y `rem` (única excepción: la línea de `2px` bajo el título), sin media queries; lo usa `stats.html`): `c-stat` (marca sobre `c-card` con `text-align: center`),
  `c-stat__label` (`muted`, `.8rem`, `600`, sin mayúsculas, `letter-spacing` en `em`), `c-stat__value` (`block`, `2rem`, `700`, color `text`),
  `c-stat__note` (`muted`, `.875rem`), `c-stat--<tono>` (uno por `CardTone`, `article.c-card.c-stat.c-stat--<tono>`: `.c-stat.c-stat--<tono>` pone fondo y borde y
  `.c-stat--<tono> .c-stat__value|__label|__note` el color; los tonos planos `primary|success|neutral|warning|danger|accent` usan fondo y borde `report-card`, la cifra en
  `report-<tono>`, el rótulo `report-card-label` y la nota `report-card-note`; `development|qa|blocked` usan `report-<tono>-soft`, `-border` y `-text` para todo), `c-stats-heading`
  (el `h2` de cada sección de `#stats-results`, como el título del correo: `report-primary`, `700`, línea inferior de `2px` en `report-primary-soft`; no lo llevan el `h2` de filtros ni los `h2` de los avisos),
  `c-stats-results` (columna `flex` con `gap` de `1.5rem`) y
  `c-stats-toolbar` (`flex` alineado al final), `c-bars` (lista `flex` en columna sin viñetas, margen ni relleno, `gap` de `.5rem`) con `c-bar` (grilla `minmax(0, 10rem) 1fr auto`,
  `align-items: center`, `gap` de `.75rem`), `c-bar__label` (`nowrap` con puntos suspensivos), `c-bar__track` (`100%` de ancho, `1.0667rem` de alto, los 16 px del correo),
  `c-bar__fill` (`fill: var(--c-report-primary)`), `c-bar__fill-ai` (`fill: var(--c-report-success)`, la barra de la fila «Agente», que ocupa el lugar de la azul), `c-bar__figures` (`white-space: nowrap`, envuelve la cifra) y `c-bar__value` (`report-primary`, `700`) con su modificador `c-bar__value--ai` (`report-success`, `700`, la cifra de la fila «Agente»). El par `report-success` sobre `surface` se prueba a 3:1 como relleno en `test_tokens_css.py`. Los avisos de Warroom, Reunión y Tarea no oficial (`kind_records_card`) son `section.c-card.c-notice.c-notice--<tono>` con `h2.c-notice__heading`:
  `.c-card.c-notice` fija fondo `report-notice`, texto `report-notice-text`, sin sombra y solo el borde izquierdo de `.25rem`; `.c-notice.c-notice--danger|accent|warning`
  pinta ese borde con `report-danger|accent|warning` y el `h2` y la cifra con el mismo color (en el ámbar, `report-warning-strong`); dentro del aviso la cifra mide `1.3333rem` y
  la nota usa `report-card-note`. La tabla interna sigue siendo `c-table` sobre `surface`. La plantilla solo interpola `card.tone` (un `CardTone` cerrado, nunca texto libre):
  `tests/web/test_template_classes.py` trata un token de clase que termina en `--` como prefijo dinámico y exige que esté en `DYNAMIC_CLASS_PREFIXES`
  (`c-notice--` con los tonos de `KIND_CARD_TONES`, `c-stat--` con `CardTone`) y que cada `prefijo + valor` exista en el CSS compilado; un prefijo no listado hace fallar la prueba.
  `tests/web/test_app_css.py` exige que las clases `c-notice--*` del compilado sean exactamente esos tonos. `c-stat` es solo una marca sobre `c-card`: no redefine `padding`,
  `border` ni `background`. `tests/web/test_app_css.py` lo vigila.
- Resumen de Jira en `stats.html` (dentro de `#stats-results`, justo bajo la barra de exportar, con piezas existentes; su único CSS
  propio es el modificador `c-card-grid--compact`): `section[aria-labelledby=stats-jira-summary-heading]` con un `h2`, las alertas (`forms.alert`: error →
  `danger`; avisos de dato viejo o truncado → `warning`, sin repetidos) y una `c-card-grid c-card-grid--compact` (solo esta; las de Historias no llevan el modificador) de 4 a 6 `c-stat` (Tickets resueltos,
  Historias finalizadas, Tickets desestimados y Tickets pendientes con la nota "N en deploy · … · N otros" y "foto del
  momento"; la quinta, Tickets priorizados (`TICKETS_PRIORITIZED_CARD_TITLE`), va al final, sin nota, solo con `JIRA_PRIORITY_LABEL` y muestra "—" si falla `tickets_open` o `tickets_resolved`; la arma `_cards` con `TeamSummary.prioritized_count` y tono `accent`; la sexta, Tickets resueltos por agentes (`TICKETS_AGENT_RESOLVED_CARD_TITLE`), va después, sin nota, solo con `JIRA_AGENT_LABEL`, con `TeamSummary.agent_resolved_count`, tono `primary` y "—" si falla `tickets_resolved`; `load_stats_page` pasa `agent_label`); una tarjeta sin datos muestra "—", y sin `JIRA_JQL_HISTORY` la de historias muestra
  `STORIES_NOT_CONFIGURED_TEXT` sin cifra. Sin Jira, el bloque es solo `JIRA_NOT_CONFIGURED_TEXT`. Siguen "Tickets resueltos por día"
  (`stats-resolved-day-heading`; por semana ISO si el rango pasa de 31 días, `team_summary.is_weekly_range`) y "…por persona", ambos como barras horizontales
  (macro `bar_chart` de `stats.html`: `ul.c-bars` con un `li.c-bar` por fila, rótulo en `span.c-bar__label`, barra decorativa `svg.c-bar__track[aria-hidden]` con un
  `rect.c-bar__fill` cuyo `width` es un atributo en porcentaje (nunca `style=`) con `row.rest_width` y solo si lo hay, o bien, solo si `row.ai_width`, un `rect.c-bar__fill-ai` con `x="0"` y su `width` en %: a lo sumo un `rect` por fila; la cifra va en `span.c-bar__figures` > `strong.c-bar__value`, con `c-bar__value--ai` si hay `row.ai_width`, y la pantalla ya no muestra «· N con IA» (los campos de `BarRow` están descritos en «Correo (ruta)»; la plantilla no resta ni compara). En «por persona», `by_person` ya trae las filas netas y la fila «Agente» (ver «Correo (ruta)»); sin fila de encabezado;
  `routes_stats._resolved_bars(jira_summary, max_width)` arma las dos listas con `email_view.bar_rows` para la pantalla (`SCREEN_BAR_MAX_PERCENT`, 100, publicadas por `_context`
  como `resolved_by_day_bars` y `resolved_by_person_bars`, vacías sin resumen) y para el correo; «Sin datos» por persona sin filas se mantiene). Después, solo con `JIRA_AGENT_LABEL` y `tickets_resolved` disponible (`JiraSummaryView.show_agent_keys`, dentro del bloque `show_resolved`: si la búsqueda falla desaparece con «por día» y «por persona»), `section.c-card[aria-labelledby=stats-agent-keys-heading]` con `h2.c-stats-heading` (`ui_messages.AGENT_RESOLVED_KEYS_HEADING`, «Tickets resueltos por agente») y una `tables.table()` sin encabezado: una `tr` por fila de `JiraSummaryView.agent_key_rows` (`key_rows(keys, base_url, AGENT_KEYS_PER_ROW)` de `stats_jira_view`, función pura que parte `TeamSummary.agent_resolved_keys` en tuplas de 5 `KeyLink` (`issue_key`, `url` de `browse_url`) y rellena la última con `None`), con `td.c-nowrap` y enlace con `target="_blank"` y `rel="noopener noreferrer"` por clave o `<td></td>` por `None` (la plantilla solo pregunta `{% if cell %}`, no cuenta ni parte filas); sin claves, `NO_DATA_TEXT` y sin tabla. Sin CSS nuevo. Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): abrir `/stats` (la semana en curso, sin tocar las fechas) y ver la grilla bajo «Tickets resueltos por persona», con 5 claves por fila y casillas vacías al final; pulsar una clave y comprobar que abre el ticket en otra pestaña; contrastar la cantidad de claves con la tarjeta «Tickets resueltos por agentes»; cambiar al tema oscuro y comprobar que se lee; achicar a ancho de móvil y comprobar que la tabla se desplaza dentro de su recuadro sin desplazar la página. Después, una
  `section[aria-labelledby=stats-stories-summary-heading]` con un `h2` «Resumen de Historias» (`STORIES_SUMMARY_HEADING`) y su fila
  `div.c-card-grid#stats-stories-cards` con 5 `article.c-card.c-stat` armados por `_story_cards` (`JiraSummaryView.story_cards`;
  Finalizados de `finished_count`, En QA y En Desarrollo de `in_progress.qa`/`development`, Pendientes de
  `unassigned_todo_stories` con la nota `STORY_CARD_PENDING_NOTE` y Bloqueados de `blocked_stories`, al final; títulos en `ui_messages.py`, En QA reutiliza `QA_HEADING`; sin
  `JIRA_JQL_HISTORY` las cinco van sin cifra y con `STORIES_NOT_CONFIGURED_TEXT`, una sección caída deja "—" solo en sus
  tarjetas y sin Jira no se dibuja), que comparte con la grilla del Resumen la macro `stat_card` de `stats.html`, y las
  tarjetas de historias (`stats-stories-finished-heading`: clave con enlace `browse_url`, resumen, épica o `EMPTY_CELL_TEXT`,
  asignado y `dd/mm`; `stats-stories-progress-heading`: el desglose por
  asignado (Asignado · En desarrollo · En QA · Bloqueadas · Total · Finalizadas (período), sin "Otros") con la fila Total como
  `th scope="row"`, sin fila de historias sin asignar (la fila Total suma solo las filas, así que difiere de las tarjetas cuando las hay); cada una, con `tables.table`, muestra
  `STORIES_NOT_CONFIGURED_TEXT` sin `JIRA_JQL_HISTORY`, una `forms.alert("danger")` si su sección falla y "Sin datos" si
  no hay filas), después de ellas
  `section[aria-labelledby=stats-unplanned-heading]` con un `h2` «Incidencias no planeadas» (`ui_messages.UNPLANNED_HEADING`, también sin Jira) y dentro la tarjeta Warroom
  (`stats-warroom-heading`, tras Historias en curso; la arma `build_kind_records(session, report, EMERGENCY)` y la dibuja la macro `kind_records_card` de `stats.html`, que recibe un `KindRecords` con `heading_id`, `heading`, `total`, `rows`, `more` y `tone` (la clase `c-notice--<tono>` de la tarjeta; también lo lee el correo), con id y título de la constante `KIND_CARD_HEADINGS`: conteo de `report.team.by_kind` y hasta `PAGE_SIZE` registros del tipo de `list_records` con sus personas, de `people_names_by_record` como en Registros, con "y N más"; columnas Nombre (las personas) · Fecha · Duración · Descripción); no hay línea de fuente ni enlaces de desestimados (la cifra vive en la tarjeta «Tickets desestimados»). Fuera de esa sección y justo después van dos tarjetas más, `section.c-card.c-notice` con la misma macro: Reunión (`stats-meeting-heading`) y Tarea no oficial (`stats-unofficial-heading`), una por tipo de `stats_jira_view.OTHER_KIND_CARDS` (`MEETING`, `UNOFFICIAL`), que `show_stats` pasa como la lista `other_kind_records` (`_context` la publica) y la plantilla recorre con `kind_records_card`, sin contar; se ven también sin Jira.
  `SummaryCard` lleva `tone` (`CardTone`, por defecto `primary`), asignado en `stats_jira_view`: `stat_card` de `stats.html` lo interpola como `c-stat--{{ card.tone }}` (cifra primero, luego rótulo y notas) y el correo lo lee igual. Historias en curso no dibuja tarjetas, ni en la pantalla ni en el correo (ya no hay `progress_cards`, `#stats-progress-cards`, `progress_note` ni `STORIES_PROGRESS_NOTE`). En el desglose, las celdas Total llevan `c-stats-total` (`report-primary`, `700`) y las de Finalizadas `c-stats-finished` (`report-success`, `700`), también en la fila Total; esa fila es `tr.c-stats-total-row` (celdas en `700` y su `th scope="row"` con color `text`, sin mayúsculas, con el tamaño de una celda y `background-color: inherit`). Las reglas son `.c-table .c-stats-…` para ganarle en especificidad a `.c-table th/td`.
  Las cifras salen de `build_team_summary`; `web/stats_jira_view.py` las deja formateadas (la plantilla no cuenta ni suma) y
  `show_stats` pasa `jira_summary`, `warroom` y `other_kind_records`. La carga en frío hace 4 búsquedas con
  `JIRA_JQL_HISTORY` y 2 sin historias (abiertos y resueltos); en ambos casos una menos si la de abiertos ya está en la caché de Incidencias. Estadísticas no consulta el rango de Jira: solo lo hace `/stats/summary.json`.
- `tabs(legend, name, items, selected=none)` dibuja pestañas con radios reales dentro de un `fieldset`/`legend`:
  `items` son triples `(key, label, payload)` y el contenido de cada panel sale del bloque
  `{% call(payload) %}`. Cada panel se muestra con `:checked + label + panel` (sin JS); los ids son
  `<name>-<key>`, con claves seguras (constantes o enteros), y la barra de etiquetas se envuelve en
  varias filas. Con `selected=none` solo el primer radio va marcado; con una clave, solo ese radio, y si la clave no coincide con ninguna cae al primero (Historias no la pasa); sin `items` no dibuja nada. Aspecto: el `legend` es
  un rótulo chico, atenuado y en mayúsculas en su propia fila; cada pestaña lleva una línea inferior
  (`--c-border`) que un `::after` del `fieldset` completa a todo el ancho, y el panel deja espacio
  arriba para que la tabla no quede pegada. Sus reglas `c-tabs*` viven en `styles/app.css`.
- `layout.html` configura htmx con `<meta name="htmx-config">` y `historyRestoreAsHxRequest: false`:
  al volver atrás sin caché de historial se pide la página completa, no el parcial `HX-Request`.
- La franja del menú es `<header class="c-app-header"><nav class="container">` (fondo a todo el
  ancho, línea inferior); `app.css` usa `--c-surface-alt` y `--c-border`. Queda fija arriba al
  desplazarse (`position: sticky`, `top: 0`, `z-index: 10`) en todos los anchos.
- El `nav` de la franja tiene tres `ul` con clase, en el orden del foco (marca, enlaces, tema):
  `c-app-brand` (logo y título), `c-app-menu` (enlaces) y `c-app-tools` (botón de tema). Desde `sm`
  (36rem) es una sola fila, grilla `auto 1fr auto`: marca, enlaces con una línea
  vertical (`border-left: 1px solid` y `padding-left: 1rem`) y tema a la derecha. En móvil es una
  grilla `1fr auto`: marca y tema en la fila 1 y `c-app-menu` en la fila 2, a todo el ancho
  (`grid-column: 1 / -1`), con `border-top: 1px solid` (`--c-border`) y sin línea vertical. Las posiciones salen de
  `grid-row`/`grid-column` explícitos en `.c-app-header .c-app-brand|menu|tools`, así que en móvil
  el tema se ve antes que los enlaces aunque el foco pase por ellos primero. Los enlaces son `inline-flex` con `white-space: nowrap`
  y la fila usa `flex-wrap: wrap`: en móvil se envuelven, sin desplazamiento de la página. No hay
  `nth-of-type`; la única media query de la franja es la de `sm`;
  la regla de la fila es `.c-app-header .c-app-menu` (mayor especificidad que el reinicio de los
  `ul`) para que su `margin-top` y su `gap` (`.5rem`, igual en `app.css`) se apliquen. Los
  enlaces son píldoras (`border-radius: 9999px`) con texto neutro y sin subrayado; en `:hover`
  muestran un fondo `--c-surface`, y el activo
  (`aria-current="page"`) usa `--c-primary-soft` / `--c-primary-soft-foreground`, `font-weight: 600`
  y ninguna barra inferior; su regla va después de `:hover` para conservar el fondo. El foco
  es el global `:focus-visible` (`--c-focus`) en `app.css`, sin regla propia. El logo del título (`<strong class="c-app-title">`) es `inline-flex`
  con `gap`, y su SVG mide `1.25em` y usa `--c-primary`. `nav` y `main` llevan
  `container c-container`.
- El menú se define en `MENU_ITEMS` de `web/navigation.py` (rutas de los `routes_*`, textos en
  `ui_messages.py`). `create_app` lo registra en los dos entornos Jinja con `navigation.install`;
  ningún `routes_*` importa `navigation`. Cada `NavItem` lleva `icon` (obligatorio: un nombre del
  conjunto de `icons.html`, como constante de módulo; Historias usa `book` y va después de Incidencias Jira) y el logo sale de `APP_ICON`, que `install`
  publica como global `app_icon`. `layout.html` importa `icons`: cada enlace dibuja su ícono antes del
  texto y el título lleva el logo (`app_icon`); `layout.html` está en `COLOR_CHECKED_TEMPLATES`. El
  enlace activo (`aria-current="page"`) es el de mayor prefijo de ruta por segmento completo.
- El tema claro/oscuro sale de `theme_toggle(request)` (`web/routes_theme.py`), que `create_app`
  registra con `routes_theme.install` (junto con el global `ThemeChoice`, con el que `layout.html`
  elige el ícono) en los dos entornos Jinja; `layout.html` lo llama y ningún
  `routes_*` pasa el tema a mano. `data-theme` de `<html>` solo toma valores de `ThemeChoice` y se
  omite en `system` (el sistema decide). El botón del menú es un `<form method="post"
  action="/theme">` sin `hx-*` ni JavaScript; el ícono (SVG inline sin colores fijos) y su
  `aria-label`/`title` salen de `ui_messages.THEME_TOGGLE_LABELS`. El botón lleva solo
  `c-theme-toggle` (sin `secondary` ni `outline`: en Tailwind `outline` es una utilidad); `app.css` usa
  `--c-border`, `--c-muted` y `--c-selected`. El campo oculto `next` repite la
  URL de la página al renderizarla solo si responde a un `GET` (en otro método vale `/`), así que
  las pruebas que miran el texto de toda la página usan
  `without_theme_form` (`tests/html_tree.py`).
- Los chips de personas del formulario de registro (alta y edición) muestran `short_person_labels` (`web/names.py`): nombre corto (`short_person_name`) y, si dos personas quedan con el mismo nombre corto (sin distinguir mayúsculas), el nombre completo de ambas. El valor del chip sigue siendo el id; la columna de personas del listado y el CSV no cambian.
- La grilla de personas (`web/templates/settings_people.html`, dentro de `#people-grid`) usa HTMX
  (`hx-get` en encabezados y filtro, `hx-post` en Activar/Desactivar), sin JavaScript propio ni
  dependencias. `status`, `sort` y `order` se validan contra los `StrEnum` de `catalog` (otro valor
  responde `400`); los botones llevan esos tres valores en campos ocultos y, sin HTMX, el `POST`
  redirige con `303` a `/settings?status=…&sort=…&order=…`.
  El filtro (`field`, `id="status-filter"`) y los campos ocultos de cada fila salen de `field` y
  `hidden_fields` de `components/forms.html`; los formularios de fila llevan `c-inline-form` y
  Sincronizar va dentro de `actions()`.
  `settings.html` extiende `layout.html` (Tailwind): los mensajes salen de `forms.alert` (error →
  `danger`, aviso → `success`), los botones de `forms.button` (Activar/Desactivar son `secondary`
  `sm`), la tabla va en `c-table-wrap` > `c-table` y la fila de una persona inactiva lleva
  `text-muted`. Las plantillas migradas (`MIGRATED_TEMPLATES` en `tests/web/test_template_classes.py`, que suma `incidents.html`, `history.html`, `stats.html` y `dashboard.html`)
  solo usan colores semánticos: nada de colores crudos de Tailwind, valores arbitrarios de color,
  clases de Pico (`PICO_CLASSES`), `style=` ni `<style>`; esa prueba lo vigila. El título "Filtros" de las tarjetas de
  filtros (Registros y Estadísticas) es el texto compartido `ui_messages.FILTERS_HEADING`.
- Dashboard (`GET /dashboard`, `routes_dashboard.show_dashboard`, `dashboard.html`, solo personas activas del catálogo con cuenta de Jira y «Sin asignar»; el Total suma las filas visibles, en el menú tras Estadísticas con el ícono `dashboard`): filtros Desde/Hasta con HTMX como `/stats` (`run_for_range` y `catalog_account_names` de `routes_stats`, públicas; fechas inválidas `400`, o `200` con `forms.alert("danger")` con `HX-Request`, sin consultar Jira). Lee `IncidentService.get_summary_issues` (misma caché, sin búsquedas con la caché caliente) y `dashboard_view.build_dashboard(issues, activity)` deja `DashboardView` (`problem`, `alerts` con `figure_text` y `section_alerts` de `stats_jira_view`, `rows` y `total`): «—» en la columna de una sección caída (también en Total), aviso `info` `STORIES_NOT_CONFIGURED_TEXT` sin `JIRA_JQL_HISTORY` y, sin Jira, solo `JIRA_NOT_CONFIGURED_TEXT`. La tabla usa `tables.table` y la fila Total es `tr.c-stats-total-row` con `th scope="row"`. Con `JIRA_AGENT_LABEL` (`Settings.jira_agent_label`, inyectado con `SettingsDep` en `routes_dashboard`), `section.c-card[aria-labelledby=dashboard-resolution-heading]` bajo «Por persona» (dentro del mismo `#dashboard-results`): `dashboard_view.ResolutionTimesView` (6 filas (Bloqueo de documentos, Bloqueo de mail y Otros, cada uno con «Resueltos por agentes» y «Resueltos por personas», en `KIND_LABELS`) con columnas Tipo · Grupo · Tickets · Mediana · Promedio de `ResolutionRow`, ya escritas con `duration_text`: «2 d 4 h», «5 h 30 min», «45 min», «—» sin dato) y, si falla la búsqueda de resueltos, «—» en las 6 filas y `forms.alert("danger")` con `stats_jira_view.section_error_text`; sin etiqueta o sin Jira no se dibuja (`DashboardView.resolution_times` es `None`). Bajo el `h2` va una ayuda (`ui.DASHBOARD_RESOLUTION_HINT`: el tiempo es de la creación al primer paso a «En Deploy») y, si `ResolutionTimes.missing_deploy` es mayor que 0 con la sección disponible, `ResolutionTimesView.warning` (`DASHBOARD_RESOLUTION_MISSING_DEPLOY_TEXT`) como `forms.alert("warning")`. Sin búsquedas nuevas. Solo `GET`; no escribe en Jira.
- `stats.html` extiende `layout.html` (Tailwind). `show_stats` arma la vista con `routes_stats.load_stats_page` (rango, resumen de Jira y tarjetas de registros, en un `StatsPage`, que ya no lleva `period`). Bajo el `h1`, un `div.c-card-stack` con la tarjeta de filtros
  (`section.c-card`, `stats-filters-heading`, formulario `GET` solo con Desde y Hasta (dos `forms.field(type="date", width="date")` de nombres `date_from` y `date_to`, por defecto el lunes y el domingo de la semana en curso), sin selector de Persona ni de Jira ni de período, y Filtrar
  como `forms.button` dentro de `<noscript>`, en `actions()`) y `div#stats-results.c-stats-results`, que contiene el error (`forms.alert("danger")`), la fila
  `c-stats-toolbar` con «Exportar resumen para correo», enlace a `/stats/summary.html?date_from=&date_to=` (`_summary_url(date_from, date_to)`; `c-btn c-btn--secondary c-btn--sm` con ícono de descarga), el
  resumen de Jira (abajo; sus cuatro `article.c-card.c-stat` son lo primero tras la barra: ya no hay tarjetas de horas-persona,
  registros, personas ni tickets de Jira), el resto de tarjetas del resumen y las de registros Warroom, Reunión y Tarea no oficial
  (esta última cierra la página: ya no hay tarjeta «Por persona» ni botones «Exportar CSV» en Estadísticas, ni tarjetas de equipo por tipo, solicitantes o serie semanal).
  Los avisos de Jira son `forms.alert("warning")`.
  El filtro usa HTMX como Incidencias: el formulario lleva `hx-get`, `hx-trigger="change"`,
  `hx-select="#stats-results"`, `hx-target="#stats-results"`, `hx-swap="outerHTML"` y `hx-push-url="true"`, y queda fuera
  de `#stats-results` y no usa `hx-select-oob`. `/stats` no tiene parcial
  (ni `#member-detail`): responde siempre la página completa. `person_id` en la URL se ignora (`200`, con cualquier valor y
  con o sin HTMX); un período no ofrecido responde `400`, también con HTMX (htmx no intercambia ese `400`).
  `/stats/export.csv` ya no existe y responde `404`, con o sin parámetros; el CSV queda solo en Registros (`/records/export.csv`).
  `settings.html` agrupa Personas y Jira en dos `<section class="c-card" aria-labelledby="settings-…-heading">`
  dentro de `.c-card-stack` (columna con separación `1.5rem` y `margin-top: 1.5rem` respecto del
  título y las alertas); `.c-card-grid` usa el mismo `gap` de `1.5rem`, `.c-card` lleva `padding`
  de `1.25rem` (`1.5rem` desde `sm`) y su `h2` `margin-bottom: 1rem`. Las alertas quedan arriba,
  fuera de las tarjetas, y el parcial `#people-grid` sigue siendo solo la grilla (la tabla se
  desplaza en su `c-table-wrap`). Las filas activas de la grilla no llevan atributo `class`.
- `incidents.html` extiende `layout.html` (Tailwind). Bajo el `h1`, un `div.c-card-stack` con una sola
  `section.c-card` ("Tickets de Jira", `aria-labelledby` ↔ `incidents-tickets-heading`): su `div.c-card-header` lleva el `h2` a la izquierda y, a la derecha,
  el formulario `GET` del filtro (`#incidents-filter-form`, sin tarjeta ni título "Filtros": `forms.field` Desde y Hasta de tipo `date`, la casilla `forms.checkbox` «Incluir cerrados» y, bajo ellos, `<p class="text-muted">` con `ui.DATES_APPLY_TO_CLOSED_HINT`: sin la casilla las fechas no filtran); después viene el único
  `div#incident-results`. No hay barra de estado ni texto "Actualizado". No hay botón Refrescar ni ruta de
  refresco (`POST /incidents/refresh` responde `404`): los datos se renuevan cuando vence
  `JIRA_CACHE_TTL_MIN`. Filtrar es `forms.button` `primary` con todo `actions()` dentro de `<noscript>`,
  como en Registros, así que con JavaScript la fila del filtro no deja ningún hueco.
- Las celdas de clave y de comentario de Incidencias y el bloque de resultados (error, no configurado, avisos, pestañas y grupos `outside`) salen de las macros de `components/jira_issues.html` (`key_cell`, `comment_cell`, `results(..., selected_tab=none)`, que pasa `selected_tab` a `tabs`; no leen el contexto, los textos entran por parámetro, y `results` llama al bloque de la página solo con listas no vacías). `routes_incidents.issues_page_context(view, filters, error)` arma el contexto común (con `not_configured_text`; `filters` es un `IssueFilters` válido o los `RawFilters` recibidos, que se dibujan tal cual si no validaron) y publica `filters`, `filter_fields` (los pares ocultos), `date_from_value`, `date_to_value` e `include_closed` (de `issue_filters.filter_context`); `issues_status_code` da el código de estado.
- `history.html` (`/history`, `routes_history.py`) extiende `layout.html` y copia la estructura de Incidencias con las
  macros de `components/jira_issues.html`: `h1` «Historias», `div.c-card-stack` con la tarjeta de filtros
  (`history-filters-heading`, formulario `GET` con `hx-get="/history"`, `hx-trigger="change"`, `hx-target` y `hx-select`
  `#history-results`, `hx-swap="outerHTML"`, `hx-push-url="true"` y Filtrar en `<noscript>`) y la tarjeta «Historias de Jira»
  (`history-stories-heading`) con el único `div#history-results`; sin parcial. Tiene el mismo formulario que Incidencias (Desde, Hasta, casilla «Incluir cerrados» y la ayuda; sin campos ocultos) y lo lee
  `issue_filters.parse_issue_filters` (`400` con un valor inválido; con `HX-Request`, `200` con `forms.alert("danger")` dentro de `#history-results`, sin consultar Jira); llama a `IncidentService.get_stories(filters.jira_filter, filters.date_from, filters.date_to, hide_dismissed=True)`, con ids de pestaña `history-tab-…`.
  Tabla de 5 columnas: Clave, Resumen (`c-ticket-summary`), Épica, Estado y Creación (sin Comentario). La celda Épica sale de
  `routes_history.epic_cell` (enlace `browse_url(epic_key)` con solo la clave, sin el resumen; `EMPTY_CELL_TEXT` sin épica) y el texto
  sin datos de `_not_configured_text` según `view.reason` (`STORIES_NOT_CONFIGURED_TEXT` sin `JIRA_JQL_HISTORY`). La celda Estado es una `span.c-badge` con la clase de
  `routes_history.status_badge_class` (nombre con `strip()` y `casefold()` contra `STATUS_BADGE_GROUPS`, que reutiliza
  las listas de `team_summary`: QA y «Listo para QA» `warning`; En curso, En desarrollo y «Tareas por hacer» `info`;
  deploy y «Listo para deploy» `success`; bloqueado `caution`); otro estado queda en texto plano y la plantilla no compara.
  Vacío: `NO_STORIES_TEXT`. Está en `MIGRATED_TEMPLATES`.
- En Incidencias, el enlace de la clave lleva `target="_blank"` y `rel="noopener noreferrer"`. Cada
  tabla se dibuja con la macro `tables.table` (`c-table-wrap` > `c-table`, sin `.overflow-auto`, sin
  `c-ticket-table` y sin `--c-table-background`), con los `th` en `scope="col"`; las celdas de resumen
  (`th` por el mapa `{"text", "class"}` y `td`) llevan `.c-ticket-summary` (`min-width` en `rem`), así
  que la tabla se desplaza dentro de su contenedor y no comprime el resumen, sin depender del número
  de columnas; la página no se desplaza. La tabla tiene 9 columnas: clave, resumen, estado, creación,
  Origen, Estado origen, Enlazados, Comentario y Acciones (10 con la columna Prioridad, abajo); todas las celdas salvo el resumen llevan `c-nowrap`.
  Con Jira y `JIRA_PRIORITY_LABEL` (`priority_enabled`, que publica `routes_incidents` desde `Settings`: `jira_configured` y etiqueta definida), la columna
  «Prioridad» (`ui.PRIORITY_HEADING`) va entre Estado y Creación: su `td` (`c-nowrap c-cell-center`) es el control. Lleva un
  `form.c-inline-form` (`method="post"`, `action` y `hx-post` `routes_incidents.priority_path(clave)`, `hx-target` y `hx-select` `#incident-results`,
  `hx-swap="outerHTML"`, `hx-push-url="false"`, `hx-include="#incident-results input[name='incidents-tab']:checked"` (solo el radio marcado: incluir
  todo `#incident-results` arrastraría los campos de todas las filas) y `hx-sync="closest .c-card-stack:replace"`: cancela un refresco en vuelo y el
  refresco, con `drop`, se descarta mientras el `POST` está en curso) con los campos ocultos `filter_fields` (`date_from`, `date_to` y, si está marcada, `include_closed`) y `prioritized` (`on` si el
  ticket no está priorizado, `off` si lo está: el estado deseado, nunca «alternar») y un único `button.c-priority-toggle` de solo ícono `check`
  (`type="submit"`, `aria-pressed`, `aria-label` y `title` `ui.PRIORITIZE_BUTTON_LABEL` «Priorizar» o `ui.UNPRIORITIZE_BUTTON_LABEL` «Quitar prioridad»).
  Priorizado lleva `aria-pressed="true"` y `text-caution` (naranjo); si no, `false` y `text-muted`; el color no es la única pista. `.c-priority-toggle` (bloque
  «Incidents: the icon-only toggle» de `styles/app.css`, solo `var(--c-*)` y `rem`) fija forma de píldora, borde `--c-border`, `surface-alt` en `:hover`
  y borde `--c-caution` y fondo `--c-caution-soft` con `aria-pressed="true"`. Sin JavaScript el formulario envía igual (y, sin el radio marcado, la pestaña vuelve a la primera).
  Con la respuesta, `#incident-results` lleva antes de las pestañas `forms.alert("success")` (`notice`) y, si no se pudo parchear la caché,
  `forms.alert("warning")` (`caution`). La plantilla no compara etiquetas. Sin la etiqueta o sin Jira no hay columna, formulario ni botón. Historias no la tiene.
- `POST /incidents/{issue_key}/priority` (`routes_incidents.set_ticket_priority`, `PRIORITY_PATH`; campos `prioritized` (`PriorityState`: `on`/`off`),
  `date_from`, `date_to`, `include_closed` e `incidents-tab`) valida en este orden: sin Jira o sin `JIRA_PRIORITY_LABEL` → `404` sin llamar a Jira (la acción no existe en esa
  configuración); clave fuera de `ISSUE_KEY_PATTERN`, `prioritized` o fechas inválidas (`_validated_filters`, que usa `parse_issue_filters`) → `400`; clave que no está en la
  vista del filtro (otro proyecto, fuera de `JIRA_JQL` o desestimada; un resuelto solo está con la casilla marcada) → `404`. Un fallo de Jira da `200` con la página y un `forms.alert("danger")` en
  español (`jira.connection.priority_error_text`, sin token ni cuerpo crudo: `403` sin permiso para editar, `404` el ticket no existe o no es visible,
  `400` los detalles de Jira, `401` credenciales, red o `5xx` Jira no disponible; una vista caída sin dato previo, el error de Jira y sin `PUT`),
  porque htmx no intercambia 4xx/5xx. Éxito: con `HX-Request` la página `200` con `forms.alert("success")`; sin HTMX, `303` a
  `/incidents?date_from=<desde>&date_to=<hasta>[&include_closed=on][&incidents-tab=<pestaña>]` (`_redirect_to_screen`, con `issue_filters.query_params`; la pestaña solo si es una clave de la vista). Si la base falla tras un `PUT` exitoso
  (`PriorityOutcome.cache_updated` falso) siempre se dibuja la página, con el éxito y un aviso de que la tabla se actualizará al vencer la caché.
  Convive con el refresco: el `POST` cancela un refresco en vuelo y viceversa, y la respuesta conserva filtro y pestaña. Los textos viven en `ui_messages.py`
  (`PRIORITY_*`, `INVALID_ISSUE_KEY_TEXT`, `INVALID_PRIORITY_STATE_TEXT`).
- `POST /incidents/{issue_key}/finish` y `POST /incidents/{issue_key}/dismiss` (`routes_incidents.finish_ticket` y `dismiss_ticket`, `FINISH_PATH`/`DISMISS_PATH`,
  `action_path(clave, accion)`; campos `observation`, `date_from`, `date_to`, `include_closed` e `incidents-tab`; los abre el pop up de más abajo) comparten `_close_ticket_response`
  y validan en este orden: sin Jira (`_actions_enabled`) → `404` sin llamar a Jira (`ACTION_NOT_AVAILABLE_TEXT`); clave fuera de `ISSUE_KEY_PATTERN`, fechas o casilla
  inválidas u observación inválida (vacía al desestimar, de más de 2000 caracteres o con caracteres de control; `_validated_observation`) → `400` sin ninguna petición a Jira.
  Después `IncidentService.close_ticket`: `not_in_view` → `404` y `not_allowed` → `409` **sin HTMX**; **con `HX-Request`** (htmx no intercambia 4xx) ambos responden `200` con
  la página y un `forms.alert("danger")` en `#incident-results` («El ticket ya no está disponible en esta vista», «El ticket ya no está en «En Deploy»…»), sin escribir en Jira
  (el `GET` del pop up sí lo dibuja dentro del pop up). `view_error` → `200` con el error de Jira y sin tabla. Cualquier otro fallo de Jira → `200` con `forms.alert("danger")` de
  `jira.connection.action_error_text(outcome, action)`: dice el paso que falló, «No se hizo
  ningún cambio en Jira.» cuando nada se escribió y «revise el ticket antes de reintentar» si la transición no tuvo respuesta (el comentario viaja dentro de la transición: no existe «comentario escrito y estado sin cambiar»); nunca trae el token, la observación ni el cuerpo crudo.
  Al desestimar un ticket sin asignado (ver «Dominio»): si la asignación falla con `403` dice `ACTION_ASSIGN_FORBIDDEN_TEXT` («El usuario de Jira no tiene permiso para asignarse este ticket.») + «No se hizo ningún cambio en Jira.»;
  con `400` (por ejemplo cuenta no asignable), `401` o `404` usa los textos de siempre + «No se hizo ningún cambio en Jira.»; sin respuesta tras el reintento, `ACTION_ASSIGN_UNKNOWN_TEXT` («Jira no respondió al asignar el ticket; su estado no cambió. Revise el ticket antes de reintentar.»),
  sin el sufijo de «ningún cambio»; si la transición falla con `assigned=True`, el texto de la transición + `ACTION_ASSIGNED_SUFFIX` («El ticket quedó asignado a la cuenta del token.») en lugar de «No se hizo ningún cambio en Jira.» (con `assigned=True` ese sufijo nunca aparece).
  El aviso de éxito de desestimar sigue siendo `TICKET_DISMISSED_TEXT` (no menciona la asignación; decisión del usuario, 2026-11-27).
  Éxito: con HTMX `200` con `forms.alert("success")` (`TICKET_FINISHED_TEXT`/`TICKET_DISMISSED_TEXT` con la clave) y `div#incident-dialog` vacío (dentro de `.c-card-stack`, fuera de
  `#incident-results`); sin HTMX `303` a `/incidents?date_from=<desde>&date_to=<hasta>[&include_closed=on][&incidents-tab=<pestaña>]` (la pestaña solo si es clave de la vista). Si la base falla tras escribir en Jira
  (`cache_updated` falso) siempre se dibuja la página, con el éxito y `forms.alert("warning")`. El éxito de las tres rutas de escritura lo arma `_success_response`.
  Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con un ticket de prueba y `JIRA_PRIORITY_LABEL`): (1) abrir `/incidents` y elegir la pestaña de una
  persona; (2) pulsar el check de un ticket sin marca: se pinta verde, sale el aviso de éxito y la pestaña no cambia; (3) en Jira, el ticket tiene la etiqueta;
  (4) pulsar de nuevo: la marca se va y Jira ya no tiene la etiqueta (ni sus variantes de mayúsculas); (5) esperar un refresco (~60 s): la marca sigue coherente;
  (6) abrir `/stats`: la tarjeta «Tickets priorizados» refleja el cambio (o lo hará al vencer la caché si el ticket no estaba en ella); (7) con un token sin permiso de edición, el aviso dice que no hay permiso.
  Prueba manual pendiente del usuario (tarjeta «Tickets resueltos por agentes»; `uv run radar-equipo`, Jira real, `JIRA_PRIORITY_LABEL` y `JIRA_AGENT_LABEL=LLT_Agent_Resolved` en el archivo de entorno): (1) abrir `/stats` con Desde y Hasta de un mes: la tarjeta aparece al final del Resumen de Jira, azul, con una cifra que no supera «Tickets resueltos»; contrastarla con una búsqueda en Jira (`labels = LLT_Agent_Resolved AND resolved` en el mes, sin desestimados); (2) cambiar a una semana y a un año: la cifra cambia con el rango; (3) tema oscuro: la tarjeta se lee bien; (4) descargar «Exportar resumen para correo», abrirlo en el navegador, copiar y pegar en un borrador de Gmail y otro de Outlook: la primera fila tiene seis tarjetas del mismo ancho, las cifras no se cortan y los rótulos se leen (se acepta que la fila sea algo más alta); (5) quitar `JIRA_AGENT_LABEL` y reiniciar: la tarjeta desaparece de `/stats` y del correo.
  Columna **Acciones** (la última, tras Comentario; `actions_enabled`, que `_render` publica igual a `has_data`: solo con Jira y datos; `ui.ACTIONS_HEADING` en un encabezado `{"text", "class": "c-cell-center"}`
  y `td.c-nowrap.c-cell-center`): «Finalizar» (`c-btn c-btn--success-soft`) si `ticket.can_finish` y «Desestimar» (`c-btn--danger-soft`) si `ticket.can_dismiss` y, en **toda** fila con datos, «Comentarios» (`c-btn--info-soft`, ícono `message`, `c-action-slot-3`, `ui.COMMENTS_BUTTON_LABEL` «Comentarios de OPS-1»; `href` y `hx-get` de `comments_href`); la celda ya no muestra `EMPTY_CELL_TEXT`;
  la plantilla no compara estados. Los enlaces son solo ícono (`c-btn--icon`: cuadrado de `2rem`, sin el `min-width` de `7rem` de las variantes `soft`; `check-circle` verde para Finalizar y `x-circle` rojo para Desestimar, con `aria-label` y `title` «Finalizar OPS-1» / «Desestimar OPS-1», sin texto) y van en un `div.c-icon-actions` (grilla de tres columnas fijas de `2rem`, centrada; Registros sigue con `.c-row-actions`): Finalizar lleva `c-action-slot-1` y Desestimar `c-action-slot-2`, y Comentarios `c-action-slot-3`, así que con un solo botón Desestimar queda en el segundo lugar, Comentarios siempre en el tercero y las filas se alinean. Cada uno es un enlace `<a>` (macro `action_link(ticket, href, clase, ícono, rótulo)`, que recibe el `href` ya armado: `action_href` para Finalizar y Desestimar, `comments_href` para Comentarios) con `href` y `hx-get` iguales (`routes_incidents.action_href(clave, accion, filtro)`:
  `/incidents/<clave>/finish|dismiss?date_from=<desde>&date_to=<hasta>[&include_closed=on]`; `comments_href` arma `/incidents/<clave>/comments?` con los mismos parámetros; ambos reciben un `IssueFilters`), `hx-target` y `hx-select` `#incident-dialog`, `hx-swap="outerHTML"`, `hx-push-url="false"`,
  `hx-include` del radio marcado y `aria-label` «Finalizar OPS-1» (`FINISH_BUTTON_LABEL`/`DISMISS_BUTTON_LABEL`) o «Comentarios de OPS-1» (`COMMENTS_BUTTON_LABEL`). Es la única excepción a «ninguna tabla lleva `hx-`». Historias no tiene la columna.
- Pop up de confirmación (sin JavaScript propio): `GET /incidents/{clave}/finish` y `/dismiss` (`routes_incidents.open_finish_dialog`/`open_dismiss_dialog`, `_dialog_response`; parámetros `date_from`, `date_to`, `include_closed` e
  `incidents-tab`) devuelven la página completa de Incidencias con el pop up abierto en `div#incident-dialog` (dentro de `.c-card-stack`, fuera de `#incident-results`, así que el refresco de
  cada minuto no lo cierra ni borra lo escrito; vacío, `.c-card-stack > :empty` (regla junto a `.c-card-stack`) no ocupa espacio). Validan como el `POST` pero nunca escriben ni piden transiciones: sin Jira (o sin `JIRA_JQL`) `404`, clave
  o filtro inválidos `400`, vista caída `200` con el error y sin pop up; ticket fuera de la vista `404` y ticket que no admite la acción `409` **sin HTMX**; **con `HX-Request`** ambos responden `200`
  con el pop up mostrando un `forms.alert("danger")` (`action_error_text`), sin formulario de envío (solo el botón «Cerrar» del formulario `method="dialog"`). El pop up (`ActionDialog`, macro `action_dialog`) es
  `<dialog open class="c-dialog" aria-labelledby="incident-dialog-heading">`, no modal (sin `aria-modal`: abrirlo modal pide `showModal()` en JS), con `h2` (`DialogSpec.title`), clave y resumen del ticket, el
  `textarea[name=observation]` (`forms.field`, `maxlength` `MAX_COMMENT_LENGTH`, `autofocus`, `required` solo al desestimar), `OBSERVATION_HINT` y el formulario `method="post"` con `action`/`hx-post`
  a la ruta `POST`, `hx-target`/`hx-select` `#incident-results`, `hx-select-oob="#incident-dialog"` (la respuesta trae el contenedor vacío y el pop up se cierra), `hx-swap="outerHTML"`,
  `hx-push-url="false"`, `hx-include` del radio marcado, `hx-sync="closest .c-card-stack:replace"` y los campos ocultos de `filter_fields`. Confirmar es `forms.button` `primary` (finalizar) o `danger` (desestimar); **Cancelar**
  es `forms.button` `secondary` con `form="incident-dialog-cancel"`, que envía el `<form method="dialog" id="incident-dialog-cancel">` vacío y sin `hx-*`: el navegador cierra el `<dialog>` sin JS. Sin
  JavaScript el enlace navega a la página con el pop up y confirmar hace el `POST` normal (`303` de vuelta con el filtro). El CSS es el bloque «Incidents: the action dialog» de `styles/app.css`
  (`.c-dialog`: `position: fixed`, `z-index: 20` sobre el menú, `max-height: calc(100vh - 7rem)` con `overflow-y: auto`, `surface`, `border`, `--c-shadow`, solo `var(--c-*)` y `rem`, sin fondo oscurecido). Textos en `ui_messages.py` (`FINISH_*`, `DISMISS_*`,
  `OBSERVATION_*`, `CONFIRM_*`, `CANCEL_BUTTON`, `CLOSE_BUTTON`). Una alerta del `POST` (ticket cambiado, fallo de Jira) se ve en `#incident-results` y el pop up se cierra.
  Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con tickets de prueba de LLT, `JIRA_CACHE_TTL_MIN` corto): (1) abrir `/incidents` y elegir la pestaña de una persona: un ticket en
  «En Deploy» muestra «Finalizar» y «Desestimar»; uno en otro estado abierto, solo «Desestimar»; (2) pulsar «Finalizar»: se abre el pop up con el cursor en la observación; esperar más de un minuto
  escribiendo: el refresco no lo cierra ni borra el texto; (3) «Cancelar» lo cierra sin cambios en Jira; (4) finalizar con observación: aviso de éxito, el ticket sale de la tabla (filtro «Abiertos»), la
  pestaña no cambia; en Jira, un comentario con el texto literal (probar `*negrita*` y un salto de línea) a nombre del token y el estado «Finalizado»; (5) finalizar sin observación: no aparece
  comentario nuevo; (6) desestimar sin observación: el navegador no deja enviar; con observación: comentario y estado «Desestimado»; (7) si la transición pide «Resolución» y el ticket la tiene vacía: aviso que nombra solo ese campo y sin comentario nuevo en Jira; un campo obligatorio que el ticket ya tiene lleno (por
  ejemplo «Resumen») no bloquea: se comenta y se finaliza (caso del ticket que falló antes); (8) abrir `/stats`: «Tickets pendientes» ya bajó; resueltos y desestimados suben al vencer la caché; (9) con JavaScript desactivado: «Finalizar» abre la
  página con el pop up y confirmar vuelve a `/incidents` con el filtro; (10) tema oscuro: el pop up se lee bien; (11) dejar el pop up abierto, cambiar el ticket en Jira (por ejemplo sacarlo de «En Deploy») y
  abrir el pop up de nuevo: muestra el aviso dentro del pop up.
  Prueba manual pendiente del usuario (comentarios del ticket, diciembre de 2026; `uv run radar-equipo`, Jira real con un ticket de prueba de LLT y al menos una persona activa con cuenta de Jira): (1) abrir `/incidents`: cada fila tiene el globo azul en el tercer lugar, también las que no tienen Finalizar ni Desestimar, y las filas quedan alineadas; (2) pulsar el globo de un ticket con comentarios: el pop up muestra los últimos comentarios, el más nuevo arriba, con autor, fecha y hora de Santiago y saltos de línea; las menciones salen como `@Nombre`; (3) en un ticket con más de 10 comentarios aparece «Ver todos en Jira» y abre el ticket en otra pestaña; (4) escribir un comentario (probar `*negrita*` y un salto de línea), marcar una persona y pulsar Comentar: aviso de éxito, el pop up sigue abierto con el comentario arriba y el formulario vacío; en Jira el comentario es literal, a nombre del token, y la persona queda mencionada y recibe la notificación; (5) la columna Comentario del ticket muestra al autor nuevo sin la insignia «Último»; (6) dejar el pop up abierto escribiendo más de un minuto: el refresco no lo cierra ni borra el texto; (7) con JavaScript desactivado: el globo abre la página con el pop up y Comentar vuelve a ella con la lista nueva; (8) tema oscuro y ancho de móvil: el pop up se lee y se desplaza dentro de sí; (9) con un token sin permiso para comentar: aviso de que no hay permiso y el texto sigue en el formulario.
  Prueba manual pendiente del usuario (mención al creador, diciembre de 2026; `uv run radar-equipo`, Jira real con un ticket de prueba de LLT **creado por alguien fuera del catálogo**, por ejemplo Vicente, Tony o Álvaro): (1) abrir `/incidents` y pulsar Comentarios en ese ticket: al final de «Mencionar a» aparece «Nombre (creador)»; (2) escribir un comentario, marcar al creador y pulsar Comentar: aviso de éxito y, en Jira, el comentario lo menciona y el creador recibe la notificación; (3) en un ticket creado por una persona del catálogo, la casilla del creador no aparece (solo la de la persona); (4) en un ticket creado por una automatización, no aparece casilla del creador.
  Prueba manual pendiente del usuario (asignación al desestimar; `uv run radar-equipo`, Jira real con tickets de prueba de LLT; la cuenta del token debe ser «Usuario asignable» en el proyecto y tener «Asignar issues»): (1) desestimar con observación un ticket sin asignado → en Jira queda asignado a la cuenta
  del token, en «Desestimado» y con el comentario; (2) desestimar uno asignado a otra persona → sigue asignado a esa persona; (3) finalizar uno sin asignado → sigue sin asignado; (4) con un token sin permiso para asignar → el aviso dice que no hay permiso para asignarse el ticket y el ticket no cambió.
  Prueba manual pendiente del usuario (comentario dentro de la transición; `uv run radar-equipo`, Jira real con un ticket de prueba de LLT): (1) desestimar un ticket con observación:
  en Jira queda un comentario con el texto literal y el estado «Desestimado», y la app muestra el aviso de éxito (antes Jira rechazaba el cambio y dejaba un comentario suelto); (2) finalizar un ticket en
  «En Deploy» con observación: comentario y estado «Finalizado»; (3) finalizar sin observación: estado «Finalizado» y ningún comentario nuevo.
  La columna Comentario va antes de Acciones y sale de `IncidentTicket`: la celda (`td.c-nowrap`) muestra solo
  `last_comment.author_name` (o `COMMENT_UNKNOWN_AUTHOR_TEXT`) y, antes, si `comment_unseen`, la insignia
  sólida `<strong class="c-badge">` "Último" (`primary` con `primary-foreground`; la plantilla no compara
  cuentas ni fechas); `comments_incomplete` muestra `COMMENT_UNKNOWN_TEXT` y sin comentario sale
  `EMPTY_CELL_TEXT`. Sin fecha, extracto ni "Ver completo".
  Origen (`c-origin-cell`) y Estado origen (`c-origin-status-cell`) van antes de Enlazados. Cada una
  lista `IncidentTicket.origins` en su `<ul class="c-origin-list">`, en el mismo orden y una línea por
  origen (clave con enlace seguro en Origen, estado en Estado origen). Un estado vacío muestra
  `EMPTY_CELL_TEXT` y, sin orígenes, las dos celdas también; la plantilla no filtra ni cuenta.
  La columna Enlazados es una `td.c-nowrap` con un `<a class="c-badge c-badge--success|danger|info">`
  por enlace de `IncidentTicket.links` (solo la clave, `target="_blank"`, `rel="noopener noreferrer"`,
  URL de `browse_url`), en una sola línea; la clase sale de `routes_incidents.link_badge_class` según
  `IncidentLink.state` (verde finalizado, rojo rechazado, azul el resto), y `title` y `aria-label` de
  `link_status_text` y `link_aria_label` (estado en Jira o, si llega vacío, el texto de `LinkState`).
  La plantilla no compara estados ni cuenta; sin enlaces muestra `EMPTY_CELL_TEXT`.
  El filtro se aplica al cambiar un campo (fecha o casilla) con HTMX (`hx-get`, `hx-trigger="change"`,
  `hx-push-url="true"`, sin JavaScript propio; el formulario lleva `id="incidents-filter-form"` y `hx-include="#incident-results input[name='incidents-tab']:checked"`
  para enviar solo el radio marcado; incluir todo `#incident-results` arrastraría los campos ocultos (`date_from`, `date_to`, `include_closed` y `prioritized`) de los formularios de las filas y el servidor leería fechas equivocadas): `/incidents` no tiene parcial y responde siempre la
  página completa, de la que `hx-select` toma solo `#incident-results` (errores, avisos, "Jira no
  configurado" y pestañas) con `hx-swap="outerHTML"`; el formulario del filtro no se reemplaza. El parámetro `incidents-tab` (`TABS_NAME`; `Query(alias=TABS_NAME)` en `show_incidents`)
  marca la pestaña: `routes_incidents.selected_tab_key(tab_items, raw_tab)` devuelve la clave si está entre las de **esta**
  respuesta y, si no (desconocida, persona inactiva, `outside` ausente, vacía), la primera, o `None` sin pestañas; nunca
  `400` por la pestaña (sí por un filtro inválido), nunca entra en la JQL ni en la clave de caché y no se escribe en la
  página (el contexto la pasa como `selected_tab`). Historias no lee el parámetro.
  Refresco automático: `routes_incidents.INCIDENTS_REFRESH_SECONDS` (60), publicada como `refresh_seconds`, dibuja `div#incidents-refresh` (`hidden`, dentro de `div.c-card-stack` y fuera de `#incident-results`, siempre: también sin Jira, con Jira caído y con `400`) con
  `hx-get="/incidents"`, `hx-trigger="every <refresh_seconds>s [document.visibilityState === 'visible']"` (solo con la pestaña del navegador visible),
  `hx-include="#incidents-filter-form, #incident-results input[name='incidents-tab']:checked"` (filtro y pestaña actuales; solo el radio marcado, por lo mismo que en el filtro), `hx-target`/`hx-select="#incident-results"`, `hx-swap="outerHTML"`,
  `hx-push-url="false"` (ni URL ni historial cambian) y `hx-sync="closest .c-card-stack:drop"`; el formulario del filtro lleva
  `hx-sync="closest .c-card-stack:replace"`, así que un cambio de filtro cancela el refresco en curso y el refresco se descarta si hay algo en vuelo. No hay JavaScript propio; la caché de Jira y `JIRA_CACHE_TTL_MIN` no cambian. Un CSP futuro o `allowEval:false` rompería el filtro `[document.visibilityState === 'visible']` de htmx (no dispararía). Historias no tiene refresco. La URL conserva el `incidents-tab` del último filtro aunque se cambie de pestaña con clic.
  Prueba manual pendiente del usuario (`uv run radar-equipo`, `JIRA_CACHE_TTL_MIN` corto): (1) abrir `/incidents`, marcar «Incluir cerrados» con un rango de un mes y elegir la pestaña Sin asignar; (2) en Red, ver cada ~60 s `GET /incidents?date_from=…&date_to=…&include_closed=on&incidents-tab=unassigned` y la pestaña sigue en Sin asignar; (3) la URL y el botón Atrás no cambian con los refrescos; (4) con otra pestaña del navegador al frente 2–3 minutos no salen peticiones y al volver la siguiente sale en ≤ 60 s; (5) detener el servidor: los tics fallan y la tabla sigue visible; (6) cambiar el filtro justo cuando sale un refresco: queda el filtro nuevo.
  Prueba manual pendiente del usuario (filtro Desde/Hasta, diciembre de 2026; `uv run radar-equipo`, Jira real): (1) abrir `/incidents`: Desde y Hasta muestran el lunes y el domingo de la semana en curso y la casilla «Incluir cerrados» está sin marcar (se ven solo los abiertos, y bajo los campos se lee «Las fechas se aplican a los tickets cerrados.»); (2) marcar «Incluir cerrados»: aparecen además los resueltos de la semana; (3) finalizar un ticket con la casilla marcada: sigue en la tabla con estado «Finalizado» y, sin la casilla, ya no está; (4) cambiar de pestaña y esperar el refresco: se conservan las fechas y la casilla; (5) escribir un Desde posterior al Hasta: aviso rojo en los resultados y sin consultar Jira; (6) en `/stats`, elegir un rango de 45 días: «Tickets resueltos por día» sale por semana; exportar el correo y revisar el nombre `resumen_<desde>_<hasta>.html` y el subtítulo (solo el rango); (7) `/history` con la casilla marcada: aparecen las historias resueltas del rango.
  Dentro de
  `#incident-results`, el error es `forms.alert("danger")` y cada aviso de la vista
  `forms.alert("warning")`; "Jira no está configurado." y "Sin tickets." quedan en `<p>`. En la
  pestaña `outside`, cada grupo es un `div.c-ticket-group` con un `h3` (el `h2` es el título de la
  tarjeta).
- Pop up de comentarios (`GET` y `POST /incidents/{clave}/comments`, `routes_incidents.open_comments_dialog`, `COMMENTS_PATH`, `comments_path(clave)` y `comments_href(clave, filters)`, este último publicado en el contexto para el botón «Comentarios» de la columna Acciones, igual que `comments_path`; parámetros `date_from`, `date_to`, `include_closed` e `incidents-tab`): devuelve la página completa de Incidencias con el pop up abierto en `div#incident-dialog` (fuera de `#incident-results`, como el de Finalizar/Desestimar). Los chequeos comunes (sin Jira → `404` con `COMMENTS_NOT_AVAILABLE_TEXT` en esta ruta y `ACTION_NOT_AVAILABLE_TEXT` en Finalizar/Desestimar, clave o filtro inválidos → `400`) salen de `_checked_dialog_request`, que usan `_dialog_response`, `_close_ticket_response` y las rutas de comentarios. El esqueleto de los pop ups (`dialog`, `h2`, línea «clave · resumen», `<form method="dialog">`) es la macro `dialog_frame` de `incidents.html` y «Cerrar» la macro `close_actions`. Lee **una sola vez** `IncidentService.get_ticket_comments` al abrir (los últimos 10 del más nuevo al más antiguo, sin caché; las cuentas `app` se muestran, a diferencia de la columna Comentario). Vista caída → página `200` con el error y sin pop up; ticket fuera de la vista → `404` sin HTMX y, con `HX-Request`, `200` con el pop up que solo trae `forms.alert("danger")` (`ACTION_TICKET_NOT_IN_VIEW_TEXT`) y «Cerrar»; fallo de la lectura de comentarios → pop up con la alerta de `error_text` y sin lista. El pop up (`CommentsDialog`, macro `comments_dialog`) es `<dialog open class="c-dialog">` no modal con `h2` (`COMMENTS_DIALOG_TITLE`), clave y resumen, un `ol` de `CommentView` (autor o `COMMENT_UNKNOWN_AUTHOR_TEXT` en `strong`, fecha de `format_ticket_date` en `span.text-muted` y el texto en `p.whitespace-pre-line`, todo escapado, sin `|safe`), `NO_COMMENTS_TEXT` sin comentarios y, si hay más de los recibidos, `more_text` (`COMMENTS_MORE_TEXT`) con el enlace «Ver todos en Jira» (`browse_url`, `target="_blank"`, `rel="noopener noreferrer"`); la plantilla no cuenta. «Cerrar» usa el `<form method="dialog">` de siempre. El botón de la tabla es el tercer lugar de la columna Acciones (ver «Columna **Acciones**»).
  Formulario (`CommentForm` dentro de `CommentsDialog`; solo si se conoce el ticket o se intentó comentarlo: el pop up de «ticket fuera de la vista» no lo trae): `method="post"`, `action` y `hx-post` a `comments_path(clave)`, `hx-target`/`hx-select` `#incident-dialog`, `hx-select-oob="#incident-results"` (la columna Comentario se pone al día), `hx-swap="outerHTML"`, `hx-push-url="false"`, `hx-include` del radio de pestaña marcado y `hx-sync="closest .c-card-stack:replace"`; campos: oculto `filter`, `textarea[name=comment]` (obligatorio, `maxlength` `MAX_COMMENT_LENGTH`, `autofocus`) y `forms.chips` `mention` con las personas activas con `jira_account_id` (`IncidentService.comment_mention_options(ticket)` vía `routes_incidents._mention_choices(service, ticket)`, etiquetas de `short_person_labels`; el `value` es el id de la persona, **nunca** el `accountId`; al final, si el ticket de la vista tiene un creador mencionable que no es una persona activa del catálogo, una casilla con `value="reporter"` y el rótulo `REPORTER_MENTION_LABEL` «<nombre corto> (creador)» (`short_person_name`); con creador pero sin personas no sale `NO_MENTIONABLE_PEOPLE_TEXT`; sin personas ni creador, sí; el `accountId` del creador nunca está en el HTML), `COMMENT_HINT`, Comentar (`primary`) y Cerrar.
  `POST` (`routes_incidents.add_comment_to_ticket`; campos `comment`, `mention` repetible, `date_from`, `date_to`, `include_closed` e `incidents-tab`), en este orden: sin Jira → `404` (`COMMENTS_NOT_AVAILABLE_TEXT`); clave → `400`; fechas o casilla → `400`; comentario (`clean_comment_text`; vacío, de más de 2000 caracteres o con caracteres de control → `400` con `COMMENT_EMPTY_TEXT`/`COMMENT_TOO_LONG_TEXT`/`COMMENT_CONTROL_TEXT`, que salen de `COMMENT_PROBLEM_TEXTS` por el ayudante `_cleaned_text`, el mismo de la observación) → `400`; `IncidentService.add_ticket_comment` (`InvalidMentionError` → `400` `INVALID_MENTION_TEXT`, también el marcador `reporter` sin creador mencionable en el ticket; todo esto sin ninguna petición a Jira). Ticket fuera de la vista: `404` sin HTMX y, con HTMX, `200` con el pop up de solo la alerta. Fallo de la vista o de Jira: `200` (htmx no intercambia 4xx) con el pop up abierto, `forms.alert("danger")` de `jira.connection.comment_error_text` (`forbidden`, `not_found`, `auth` y `rejected` con «No se guardó el comentario.»; `unavailable` dice que puede haberse guardado y que se revise el ticket; nunca trae el token, el texto ni el cuerpo crudo), el texto y las menciones marcadas tal como venían (también la del creador, si el ticket sigue en la vista; con la vista caída no se ofrece) y sin lista (no se vuelve a leer; `_comment_failed_response` arma el formulario con el ticket que busca). Éxito con HTMX: `200` con el pop up abierto, `forms.alert("success")` `COMMENT_ADDED_TEXT`, la lista releída con `get_ticket_comments`, el formulario vacío y, si `cache_updated` es falso, `forms.alert("warning")` `JIRA_CACHE_STALE_TEXT`; `#incident-results` trae la vista actual. Éxito sin HTMX: `303` a `/incidents/{clave}/comments?date_from=…&date_to=…[&include_closed=on]` (más `incidents-tab` si es una pestaña de la vista); con `cache_updated` falso, la página con el pop up y el aviso. Los comentarios no se guardan en la caché (solo se parchea `last_comment` del ticket).
- Los tickets de Incidencias se muestran con `forms.tabs` alimentado por `incident_tabs`
  (`jira/incidents.py`); las etiquetas ("Nombre (n)") las arma `routes_incidents.tab_label`, que acorta
  los nombres de persona con `short_person_name` (`web/names.py`; 3 o más palabras: la primera y la penúltima), y la
  plantilla no cuenta ni suma tickets. El filtro de Incidencias e Historias son dos fechas (Desde y Hasta, por defecto la semana en curso) y la casilla «Incluir cerrados»
  (`IssueFilters`, ver «Jira»): `web/issue_filters.py` (`parse_issue_filters`, `query_params`, `hidden_fields`, `filter_context`, `RawFilters` y las dependencias `raw_query_filters`/`raw_form_filters`;
  `JiraRequestError`, que antes vivía en `routes_incidents`) es el único lugar que las lee. La casilla vale `INCLUDE_CLOSED_VALUE` (`on`) o está ausente/vacía (otro valor → error); un valor inválido
  responde `400` sin HTMX y, con `HX-Request`, `200` con `forms.alert("danger")` dentro de los resultados (`error_status_code`), sin consultar Jira; un `filter=` antiguo se ignora. Ya no existen `INCIDENT_FILTERS`
  ni `parse_offered_filter`. Estadísticas no ofrece filtros de Jira (sin `STATS_FILTERS`): `routes_stats.STATS_JIRA_FILTER` es `JiraFilter.RANGE`
  con los extremos del rango, y `jira_filter`, `period`, `from`, `to` y `person_id` en la URL se ignoran (`200`). `week`, `month`, `year`, `current_month` y `current_year`
  quedan en `JiraFilter` sin pantalla.

## Configuración

- `Settings` vive en `src/radar_equipo/config.py` (`load_settings()` lee el archivo de entorno y
  avisa si sus permisos son más abiertos que `600`). Variables en `.env.example`; ver `README.md`.
- Las credenciales (`JIRA_API_TOKEN` es `SecretStr`) nunca se registran en logs ni se muestran.
- `JIRA_JQL_HISTORY` (opcional, JQL base de las historias) no forma parte del grupo de cuatro variables
  obligatorias y se valida igual que `JIRA_JQL` (ni en blanco ni con `ORDER BY`) con un solo
  validador que nombra la variable en el error; definida sin Jira configurado no es un error, pero
  no se usa.
- `JIRA_PROJECT` (opcional) se valida con `PROJECT_KEY_PATTERN`, solo lo usa Sincronizar y solo
  entra en una JQL por `build_project_assignees_jql` (regla en "Jira"); sin él,
  `POST /settings/jira/sync` avisa y no llama a Jira.
- `JIRA_PRIORITY_LABEL` (opcional, `Settings.jira_priority_label`, fuera del grupo de cuatro) es la etiqueta de
  Jira de los tickets priorizados; se valida tal como está escrita con `LABEL_PATTERN` (`\S{1,255}`, `fullmatch`;
  error `INVALID_PRIORITY_LABEL_MESSAGE`), nunca entra en la JQL y definida sin Jira no es un error ni se usa.
  Sin ella (o sin Jira) Incidencias no dibuja la columna Prioridad ni su botón y `POST /incidents/{clave}/priority` responde `404`.
- `JIRA_AGENT_LABEL` (opcional, `Settings.jira_agent_label`, fuera del grupo de cuatro) es la etiqueta de Jira de los tickets
  resueltos por agentes; se valida con `LABEL_PATTERN` (`fullmatch`; error `INVALID_AGENT_LABEL_MESSAGE`, que nombra la variable),
  con el mismo validador que `JIRA_PRIORITY_LABEL` (`_validate_label`, mensaje por campo en `LABEL_MESSAGES`), nunca entra en la
  JQL y definida sin Jira no es un error ni se usa. Sin ella (o sin Jira) la tarjeta «Tickets resueltos por agentes» y la tabla de tiempos de resolución del Dashboard no aparecen.
- La dirección de escucha es `RADAR_HOST` (`Settings.host`, por defecto `127.0.0.1`, validada como IP);
  `main.run` la pasa a uvicorn. `RADAR_ALLOWED_HOSTS` (`Settings.allowed_hosts`, nombres o IPv4 sin
  esquema ni puerto, en minúsculas, validados con `HOST_NAME_PATTERN`) suma `Host` aceptados.
  Docker: `Dockerfile` (python 3.15-slim + uv, proyecto instalado en `/app` junto a `migrations/`,
  usuario sin privilegios, `RADAR_HOST=0.0.0.0`, base en `/data`), `docker-compose.yml` (por defecto el mismo puerto
  dentro y fuera, aunque los chequeos de Host y Origin no lo exigen; `RADAR_PORT` solo lo usa uvicorn, `env_file: .env`, `./data:/data`) y `.dockerignore` (el `.env` nunca entra a la
  imagen). Abierta a la red, la app no tiene login: decisión del usuario (noviembre de 2026).
- Los agentes no leen ni crean el archivo de entorno real; solo `.env.example`.

## Base de datos

- `db.py` crea el engine de SQLite (carpeta incluida; `journal_mode=WAL` y `foreign_keys=ON` en
  cada conexión), la fábrica de sesiones y `upgrade_to_head(db_path)`; `main.run()` la llama antes
  de levantar uvicorn.
- Alembic se configura en `[tool.alembic]` de `pyproject.toml`; `migrations/env.py` toma la ruta de
  `Settings.db_path`. Aplicar a mano: `uv run alembic upgrade head`.
- Crear una migración: `uv run alembic revision -m "..."`.
- La tabla `area`, la columna `record.area_id` y la tabla `record_issue` (vínculos de registros con
  issues de Jira) quedan en la base como datos heredados: el modelo no las mapea y ninguna
  migración las borra ni las modifica. Los registros solo se borran de forma lógica, así que la
  clave foránea de `record_issue` no estorba; un borrado físico futuro chocaría con ella
  (`foreign_keys=ON`).
- Sin tipos exclusivos de SQLite; los datos JSON se guardan como texto.
- Las pruebas usan bases temporales en `tmp_path`, nunca `data/radar.db`.

## Dominio

- Hora-persona (`domain/stats.py`): `duration_min` por el número de participantes del registro; los
  minutos por persona son los `duration_min` de los registros donde participa. Los registros
  borrados (`deleted_at`) nunca cuentan.
- Las semanas son semanas ISO, identificadas por su lunes (`periods.week_start`, que usa `stats`); la serie semanal
  incluye las semanas en 0 del rango.
- `build_period_summary` (`domain/summary.py`) devuelve `PeriodSummary` (`stats`, `records`, `jira`,
  `meta`), sin áreas ni issues: es el contrato de la fase 2 (`resumen_periodo` en la arquitectura, ya
  actualizada). Cambiar sus campos exige actualizar esa arquitectura y el plan de la fase 2.
  Reutiliza `compute_stats` (no recalcula cifras) y lee Jira vía `IncidentService` (con su
  caché).
- `period_totals` (`domain/stats.py`) y `ticket_total` (`jira/incidents.py`) ya no los usa la pantalla de Estadísticas (sin
  tarjetas de totales); siguen con sus pruebas. La web y las plantillas no suman cifras.
- Las pantallas de Incidencias e Historias omiten los issues desestimados: `routes_incidents` y `routes_history` llaman a
  `get_incidents` / `get_stories` con `hide_dismissed=True` (parámetro keyword-only, por defecto `False`, que llega a
  `IncidentService._build_view`). El estado se reconoce con `is_dismissed_status` (`jira/incidents.py`; `strip()` y
  `casefold()` contra `DISMISSED_STATUS_NAMES`: `desestimado`, `rechazado`; `team_summary` usa esa misma función) y el
  filtro actúa antes de repartir los tickets, así que tampoco entran en las cifras de las pestañas. El payload, la caché,
  `get_summary_issues`, `build_period_summary` y `/stats/summary.json` los conservan (`jira.tickets` y `meta.ticket_count`
  los incluyen).
- Las pestañas de Incidencias salen de `incident_tabs(view)` (`jira/incidents.py`): una por persona
  activa (en el orden de `view.people`; las inactivas nunca tienen pestaña), `unassigned` siempre y
  `outside` solo si hay tickets fuera del catálogo o de personas inactivas (estas entran como un
  `OutsideAssignee` con su nombre y los grupos van ordenados por nombre); `[]` si la vista no está en `OK`. Las claves son `person-<person_id>`, `unassigned` y
  `outside` (nunca texto libre) y `count` es la cifra de cada pestaña. No cambia `IncidentsView` ni
  `ticket_total`.
- `sync_people` (`domain/people_sync.py`) hace upsert de personas solo por `jira_account_id`, en una
  transacción: las cuentas nuevas nacen inactivas y no se borra ni se desactiva a nadie. Un nombre
  ocupado lleva el sufijo `(<últimos 6 del accountId>)` y luego `(<accountId>)`; si también choca,
  se omite. No se vincula a personas manuales.
- La grilla de personas filtra y ordena en `catalog.people_grid` con valores de `StrEnum` cerrados
  (`PeopleStatus`, `PeopleSort`, `SortOrder`).
- `IncidentTicket` (`jira/incidents.py`) trae `origins` (los `IncidentLink` que cumplen `is_origin`:
  tipo `Blocks` y el otro issue en el lado `outward`; el orden de Jira) y `links` (el resto, con URL,
  los abiertos primero y el orden de Jira dentro de cada grupo); las URL salen de
  `browse_url` y la web no cuenta. Cada `IncidentLink` lleva `state` (`LinkState`: `done`,
  `rejected`, `other`), que `link_state` calcula al armar la vista (no se guarda: `PAYLOAD_VERSION`
  no cambia y un snapshot viejo también tiene estado). `_Payload` lleva `version` y `PAYLOAD_VERSION` sube cada vez que
  el payload gana datos: un snapshot de otra versión no se reutiliza dentro del TTL, pero sí se
  sirve como dato viejo si Jira falla (con los datos nuevos vacíos).
- `IncidentTicket.prioritized` es verdadero si `JiraIssue.labels` trae `Settings.jira_priority_label` según `has_label(labels, label)`
  (`jira/incidents.py`, pública: `strip()` y `casefold()` por igualdad exacta); `team_summary` usa esa misma función. Sin la etiqueta es falso;
  se calcula al armar la vista y no se guarda (`PAYLOAD_VERSION` no cambia).
- `IncidentTicket.comment_unseen` es verdadero si el último comentario es de una cuenta distinta de
  `_Payload.viewer_account_id` (un autor sin cuenta cuenta como otra persona; sin comentario, con
  la lista incompleta o sin `viewer_account_id` es falso). El dominio lo calcula y nunca se guarda
  estado de lectura. `PAYLOAD_VERSION` vale 9 (la 9 agregó `deployed` a `JiraIssue`; un snapshot v8 se pide de nuevo dentro del TTL y, servido como dato viejo, no trae fecha de deploy; la 8 agregó `reporter_account_id`, `reporter_name` y `reporter_account_type` a `JiraIssue`; un snapshot v7 se pide de nuevo dentro del TTL y, servido como dato viejo, no trae creador; la 7 agregó `labels` a `JiraIssue`; un snapshot v6 se pide de nuevo dentro del TTL y, servido como dato viejo, trae las etiquetas vacías; la 6 agregó `status_category`, `epic_key` y `epic_summary` a `JiraIssue`; un snapshot v5 se pide de nuevo dentro del TTL y, servido como dato viejo, los trae vacíos; la 5 agregó `LinkedIssue.link_type` y `side`; la 4
  agregó `LastComment.text`, que se quitó después sin subir la versión: un snapshot v5 con `text`
  se lee igual y el campo se ignora; uno anterior a la 5 se pide de nuevo dentro del TTL y, servido
  como dato viejo, no trae orígenes).
- Reglas de las acciones sobre un ticket (`jira/ticket_actions.py`, funciones puras sin Jira, no importa `incidents.py`): `TicketAction` (`StrEnum`: `finish`, `dismiss`) y
  `TARGET_STATUS_NAMES` (`finish` → «Finalizado», `dismiss` → «Desestimado»; constantes, no variables de entorno). `can_finish(status)` es verdadero solo con «En Deploy»
  (`EN_DEPLOY_STATUS_NAME`, tras `strip()` y `casefold()`; «Deploy» a secas no; `team_summary.DEPLOY_STATUS_NAMES` reutiliza la constante sin cambiar su contenido) y
  `can_dismiss(status_category)` con cualquier categoría distinta de `done` (vacía cuenta como abierta). `find_transition(transitions, action)` devuelve la primera
  transición (orden de Jira) cuyo `to_name` normalizado es el destino de la acción, nunca por el nombre de la transición, o `None`. `require_observation(action, cleaned)`
  exige texto con `dismiss` (`InvalidCommentError` con `CommentProblem.EMPTY`) y deja la observación opcional con `finish`. `IncidentTicket.can_finish` y `can_dismiss`
  los calcula `_ticket` desde el estado y su categoría; no se guardan (`PAYLOAD_VERSION` no cambia por ellos, así que un snapshot viejo también los trae).
- `IncidentService.close_ticket(issue_key, action, observation, filters)` finaliza o desestima un ticket y devuelve un `TicketActionOutcome` cerrado (`error_kind`
  de `TicketActionErrorKind`, `error_message` solo de Jira y solo con `rejected`, `failed_step` de `ActionStep`: `transitions`, `assign` o `transition`;
  `target_status`, `required_fields`, `cache_updated`, `assigned`, `view_error_kind`/`view_error_message` y `ok`). Orden: (1) limpia y valida la observación (`clean_comment_text` y
  `require_observation`; `InvalidCommentError`, sin ninguna petición); (2) `not_configured` sin Jira o sin `JIRA_JQL`; (3) la vista de `filters` (`IssueFilters`; `_ticket_in_view` llama a `get_incidents(filters.jira_filter, filters.date_from, filters.date_to, hide_dismissed=True)`) con `hide_dismissed=True`
  (`view_error` si falla, `not_in_view` si la clave no está, buscada con `find_in_view`, pública, que también usan `set_priority` y el `GET` del pop up); (4) `not_allowed` si el ticket no acepta la acción (`ticket_accepts(ticket, action)`, pública, que también usa el `GET` del pop up)
  (`can_finish` / `can_dismiss`, validado en el servidor, sin pedir transiciones); (5) lee `get_transitions` **antes de escribir**: `transition_unavailable` si ninguna lleva al
  destino y `needs_fields` (con `required_fields`) solo si la que lleva pide campos obligatorios **que el ticket tiene vacíos**, en ambos casos sin escribir nada. Al **finalizar**, si la transición no pide campos no hay
  lectura extra; si los pide, una sola `get_issue_fields` con sus claves legibles (`readable_field_keys`, por `FIELD_KEY_PATTERN`; una clave que no cumple nunca se pide y cuenta como vacía, y si ninguna es legible no se lee) y
  `missing_required_fields` (`ticket_actions.py`) deja solo los nombres vacíos, en el orden de Jira: vacío (`is_empty_field_value`) es clave ausente, `None`, texto en blanco tras `strip()`, lista vacía u objeto `{}`; `0`, `False`
  y cualquier objeto o lista con datos están llenos. Un fallo de esa lectura (`JiraError`) es `failed_step=transitions` (como un fallo de `get_transitions`) y no escribe nada.
  **Al desestimar** esa lectura se hace siempre y es **una sola** (`_fields_to_read`): las claves legibles de la transición más `assignee` (`ASSIGNEE_FIELD`, una vez, aunque la transición también lo pida), porque el asignado se lee **fresco de Jira**, nunca de la
  caché (la vista puede tener hasta `JIRA_CACHE_TTL_MIN` y alguien pudo tomar el ticket; asignar con un dato viejo lo pisaría). `needs_fields` y `transition_unavailable` no escriben nada, tampoco la asignación. (6) Solo al desestimar y con `is_empty_field_value(values.get("assignee"))`:
  `current_account_id()` (`/myself`; un fallo es `failed_step=transitions` y no escribe nada) y `client.assign_issue(clave, id)` (el id sale siempre de `/myself`, nunca del navegador); un fallo es `failed_step=assign`, `assigned=False` y **no se transiciona**. Se asigna **antes** de transicionar porque asignar es inocuo si
  después la transición falla y un reintento ya ve el ticket asignado. Finalizar no lee ni escribe el asignado. Un ticket que ya tiene asignado no cambia de asignado. (7) una sola escritura de estado: `client.transition_issue(clave, id, comment=texto or None)`, sin reintento; con observación la
  transición lleva `update.comment` (el ADF de la observación limpia) y sin ella solo `transition`, así que o quedan el comentario y el estado o no queda nada. Si falla,
  `failed_step=transition` y `assigned` dice si esta llamada ya asignó el ticket (también es verdadero en el éxito y en el éxito con la base caída). Los fallos de escritura los clasifica `jira_write_error_kind` (`WriteErrorKind`: `forbidden`, `auth`, `not_found`,
  `rejected` para el `400`, `unavailable`), común con `classify_priority_error`. Con éxito parchea la caché (`_patch_closed_ticket`, sin búsquedas ni tocar `fetched_at`; **no parchea el asignado**: un desestimado ya no se muestra en Incidencias ni en Historias (`hide_dismissed=True`) y Estadísticas solo lo cuenta, así que el asignado nuevo no se ve en ninguna pantalla; si la transición falla tras asignar, la tabla lo mostrará asignado al vencer la caché y el aviso ya lo dice): en cada
  snapshot exitoso de la versión actual que tenga la clave, si el destino es de categoría `done` y su JQL es exactamente la de abiertos (`is_open_only_jql`; la cláusula de `OPEN_OR_RESOLVED` contiene `OPEN_CLAUSE` como texto y no cuenta) el ticket se quita; en cualquier otro caso (incluido el snapshot «abiertos o resueltos») se cambian
  su estado y su categoría. Así Incidencias (sin «Incluir cerrados») y Estadísticas (`tickets_open`, `stories_open`) dejan de mostrarlo sin consultar Jira, y los snapshots de período lo
  muestran con el estado nuevo. Un fallo no cambia la caché; si la base falla tras escribir en Jira, `ok` con `cache_updated=False` (como la prioridad). Las rutas `POST` ya existen (ver «Interfaz»).
- Comentarios de un ticket (`jira/ticket_comments.py`, sin Jira y sin importar `incidents.py`; `write_errors.py` aloja `WriteErrorKind`, `jira_write_error_kind` y `jira_write_error_details`; `incidents.py` importa las dos funciones): `mention_options(people)` (`MentionOption(person_id, name)`: personas activas con `jira_account_id`, en el orden del catálogo, sin el `accountId`), `resolve_mentions(people, raw_ids)` (ids de persona en texto → `CommentMention` con el `accountId` y el nombre del catálogo; repetidos una vez, en el orden enviado; `InvalidMentionError`, un `ValueError`, si el id no es un entero ASCII o no es una persona ofrecida: inexistente, inactiva o sin cuenta), `REPORTER_MENTION_VALUE` (`reporter`, el único marcador que el navegador envía para el creador; comparación exacta), `reporter_mention(issue)` (el creador de `JiraIssue.reporter_*` es mencionable solo con `reporter_account_type == atlassian` exacto, `reporter_account_id` que cumple `ACCOUNT_ID_PATTERN` y nombre no vacío tras `strip()`; usa el `displayName` de Jira tal cual; si no, `None`), `offered_reporter(people, issue)` (ese creador, salvo que su `accountId` sea el de una persona activa del catálogo, que ya tiene casilla; una inactiva no la tiene), `MentionChoices(people, reporter)` y `mention_choices(people, issue | None)` (las casillas en una sola lectura del catálogo; sin ticket, sin creador), `MentionRequest(people, reporter)` y `parse_mention_values(people, raw_values)` (separa el marcador exacto —`Reporter`, ` reporter` o `reporter,3` son inválidos— y delega el resto en `resolve_mentions`; `InvalidMentionError` antes de cualquier petición), `final_mentions(request, reporter)` (las personas en el orden enviado y el creador al final, una vez por `accountId`; `InvalidMentionError` con `INVALID_REPORTER_MENTION_MESSAGE` si se pidió el creador y no hay uno mencionable; nunca agrega al creador si no se pidió; los usa el servicio, ver abajo), `TicketComments` (`CommentsErrorKind`: `not_configured`, `not_in_view`, `view_error`, `read_error`; `has_more` = `total > len(comments)`), `CommentOutcome` (`CommentErrorKind`: los tres primeros más los de `WriteErrorKind`; `error_message` solo con `rejected`; `cache_updated`) con `classify_comment_error`, y `with_new_comment(issue, comment)` (`last_comment` = autor y fecha del comentario y `comments_incomplete = False`).
- `IncidentService.comment_mention_options(ticket=None)` devuelve un `MentionChoices` (`mention_choices` sobre el catálogo activo, una sola lectura; sin ticket, sin creador). `get_ticket_comments(issue_key, filters)`: sin Jira o sin `JIRA_JQL` → `not_configured` sin llamar a Jira; vista de Incidencias del filtro con `hide_dismissed=True` (caída → `view_error`; clave ausente o desestimada → `not_in_view`, sin pedir comentarios); luego **una** `get_comments` (un `JiraError` → `read_error` con `read_error_kind` de `classify_error`, conservando el ticket). Los comentarios nunca se guardan en la caché ni en el payload. `add_ticket_comment(issue_key, text, raw_mention_ids, filters)` valida en este orden: menciones contra el catálogo activo con `parse_mention_values` (`InvalidMentionError`, sin ninguna petición), `not_configured`, vista (`view_error` / `not_in_view`, sin `POST`), el creador (`final_mentions(request, reporter_mention(ticket))`: `InvalidMentionError` sin `POST` si se pidió `reporter` y el ticket de la vista no tiene creador mencionable, por ejemplo un snapshot v7 servido como dato viejo) y una sola escritura `add_comment` sin reintento (un `JiraError` → `classify_comment_error`; el texto lo limpia y valida la ruta y el cliente lo revalida, `ValueError`). Con el comentario devuelto, `_rewrite_snapshots` aplica `with_new_comment` al ticket de esa clave en cada snapshot exitoso de la versión actual, sin tocar `fetched_at` ni buscar de nuevo (`PAYLOAD_VERSION` no cambia; `comment_unseen` queda falso al armar la vista porque el autor es la cuenta del token); si Jira no devuelve un comentario legible o la base falla (`rollback`) el resultado es `ok` con `cache_updated = False`. Un fallo no cambia la caché.
- `IncidentService.get_stories(jira_filter, date_from, date_to)` es `get_incidents` sobre `JIRA_JQL_HISTORY` (comparten un método interno): mismos filtros, caché y TTL; con `open` comparte snapshot con `stories_open` del resumen. Sin `JIRA_JQL_HISTORY` devuelve `NOT_CONFIGURED` con `reason=NO_HISTORY_JQL` sin llamar a Jira (ni `/myself`). `IncidentsView.reason` (`SummaryReason`, por defecto `None`) vale `NO_JIRA` cuando no hay Jira. `PAYLOAD_VERSION` vale 9.
- `IncidentService.get_summary_issues(date_from, date_to)` devuelve `SummaryIssues` con cuatro
  `SummarySection` (`tickets_resolved`, `tickets_open`, `stories_resolved`, `stories_open`): los
  tickets salen de `JIRA_JQL` y las historias de `JIRA_JQL_HISTORY`, con `build_resolved_jql` y
  `build_open_jql`. Cada sección pasa por `_cached_payload` (el mismo ciclo, TTL y `fetch` con
  `/myself` que `get_incidents`), así que `tickets_open` comparte snapshot con el filtro `open` de
  Incidencias (misma JQL) y `comment_unseen` sigue valiendo. Cada
  sección trae su `status` (`ok`, `not_configured` o `error`), `reason` (`SummaryReason`: `no_jira`
  o `no_history_jql`), `issues` (`JiraIssue`), `fetched_at`, `stale`, `truncated`, `warnings`
  (aviso de dato viejo primero) y su error: si una falla, las demás se muestran igual. Sin
  `JIRA_JQL_HISTORY` las historias no consultan Jira; sin Jira no se busca nada. Una carga en frío
  hace hasta 4 búsquedas (3 si el filtro `open` está en caché) y con la caché caliente, ninguna.
- `IncidentService.set_priority(issue_key, prioritized, filters)` (`jira/incidents.py`) marca o desmarca un
  ticket con `JiraClient.set_label` y `JIRA_PRIORITY_LABEL`, y devuelve un `PriorityOutcome` cerrado (no lanza
  errores a la web): `error_kind` (`PriorityErrorKind`: `not_configured`, `not_in_view`, `view_error`, `auth`,
  `forbidden`, `not_found`, `rejected`, `unavailable`; `None` si salió bien; `ok` lo resume), `error_message`
  (solo los detalles de Jira, y solo con `rejected`: un `400` al escribir no es el error de «consulta» de las
  lecturas) y, con `view_error`, `view_error_kind`/`view_error_message` de la vista. Solo escribe si hay Jira y
  etiqueta (si no, `not_configured` sin llamar a Jira) y si la clave está en `all_tickets` de la vista de
  Incidencias del filtro enviado (`get_incidents(..., hide_dismissed=True)`, normalmente de la caché; una clave
  inválida o de otro proyecto es `not_in_view`, sin `PUT`; una vista caída sin dato previo es `view_error`).
  Tras un `PUT` exitoso `_patch_snapshots` agrega la etiqueta (una sola vez, comparada con `has_label`) o quita
  todas sus variantes normalizadas en cada `JiraIssue` con esa clave de todos los snapshots exitosos de
  `PAYLOAD_VERSION` (también el de `tickets_open` del resumen de Estadísticas, que comparte la tabla), sin
  tocar `fetched_at` ni hacer búsquedas; los demás snapshots, los fallidos y los de otra versión quedan
  intactos y un fallo de Jira no toca la caché. No se invalida el snapshot porque la búsqueda de Jira tiene
  consistencia eventual (volver a buscar podría traer la etiqueta vieja) y borrarlo perdería el respaldo de
  dato viejo. Al desmarcar se envía un `remove` por cada variante de la etiqueta que trae el ticket (`_label_variants`:
  las que `has_label` reconoce, una vez cada una y en su orden, p. ej. `llt_priorizado`; Jira distingue mayúsculas;
  sin ninguna, el texto de `JIRA_PRIORITY_LABEL`), así Jira y la caché quedan coherentes; si falla el segundo, no se
  parchea la caché. Si la base falla al parchear tras el `PUT`, hace `rollback` y devuelve el resultado `ok` con
  `cache_updated` falso (la pantalla avisa que la marca se verá al vencer la caché).
- Un período (`domain/periods.py`) incluye ambos extremos y dura como máximo `MAX_RANGE_DAYS`
  (731) días; Estadísticas y Jira comparten esa constante. `RecordPeriod` (`StrEnum`: `current_week`,
  `current_month`, `current_year`, `all`) y `period_bounds(period, today)` dan los extremos de un
  período de calendario (`None` para `all`, extremos incluidos); no leen el reloj: reciben el día de
  Santiago. Registros y Estadísticas los usan: Estadísticas, Incidencias e Historias leen dos fechas con
  `periods.parse_date_range(raw_from, raw_to, today)` (cada extremo en blanco toma el de `periods.current_week(today)`; un texto que no es fecha ISO lanza `InvalidDateError`, subclase de
  `InvalidPeriodError`; después `validate_period`, y una semana fuera del calendario también es `InvalidPeriodError`) con el día de Santiago (`PeriodSummary` y `compute_stats` siguen recibiendo fechas).
  Un valor inválido responde `400` en `/stats`, `/stats/summary.html` y `/stats/summary.json` (con `HX-Request`, `/stats` da `200` con la alerta en `#stats-results`); `period`, `from` y `to`
  se ignoran. `STATS_PERIODS`, `DEFAULT_PERIOD` y `PERIOD_OPTIONS` ya no existen. Estadísticas siempre consulta Jira con `range` y los extremos del rango elegido: `/stats/summary.json`
  (`meta.jira_filter` vale `range`; el botón «Exportar resumen para correo» apunta a `/stats/summary.html` y lleva solo `date_from` y `date_to`; `/stats/summary.json` no tiene botón) es lo único que hace esa búsqueda de rango; la página no.
  «Resueltos por día» rotula por semana si y solo si `team_summary.is_weekly_range(date_from, date_to)` (el rango pasa de `MONTH_MAX_DAYS`, 31 días): la usan `_resolved_by_day` y `stats_jira_view.build_jira_summary`, que ya no recibe `period`.
- `build_resolution_times(issues, date_from, date_to, agent_label)` (`jira/team_summary.py`, pura) devuelve `ResolutionTimes` (`kinds`: siempre un `ResolutionKindTimes(kind, agents, people)` por `ResolutionKind` —`documents`, `mail`, `other`, en ese orden, aunque estén vacíos—, con `ResolutionGroup(count, median, mean)` y `timedelta`, `missing_deploy` y el `SectionState` de resueltos): usa la base de «Tickets resueltos» (`_activity_issues` con `resolved=True`: resueltos en el rango en hora de Santiago, sin desestimados, una vez por `issue_key`) reparte cada ticket por tipo con `resolution_kind` (constantes `DOCUMENTS_BLOCK_LABEL` = `LLT_Bloqueo_Documentos` y `MAIL_BLOCK_LABEL` = `LLT_Bloqueo_Mail` comparadas con `has_label`; el orden de `RESOLUTION_KIND_LABELS` es la prioridad, así que con las dos etiquetas cuenta como documentos; sin ninguna, `other`) y dentro del tipo separa por `has_label` con la etiqueta de agentes (la suma de todos los grupos es «Tickets resueltos» y la de los agentes, «Tickets resueltos por agentes»); la duración es `deployed - created` (`JiraIssue.deployed`, la primera vez que pasó a «En Deploy»; `aware_moment` exige zona), no `resolved`; todo ticket de la base cuenta en `count` aunque no tenga duración, y uno sin `created`/`deployed` utilizable o con `deployed < created` queda fuera de mediana y promedio (`None` si el grupo no tiene ninguna duración); `missing_deploy` cuenta los tickets de la base sin fecha de deploy utilizable (no los que la tienen anterior a `created`) y vale 0 si la sección no está disponible; mediana y promedio por `statistics` sobre segundos.
- `build_person_activity(issues, date_from, date_to, people)` (`jira/team_summary.py`, pura) devuelve `ActivityByPerson`: `PersonActivity` por persona con `tickets_open`, `tickets_resolved`, `stories_open` y `stories_resolved`, con las reglas de Estadísticas (resuelto en el rango en hora de Santiago con `_resolved_in_period`, sin desestimados con `_is_dismissed`, persona de `_person_name`); solo cuentan los issues sin asignado (van a «Sin asignar») o cuya cuenta está en `people` (`_is_listed`, por `accountId`, nunca por nombre): el Dashboard pasa solo las personas activas del catálogo (`catalog_account_names(session, active_only=True)`), así que las de fuera del catálogo, las inactivas y los asignados sin cuenta no tienen fila ni pasan a «Sin asignar»; una sección no disponible no aporta y su `SectionState` viaja en el resultado. «Sin asignar» va aparte en `unassigned` (`None` sin datos) y el resto en `rows`, ordenado por `person_order_key` sobre la suma de sus cifras. Las sumas coinciden con «Tickets resueltos», «Historias finalizadas» y «Tickets pendientes» de Estadísticas solo si todos los asignados son personas activas del catálogo.
- `build_team_summary(issues, date_from, date_to, today, people)` (`jira/team_summary.py`, funciones puras)
  clasifica las cuatro secciones de `SummaryIssues` y devuelve `TeamSummary`. Ticket o historia lo decide
  la sección (la JQL de origen), nunca el tipo del issue. Los nombres de estado salen de listas cerradas
  de constantes de módulo, comparadas tras `strip()` y `casefold()` y revisables cuando se conozcan los
  nombres reales: `DEPLOY_STATUS_NAMES`,
  `BLOCKED_STATUS_NAMES` (`bloqueado`, `bloqueada`), `DEV_STATUS_NAMES` (`en desarrollo`, `en curso`) y `QA_STATUS_NAMES`;
  los desestimados se reconocen con `is_dismissed_status`, importada de `jira/incidents.py` (donde vive `DISMISSED_STATUS_NAMES`).
  - Desestimado: ticket resuelto en el período con un estado desestimado; se lista en `dismissed` y no
    cuenta como resuelto (ni por día ni por persona). Una historia con ese estado no es finalizada.
  - Resuelto o finalizada: no desestimado y con `resolutiondate` dentro del período en hora de Santiago
    (sin fecha utilizable o sin zona, se ignora).
  - Pendientes (`tickets_open`): los desestimados (`is_dismissed_status`) no cuentan en ningún grupo;
    el resto, primero por nombre (deploy y luego bloqueado); si no, por categoría
    (`indeterminate` en curso, `new` por hacer); lo demás es `other`, que siempre existe aunque valga 0.
  - Historias en curso (`stories_open`): una sola clasificación (`_story_bucket`): estado bloqueado
    (`_is_blocked_story`) en cualquier categoría gana y cuenta como `blocked`; si no, solo la categoría
    `indeterminate` se reparte por nombre en desarrollo y QA, y lo demás no tiene grupo (`None`) y no se
    cuenta en ningún contador. `total` es desarrollo + QA + bloqueadas, por fila y en la fila Total; cada
    fila y `InProgressSummary` llevan `blocked` y no hay campo `other`. Tiene fila quien tenga historias
    de desarrollo, QA, bloqueadas o finalizadas del período (con ceros si solo tiene finalizadas); quien
    solo tiene historias de otros estados y ninguna finalizada no aparece. El desglose trae además las
    finalizadas y una fila Total. Las historias sin asignar (`_is_unassigned`) no tienen fila y no suman en la
    fila Total ni en su columna de finalizadas (el Total es la suma de las filas); los contadores globales
    de `InProgressSummary` (`development`, `qa`, `blocked`, `total`) y las tarjetas sí las cuentan. Persona: nombre del catálogo (`people`: `jira_account_id` → nombre),
    si no el de Jira, si no "Sin asignar"; orden por cantidad descendente y luego nombre.
  - Historias por hacer sin asignar (`unassigned_todo_stories`): de `stories_open`, categoría `new` y sin
    `assignee` (cuenta e id vacíos), sin mirar el nombre del estado; `None` si la sección no se usa.
  - Historias bloqueadas (`blocked_stories`): de `stories_open`, las de estado en `BLOCKED_STATUS_NAMES` en
    cualquier categoría; coincide con `in_progress.blocked` porque ambos usan `_is_blocked_story`; `None`
    si la sección no se usa.
  - Tickets priorizados (`prioritized_count`, solo con `priority_label` keyword-only, que viene de
    `JIRA_PRIORITY_LABEL`): los tickets de `tickets_open` más los de `tickets_resolved` resueltos en el
    período, sin desestimados (`_is_dismissed`), con la etiqueta en `JiraIssue.labels`, comparada tras
    `strip()` y `casefold()` por igualdad exacta (nunca subcadena) y contados por `issue_key` (una clave
    en las dos secciones cuenta una vez). Las historias no aportan y una sección truncada cuenta lo
    recibido. Vale `None` si `tickets_open` o `tickets_resolved` no están disponibles (error, sin Jira);
    sin etiqueta, `prioritized_enabled` es `False` y `prioritized_count` `None`. El filtro es de Python:
    la etiqueta no entra en la JQL.
  - Tickets resueltos por agentes (`agent_resolved_count`, solo con `agent_label` keyword-only, que viene de `JIRA_AGENT_LABEL`):
    claves distintas de los tickets resueltos en el período sin desestimados (la misma base de «Tickets resueltos», así que nunca la
    supera) con la etiqueta en `JiraIssue.labels`, comparada con `has_label` (`strip()` y `casefold()`, igualdad exacta). Las
    historias y los pendientes no aportan y una sección truncada cuenta lo recibido. Vale `None` si `tickets_resolved` no está disponible
    (error, sin Jira); sin etiqueta, `agent_resolved_enabled` es `False` y la cifra `None`. El filtro es de Python (la etiqueta no entra en la
    JQL) y comparte con priorizados el ayudante `_labeled_keys`.
    `TeamSummary.agent_resolved_keys` (`tuple[str, ...] | None`, por defecto `None`) son esas mismas claves, sin repetidos, ordenadas por día de resolución en Santiago y,
    a igual día, por clave natural (`_issue_key_order`: prefijo y número por longitud y texto, así `LLT-9` va antes que `LLT-10`); sale de `_labeled_keys` (la regla vive solo ahí)
    y `agent_resolved_count` es su largo, así que cifra y lista nunca difieren; ambas son `None` en los mismos casos (sin etiqueta, o `tickets_resolved` no disponible).
    `PersonCount.agent_count` (por fila de `resolved_by_person`, con `agent_label`) usa esa misma regla (`_labeled_keys`) y la misma atribución
    de persona que `count` sobre los tickets resueltos sin desestimados, así que `agent_count <= count` y la suma de las filas es
    `agent_resolved_count`; sin etiqueta vale `None` y el orden de las filas no cambia.
    `stats_jira_view._person_rows` lo consume para armar la tabla de la pantalla y del correo (personas netas más la fila «Agente», siempre al final; ver «Correo (ruta)»); el dominio no cambia sus cifras. El orden de las filas por persona sale de `team_summary.person_order_key(name, count)` (cantidad descendente y nombre sin distinguir mayúsculas), que usan `_by_person` y `_person_rows` (esta última solo para las personas: «Agente» se agrega después).
  - Resueltos por día: un período de hasta 7 días muestra lunes a viernes completos; hasta 31 días, los
    días hábiles hasta hoy; más largo, una fila por semana ISO (su lunes) hasta la de hoy. En todos se
    suman los fines de semana (o días futuros) que tengan resueltos, así el total es la suma de las filas.
  - Una sección que falla o no se consultó deja sus cifras en `None` y sus listas vacías (`SectionState`
    con `reason` o `error_message`); una truncada marca `incomplete`. Las demás partes no se afectan.

## Jira

- Ningún texto del navegador entra en la JQL: `jira/jql.py` solo interpola valores del enum
  `JiraFilter`, fechas ya parseadas (`date`), un campo de fecha de la lista cerrada, las funciones
  constantes `startOfMonth()`/`startOfYear()` (solo para `current_month`/`current_year`, siempre
  sobre ese campo) y la clave
  `JIRA_PROJECT`, esta última solo en `build_project_assignees_jql`: la valida otra vez con
  `PROJECT_KEY_PATTERN`, la pone siempre entre comillas dobles y lanza `ValueError` antes de armar
  nada. Al cambiar esa parte, mantener esa regla; la JQL base va siempre entre paréntesis y el
  `ORDER BY` lo agrega la app. La ventana de Sincronizar es `PROJECT_PEOPLE_WINDOW_DAYS`
  (su valor vive en `jira/jql.py`).
- `JiraFilter.OPEN_OR_RESOLVED` (`open_or_resolved`, el filtro de Incidencias e Historias con «Incluir cerrados») arma `(statusCategory != Done OR (resolutiondate >= "<desde>" AND resolutiondate < "<hasta+1>"))`
  (`OPEN_OR_RESOLVED_CLAUSE`) siempre sobre `RESOLVED_DATE_FIELD`, sin importar `JIRA_CAMPO_FECHA` (que solo ordena), con `_checked_range` y el fin exclusivo compartido con `RANGE` (`_range_bounds`);
  su rótulo es `FILTER_LABEL_OPEN_OR_RESOLVED`. `is_open_only_jql(final_jql)` es verdadero solo si la cláusula es exactamente `OPEN_CLAUSE`. `IssueFilters(include_closed, date_from, date_to)` (dataclass
  congelado en `jql.py`) trae la propiedad `jira_filter` (`OPEN` sin casilla, `OPEN_OR_RESOLVED` con ella); sin la casilla las fechas no cambian la JQL ni fragmentan la caché. `set_priority`, `close_ticket`,
  `get_ticket_comments` y `add_ticket_comment` reciben `filters: IssueFilters` (no `JiraFilter`): el control «ticket en la vista» usa la misma vista y snapshot que vio la persona. Jira lee `resolutiondate` en la zona del usuario
  del token, así que un resuelto cerca de medianoche puede entrar o salir unas horas respecto del día de Santiago (no se ensancha la ventana).
- Las bases de JQL son `JIRA_JQL` y `JIRA_JQL_HISTORY`, siempre entre paréntesis. `build_resolved_jql`
  y `build_open_jql` (`jira/jql.py`) solo componen `build_filter_clause` y `build_final_jql`: la de
  resueltos ensancha la ventana `RESOLVED_WINDOW_MARGIN` (un día) por lado y ordena por
  `resolutiondate`; la de abiertos con `JIRA_JQL` es idéntica a la del filtro `open` de Incidencias
  (misma clave de caché). `JIRA_PROJECT` sigue solo en `build_project_assignees_jql`.
- `jira/client.py` es de solo lectura salvo cuatro escrituras acotadas: `set_label`,
  `transition_issue`, `assign_issue` y `add_comment` (decisión del usuario, 2026-11-26: `set_label` para marcar tickets priorizados y
  `transition_issue`, con el comentario dentro de la misma petición, para finalizar y desestimar desde Incidencias; 2026-11-27: `assign_issue`, para asignar a la cuenta del token al desestimar un ticket sin asignado; 2026-12-02: `add_comment`, para comentar un ticket con menciones desde Incidencias); no se agregan otras. `JiraClient` expone
  `search_issues`, `current_account_id` (lectura: `GET /rest/api/3/myself`), `list_project_assignees` (lectura,
  `POST` a la búsqueda con `fields=["assignee"]`; comparte con `search_issues` la paginación),
  `get_transitions`, `get_issue_fields` y `get_comments` (lecturas, abajo) y esas cuatro escrituras. Todas validan la clave con `ISSUE_KEY_PATTERN`
  (`config.py`) antes de armar la URL (`ValueError`, sin petición):
  - `set_label(issue_key, label, *, present)` agrega o quita una etiqueta con `PUT /rest/api/3/issue/{clave}` y el
    cuerpo `{"update": {"labels": [{"add"|"remove": label}]}}`, sin `notifyUsers`; valida la etiqueta con
    `LABEL_PATTERN`. Usa el único reintento de `_request`: agregar o quitar una etiqueta es idempotente.
  - `transition_issue(issue_key, transition_id, *, comment=None)` hace `POST /rest/api/3/issue/{clave}/transitions`
    (`ISSUE_TRANSITION_PATH`, sin query) con `{"transition": {"id": transition_id}}` y nada más (sin `fields`); con
    `comment` suma `"update": {"comment": [{"add": {"body": plain_text_adf(comment)}}]}`, así el comentario y el
    cambio de estado viajan en una sola petición (la transición «Desestimado» de LLT lo exige). Valida en este orden
    la clave, el id con `TRANSITION_ID_PATTERN` (`INVALID_TRANSITION_ID_MESSAGE`) y el comentario (no vacío y ya limpio
    con `clean_comment_text`, `INVALID_COMMENT_MESSAGE`), todo antes de la
    petición. `jira/comment_text.py` (funciones puras) arma el ADF de texto plano (un `paragraph` por línea, una línea
    vacía es un párrafo sin contenido, un solo nodo `text` por línea sin `marks`: el texto nunca se interpreta como
    marcado) y limpia la observación: `clean_comment_text` cambia `\r\n` y `\r` por `\n`, recorta los bordes y devuelve
    `""` si no queda nada; lanza `InvalidCommentError` (`ValueError` con `reason` de `CommentProblem`: `empty` (no lo
    lanza `clean_comment_text`: lo usa `require_observation` al desestimar sin texto), `too_long` si pasa de
    `MAX_COMMENT_LENGTH` = 2000 caracteres ya limpio, `control_character` con C0 salvo `\n` y `\t`, `DEL` y C1, que se
    buscan antes de recortar) y su mensaje nunca trae el texto. `close_ticket` lo usa con la observación como `comment`.
  - `assign_issue(issue_key, account_id)` hace `PUT /rest/api/3/issue/{clave}/assignee` (`ISSUE_ASSIGNEE_PATH`, sin query) con
    `{"accountId": account_id}` y nada más. Valida la clave con `ISSUE_KEY_PATTERN` y el id con `ACCOUNT_ID_PATTERN`
    (`[A-Za-z0-9:_-]{1,128}`, `fullmatch`; `INVALID_ACCOUNT_ID_MESSAGE`), en ese orden y antes de la petición. Usa el
    reintento normal (asignar la misma cuenta dos veces deja el mismo estado). El id sale siempre de `current_account_id()`
    (`/myself`), nunca del navegador. La usa `close_ticket` al desestimar un ticket sin asignado (ver «Dominio»).
  - `add_comment(issue_key, text, mentions=()) -> JiraComment | None` (decisión del usuario, 2026-12-02: comentar desde Incidencias) hace `POST /rest/api/3/issue/{clave}/comment` (`ISSUE_COMMENT_PATH`, sin query) con `{"body": comment_adf(text, mentions)}` y nada más. Valida en este orden la clave (`ISSUE_KEY_PATTERN`), el texto (`_require_clean_comment`: no vacío y ya limpio) y cada `CommentMention` (`account_id` con `ACCOUNT_ID_PATTERN` y `name` no vacío; `INVALID_MENTION_MESSAGE`), todo antes de la petición y sin que ningún mensaje traiga el texto. **No reintenta** (`_request(..., retry=False)`): repetir la petición podría duplicar el comentario y, ante red, `429` o `5xx`, no se sabe si Jira lo guardó (el fallo es `JiraUnavailableError`). Devuelve el comentario creado, parseado con el mismo `_parse_full_comment` de `get_comments`, o `None` si la respuesta no se puede leer (vacía, no objeto o sin JSON: el comentario igual quedó guardado). `comment_text.CommentMention` (dataclass frozen: `account_id`, `name`) y `comment_adf(text, mentions)` arman el ADF: el de `plain_text_adf` con, al inicio del primer párrafo y en el orden dado, un nodo `mention` (`attrs.id` = `account_id`, `attrs.text` = `@<name>`) seguido de un `text` con un espacio por cada mención; sin menciones es idéntico a `plain_text_adf`; ningún nodo lleva `marks`.
  - `transition_issue` **no reintenta** (`_request(..., retry=False)`): una transición repetida falla con un `400`
    engañoso (y un comentario repetido quedaría duplicado); ante red, `429` o `5xx` no se sabe si Jira
    aplicó el cambio, así que el fallo es definitivo (`close_ticket` lo informa con `action_error_text`: «No se hizo ningún cambio en Jira.», «revise el ticket antes de reintentar» o, si ya se asignó al usuario, la variante `ACTION_ASSIGNED_SUFFIX`; ver «Interfaz»).
  Misma autenticación y timeout para todas. `403` lanza `JiraForbiddenError` (subclase de
  `JiraAuthError`) y `404` `JiraNotFoundError` (subclase de `JiraUnavailableError`), también en las
  lecturas; `401` sigue siendo `JiraAuthError`. Los mensajes (`messages.py`) no traen el token, el
  cuerpo de Jira ni el texto del comentario.
- `JiraClient.get_transitions(issue_key) -> tuple[JiraTransition, ...]` es una lectura: `GET
  /rest/api/3/issue/{clave}/transitions?expand=transitions.fields` (query fija en `ISSUE_TRANSITIONS_PATH`),
  con la clave validada por `ISSUE_KEY_PATTERN` (`ValueError`, sin petición) y el reintento normal.
  `JiraTransition` trae `transition_id` (`TRANSITION_ID_PATTERN`, `[0-9]{1,10}`), `to_name`, `to_category` y
  `required_fields`: tupla de `JiraRequiredField` (`key` y `name`, frozen) de los campos `required: true` sin `hasDefaultValue`, en el
  orden de Jira; sin nombre, `name` es la clave. Una transición sin id válido o sin `to.name` se omite; `transitions` ausente o que no es lista →
  `JiraUnavailableError`.
- `JiraClient.get_issue_fields(issue_key, field_keys) -> dict[str, Any]` es una lectura: `GET
  /rest/api/3/issue/{clave}?fields=<k1>,<k2>` (ruta fija en `ISSUE_FIELDS_PATH`, sin cuerpo), con el reintento normal. Valida la clave
  con `ISSUE_KEY_PATTERN` y cada clave de campo con `FIELD_KEY_PATTERN` (`[A-Za-z][A-Za-z0-9_]{0,63}`, `fullmatch`) antes de armar la
  URL; una lista vacía o una clave inválida lanza `ValueError` (`INVALID_FIELD_KEY_MESSAGE`) sin petición. Devuelve solo las claves
  pedidas que vengan en `fields` (las ausentes quedan ausentes); `fields` ausente o que no es objeto → `JiraUnavailableError`. Las
  claves salen de la respuesta de transiciones de Jira, nunca del navegador. La usa `close_ticket` para leer los campos que pide la transición.
- `JiraClient.get_comments(issue_key) -> CommentPage` es una lectura: `GET /rest/api/3/issue/{clave}/comment?orderBy=-created&maxResults=10` (`ISSUE_COMMENTS_PATH` con la query fija y `COMMENTS_PAGE_SIZE` = 10; sin cuerpo), una sola petición con el reintento normal y la clave validada por `ISSUE_KEY_PATTERN` antes de armar la URL (`ValueError`, sin petición). `CommentPage` (frozen) trae `comments` (tupla de `JiraComment`: `comment_id`, `author_account_id`, `author_name`, `author_is_app`, `created`, `text`) en el orden de Jira (el más nuevo primero) y `total` (el del cuerpo si es entero; si no, la cantidad recibida). Las cuentas `app` **se incluyen** (`author_is_app` verdadero), a diferencia de `_parse_comment`/`LastComment`, que las excluye y no cambia (la columna Comentario sigue igual: su insignia «Último» señala respuestas de personas). Un comentario que no es objeto se omite; `comments` ausente o que no es lista → `JiraUnavailableError`. El texto sale de `comment_text.adf_plain_text` (función pura: párrafos, encabezados, citas, listas y bloques de código en líneas separadas, `hardBreak` → salto de línea, `mention` → `attrs.text`, `emoji` → `attrs.text` o `shortName`, `inlineCard` → `attrs.url`, `marks` ignoradas, nodo desconocido → el texto de sus hijos, profundidad máxima `MAX_ADF_DEPTH` = 32, tres o más saltos seguidos reducidos a dos y bordes recortados; un cuerpo `str` se devuelve igual y cualquier otra cosa da `""`). Es texto crudo: la plantilla lo escapa. Los comentarios no se guardan en la caché ni en el payload.
- La búsqueda de incidencias también pide `issuelinks` (sin requests por ticket). La relación de
  cada `LinkedIssue` sale de `type.outward` o `type.inward` según el lado que trae el otro issue
  (respaldo: `type.name`) y "resuelto" (`done`) sale solo de la categoría del estado
  (`DONE_CATEGORY_KEY`), nunca de su nombre. Excepción: "rechazado" se reconoce solo por el nombre
  normalizado (`strip` y `casefold`) en la lista cerrada `REJECTED_STATUS_NAMES` y gana a `done`,
  porque Jira no tiene una categoría para él. `LinkedIssue` guarda además `link_type` (`type.name`)
  y `side` (`outward`/`inward`); el origen se reconoce con `BLOCKS_LINK_TYPE` y `OUTWARD_SIDE`, no
  por el texto de la relación. Un enlace inutilizable se omite; si `issuelinks` no es
  una lista, la respuesta es inesperada (`JiraUnavailableError`).
- `current_account_id()` devuelve el `accountId` del usuario del token con un solo `GET`
  (misma autenticación, reintentos y errores que la búsqueda); se memoriza por instancia y un
  fallo no se memoriza. `IncidentService` lo llama justo antes de `search_issues`, solo al pedir
  datos frescos y dentro del mismo `try`, así que un fallo se trata como un fallo de la búsqueda.
- La búsqueda también pide `parent`: de él solo se guarda la épica (`epic_key` y `epic_summary`), y
  únicamente si el tipo del padre tiene `hierarchyLevel == EPIC_HIERARCHY_LEVEL` (1, entero); el
  tipo de issue no se guarda. La clave de la categoría del estado (`new`, `indeterminate` o `done`)
  se guarda como `status_category` junto al nombre del estado (vacía si falta). Los tres campos
  tienen valor por defecto y cualquier ausencia o forma inesperada no es un error.
- La búsqueda también pide `labels` (campo de `SEARCH_FIELDS`): `JiraIssue.labels` guarda las
  etiquetas tal como llegan, en su orden, y omite las entradas que no son texto o están vacías; si el
  campo falta o no es una lista queda `()`, sin error. No entra en la JQL ni agrega búsquedas.
- La búsqueda también pide `reporter` (campo de `SEARCH_FIELDS`): `JiraIssue.reporter_account_id`, `reporter_name` y
  `reporter_account_type` guardan el `accountId`, el `displayName` y el `accountType` del creador, cada uno solo si es
  texto no vacío (si no, `None`); un `reporter` ausente, `null` o de otra forma deja los tres en `None` y nunca es un
  error (a diferencia del asignado). El tipo de cuenta se guarda tal cual, sin filtrar: quién es mencionable lo juzga
  `ticket_comments`. No entra en la JQL ni agrega búsquedas.
- `search_issues(jql, *, with_changelog=False)`: con `with_changelog` suma `"expand": "changelog"` (`CHANGELOG_EXPAND`) al cuerpo de cada página, en la misma petición y sin pedir nada por ticket. Solo la búsqueda de tickets resueltos (`JIRA_JQL`) de `IncidentService.get_summary_issues` lo pide (`_summary_pair`/`_summary_section`/`_cached_payload` reciben el indicador); abiertos, historias e Incidencias no. `JiraIssue.deployed` (`str | None`, texto ISO como `created`) es el `created` más antiguo de las `histories` del changelog con un ítem `field == "status"` cuyo `toString` normalizado (`strip()` y `casefold()`) es `EN_DEPLOY_STATUS_NAME` (`_parse_changelog_deployed`); sin changelog o con forma inesperada es `None` sin error y no se guarda el resto del changelog. Jira puede cortar el changelog de la búsqueda (~100 histories; se reconoce porque `total` del changelog supera las `histories` recibidas, `_changelog_is_truncated`; `maxResults` no cuenta: es el tamaño de página): el primer paso a «En Deploy» pudo quedar fuera, así que `deployed` es `None` aunque haya uno visible y el ticket cae en el aviso «sin fecha de deploy» (singular con 1: `DASHBOARD_RESOLUTION_MISSING_DEPLOY_SINGULAR_TEXT`). `aware_moment(text)` (pública en `jira/client.py`: ISO con zona o `None`) es la única lectura de momentos, también para `team_summary`. `EN_DEPLOY_STATUS_NAME` vive en `jira/client.py` (`ticket_actions` lo importa de ahí).
- La búsqueda también pide `comment`, pero solo se conservan autor y fecha del último comentario
  que no sea de una cuenta `app` (`LastComment`): el `body` no se lee ni se guarda (no se pide
  `renderedFields`) y los demás comentarios tampoco. Si la lista
  llegó cortada (`total` mayor que lo recibido) no hay "último" y `comments_incomplete` queda en
  verdadero. Los dobles de prueba responden `/myself` aparte de las búsquedas (`myself_calls`,
  `myself_requests`), así que `requests` sigue contando solo búsquedas.
- `create_app(session_factory, settings, jira_client)` arma el cliente real si Jira está
  configurado; las pruebas web inyectan un `JiraClient` sobre `httpx.MockTransport` (ver
  `tests/jira_fakes.py`). El arranque no llama a Jira (sin `lifespan`); un error de la JQL base se
  muestra al consultarla (`connection.error_text`).
- Las pruebas del cliente usan `httpx.MockTransport` (con lista blanca de rutas) y un `sleep`
  inyectado; nunca llaman a Jira real ni esperan de verdad.

## Comandos

- Pruebas con cobertura: `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- Cobertura sobre el diff: `uv run diff-cover coverage.xml --compare-branch=<base> --fail-under=80`
- Lint: `uv run ruff check` y `uv run ruff format --check`
- Tipos: `uv run mypy src` y `uv run mypy tools`
- Compilar CSS: `uv run python tools/build_css.py`. Si tocas una plantilla o `styles/app.css`,
  recompila y commitea `static/app.css`.

## Convenciones

- Identificadores, comentarios y mensajes del backend en inglés; textos de pantalla en español
  formal.
- Docstrings estilo Google (regla `D` de ruff), type hints obligatorios (`mypy --strict`).
- TDD: commit 🔴 con solo pruebas, luego 🟢; cobertura mínima 80 % de líneas y ramas.

## Seguridad

- `security.py` aplica `HostOriginMiddleware` en `create_app` con `settings.allowed_hosts`: el `Host` se valida
  solo por nombre (`127.0.0.1`, `localhost` o `<RADAR_ALLOWED_HOSTS>`, sin distinguir mayúsculas), con cualquier puerto
  numérico de 1 a 65535 o sin puerto, así que la app responde aunque se publique en otro puerto que `RADAR_PORT`; otro nombre o un puerto inválido recibe `400`.
  Un `POST`/`PUT`/`PATCH`/`DELETE` cuyo `Origin` (o `Referer`, si falta `Origin`) no sea `http://<Host de la misma petición>` recibe `403`. Las lecturas (`GET`)
  no exigen `Origin`.
- `POST /incidents/{issue_key}/priority` escribe en Jira la etiqueta de prioridad (a nombre del token; las otras rutas que escriben son finalizar, desestimar y comentar, más abajo): queda detrás de
  `HostOriginMiddleware` (`Origin` ajeno o ausente → `403` sin escribir; `GET` → `405`), exige Jira y `JIRA_PRIORITY_LABEL` (si no, `404`),
  valida la clave con `ISSUE_KEY_PATTERN` antes de usarla y solo escribe tickets de la vista de Incidencias del filtro enviado (otro ticket, aunque
  la clave sea válida → `404`), así que no se puede etiquetar por URL un ticket fuera de `JIRA_JQL`. En modo red (sin login) cualquiera que alcance la
  app puede marcar o desmarcar esos tickets.
- `POST /incidents/{issue_key}/finish` y `POST /incidents/{issue_key}/dismiss` escriben en Jira (el cambio de estado a «Finalizado» o «Desestimado» y el comentario con la observación,
  en una sola petición de transición, a nombre del token): quedan detrás de `HostOriginMiddleware` (`Origin` ajeno o ausente → `403` sin escribir; su `GET` solo abre el pop up y nunca escribe), exigen Jira configurado (si no, `404`),
  validan la clave con `ISSUE_KEY_PATTERN`, el filtro y la observación antes de llamar a Jira, y solo escriben tickets de la vista de Incidencias del filtro enviado con la
  precondición cumplida en el servidor (`can_finish` / `can_dismiss`), así que no se puede finalizar ni desestimar por URL un ticket fuera de `JIRA_JQL` ni uno que no está «En Deploy».
  `POST .../dismiss` también **asigna el ticket a la cuenta del token** cuando no tiene asignado (una escritura más en Jira, `assign_issue`): el `accountId` sale de `/myself`, nunca del navegador, y el asignado se lee fresco de Jira antes de escribir.
  En modo red (sin login) cualquiera que alcance la app puede finalizar o desestimar los tickets de la vista, y con ello provocar esa asignación a la cuenta del token.
- `POST /incidents/{issue_key}/comments` escribe en Jira un comentario de texto plano (con menciones opcionales) a nombre del token: queda detrás de `HostOriginMiddleware` (`Origin` ajeno o ausente → `403` sin escribir; su `GET` solo abre el pop up y nunca escribe), exige Jira configurado (si no, `404`), valida la clave con `ISSUE_KEY_PATTERN`, el filtro, el texto (obligatorio, máx. 2000, sin caracteres de control) y las menciones antes de llamar a Jira, y solo escribe tickets de la vista de Incidencias del filtro enviado, así que no se puede comentar por URL un ticket fuera de `JIRA_JQL`. Las menciones llegan como ids de persona o como el marcador cerrado `reporter`, y el servidor las traduce a `accountId` solo desde el catálogo (personas activas con cuenta) **o desde el creador del ticket leído de Jira por el servidor** (la búsqueda de la vista, nunca el navegador; decisión del usuario, 2026-12-02); un id desconocido, inactivo o sin cuenta, o un marcador distinto de `reporter` → `400` sin ninguna petición, y `reporter` en un ticket sin creador mencionable (cuenta `atlassian` válida) → `400` sin escribir. El `accountId` del creador nunca se dibuja en el HTML. Es una sola petición, sin reintento. En modo red (sin login) cualquiera que alcance la app puede comentar y mencionar a esas personas y al creador de los tickets de la vista, y Jira les enviará la notificación.
- `POST /theme` queda detrás de `HostOriginMiddleware`. `next` solo acepta rutas locales
  (`safe_return_path`: lista blanca; `//`, `\\`, esquemas, espacios, caracteres de control y
  `%2F`/`%5C` en la ruta van a `/`) y nunca se usa `Referer`. La cookie `theme` lleva `HttpOnly`,
  `SameSite=Lax`, `Path=/` y un año de vida, sin `Secure` porque la app sirve http en
  `127.0.0.1`; un valor desconocido cuenta como `system`.
- Toda ruta nueva queda detrás del middleware (se registra en `create_app`, no se evita).
- Las acciones que cambian datos se hacen con `POST`/`PUT`/`PATCH`/`DELETE`, nunca con `GET`.
- Los mensajes de error del backend viven en `messages.py` como constantes (R-06, R-07).
