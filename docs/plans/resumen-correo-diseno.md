# resumen-correo-diseno — Nuevo diseño visual del resumen para correo

**Rama sugerida:** `feature/exportar-resumen-html` (la misma del plan anterior y del PR #15, por decisión del usuario; no se crea otra)
**Fecha:** 2026-11-22
**Estado:** ✋ Esperando usuario (prueba manual de pegado en Gmail/Outlook)

## ¿Qué queremos lograr?
El HTML que descarga «Exportar resumen para correo» funciona, pero se ve plano. Lo rediseñamos para
que se parezca a la referencia que entregó el usuario: un contenedor de 640 px con franja azul de
cabecera, tarjetas de color, títulos azules, barras horizontales para los resueltos y avisos con
borde de color para Warroom, Reunión y Tarea no oficial. El contenido es exactamente el de hoy: solo
cambia cómo se ve. La pantalla `/stats` no cambia.

## Lo que sabemos hoy
- Plan anterior, completo: `docs/plans/exportar-resumen-html.md`. Creó `GET /stats/summary.html`
  (`routes_stats.export_summary_html`, `src/radar_equipo/web/routes_stats.py:259`), que llama a
  `load_stats_page` y renderiza `web/email_templates/stats_summary.html` con su propio
  `Jinja2Templates` (`email_style` como global, `routes_stats.py:31-34`).
- La plantilla (`stats_summary.html`, 127 líneas) define las macros `stat_cards`, `count_table`,
  `kind_records` y `progress_row`, y dibuja todo con tablas de borde gris. Cada `style` es
  `style="{{ email_style.X }}"`.
- `web/email_style.py` tiene `PALETTE` copiada de la paleta clara de `styles/app.css`;
  `tests/unit/test_email_style.py:41-45` exige esa igualdad leyendo `app.css`. `FORBIDDEN_FRAGMENTS`
  (`test_email_style.py:11`) prohíbe `var(`, `rem`, `"`, `<` y `>` en los estilos, y `STYLE_NAMES`
  es una lista a mano.
- `FONT_FAMILY` ya escribe `Segoe UI` sin comillas (`email_style.py:24`).
- `tests/web/test_stats_email_web.py` (848 líneas) cubre la ruta: reglas de período, búsquedas de
  Jira, autonomía del cuerpo, que cada `style` sea una constante de `email_style` (`known_styles`,
  línea 187, también con lista a mano), que el fuente solo tenga `style="{{ email_style.… }}"`
  (`STYLE_SOURCE_PATTERN`, línea 105), orden de los 9 `h2` y todos los estados degradados.
- `stats_jira_view.py` deja todo formateado: `SummaryCard(label, value, note, footnote)` (línea 41),
  `CountRow(label, amount)` (línea 50), `StoriesView` (línea 79) con `progress_note`,
  `progress_rows` y `progress_total`, `KindRecords` (línea 115) y `KIND_CARD_HEADINGS` (línea 27).
  `stats.html` usa los mismos objetos: un campo nuevo con valor por defecto no cambia la pantalla.
- La línea de período sale de `ui_messages.EMAIL_SUMMARY_PERIOD_TEXT` = `"Período: {period}
  ({date_from} al {date_to})"` con `LONG_DATE_FORMAT` (`ui_messages.py:187`, `routes_stats.py:283`).
  `WEEKDAY_ABBREVIATIONS` (`ui_messages.py:240`) ya tiene `lun … dom`; no hay nombres de meses.
- El cálculo de contraste ya existe en `tests/web/test_tokens_css.py:171-183`
  (`relative_luminance`, `contrast_ratio`). Los ayudantes de prueba de la raíz de `tests/` se
  importan por nombre (`from html_tree import …`).
- La referencia visual (extracto limpio) está en el scratchpad de la sesión:
  `referencia-correo.html`. Sus valores se copian en "Decisiones de diseño".

## Decisiones de diseño (fijas para todas las etapas)
- **Mismo contenido.** No se agrega ni se quita información: ni Historias finalizadas, ni pie, ni
  párrafo narrativo. Se conservan todos los estados degradados (sin Jira, sin `JIRA_JQL_HISTORY`,
  sección caída, "—", "Sin datos", "y N más", alertas). Únicas licencias de forma: la nota
  "N En desarrollo · N En QA · N Bloqueadas" de Historias en curso pasa a ser tres tarjetas de color
  con las mismas cifras, y las tablas de resueltos pierden su fila de encabezado (Día/Semana ·
  Tickets resueltos) porque las barras ya muestran el rótulo y la cifra.
- **Paleta propia del correo** en `email_style.PALETTE`, ya no atada a `styles/app.css`. Valores de
  la referencia, salvo dos grises que se oscurecen para cumplir AA en texto chico:

  | Clave | Hex | Uso |
  |---|---|---|
  | `primary` | `#0b5394` | franja de cabecera, títulos, barras, cifra de Tickets resueltos, total en curso |
  | `on-primary` | `#ffffff` | texto de la cabecera |
  | `primary-soft` | `#e8f0fa` | fondo de tarjetas, línea bajo títulos y bajo encabezados de tabla |
  | `surface` | `#ffffff` | fondo del contenedor |
  | `surface-alt` | `#f7f9fc` | fondo de avisos y alertas |
  | `frame` | `#dde3ea` | borde del contenedor |
  | `row-border` | `#eeeeee` | línea entre filas de tabla |
  | `text` | `#333333` | texto general, filas de barras y tablas |
  | `label` | `#444444` | rótulo de tarjeta |
  | `secondary` | `#555555` | subtítulos (por ejemplo "Desglose por asignado") |
  | `muted` | `#666666` | encabezados de tabla, notas chicas (la referencia usa `#888888`/`#777777`: 3.5:1 y 3.9:1, no pasan AA) |
  | `neutral` | `#888888` | solo la cifra grande de Tickets desestimados (3.08:1 sobre `primary-soft`, texto grande) |
  | `success` | `#38761d` | cifras de finalizadas |
  | `warning` | `#b45f06` | cifra grande de pendientes, bordes ámbar |
  | `warning-strong` | `#9c5205` | texto chico ámbar (título del aviso de Tarea no oficial; `#b45f06` da 4.35:1) |
  | `danger` | `#cc0000` | Warroom, borde de la alerta de error |
  | `accent` | `#674ea7` | Reunión |
  | `development-soft` / `-border` / `-text` | `#fff2cc` / `#f1c232` / `#7f6000` | tarjeta En desarrollo |
  | `qa-soft` / `-border` / `-text` | `#d9ead3` / `#93c47d` / `#274e13` | tarjeta En QA |
  | `blocked-soft` / `-border` / `-text` | `#f4cccc` / `#e06666` / `#990000` | tarjeta Bloqueadas/Bloqueados |

- **Qué vigila la prueba de la paleta** (reemplaza la igualdad con `app.css`): contraste WCAG AA de
  cada par texto/fondo usado: 4.5:1 para texto normal y 3:1 para texto grande (las cifras de 30 px en
  negrita). Los pares salen de tres fuentes: (a) toda constante de estilo que declara a la vez
  `color` y `background-color`; (b) `CONTRAST_PAIRS`, lista explícita en `email_style` de
  `(texto, fondo, mínimo)` para los textos cuyo fondo viene de la celda que los contiene; (c) cada
  tono de `CARD_TONES` (cifra/fondo ≥ 3, rótulo/fondo y nota/fondo ≥ 4.5). Además, todo hex de un
  estilo es un valor de `PALETTE`. `contrast_ratio` se mueve a `tests/contrast.py` y la importan
  `test_tokens_css.py` y `test_email_style.py` (R-10).
- **Fuente:** `FONT_FAMILY = "Segoe UI, Arial, sans-serif"`, sin comillas. Un nombre de familia de
  varias palabras sin comillas es CSS válido, así que no hace falta comilla alguna dentro de
  `style="…"` y las pruebas siguen prohibiendo `"` y pasan a prohibir también `'` (con autoescape,
  `'` saldría como `&#39;`, válido pero frágil al pegar).
- **Sin `opacity`** (Outlook la ignora y falsea el contraste): los textos de la cabecera son
  `on-primary` sólido, con distinto tamaño.
- **Estructura del correo:** `body` → una tabla `role="presentation"` con `width="640"`,
  `align="center"` y estilo `CONTAINER` (fondo `surface`, borde 1 px `frame`, radio 10 px). Cada
  bloque es una fila `<tr><td>` de esa tabla. Las grillas de tarjetas, las barras y los avisos son
  tablas anidadas `role="presentation"`; las tablas de datos (desglose y registros) conservan `th`.
  Se conservan el `h1` (título) y los 9 `h2` con su texto y su orden. Atributos HTML permitidos para
  maquetar: `width`, `height`, `align`, `valign`, `cellpadding`, `cellspacing`, `role`, `scope`.
- **Cabecera:** franja `primary` con tres líneas: `ui_messages.EMAIL_BRAND_TEXT = "LEGACY LEGEND TEAM
  · LLT"` (12 px), el `h1` `EMAIL_SUMMARY_TITLE` (22 px, negrita) y el subtítulo
  `EMAIL_SUMMARY_PERIOD_TEXT = "{period} · {range}"` (13 px), por ejemplo «Semana actual · Lun 9 al
  dom 15 de noviembre de 2026». El rango lo arma `email_view.date_range_text`.
- **Tonos de tarjeta:** `stats_jira_view.CardTone` (`StrEnum`: `primary`, `success`, `neutral`,
  `warning`, `danger`, `accent`, `development`, `qa`, `blocked`). `SummaryCard` y `KindRecords`
  ganan un campo `tone` (con valor por defecto, que `stats.html` no lee). `email_style.CARD_TONES`
  da, por tono, fondo, borde, color de cifra, de rótulo y de nota; de ahí salen `CARD_BOX_STYLES`,
  `CARD_VALUE_STYLES`, `CARD_LABEL_STYLES` y `CARD_NOTE_STYLES` (dicts por tono). Los tonos
  "planos" (`primary`, `success`, `neutral`, `warning`, `danger`) usan fondo `primary-soft` y solo
  cambian la cifra; `development`, `qa` y `blocked` usan su fondo, borde y texto propios.
  Asignación: Resumen de Jira → resueltos `primary`, historias finalizadas `success`, desestimados
  `neutral`, pendientes `warning`. Resumen de Historias → Finalizados `success`, En QA `qa`, En
  Desarrollo `development`, Pendientes `warning`, Bloqueados `blocked`. Historias en curso → En
  desarrollo `development`, En QA `qa`, Bloqueadas `blocked`. Avisos → Warroom `danger`, Reunión
  `accent`, Tarea no oficial `warning` (título en `warning-strong`).
- **Tarjeta:** celda con `padding: 5px` → tabla con `CARD_BOX_STYLES[tone]` (radio 8 px) → celda
  centrada con `height="118"` y `height: 118px`: cifra 30 px negrita, rótulo 12 px, nota y nota al
  pie 10 px. La fila de tarjetas usa `table-layout: fixed; width: 100%` para que las columnas midan
  lo mismo sin que la plantilla divida nada. Sin cifra (`value` `None`) no se dibuja la línea de
  cifra, como hoy.
- **Títulos de sección:** `h2` con `SECTION_HEADING` (16 px, negrita, `primary`, `margin: 0`,
  `padding: 22px 0 8px 0`, `border-bottom: 2px solid primary-soft`; los 24 px laterales los pone `BLOCK_CELL`, así que el subrayado cubre el ancho del contenido — ajuste aceptado en la revisión 1 de E3).
- **Barras:** `email_view.bar_rows(rows, max_width=BAR_MAX_WIDTH)` convierte `CountRow` en
  `BarRow(label, amount, width)`. `BAR_MAX_WIDTH = 300`, `BAR_MIN_WIDTH = 2`. Ancho = `amount ×
  max_width / máximo`, redondeado al entero más cercano con las mitades hacia arriba (aritmética
  entera, sin `round()` de banquero); una cantidad mayor que 0 nunca baja de `BAR_MIN_WIDTH`;
  cantidad 0, lista con máximo 0 o lista vacía → ancho 0. El ancho llega a la plantilla como el
  atributo HTML `width="{{ row.width }}"` de la celda de la barra (Outlook lo respeta mejor que el
  CSS), y el estilo de la barra es la constante fija `BAR` (fondo `primary`, alto 16 px, radio
  3 px). Así cada `style` sigue siendo una constante. Con ancho 0 no se dibuja la celda de la barra
  (la plantilla solo pregunta `{% if row.width %}`), y la cifra va al lado con `BAR_VALUE`.
- **Desglose de Historias en curso:** encabezados `TH` 11 px `muted` en mayúsculas con
  `text-transform: uppercase` (el texto no cambia) y línea inferior 2 px `primary-soft`; filas `TD`
  13 px con línea `row-border`; la columna Total en `TD_TOTAL` (negrita, `primary`) y Finalizadas en
  `TD_FINISHED` (negrita, `success`); la fila Total sigue en `th scope="row"`, en negrita. **Los
  ceros se muestran como "0"**, no como "–": el correo ya usa "—" (`EMPTY_CELL_TEXT`) para "sin
  dato" y un guion casi igual para el cero confundiría.
- **Avisos de registros:** Warroom, Reunión y Tarea no oficial son una tabla con `NOTICE_STYLES[tone]`
  (fondo `surface-alt`, borde izquierdo 4 px del color del tono, texto `text`, 13 px). Dentro: el
  `h2` del tipo con `NOTICE_HEADING_STYLES[tone]` (color del tono, 14 px, negrita), la cifra con
  `NOTICE_TOTAL_STYLES[tone]` (20 px, negrita), la tabla de registros con `TH`/`TD` compactos, "y N
  más" en `NOTE` y "Sin datos" en `NOTE`. El título «Incidencias no planeadas» sigue siendo un título
  de sección antes del aviso de Warroom.
- **Alertas:** `ALERT_STYLES` pasa al estilo de aviso: fondo `surface-alt`, texto `text` y borde
  izquierdo 4 px `danger` o `warning`. Los textos de "no hay datos" (`JIRA_NOT_CONFIGURED_TEXT`,
  `STORIES_NOT_CONFIGURED_TEXT`, "Sin datos") van en un `p` con `NOTE`.
- **Módulo de vista del correo:** `web/email_view.py`, funciones puras sin Jinja: `date_range_text`
  y `bar_rows` (con `BarRow`). La ruta las llama; la plantilla no cuenta, no suma ni formatea fechas.
- **Las pruebas de autonomía no se debilitan:** `test_email_style.py` y `known_styles` pasan a
  descubrir solas todas las constantes `str` en mayúsculas de `email_style` y los valores de sus
  dicts de estilo (ya no hay lista a mano que olvidar), y `STYLE_SOURCE_PATTERN` admite solo
  `email_style.NOMBRE` o `email_style.NOMBRE[variable.campo]`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Dos módulos nuevos o reescritos sin consumidores nuevos (paleta y vista pura del correo); no se pisan y suman 8 archivos (justo en el tope) con un diff chico. |
| 2 | 3 | Va sola: crea el esqueleto (contenedor, cabecera, títulos) en el que se apoyan todas las demás etapas, y llega al tope de 8 archivos. |
| 3 | 4 | Va sola: dos bloques de tarjetas con todos sus estados degradados más los tonos en `stats_jira_view`; con la etapa 5 pasa de ~400 líneas. |
| 4 | 5, 6 | Bloques distintos de la plantilla (Historias en curso y resueltos) con el diseño ya fijado arriba; 8 archivos. |
| 5 | 7 | Va sola: cierra el rediseño y pide la prueba manual de pegado en Gmail y Outlook. |

## Etapas

### Etapa 1 — Paleta propia del correo con contraste AA
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** reescribimos `PALETTE` con la tabla de "Decisiones de diseño", agregamos
`CONTRAST_PAIRS` y cambiamos `FONT_FAMILY` a `Segoe UI, Arial, sans-serif`. Las constantes de hoy
(`BODY`, `HEADING`, `SECTION_HEADING`, `TABLE`, `TH`, `TD`, `CARD_LABEL`, `CARD_VALUE`, `NOTE`,
`ALERT_STYLES`, `DANGER_ALERT`) siguen existiendo, ahora con los colores nuevos (`TH` con `muted`,
alertas con el estilo de aviso), así el correo actual sigue funcionando y solo cambia de color.
Quitamos la prueba de igualdad con `app.css` y movemos `contrast_ratio` a `tests/contrast.py`.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_style.py` — `PALETTE`, `FONT_FAMILY`, `CONTRAST_PAIRS`, umbrales `NORMAL_TEXT_MIN_CONTRAST = 4.5` y `LARGE_TEXT_MIN_CONTRAST = 3.0`, constantes recoloreadas; docstring del módulo sin la frase "copied from app.css".
- `tests/unit/test_email_style.py` — pruebas nuevas; fuera la de igualdad con `app.css`; descubrimiento automático de estilos.
- `tests/contrast.py` — se crea con `relative_luminance` y `contrast_ratio`.
- `tests/web/test_tokens_css.py` — importa `contrast_ratio` de `tests/contrast.py` (sin cambiar sus pruebas).
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", viñeta "Correo": la paleta del correo es propia (colores de la referencia, ya no copia de `styles/app.css`), vive solo en `PALETTE` y `tests/unit/test_email_style.py` vigila el contraste AA (4.5:1 texto normal, 3:1 cifras grandes) de los pares usados y que no haya hex fuera de `PALETTE`; fuente `Segoe UI, Arial, sans-serif` sin comillas; sin comillas simples ni dobles en los estilos.
- `README.md` — sin cambios de documentación — el README no describe los colores del correo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `PALETTE["primary"] == "#0b5394"`, `["primary-soft"] == "#e8f0fa"`, `["success"] == "#38761d"`, `["warning"] == "#b45f06"`, `["danger"] == "#cc0000"`, `["accent"] == "#674ea7"`, `["neutral"] == "#888888"` y los tres trios de `development`, `qa` y `blocked` → los valores de la tabla.
  - Cada par de `CONTRAST_PAIRS` cumple su mínimo con `contrast_ratio` → pasa; un par `("#888888", "#ffffff", 4.5)` agregado a mano en la prueba → `contrast_ratio` < 4.5 (la prueba del umbral detecta un gris débil).
  - Cada constante de estilo que declara `color:` y `background-color:` cumple 4.5:1 → por ejemplo `ALERT_STYLES` (`text` sobre `surface-alt`).
  - Cada mínimo de `CONTRAST_PAIRS` es `NORMAL_TEXT_MIN_CONTRAST` o `LARGE_TEXT_MIN_CONTRAST`, y solo los pares de cifras grandes usan el de 3:1.
  - Todo hex de todo estilo del módulo es un valor de `PALETTE`; ya no se lee `styles/app.css`.
  - Descubrimiento: el conjunto de estilos que revisa la prueba incluye `BODY`, `TH`, `TD`, `FONT_FAMILY` y cada valor de `ALERT_STYLES` (protege contra una lista vacía).
  - Ningún estilo contiene `var(`, `rem`, `"`, `'`, `<` ni `>`.
  - `FONT_FAMILY == "Segoe UI, Arial, sans-serif"` y `BODY` lo contiene.
  - `ALERT_STYLES[danger]` contiene `background-color: #f7f9fc`, `color: #333333` y `border-left: 4px solid #cc0000`; `ALERT_STYLES[warning]`, lo mismo con `#b45f06`. Las claves siguen siendo exactamente `{danger, warning}`.
  - `TH` usa `color` `muted` (`#666666`); `TD` lleva borde inferior `row-border`.
  - `tests/web/test_tokens_css.py` sigue verde importando `contrast_ratio` de `tests/contrast.py`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_style.py tests/web/test_tokens_css.py tests/web/test_stats_email_web.py`.
- Suite completa: `uv run python -m pytest --cov --cov-branch --cov-report=xml`; `uv run diff-cover coverage.xml --compare-branch=a392b67 --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `test_email_style.py` ya no lee `styles/app.css` y en su lugar comprueba el contraste AA de los pares de las tres fuentes descritas.
- `PALETTE` trae los colores de la referencia y ningún texto chico usa `#888888` ni `#777777`.
- `tests/web/test_stats_email_web.py` pasa sin modificarse (el correo solo cambió de color).
- `contrast_ratio` existe una sola vez, en `tests/contrast.py`.
- Hay un 🔴 `test(resumen-correo-diseno-E1)` antes del 🟢 `feat(resumen-correo-diseno-E1)`.
- Documentación al día: `AGENTS.md`, viñeta "Correo", describe la paleta propia y la prueba de contraste.

### Etapa 2 — Vista pura del correo: rango de fechas y barras
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** creamos `web/email_view.py` con dos funciones puras y sus pruebas. Todavía no
las usa nadie: las conectan las etapas 3 y 6.
- `date_range_text(date_from, date_to) -> str`: «Lun 9 al vie 13 de noviembre de 2026». Mismo mes y
  año: «<Día> <d> al <día> <d> de <mes> de <aaaa>»; meses distintos del mismo año: «<Día> <d> de
  <mes> al <día> <d> de <mes> de <aaaa>»; años distintos: ambos extremos completos; mismo día: «<Día>
  <d> de <mes> de <aaaa>». Día de la semana con `WEEKDAY_ABBREVIATIONS`, mes con el nuevo
  `ui_messages.MONTH_NAMES`, solo la primera letra del texto en mayúscula. No valida el orden: los
  extremos vienen de `period_bounds`.
- `bar_rows(rows, max_width=BAR_MAX_WIDTH) -> list[BarRow]` con la regla de "Decisiones de diseño".

**Archivos que se tocan:**
- `src/radar_equipo/web/email_view.py` — se crea (`BarRow`, `BAR_MAX_WIDTH`, `BAR_MIN_WIDTH`, `bar_rows`, `date_range_text`).
- `src/radar_equipo/web/ui_messages.py` — `MONTH_NAMES` y los formatos del rango (`DATE_RANGE_*`).
- `tests/unit/test_email_view.py` — se crea.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura": `email_view.py` en `web/` (rango de fechas y barras del correo, funciones puras).
- `README.md` — sin cambios de documentación — todavía no hay nada visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `date_range_text(2026-11-09, 2026-11-15)` → `"Lun 9 al dom 15 de noviembre de 2026"`.
  - `date_range_text(2026-11-01, 2026-11-30)` → `"Dom 1 al lun 30 de noviembre de 2026"`.
  - `date_range_text(2026-11-30, 2026-12-06)` → `"Lun 30 de noviembre al dom 6 de diciembre de 2026"`.
  - `date_range_text(2026-12-28, 2027-01-03)` → `"Lun 28 de diciembre de 2026 al dom 3 de enero de 2027"`.
  - `date_range_text(2026-01-01, 2026-12-31)` → `"Jue 1 de enero al jue 31 de diciembre de 2026"`.
  - `date_range_text(2026-11-20, 2026-11-20)` → `"Vie 20 de noviembre de 2026"`.
  - Día con tilde al inicio: `date_range_text(2026-11-11, 2026-11-14)` → `"Mié 11 al sáb 14 de noviembre de 2026"`.
  - `MONTH_NAMES` tiene 12 nombres en minúscula, de `enero` a `diciembre`.
  - `bar_rows([])` → `[]`.
  - `bar_rows([("a", 0), ("b", 0)])` (máximo 0) → anchos `0, 0`, sin división por cero.
  - Una sola fila `("a", 5)` → ancho `300`.
  - `[("a", 8), ("b", 1)]` → `300, 38` (37.5 redondea hacia arriba).
  - `[("a", 3), ("b", 1)]` → `300, 100`.
  - `[("a", 1000), ("b", 1)]` → `300, 2` (0.3 sube al mínimo).
  - `[("a", 4), ("b", 0)]` → `300, 0` (el cero no recibe el mínimo).
  - `max_width=100` con `[("a", 2), ("b", 1)]` → `100, 50`.
  - Conserva rótulo, cantidad y orden de entrada.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_view.py` y la suite completa con cobertura; `diff-cover` contra `a392b67` ≥ 80.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `email_view.py` no importa Jinja ni FastAPI y sus funciones no leen el reloj.
- El redondeo es mitad hacia arriba con aritmética entera y el caso `8, 1 → 38` lo demuestra.
- Los textos (meses y formatos) están en `ui_messages.py`, no en `email_view.py` (R-06, R-07).
- Hay un 🔴 `test(resumen-correo-diseno-E2)` antes del 🟢 `feat(resumen-correo-diseno-E2)`.
- Documentación al día: `AGENTS.md` lista `email_view.py` en "Estructura".

### Etapa 3 — Contenedor, cabecera, títulos de sección y alertas
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapas 1 y 2.

**Qué vamos a hacer:** reescribimos el esqueleto de la plantilla: `body` → tabla de 640 px con
`CONTAINER`, una fila de cabecera azul (marca, `h1` y subtítulo con período y rango) y cada bloque
actual dentro de su propia fila. Los `h2` pasan al nuevo `SECTION_HEADING`, las alertas usan el
estilo de aviso y los textos de "no hay datos" van en `NOTE`. Las tarjetas, tablas y registros
siguen con sus macros actuales (las rediseñan las etapas 4 a 7). La ruta pasa `period_text` con el
formato nuevo usando `email_view.date_range_text`.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_templates/stats_summary.html` — contenedor, cabecera, filas por bloque.
- `src/radar_equipo/web/email_style.py` — `CONTAINER`, `HEADER_CELL`, `BRAND`, `TITLE` (reemplaza `HEADING`), `SUBTITLE`, `SECTION_HEADING`, `BLOCK_CELL`, `NOTE`; pares nuevos en `CONTRAST_PAIRS` (`on-primary` sobre `primary`, `primary` sobre `surface`).
- `src/radar_equipo/web/routes_stats.py` — `period_text` con `date_range_text`.
- `src/radar_equipo/web/ui_messages.py` — `EMAIL_BRAND_TEXT`, `EMAIL_SUMMARY_PERIOD_TEXT = "{period} · {range}"`.
- `tests/web/test_stats_email_web.py` — casos nuevos; `known_styles` y `STYLE_SOURCE_PATTERN` con descubrimiento automático; se actualizan los casos del título y la línea de período.
- `tests/unit/test_email_style.py` — aserciones de las constantes nuevas.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — párrafo «Resumen para correo»: el archivo es una tarjeta de 640 px con la cabecera «LEGACY LEGEND TEAM · LLT», el título y el período con su rango de fechas.
- `AGENTS.md` — viñeta "Correo (ruta)": estructura (tabla `CONTAINER` de 640 px, una fila por bloque), cabecera con `EMAIL_BRAND_TEXT`, `h1` con `TITLE`, subtítulo con `date_range_text`, `h2` con `SECTION_HEADING`, textos sin datos en `NOTE`, atributos de maqueta permitidos y que las pruebas descubren solas las constantes de `email_style`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`, `FakeJira`, reloj fijo) y unitarias de estilos.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Cabecera: el cuerpo trae una vez `LEGACY LEGEND TEAM · LLT` (`EMAIL_BRAND_TEXT`) antes del `h1`, dentro de una celda con `HEADER_CELL`.
  - `h1` con `TITLE` y el texto `Resumen del equipo`, uno solo.
  - Subtítulo con reloj 2026-11-13: `period=current_week` → `Semana actual · Lun 9 al dom 15 de noviembre de 2026`; `current_month` → `Mes actual · Dom 1 al lun 30 de noviembre de 2026`; `current_year` → `Año actual · Jue 1 de enero al jue 31 de diciembre de 2026`.
  - Contenedor: la primera tabla del `body` lleva `width="640"`, `align="center"`, `role="presentation"` y `style` igual a `CONTAINER`; los 9 `h2` y todas las alertas están dentro de ella.
  - Todos los `h2` usan `SECTION_HEADING` y siguen en el orden de hoy (los 9 títulos).
  - Por bloque y estado degradado, con el estilo nuevo:
    - Sin Jira → `Jira no está configurado.` en un `p` con `NOTE`, sin tarjetas de Jira; siguen Incidencias no planeadas, Warroom, Reunión y Tarea no oficial; la cabecera está.
    - Jira caído (`503`) → alerta con `ALERT_STYLES[danger]` (borde `#cc0000`).
    - Snapshot viejo → un solo aviso con `ALERT_STYLES[warning]`; truncado → aviso de truncado con el mismo estilo.
    - Sin `JIRA_JQL_HISTORY` → `STORIES_NOT_CONFIGURED_TEXT` de Historias en curso en un `p` con `NOTE`.
    - Historias abiertas caídas → la alerta de Historias en curso con `ALERT_STYLES[danger]`.
    - Sin resueltos por persona → `Sin datos en el período.` en `NOTE`; Warroom vacío → igual.
  - Autonomía: el cuerpo sigue sin `<link`, `<script`, `<style`, `class=`, `hx-`, `var(--`, `<nav`, `<form`, `/theme` ni `opacity`.
  - Cada `style` del cuerpo es una constante descubierta de `email_style`; el fuente solo tiene `style="{{ email_style.NOMBRE }}"` o `style="{{ email_style.NOMBRE[variable.campo] }}"`, sin hex ni `|safe`.
  - Unitarias: `HEADER_CELL` tiene `background-color` `primary` y `color` `on-primary` (pasa 4.5:1 por la regla de constantes con ambos colores); `SECTION_HEADING` tiene `border-bottom: 2px solid #e8f0fa` y es más chico que `TITLE`; `CONTAINER` tiene borde `frame`.
  - Las reglas de período, nombre de archivo, búsquedas de Jira, `405` y `Host` ajeno siguen pasando sin tocarse.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_email_web.py tests/unit/test_email_style.py` y la suite completa con cobertura; `diff-cover` ≥ 80 contra el SHA base de la tanda.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`; `tests/unit/test_build_css.py` verde sin recompilar.
- A mano: `uv run radar-equipo`, abrir `/stats/summary.html?period=current_week` y ver la franja azul con la marca, el título y el rango.

**Lista para aprobar cuando:**
- El correo abre con la franja azul y las tres líneas pedidas; el rango sale de `date_range_text`, no de la plantilla.
- Todo el contenido está dentro de la tabla de 640 px y los 9 `h2` conservan texto y orden.
- Cada estado degradado listado tiene su caso y sigue viéndose.
- Las pruebas de autonomía y de `style` no se debilitaron: descubren las constantes solas y el patrón del fuente es igual o más estricto.
- `static/app.css` y `templates/` no cambiaron.
- Hay un 🔴 `test(resumen-correo-diseno-E3)` antes del 🟢 `feat(resumen-correo-diseno-E3)`.
- Documentación al día: `README.md` («Resumen para correo») menciona la cabecera y el rango; `AGENTS.md` ("Correo (ruta)") describe la estructura nueva.

### Etapa 4 — Tarjetas de color del Resumen de Jira y del Resumen de Historias
**Estado:** ✅ Aprobada
**Tanda:** 3
**Depende de:** etapa 3.

**Qué vamos a hacer:** agregamos `CardTone` y el campo `tone` de `SummaryCard` en
`stats_jira_view.py` con la asignación de "Decisiones de diseño", y `CARD_TONES` con sus dicts de
estilo en `email_style.py`. La macro `stat_cards` pasa al diseño de tarjeta (fila de tablas, alto
común, cifra de 30 px del color del tono, rótulo, nota y nota al pie). La pantalla no lee `tone`.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `CardTone`, `SummaryCard.tone`, tonos en `_cards` y `_story_cards`.
- `src/radar_equipo/web/email_style.py` — `CARD_TONES`, `CARD_ROW`, `CARD_CELL`, `CARD_INNER`, `CARD_BOX_STYLES`, `CARD_VALUE_STYLES`, `CARD_LABEL_STYLES`, `CARD_NOTE_STYLES`.
- `src/radar_equipo/web/email_templates/stats_summary.html` — macro `stat_cards`.
- `tests/unit/test_stats_jira_view.py` — tonos de las tarjetas.
- `tests/unit/test_email_style.py` — contraste por tono.
- `tests/web/test_stats_email_web.py` — casos de tarjetas.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", párrafo de Estadísticas: `SummaryCard` lleva `tone` (`CardTone`), que solo usa el correo; viñeta "Correo": `CARD_TONES` y los dicts de estilo por tono, y la asignación de tonos.
- `README.md` — sin cambios de documentación — el párrafo lista los bloques, no su aspecto, y los bloques no cambian.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias y funcionales de API.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Unitarias de vista: `build_jira_summary` con datos → tonos de `cards` `[primary, success, neutral, warning]` y de `story_cards` `[success, qa, development, warning, blocked]`.
  - Sin `JIRA_JQL_HISTORY` → las 5 tarjetas de historias conservan sus tonos y no traen cifra; la de historias finalizadas del Resumen de Jira sigue en `success`.
  - `SummaryCard("x", "1").tone` tiene el valor por defecto documentado (la pantalla no se rompe con tarjetas sin tono).
  - Unitarias de estilo: `CARD_TONES` tiene una entrada por cada valor de `CardTone`; para cada tono, cifra/fondo ≥ 3:1 y rótulo/fondo y nota/fondo ≥ 4.5:1; `CARD_BOX_STYLES[development]` usa `#fff2cc` y borde `#f1c232`, `qa` `#d9ead3`/`#93c47d`, `blocked` `#f4cccc`/`#e06666`; los tonos planos usan fondo `#e8f0fa`; cada valor tiene `font-size: 30px`.
  - Web, Resumen de Jira con datos (fixture actual): 4 tarjetas en orden, cada cifra en un `div` con `CARD_VALUE_STYLES[tono]` del tono esperado, rótulos con `CARD_LABEL_STYLES`, la de pendientes con su nota y "foto del momento" en `CARD_NOTE_STYLES[warning]`; celdas con `height="118"`.
  - Jira caído → las tarjetas de tickets muestran "—" con su tono.
  - Sin `JIRA_JQL_HISTORY` → Historias finalizadas del Resumen de Jira sin cifra y con `STORIES_NOT_CONFIGURED_TEXT` en la nota.
  - Sin Jira → no hay ninguna tarjeta (ningún `CARD_BOX_STYLES` en el cuerpo).
  - Resumen de Historias con datos → 5 tarjetas en orden con sus tonos y cifras; la de Pendientes con `STORY_CARD_PENDING_NOTE`.
  - Sin `JIRA_JQL_HISTORY` → las 5 sin línea de cifra y con la nota de no configurado.
  - Historias abiertas caídas → "—" en En QA, En Desarrollo, Pendientes y Bloqueados; Finalizados conserva su cifra.
  - Historias resueltas caídas → "—" solo en Finalizados.
  - La fila de tarjetas usa `CARD_ROW` (con `table-layout: fixed`) y la plantilla no escribe `width` calculado para las tarjetas.
  - Las pruebas de `/stats` (`tests/web/test_stats_*.py` salvo la del correo) pasan sin modificarse.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Las tres pruebas tocadas y la suite completa con cobertura; `diff-cover` ≥ 80; `ruff` y `mypy`.
- A mano: abrir el correo del mes y ver las dos filas de tarjetas con fondo azul suave y los tonos de color.

**Lista para aprobar cuando:**
- Cada tarjeta del correo toma su color de `tone`, asignado en `stats_jira_view` y nunca decidido en la plantilla.
- Cada estado degradado de los dos bloques tiene su caso.
- `stats.html` y las pruebas de `/stats` no cambiaron.
- Hay un 🔴 `test(resumen-correo-diseno-E4)` antes del 🟢 `feat(resumen-correo-diseno-E4)`.
- Documentación al día: `AGENTS.md` describe `tone` y `CARD_TONES`.

### Etapa 5 — Historias en curso: tarjetas por estado y desglose
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapa 4 (usa `CardTone` y `stat_cards`).

**Qué vamos a hacer:** agregamos `StoriesView.progress_cards` (En desarrollo `development`, En QA
`qa`, Bloqueadas `blocked`, con las cifras de `in_progress`; lista vacía sin `in_progress`). En el
correo, la nota "N En desarrollo · N En QA · N Bloqueadas" se reemplaza por esas tres tarjetas
(dibujadas con `stat_cards`), y el desglose toma el diseño de tabla de la referencia (`TH` en
mayúsculas `muted`, `TD_TOTAL` azul, `TD_FINISHED` verde, fila Total en `th scope="row"` en
negrita). La pantalla sigue mostrando la nota.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `StoriesView.progress_cards`.
- `src/radar_equipo/web/email_style.py` — `TH` (mayúsculas, 11 px, línea 2 px `primary-soft`), `TD`, `TD_TOTAL`, `TD_FINISHED`, `TH_ROW`, `SUBHEADING`.
- `src/radar_equipo/web/email_templates/stats_summary.html` — bloque Historias en curso y macro `progress_row`.
- `tests/unit/test_stats_jira_view.py` — `progress_cards`.
- `tests/web/test_stats_email_web.py` — casos del bloque.
- `AGENTS.md` — ver Documentación (en la tanda, también lo toca la etapa 6).

**Documentación (R-09):**
- `AGENTS.md` — viñeta "Correo": Historias en curso muestra `progress_cards` en lugar de la nota y el desglose con total azul y finalizadas verde; los ceros se muestran como "0". Párrafo de Estadísticas: `StoriesView.progress_cards` existe y la pantalla no lo usa.
- `README.md` — sin cambios de documentación — el contenido listado no cambia.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias y funcionales de API.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Unitaria: con `in_progress` (2 en desarrollo, 1 en QA, 1 bloqueada) → `progress_cards` = `[("En desarrollo", "2", development), ("En QA", "1", qa), ("Bloqueadas", "1", blocked)]` en ese orden.
  - Unitaria: sin `in_progress` (sección caída o sin `JIRA_JQL_HISTORY`) → `progress_cards == []`.
  - Web con historias: 3 tarjetas con `CARD_BOX_STYLES` de `development`, `qa` y `blocked` y sus cifras; el texto de `STORIES_PROGRESS_NOTE` ya no aparece en el correo.
  - Desglose: encabezados con `TH` (contiene `text-transform: uppercase`) en el orden Asignado · En desarrollo · En QA · Bloqueadas · Total · Finalizadas (período); cada fila con la columna Total en `TD_TOTAL` y Finalizadas en `TD_FINISHED`; la fila Total en `th scope="row"` con `TH_ROW`.
  - Un cero en una celda del desglose se ve como `0`; finalizadas sin dato, como `—`.
  - Sin `JIRA_JQL_HISTORY` → `STORIES_NOT_CONFIGURED_TEXT` en `NOTE`, sin tarjetas ni tabla.
  - Historias abiertas caídas → alerta `ALERT_STYLES[danger]`, sin tarjetas ni tabla.
  - Sin filas → `Sin datos en el período.` en `NOTE`, sin tarjetas.
  - Sin Jira → el bloque no se dibuja.
  - Escapado: un asignado `<b>Ana</b>` sale como `&lt;b&gt;Ana&lt;/b&gt;` en el desglose.
  - Las pruebas de `/stats` pasan sin modificarse (la pantalla sigue con la nota).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Pruebas tocadas y suite completa con cobertura; `diff-cover` ≥ 80; `ruff` y `mypy`.
- A mano: correo del mes con historias en curso: tarjetas amarilla, verde y roja y desglose con totales en color.

**Lista para aprobar cuando:**
- Las tres tarjetas muestran las mismas cifras que la nota de la pantalla para el mismo fixture.
- El desglose tiene las 6 columnas de hoy, con los colores pedidos, y la fila Total como `th scope="row"`.
- Cada estado degradado del bloque tiene su caso.
- Hay un 🔴 `test(resumen-correo-diseno-E5)` antes del 🟢 `feat(resumen-correo-diseno-E5)`.
- Documentación al día: `AGENTS.md` describe `progress_cards` y el desglose.

### Etapa 6 — Resueltos por día y por persona como barras
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapas 2 y 3.

**Qué vamos a hacer:** la ruta pasa `resolved_by_day_bars` y `resolved_by_person_bars` armados con
`email_view.bar_rows`. La macro `count_table` se reemplaza por `bar_chart(rows)`: una fila por
`BarRow` con el rótulo (13 px, sin cortes), la celda de la barra con `width="{{ row.width }}"` y
estilo `BAR` (solo si `row.width`) y la cifra con `BAR_VALUE`. Los rótulos (`lun 09/11`, `Semana
del 09/11`, nombres) no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — contexto con las barras.
- `src/radar_equipo/web/email_style.py` — `BAR_ROW_LABEL`, `BAR`, `BAR_VALUE`, `BAR_TABLE`; par `primary` sobre `surface` para la cifra.
- `src/radar_equipo/web/email_templates/stats_summary.html` — macro `bar_chart`; se quita `count_table`.
- `tests/web/test_stats_email_web.py` — casos del bloque.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — párrafo «Resumen para correo»: los tickets resueltos por día y por persona se muestran como barras horizontales con la cifra al lado.
- `AGENTS.md` — viñeta "Correo (ruta)": macros `stat_cards`, `bar_chart`, `kind_records` y `progress_row`; las barras salen de `email_view.bar_rows` y el ancho llega como atributo `width`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Por día, semana con resueltos (fixture actual): 5 filas lun–vie con sus rótulos y cifras; el día con más resueltos lleva `width="300"` y el resto el ancho proporcional que da `bar_rows` para las mismas cantidades.
  - Un día con 0 resueltos → su fila trae rótulo y `0` sin celda de barra.
  - Semana sin ningún resuelto → todas las cifras `0` y ninguna celda con `BAR`.
  - `current_year` → filas con `Semana del dd/mm`.
  - Por persona: filas en el orden de hoy (más resueltos primero) con barras proporcionales.
  - Sin resueltos por persona → `Sin datos en el período.` en `NOTE` y ninguna barra en ese bloque.
  - Sección de tickets resueltos caída (`show_resolved` falso) → no aparecen los dos títulos ni barras.
  - Sin Jira → no hay barras.
  - Escapado: una persona `<b>Ana & Co</b>` aparece escapada en el rótulo.
  - Todo atributo `width` del cuerpo es un entero o un porcentaje (`^\d+%?$`), y los de barras están entre 2 y 300.
  - Ya no hay `<th>` de Día/Semana ni Tickets resueltos en estos bloques.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_email_web.py` y suite completa con cobertura; `diff-cover` ≥ 80; `ruff` y `mypy`.
- A mano: correo de la semana con resueltos: barras azules proporcionales, la más larga de 300 px.

**Lista para aprobar cuando:**
- Los anchos vienen de `bar_rows`; la plantilla no divide, no multiplica ni compara cantidades.
- Cada `style` sigue siendo una constante de `email_style`; el ancho variable va solo en el atributo `width`.
- Cada estado degradado del bloque tiene su caso.
- Hay un 🔴 `test(resumen-correo-diseno-E6)` antes del 🟢 `feat(resumen-correo-diseno-E6)`.
- Documentación al día: `README.md` menciona las barras y `AGENTS.md` la macro `bar_chart` y `email_view.bar_rows`.

### Etapa 7 — Warroom, Reunión y Tarea no oficial como avisos
**Estado:** ✅ Aprobada
**Tanda:** 5
**Depende de:** etapas 3 y 4 (usa `CardTone`).

**Qué vamos a hacer:** agregamos `KindRecords.tone` (Warroom `danger`, Reunión `accent`, Tarea no
oficial `warning`), fijado junto a `KIND_CARD_HEADINGS`. La macro `kind_records` dibuja un aviso con
`NOTICE_STYLES[tone]`: el `h2` del tipo con su color, la cifra, la tabla de registros compacta, "y N
más" y "Sin datos". Cerramos el rediseño con la prueba manual de pegado.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `KindRecords.tone` y el tono por tipo.
- `src/radar_equipo/web/email_style.py` — `NOTICE_STYLES`, `NOTICE_HEADING_STYLES`, `NOTICE_TOTAL_STYLES` (por tono), `NOTICE_TABLE`; pares de contraste de los títulos sobre `surface-alt`.
- `src/radar_equipo/web/email_templates/stats_summary.html` — macro `kind_records`.
- `tests/unit/test_stats_jira_view.py` — tono por tipo.
- `tests/unit/test_email_style.py` — avisos.
- `tests/web/test_stats_email_web.py` — casos del bloque.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — viñeta "Correo": avisos con `NOTICE_*` por tono y `KindRecords.tone`; párrafo de Estadísticas: `KindRecords` lleva `tone` (solo lo usa el correo); quitar "Prueba manual pendiente del usuario" si el usuario la confirma, o dejarla con la fecha del rediseño.
- `README.md` — párrafo «Resumen para correo»: Warroom, Reunión y Tarea no oficial aparecen como avisos con borde de color.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias y funcionales de API. Prueba manual del usuario.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Unitaria: `build_kind_records` para `EMERGENCY`, `MEETING` y `UNOFFICIAL` → tonos `danger`, `accent` y `warning`.
  - Unitaria de estilo: `NOTICE_STYLES` tiene `border-left: 4px solid` con `#cc0000`, `#674ea7` y `#b45f06`, y fondo `#f7f9fc`; `NOTICE_HEADING_STYLES[warning]` usa `warning-strong` (`#9c5205`); cada título cumple 4.5:1 sobre `surface-alt`.
  - Warroom con 2 emergencias → aviso con `NOTICE_STYLES[danger]`, `h2` «Warroom» con `NOTICE_HEADING_STYLES[danger]`, cifra `2` con `NOTICE_TOTAL_STYLES[danger]` y 2 filas Nombre · Fecha · Duración · Descripción.
  - Un registro con dos personas → ambos nombres en la columna Nombre.
  - Warroom sin registros → cifra `0` y `Sin datos en el período.` en `NOTE`, sin tabla.
  - Más de `PAGE_SIZE` reuniones → `PAGE_SIZE` filas y `y N más` en `NOTE`, dentro del aviso de Reunión (`accent`).
  - Tarea no oficial → aviso `warning`, y sigue cerrando el cuerpo.
  - Sin Jira → los tres avisos aparecen igual.
  - Escapado: una descripción `<script>alert(1)</script>` sale escapada y el cuerpo no tiene `<script`.
  - Orden de los 9 `h2` sin cambios y «Incidencias no planeadas» antes del aviso de Warroom.
  - Con todos los bloques dibujados (Jira con historias y registros), las reglas de autonomía, de `style` y de `width` siguen pasando.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Pruebas tocadas y suite completa con cobertura; `diff-cover` ≥ 80; `ruff` y `mypy`.
- **Prueba manual (la hace el usuario):** descargar el correo del mes actual, abrirlo en el navegador, seleccionar todo, copiar y pegar en un borrador de Gmail y uno de Outlook. Comprobar: franja azul, tarjetas en fila con su color, barras con su largo, desglose legible y avisos con borde de color. En Outlook se acepta perder las esquinas redondeadas.

**Lista para aprobar cuando:**
- Los tres avisos usan el color de su tono, asignado en `stats_jira_view`, y conservan cifra, tabla, "y N más" y "Sin datos".
- Cada estado degradado del bloque tiene su caso.
- El usuario confirmó la prueba manual de pegado (o el revisor deja la etapa en `✋ Esperando usuario`).
- `static/app.css`, `templates/` y las pruebas de `/stats` no cambiaron en todo el plan.
- Hay un 🔴 `test(resumen-correo-diseno-E7)` antes del 🟢 `feat(resumen-correo-diseno-E7)`.
- Documentación al día: `README.md` y `AGENTS.md` describen los avisos.

## Riesgos y cosas a vigilar
- Outlook (motor de Word) ignora `border-radius`, `table-layout` a veces y el `height` de algunas celdas → la maqueta usa atributos `width`/`height` además del estilo, y la prueba manual de la etapa 7 lo confirma; perder las esquinas es aceptable.
- Una celda vacía de barra puede colapsar en algunos clientes → lleva `width` y `height` como atributos; si colapsa en la prueba manual, se agrega un `&nbsp;` fijo (no un dato) en una corrección.
- Pegar desde el navegador pierde el estilo del `body` → todo el aspecto vive en la tabla contenedora y sus celdas.
- Un color de la referencia no pasa AA → la prueba de contraste lo detecta; ya se oscurecieron `#888888`/`#777777` (texto chico) y el ámbar de texto chico.
- Que el rediseño cambie cifras → las vistas no recalculan nada: solo se agregan `tone`, `progress_cards` y las barras, con pruebas que comparan contra el mismo fixture de hoy.
- Tocar `stats_jira_view` podría cambiar `/stats` → los campos nuevos tienen valor por defecto o no se leen en `stats.html`, y ninguna prueba de `/stats` se modifica.
- Debilitar las pruebas de autonomía al cambiar el formato → el descubrimiento automático de constantes y el patrón del fuente son más estrictos que hoy; el revisor compara contra la base.

## Fuera de alcance
- Agregar contenido: Historias finalizadas, pie con desestimados o fuente, párrafo narrativo, secciones de agentes o vacaciones, insignias por persona.
- Cambiar `/stats`, `stats.html`, `styles/app.css` o `static/app.css`.
- Modo oscuro del correo.
- Enviar el correo desde la app o copiar al portapapeles con JavaScript.
- Cambiar `/stats/summary.json` o `PeriodSummary`.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261122_resumen-correo-diseno.md`.
- Tanda 1 (E1, E2) — base `ab8453c`. E1 APROBADA (reviewer 0.85, test-reviewer 0.93); E2 APROBADA (reviewer 0.92, test-reviewer 0.95). Cobertura global 99.82 %. Menores: el 🟢 de E1 relajó su prueba para admitir `warning` en 3:1 (identificar cifras grandes por uso, p. ej. `LARGE_FIGURE_PAIRS`, en E4); estilos solo con `color` no se cruzan con `CONTRAST_PAIRS`; alias `_NORMAL`/`_LARGE`; `ALERT_COLORS` entra en `discover_styles`; `bar_rows` sin casos negativo ni `max_width < BAR_MIN_WIDTH`. Tiempos en el reporte.
  - SHA base de la tanda 2: `6f60661`.
- Tanda 2 (E3) — base `6f60661`. E3 APROBADA tras 1 rechazo (ronda 1: reviewer RECHAZADA 0.85 por `SECTION_HEADING` y `opacity`; test-reviewer 0.93. Ronda 2: reviewer 0.88, test-reviewer 0.95). Incluye menores de E1. Cobertura global 99.82 %. Desvío aceptado: `h2` sin relleno lateral (lo pone `BLOCK_CELL`); plan ajustado. Menores: `test_document_title_names_the_summary` es caracterización no declarada; `height`/`valign` permitidos aún sin uso. Tiempos en el reporte.
  - SHA base de la tanda 3: `1f2752d`.
- Tanda 3 (E4) — base `1f2752d`. E4 APROBADA (reviewer 0.88, test-reviewer 0.93). Incluye menores de E1 (`LARGE_FIGURE_PAIRS`). Cobertura global 99.83 %. Menores: Tickets resueltos toma `PRIMARY` por defecto (hacerlo explícito) y `CardTone.WARNING` posicional; `test_every_text_color_…` deriva `covered` de más que `CONTRAST_PAIRS`; prueba de anchos mira el texto de la macro; `CARD_VALUE` sigue por `kind_records`. Tiempos en el reporte.
  - SHA base de la tanda 4: `cb8113a`.
- Tanda 4 (E5, E6) — base `cb8113a`. E5 APROBADA (reviewer 0.87, test-reviewer 0.93); E6 APROBADA (reviewer 0.88, test-reviewer 0.94). Incluye menores de E1 y E4. Cobertura global 99.83 %. Menores: `TD`/`TD_TOTAL`/`TD_FINISHED`/`TH_ROW` repiten texto (R-10); en la fila Total solo el rótulo va en negrita (la referencia la pone toda); `TH` en mayúsculas ya afecta las tablas de registros (documentar en E7); `_progress_cards` relee `team.in_progress`; la celda de la barra reutiliza `BAR_TABLE`; aserción de `510e8a7` no se ve fallar aislada. Tiempos en el reporte.
  - SHA base de la tanda 5: `e9f8fd6`.
- Tanda 5 (E7) — base `e9f8fd6`. E7 APROBADA tras 1 rechazo (ronda 1: reviewer RECHAZADA 0.85 por `div` en vez de tabla y tamaños 16/28; test-reviewer 0.93. Ronda 2: reviewer 0.88, test-reviewer 0.95). Incluye menores de E5 y E6. Cobertura global 99.83 %. Menores: `_accent_box_style` sin `Args:` y recibe fragmento CSS; padding del aviso `10px 14px` (referencia `10px 12px` y `line-height: 1.5`); orden de dos personas y «cierra el cuerpo» con aserciones flexibles. Pendiente del usuario: prueba manual de pegado. Tiempos en el reporte.
