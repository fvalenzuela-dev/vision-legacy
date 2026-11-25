# estadisticas-estilo-correo — Estadísticas con los colores y el estilo del correo

**Rama sugerida:** `feature/estadisticas-estilo-correo` (ya creada encima de `feature/tickets-priorizados`, PR #18 sin merge)
**Fecha:** 2026-11-24
**Estado:** ✋ Esperando usuario (prueba manual: comparar /stats con el correo en claro y oscuro)

## ¿Qué queremos lograr?

Hoy el correo que se descarga con «Exportar resumen para correo» (`/stats/summary.html`) tiene tarjetas de
color, barras horizontales y avisos con borde de color, y la pantalla de Estadísticas (`/stats`) muestra lo
mismo en tarjetas grises y tablas. Llevamos a `/stats` los colores y el estilo del correo. Cambian las
tarjetas, las barras, los avisos y el desglose de Historias en curso. Todo funciona en modo claro y en
modo oscuro. El menú y las demás pantallas no cambian.

## Lo que sabemos hoy

- **Correo (la referencia).**
  - `email_style.PALETTE` (`src/radar_equipo/web/email_style.py:11`) tiene los colores.
  - `CARD_TONES` (`email_style.py:166`) da por `CardTone` el fondo, el borde y los colores de cifra,
    rótulo y nota. Hay dos tipos de tono:
    - Tonos planos: fondo `primary-soft`; solo cambia el color de la cifra.
    - `development`, `qa` y `blocked`: fondo, borde y texto propios.
  - Avisos: `NOTICE_STYLES`, `NOTICE_HEADING_STYLES` y `NOTICE_TOTAL_STYLES` (`email_style.py:219-237`).
    Fondo `surface-alt`, borde izquierdo de 4 px del tono, texto del tono. En el ámbar el texto usa
    `warning-strong` y el borde `warning`.
  - Barras: `BAR` y `BAR_VALUE` (`email_style.py:137-145`), ambas en `primary`.
  - Desglose: `TD_TOTAL` (azul, negrita), `TD_FINISHED` (verde, negrita), fila Total en negrita
    (`TD_TOTAL_ROW`, `TH_ROW`) (`email_style.py:121-125`).
  - Plantilla `email_templates/stats_summary.html`: macros `stat_cards`, `bar_chart`, `kind_records` y
    `progress_row`.
- **Tonos ya fijados en código.**
  - `CardTone` (`src/radar_equipo/web/stats_jira_view.py:31`) es un `StrEnum` cerrado de 9 valores.
  - `SummaryCard.tone` (`:74`), `STORY_CARD_TONES` (`:257`), `_progress_cards` (`:317`),
    `KIND_CARD_TONES` (`:59`: Warroom `danger`, Reunión `accent`, Tarea no oficial `warning`) y
    `KindRecords.tone` (`:154`).
  - Los docstrings de `CardTone` (`:32`) y `KindRecords` (`:146`) dicen que solo los lee el correo.
- **Barras.** `email_view.bar_rows(rows, max_width=BAR_MAX_WIDTH)` (`src/radar_equipo/web/email_view.py:78`)
  ya escala a cualquier ancho máximo, con mínimo de 2 para cifras positivas.
  `routes_stats.export_summary_html` (`src/radar_equipo/web/routes_stats.py:284-285`) arma
  `resolved_by_day_bars` y `resolved_by_person_bars` con 300 px.
- **Pantalla.** `stats.html` (`src/radar_equipo/web/templates/stats.html`):
  - `stat_card` (`:14-21`) dibuja rótulo, cifra y notas en `article.c-card.c-stat` y no usa `tone`.
  - `kind_records_card` (`:22-44`) dibuja Warroom, Reunión y Tarea no oficial como `c-card` neutras.
  - Resueltos por día y por persona son tablas de dos columnas (`:80-108`). Usan
    `jira_summary.by_day_header` (`stats_jira_view.py:126`, `:405`) y `ui.RESOLVED_COUNT_HEADING`.
  - Historias en curso (`:134-162`) muestra `stories.progress_note` (`stats_jira_view.py:114`, `:353`) y
    la tabla sin colores.
- **CSS.** `styles/app.css`:
  - `@theme inline` (`:11-52`) mapea solo los tokens de utilidades.
  - `.c-card` (`:735`) fija `bg-surface`, borde y sombra.
  - `.c-table th` (`:706`) es `muted`, en mayúsculas y sobre `surface-alt`. Por eso hoy la fila Total
    (`th scope="row"`) se ve como un encabezado.
  - El bloque "Stats" está en `:881-918`. La Palette empieza en `:919`, con los bloques oscuros en `:965`
    y `:1011`.
- **Pruebas que vigilan esto.**
  - `tests/web/test_tokens_css.py`: tokens en los cuatro contextos, `APPROVED_VALUES` y
    `CONTRAST_PAIRS` a 4.5:1.
  - `tests/web/test_app_css.py`:
    - `test_stat_card_leaves_padding_border_and_background_to_the_card` (`:807`).
    - `DYNAMIC_CLASSES` (`:33`).
  - `tests/web/test_template_classes.py`:
    - `class_tokens` (`:58`) cambia cada `{{ … }}` por un espacio, así que `c-x--{{ tone }}` deja el token
      `c-x--`.
    - `test_component_classes_of_migrated_templates_exist_in_the_compiled_css` (`:118`) lo buscaría en
      el CSS y fallaría.
  - Dependen de la estructura de hoy y se actualizan en el 🔴 de su etapa:
    - `ARTICLE_PATTERN` (`<article class="c-card c-stat">`) en `test_stats_cards_web.py:20` y
      `test_stats_team_summary_web.py:42`.
    - Las pruebas de tablas de resueltos (`test_stats_team_summary_web.py:188-241`).
    - `PROGRESS_NOTE` (`:54`, `:694`, `:759`).
- **Contraste.** Revisé con `tests/contrast.py` los valores claros del correo y los oscuros propuestos
  abajo. Todos los pares de la tabla de la Decisión 2 pasan. Hay una sola excepción, que es válida: el
  gris `neutral` (`#888888`) sobre `#e8f0fa` da 3.07. Es cifra grande, así que basta 3:1, la misma regla
  que el correo.
- **Planes previos.** `docs/plans/resumen-correo-diseno.md` (rediseño del correo; dejó fuera de alcance
  tocar `/stats`) y `docs/plans/tickets-priorizados.md` (quinta tarjeta, tono `accent`).
- Diff de cobertura contra `feature/tickets-priorizados` (rama base del PR), no contra `main`.

## Decisiones de diseño (fijas para todas las etapas)

1. **Tokens nuevos `--c-report-*`** en el bloque Palette, en los cuatro contextos de tema.
   - No se mapean en `@theme inline`: no hay utilidades `bg-report-*`. Solo los leen las clases `c-*` del
     bloque "Stats" con `var(--c-report-*)`, así que solo Estadísticas los usa.
   - El valor claro de cada uno es el de `email_style.PALETTE`. Una prueba de `test_tokens_css.py`
     importa `email_style` y compara token por token. El acople queda solo en las pruebas: ningún
     módulo de producción importa al otro.

   | Token | Clave de `PALETTE` | Claro | Oscuro |
   |---|---|---|---|
   | `report-card` | `primary-soft` | `#e8f0fa` | `#172536` |
   | `report-card-label` | `label` | `#444444` | `#d5dde7` |
   | `report-card-note` | `muted` | `#666666` | `#b3bfcc` |
   | `report-primary` | `primary` | `#0b5394` | `#8cbcf0` |
   | `report-success` | `success` | `#38761d` | `#93d07a` |
   | `report-neutral` | `neutral` | `#888888` | `#a8b0ba` |
   | `report-warning` | `warning` | `#b45f06` | `#f2a85a` |
   | `report-warning-strong` | `warning-strong` | `#9c5205` | `#f5b878` |
   | `report-danger` | `danger` | `#cc0000` | `#ff8a8a` |
   | `report-accent` | `accent` | `#674ea7` | `#c3b0f5` |
   | `report-development-soft` | `development-soft` | `#fff2cc` | `#3a2f08` |
   | `report-development-border` | `development-border` | `#f1c232` | `#c9a227` |
   | `report-development-text` | `development-text` | `#7f6000` | `#ffe28a` |
   | `report-qa-soft` | `qa-soft` | `#d9ead3` | `#1d3517` |
   | `report-qa-border` | `qa-border` | `#93c47d` | `#6fa257` |
   | `report-qa-text` | `qa-text` | `#274e13` | `#c8ebb8` |
   | `report-blocked-soft` | `blocked-soft` | `#f4cccc` | `#451717` |
   | `report-blocked-border` | `blocked-border` | `#e06666` | `#c95454` |
   | `report-blocked-text` | `blocked-text` | `#990000` | `#ffc4c4` |
   | `report-notice` | `surface-alt` | `#f7f9fc` | `#232a33` |
   | `report-notice-text` | `text` | `#333333` | `#e3e8ee` |

2. **Pares de contraste que se prueban** (en claro y en oscuro). Son exactamente los que usa la pantalla:
   - **Cifra grande, 3:1:**
     - Cada tono plano (`report-primary`, `-success`, `-neutral`, `-warning`, `-danger`, `-accent`) sobre
       `report-card`.
     - `report-<estado>-text` sobre `report-<estado>-soft` (`development`, `qa`, `blocked`).
     - La cifra mide `2rem` en negrita, unos 30 px, así que es texto grande.
   - **Texto normal, 4.5:1:**
     - `report-card-label` y `report-card-note` sobre `report-card`.
     - `report-<estado>-text` sobre `report-<estado>-soft`.
     - `report-notice-text`, `report-card-note`, `report-danger`, `report-accent` y
       `report-warning-strong` sobre `report-notice`.
     - `report-primary` sobre `surface` (cifra de la barra).
     - `report-primary` y `report-success` sobre `surface`, `table-stripe` y `table-hover` (desglose).
   - **No textual, 3:1** (WCAG 1.4.11): `report-primary` sobre `surface` (relleno de la barra).
3. **Clase por tono, sin texto libre.** La plantilla escribe `c-stat--{{ card.tone }}` y
   `c-notice--{{ card.tone }}`. Es el mismo patrón que `c-alert--{{ kind }}` en `forms.html`. Es seguro
   por tres razones:
   - `tone` es un `CardTone`, un `StrEnum` cerrado que asigna `stats_jira_view` en código. Nunca viene de
     la petición ni de Jira, y `mypy --strict` lo garantiza en `SummaryCard` y `KindRecords`.
   - Jinja escapa el valor.
   - `test_template_classes.py` aprende que un token que termina en `--` es un prefijo dinámico. Exige
     que esté en `DYNAMIC_CLASS_PREFIXES = {"c-notice--": tonos de KIND_CARD_TONES, "c-stat--": tuple(CardTone)}`
     y que cada `prefijo + valor` exista en el CSS compilado. Un prefijo no listado hace fallar la
     prueba.

   Además, `test_app_css.py` exige que las clases de tono del CSS sean exactamente esas: ni falta una ni
   sobra una.
4. **Tarjetas como el correo.**
   - `stat_card` dibuja primero la cifra y después el rótulo, la nota y la nota al pie (el orden del
     correo). Es un cambio visible y lo ven también los lectores de pantalla: «12 Tickets resueltos».
   - El texto va centrado, la cifra mide `2rem` y el rótulo deja las mayúsculas.
   - Los selectores de tono usan dos clases (`.c-stat.c-stat--<tono>`) para ganarle a `.c-card` sin
     depender del orden del archivo.
5. **Historias en curso pasa a tarjetas.**
   - La pantalla muestra `progress_cards` (En desarrollo, En QA, Bloqueadas) con `stat_card` en vez de la
     nota «N En desarrollo · N En QA · N Bloqueadas», igual que el correo.
   - Se borran `StoriesView.progress_note` y `ui_messages.STORIES_PROGRESS_NOTE`, que quedan sin uso.
6. **Barras.**
   - Resueltos por día y por persona dejan de ser tablas. Pasan a `ul.c-bars` con un `li.c-bar` por fila:
     - Rótulo en `span.c-bar__label`.
     - La barra es un `svg.c-bar__track` con `aria-hidden="true"` y un `rect.c-bar__fill` con
       `width="{{ row.width }}%"`. Es un atributo, no `style=`, igual que el `width` del correo. Solo se
       dibuja si `row.width`.
     - Cifra en `strong.c-bar__value`.
   - El ancho sale de `email_view.bar_rows(rows, max_width=SCREEN_BAR_MAX_PERCENT)` con
     `SCREEN_BAR_MAX_PERCENT = 100` en `routes_stats`.
   - Un ayudante `_resolved_bars(jira_summary, max_width)` arma las dos listas para la pantalla y para el
     correo (R-10).
   - Se pierde la fila de encabezado (Día/Semana · Tickets resueltos), como en el correo. Se borran
     `JiraSummaryView.by_day_header`, `ui_messages.DAY_HEADING`, `WEEK_COLUMN_HEADING` y
     `RESOLVED_COUNT_HEADING`, que quedan sin uso.
   - Accesibilidad: rótulo y cifra siguen como texto. El color nunca es la única señal.
7. **Avisos.**
   - `kind_records_card` agrega `c-notice c-notice--{{ card.tone }}` a su `section.c-card`. Lleva fondo
     `report-notice`, texto `report-notice-text`, sin borde salvo el izquierdo de `.25rem` del tono y sin
     sombra.
   - El `h2` y la cifra (`c-stat__value`, de `1.3333rem` dentro del aviso) van en el color de texto del
     tono. En el ámbar se usa `report-warning-strong` para el texto y `report-warning` para el borde.
   - La tabla interna conserva `c-table`, que ya trae fondo `surface`.
8. **Desglose.**
   - Las celdas Total llevan `c-stats-total` (`report-primary`, 700) y las de Finalizadas
     `c-stats-finished` (`report-success`, 700), también en la fila Total.
   - La fila Total lleva `c-stats-total-row`: todas sus celdas en 700 y su `th` con color `text`, sin
     mayúsculas, con el tamaño y el fondo de una celda.
   - Selectores `.c-table .c-…` para ganarle a `.c-table th/td`.
9. **Lo que no cambia:**
   - Las cifras, los textos y los estados degradados (sin Jira, sin `JIRA_JQL_HISTORY`, sección caída,
     «—», «Sin datos», «y N más»).
   - La tabla Historias finalizadas.
   - El filtro HTMX, `/stats/summary.json` y el correo: su HTML sale idéntico, verificado por
     `test_stats_email_web.py` sin modificar, salvo que una prueba nombre algo que se borra.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Los tokens y su primer consumidor, el más chico (avisos); la etapa 2 solo lee lo que fija la Decisión 1. Son 4 archivos de producción y unas 300 líneas. |
| 2 | 3 | Va sola: cambia la estructura de las 10 tarjetas y obliga a actualizar varias pruebas web existentes; con otra etapa pasa de 400 líneas. |
| 3 | 4 | Va sola: reutiliza el `stat_card` con tono de la etapa 3 y borra `progress_note`; con la etapa 5 pasa de ~400 líneas. |
| 4 | 5 | Va sola: cierra el cambio y pide una prueba manual del usuario (comparar `/stats` con el correo, en claro y oscuro). |

## Etapas

### Etapa 1 — Tokens `report-*` en la Palette, con contraste AA y anclados al correo
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos los 21 tokens de la Decisión 1 a los tres bloques de la Palette, en los
cuatro contextos de tema. Todavía nadie los usa, así que la pantalla se ve igual. Las pruebas fijan los
valores, el contraste de la Decisión 2 y la coincidencia con el correo.

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — los 21 tokens en el bloque claro, en el de la media query y en
  `[data-theme=dark]`, después de los existentes.
- `src/radar_equipo/web/static/app.css` — se recompila con `uv run python tools/build_css.py`.
- `tests/web/test_tokens_css.py` — lo siguiente:
  - `REPORT_TOKENS` y `REPORT_APPROVED_DARK`.
  - `REPORT_PALETTE_KEYS`: token → clave de `email_style.PALETTE`.
  - `REPORT_LARGE_PAIRS`, `REPORT_TEXT_PAIRS` y `REPORT_NON_TEXT_PAIRS`.

**Documentación (R-09):**
- `AGENTS.md` — Interfaz, párrafo de la Palette. Describimos los tokens `--c-report-*`: los usa solo
  Estadísticas, no están en `@theme inline`, el valor claro es el de `email_style.PALETTE` y la prueba lo
  vigila.
- `README.md` — sin cambios de documentación: los tokens todavía no cambian nada visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias sobre el CSS fuente y el compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Cada uno de los 21 tokens, en cada uno de los cuatro contextos → declarado y en hex
    (parametrizada por token).
  - Cada token en claro → igual a `email_style.PALETTE[clave]` (una aserción por token).
  - Cada token en oscuro → igual al valor aprobado de la tabla (una aserción por token).
  - La media query oscura y `[data-theme=dark]` → declaran los mismos `report-*` (lo cubre la prueba
    existente; se verifica que sigue en verde).
  - Cada par 3:1 de la Decisión 2, en claro y en oscuro → ≥ 3.0.
  - Cada par 4.5:1, en claro y en oscuro → ≥ 4.5.
  - Relleno de barra sobre `surface`, en ambos temas → ≥ 3.0.
  - Borde: un CSS de muestra al que le falta un `report-*` en un contexto → `missing_tokens` lo detecta.
  - El compilado → contiene `--c-report-card` y no contiene `--color-report-` (no hay utilidades).
  - Ningún hex fuera del bloque Palette → la prueba existente sigue en verde.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_tokens_css.py tests/unit/test_build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=feature/tickets-priorizados --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`

**Lista para aprobar cuando:**
- Los 21 tokens están en los tres bloques de la Palette (cuatro contextos) y en ningún otro lugar.
- Los valores claros coinciden uno a uno con `email_style.PALETTE`, y una prueba falla si alguno se
  separa.
- Los valores oscuros son los de la tabla, y todos los pares de la Decisión 2 pasan su mínimo en ambos
  temas.
- `@theme inline` no cambió: el compilado no trae `--color-report-*`.
- `static/app.css` está recompilado: el sello y `test_build_css.py` quedan en verde.
- Documentación al día: `AGENTS.md` (Interfaz) describe los tokens `report-*`. `README.md` no cambia
  porque no hay nada visible.

### Etapa 2 — Warroom, Reunión y Tarea no oficial como avisos con borde de color
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** las tres tarjetas de registros pasan a verse como los avisos del correo. Llevan
fondo claro, borde izquierdo del color del tipo y el título y la cifra de ese color: Warroom rojo, Reunión
violeta y Tarea no oficial ámbar. El contenido no cambia. Además, `test_template_classes.py` aprende los
prefijos dinámicos (Decisión 3).

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — `kind_records_card` agrega
  `c-notice c-notice--{{ card.tone }}` a su `section` y `c-notice__heading` al `h2`.
- `src/radar_equipo/web/styles/app.css` — bloque "Stats":
  - `.c-card.c-notice`: fondo, color, bordes, sombra y borde izquierdo.
  - `.c-notice.c-notice--danger|accent|warning`: color del borde y del texto.
  - `.c-notice .c-stat__value`: tamaño.
  - `.c-notice .c-stat__note`: `report-card-note`.
- `src/radar_equipo/web/static/app.css` — se recompila.
- `src/radar_equipo/web/stats_jira_view.py` — docstring de `KindRecords`: el tono ahora lo leen la
  pantalla y el correo.
- Pruebas:
  - `tests/web/test_app_css.py`.
  - `tests/web/test_template_classes.py` (`DYNAMIC_CLASS_PREFIXES`).
  - `tests/web/test_stats_team_summary_web.py` (secciones Warroom, Reunión y Tarea no oficial).

**Documentación (R-09):**
- `README.md` — Estadísticas: Warroom, Reunión y Tarea no oficial se ven como avisos con borde de color
  (rojo, violeta y ámbar), como en el correo.
- `AGENTS.md` — Interfaz:
  - Bloque "Stats": la clase `c-notice` y sus tres tonos.
  - `stats.html`: `kind_records_card` usa `KindRecords.tone`. Quitamos el «solo lo lee el correo» de
    `KindRecords.tone`.
  - El mecanismo `DYNAMIC_CLASS_PREFIXES`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias sobre el CSS compilado y de componente (página `/stats` renderizada).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `/stats` con registros de los tres tipos → la sección `stats-warroom-heading` lleva
    `class="c-card c-notice c-notice--danger"`. `stats-meeting-heading` lleva `c-notice--accent` y
    `stats-unofficial-heading` lleva `c-notice--warning` (un caso por tipo).
  - Estados degradados, un caso por estado del bloque (las tres tarjetas se ven también sin Jira):
    - Sin registros del tipo → el aviso conserva su clase y muestra «Sin datos» y la cifra `0`.
    - Más de `PAGE_SIZE` registros → conserva su clase y «y N más».
    - Sin Jira configurado → los tres avisos conservan su clase.
  - CSS `.c-card.c-notice`, una aserción por valor:
    - `background-color: var(--c-report-notice)`.
    - `color: var(--c-report-notice-text)`.
    - `box-shadow: none`.
    - `border: 0`, o el equivalente que deje los demás bordes en cero.
    - `border-left-width: .25rem`.
    - `border-left-style: solid`.
  - CSS por tono:
    - `danger` → borde `var(--c-report-danger)` y texto `var(--c-report-danger)`.
    - `accent` → borde `var(--c-report-accent)` y texto `var(--c-report-accent)`.
    - `warning` → borde `var(--c-report-warning)` y texto `var(--c-report-warning-strong)`.
    - El texto del tono se aplica al `h2` (`c-notice__heading`) y a `.c-stat__value`.
  - `.c-notice .c-stat__value` → `font-size: 1.3333rem`. `.c-notice .c-stat__note` →
    `color: var(--c-report-card-note)`.
  - Las clases `c-notice--*` del compilado son exactamente `{danger, accent, warning}`, que es
    `set(KIND_CARD_TONES.values())`.
  - Las reglas nuevas usan solo `var(--c-*)` y `rem`, y no están dentro de una media query.
  - `class_tokens` sobre `stats.html` → el token `c-notice--` es un prefijo conocido.
  - Un prefijo dinámico no listado (muestra `class="c-foo--{{ x }}"`) → la prueba lo rechaza.
  - Cada `c-notice--<tono>` existe en el compilado.
  - `stats.html` sigue sin `style=`, sin colores crudos y sin `<table>` a mano.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y después
  `uv run python -m pytest tests/web/test_app_css.py tests/web/test_template_classes.py tests/web/test_stats_team_summary_web.py tests/web/test_stats_email_web.py`
- Suite completa, diff-cover, ruff y mypy, como en la etapa 1.

**Lista para aprobar cuando:**
- Las tres tarjetas de registros llevan `c-notice` y su tono. El tono sale de `KindRecords.tone` y la
  plantilla no compara ni elige colores.
- Los valores de color y medida de la Decisión 7 están en el compilado, cada uno con su aserción.
- Los textos, cifras, «Sin datos» y «y N más» no cambian. `test_stats_email_web.py` pasa sin
  modificarse.
- `DYNAMIC_CLASS_PREFIXES` existe y rechaza prefijos no listados.
- `static/app.css` está recompilado y su sello vale.
- Documentación al día: `README.md` (Estadísticas) menciona los avisos de color y `AGENTS.md` (Interfaz)
  describe `c-notice`, el uso de `KindRecords.tone` en pantalla y los prefijos dinámicos.

### Etapa 3 — Tarjetas de color en el Resumen de Jira y el Resumen de Historias
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** las tarjetas de `stat_card` toman el color de su `tone`, como en el correo.
- **Agregado por el usuario (2026-11-24):** los `h2` de sección de `stats.html` (dentro de `#stats-results`, no el `h2` de la tarjeta de filtros) pasan al estilo del correo: color `report-primary`, negrita y línea inferior de 2px en `report-primary-soft` (un `c-*` del bloque "Stats", solo con tokens; valores claro y oscuro con contraste AA probados). Sin franja de cabecera.
- Resumen de Jira: resueltos azul, finalizadas verde, desestimados gris, pendientes ámbar y priorizados
  violeta.
- Resumen de Historias: finalizados verde, En QA, En Desarrollo y Bloqueados con su fondo, y pendientes
  ámbar.

La cifra pasa arriba, centrada y más grande, y el rótulo deja las mayúsculas (Decisión 4).

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — `stat_card`: `class="c-card c-stat c-stat--{{ card.tone }}"`
  y el orden cifra → rótulo → nota → nota al pie.
- `src/radar_equipo/web/styles/app.css` — bloque "Stats":
  - `.c-stat` con `text-align: center`.
  - `.c-stat__value` a `2rem`.
  - `.c-stat__label` sin `text-transform`.
  - Las 9 reglas `.c-stat.c-stat--<tono>`: fondo, borde y colores de `__value`, `__label` y `__note`.
- `src/radar_equipo/web/static/app.css` — se recompila.
- `src/radar_equipo/web/stats_jira_view.py` — docstrings de `CardTone` y `SummaryCard`: el tono lo leen
  la pantalla y el correo.
- Pruebas:
  - `tests/web/test_app_css.py` (incluye cambiar `test_stat_card_leaves_padding_border_and_background_to_the_card`:
    `.c-stat` solo sigue sin tocar padding, borde ni fondo; los modificadores de tono sí fijan fondo y
    borde).
  - `tests/web/test_template_classes.py` (prefijo `c-stat--`).
  - `tests/web/test_stats_cards_web.py` y `tests/web/test_stats_team_summary_web.py`
    (`ARTICLE_PATTERN` y el orden).

**Documentación (R-09):**
- `README.md` — Estadísticas: las tarjetas muestran la cifra grande arriba, con el color del correo.
- `AGENTS.md` — Interfaz:
  - Bloque "Stats": `c-stat--<tono>`, el centrado, `2rem` y el rótulo sin mayúsculas.
  - Resumen de Jira y `SummaryCard`: quitamos «`stats.html` no lo lee».

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias sobre el CSS compilado y de componente (página `/stats`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Resumen de Jira con datos y `JIRA_PRIORITY_LABEL` → las cinco `article` llevan, en orden,
    `c-stat--primary`, `c-stat--success`, `c-stat--neutral`, `c-stat--warning` y `c-stat--accent`.
  - Resumen de Historias con datos → `c-stat--success`, `c-stat--qa`, `c-stat--development`,
    `c-stat--warning` y `c-stat--blocked`, en orden.
  - Orden interno de una tarjeta con cifra y nota → `c-stat__value` aparece antes que `c-stat__label`, y
    este antes que `c-stat__note`.
  - Estados degradados, un caso por estado y por bloque:
    - Sin `JIRA_JQL_HISTORY` → las cinco de historias conservan su tono, no tienen cifra y el rótulo es
      lo primero.
    - Sección de historias caída → «—» en sus tarjetas, con tono.
    - Jira caído con dato viejo → las tarjetas de Jira conservan su tono, además del aviso `warning`.
    - Sin Jira → la página no tiene ninguna `article` con `c-stat--` (solo el texto de no
      configurado), y los avisos de la etapa 2 siguen ahí.
    - Sin `JIRA_PRIORITY_LABEL` → cuatro tarjetas de Jira, sin `c-stat--accent` en esa fila.
  - CSS de los tonos planos `primary`, `success`, `neutral`, `warning`, `danger` y `accent`, una aserción
    por valor:
    - `background-color: var(--c-report-card)`.
    - `border-color: var(--c-report-card)`.
    - `.c-stat__value` con `color: var(--c-report-<tono>)`.
    - `.c-stat__label` con `var(--c-report-card-label)`.
    - `.c-stat__note` con `var(--c-report-card-note)`.
  - CSS de `development`, `qa` y `blocked`, una aserción por valor:
    - Fondo `var(--c-report-<tono>-soft)`.
    - Borde `var(--c-report-<tono>-border)`.
    - Cifra, rótulo y nota con `var(--c-report-<tono>-text)`.
  - `.c-stat` → `text-align: center`. `.c-stat__value` → `font-size: 2rem`, `font-weight: 700` y
    `display: block`. `.c-stat__label` → sin `text-transform: uppercase`.
  - Las clases `c-stat--*` del compilado son exactamente los valores de `CardTone`.
  - Cada `c-stat--<tono>` existe en el compilado (por `DYNAMIC_CLASS_PREFIXES`).
  - Las reglas usan solo tokens y `rem`, y no están dentro de una media query.
  - El bloque fuente sigue antes de la Palette.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y después
  `uv run python -m pytest tests/web/test_app_css.py tests/web/test_template_classes.py tests/web/test_stats_cards_web.py tests/web/test_stats_team_summary_web.py tests/web/test_stats_email_web.py`
- Suite completa, diff-cover, ruff y mypy.

**Lista para aprobar cuando:**
- Cada tarjeta de los dos resúmenes lleva la clase de su `tone`. La plantilla solo interpola `card.tone`
  y no elige colores.
- Los 9 tonos tienen sus 5 valores de color en el compilado (45 aserciones), con selectores de dos
  clases.
- La cifra va primero y mide `2rem`, el texto está centrado y el rótulo no va en mayúsculas.
- Los `h2` de sección de Estadísticas usan la clase de título del correo (color `report-primary`, negrita, línea inferior de 2px `report-primary-soft`), con una aserción por valor en el compilado y una prueba web de que cada `h2` de `#stats-results` la lleva.
- Las cifras, los textos y los estados degradados no cambian. El correo no cambia.
- `static/app.css` está recompilado.
- Documentación al día: `README.md` (Estadísticas) y `AGENTS.md` (Interfaz, bloque Stats y
  `SummaryCard.tone`).

### Etapa 4 — Historias en curso: tarjetas por estado y desglose con colores
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:**
- La nota «N En desarrollo · N En QA · N Bloqueadas» se reemplaza por tres tarjetas de color, las de
  `progress_cards`, con el `stat_card` de la etapa 3 y como en el correo.
- En la tabla, la columna Total va en azul y negrita, Finalizadas en verde y negrita, y la fila Total en
  negrita, con su encabezado de fila como texto normal (Decisión 8).
- Borramos `progress_note` y `STORIES_PROGRESS_NOTE`. **Cambio visible:** desaparece la nota.

**Depende de:** etapa 3 (tono en `stat_card`), ya aprobada en la tanda 2.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html`:
  - Dentro de `{% if stories.progress_rows %}`, un `div.c-card-grid#stats-progress-cards` con
    `stat_card` por cada `stories.progress_cards`, en lugar de la nota.
  - Clases `c-stats-total` y `c-stats-finished` en las celdas.
  - `c-stats-total-row` en la fila Total.
- `src/radar_equipo/web/stats_jira_view.py` — se quita `StoriesView.progress_note` y su armado
  (`:114`, `:353`). Se actualiza el docstring de `progress_cards`.
- `src/radar_equipo/web/ui_messages.py` — se borra `STORIES_PROGRESS_NOTE`.
- `src/radar_equipo/web/styles/app.css` y `static/app.css` — `.c-table .c-stats-total`,
  `.c-table .c-stats-finished` y `.c-table .c-stats-total-row th|td`.
- Pruebas:
  - `tests/web/test_stats_team_summary_web.py` (los casos de `PROGRESS_NOTE` pasan a tarjetas).
  - `tests/unit/test_stats_jira_view.py`, si nombra `progress_note`.
  - `tests/web/test_app_css.py`.

**Documentación (R-09):**
- `README.md` — Estadísticas, Historias en curso: «tres tarjetas de color (en desarrollo, en QA y
  bloqueadas)» en lugar de «cuántas hay…», y que el desglose marca Total en azul y Finalizadas en verde.
- `AGENTS.md` — Interfaz:
  - Resumen de Jira en `stats.html`: la pantalla usa `progress_cards`, ya no `progress_note`.
  - Las clases del desglose.
  - Quitamos «`progress_cards` … es solo del correo».

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (vista y CSS compilado) y de componente (`/stats`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Historias en curso con 1 en desarrollo, 2 en QA y 3 bloqueadas → `#stats-progress-cards` tiene tres
    `article`, en orden `c-stat--development` «1 En desarrollo», `c-stat--qa` «2 En QA» y
    `c-stat--blocked` «3 Bloqueadas» (cifra y rótulo). La nota ya no aparece.
  - Con historias sin asignar → las tarjetas las cuentan (reemplaza
    `test_cards_and_note_still_count_the_unassigned_in_progress_stories`) y la fila Total no.
  - Fila de una persona → la celda Total lleva `c-stats-total` y la de Finalizadas `c-stats-finished`.
    Desarrollo, QA y Bloqueadas no llevan ninguna de las dos.
  - Fila Total → el `tr` lleva `c-stats-total-row`, su `th scope="row"` se mantiene y sus celdas Total y
    Finalizadas también llevan `c-stats-total` y `c-stats-finished`.
  - Estados degradados, un caso por estado:
    - Sin filas → «Sin datos», sin `#stats-progress-cards`.
    - Sección caída → alerta `danger`, sin tarjetas ni tabla.
    - Sin `JIRA_JQL_HISTORY` → `STORIES_NOT_CONFIGURED_TEXT`, sin tarjetas.
    - Sin Jira → el bloque no se dibuja.
  - `StoriesView` → ya no tiene `progress_note`. `ui_messages` → ya no tiene `STORIES_PROGRESS_NOTE`.
  - CSS, una aserción por valor:
    - `.c-table .c-stats-total` → `color: var(--c-report-primary)` y `font-weight: 700`.
    - `.c-table .c-stats-finished` → `color: var(--c-report-success)` y `font-weight: 700`.
    - `.c-table .c-stats-total-row td` → `font-weight: 700`.
    - `.c-table .c-stats-total-row th` → `font-weight: 700`, `color: var(--c-text)`,
      `text-transform: none`, `letter-spacing: normal`, `font-size: inherit` y
      `background-color: transparent` (o el valor que deje la fila sin el sombreado del encabezado).
    - La especificidad de cada selector supera a `.c-table th`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y después
  `uv run python -m pytest tests/web/test_stats_team_summary_web.py tests/unit/test_stats_jira_view.py tests/web/test_app_css.py tests/web/test_stats_email_web.py`
- `grep -rn "progress_note\|STORIES_PROGRESS_NOTE" src` → sin resultados (en `tests` solo quedan las pruebas de ausencia).
- Suite completa, diff-cover, ruff y mypy.

**Lista para aprobar cuando:**
- Historias en curso muestra las tres tarjetas de color de `progress_cards` y ya no la nota. Las cifras
  coinciden con las de antes.
- Las celdas Total y Finalizadas, y la fila Total, llevan sus clases. El compilado tiene los valores de
  la Decisión 8, cada uno con su aserción.
- `progress_note` y `STORIES_PROGRESS_NOTE` no existen. El correo no cambia.
- `static/app.css` está recompilado.
- Documentación al día: `README.md` (Estadísticas, Historias en curso) y `AGENTS.md` (Interfaz).

### Etapa 5 — Resueltos por día y por persona como barras horizontales
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:**
- Las dos tablas de resueltos pasan a barras horizontales azules con el rótulo a la izquierda y la cifra
  al lado, como en el correo (Decisión 6). El ancho lo calcula `email_view.bar_rows` en porcentaje. La
  plantilla no divide ni compara.
- **Cambio visible:** desaparece la fila de encabezado (Día/Semana · Tickets resueltos). Borramos
  `by_day_header` y las tres constantes de encabezado.
- Al final, el usuario compara la pantalla con el correo en claro y en oscuro.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py`:
  - `SCREEN_BAR_MAX_PERCENT = 100`.
  - `_resolved_bars(jira_summary, max_width)`, que devuelve las dos listas.
  - `_context` publica `resolved_by_day_bars` y `resolved_by_person_bars`, vacías si no hay informe.
  - `export_summary_html` usa el mismo ayudante con `email_view.BAR_MAX_WIDTH`.
- `src/radar_equipo/web/templates/stats.html` — macro `bar_chart(rows)` (Decisión 6), usada en las dos
  secciones. «Sin datos» por persona sin filas se mantiene.
- `src/radar_equipo/web/stats_jira_view.py` — se quita `JiraSummaryView.by_day_header` (`:126`, `:405`).
- `src/radar_equipo/web/ui_messages.py` — se borran `DAY_HEADING`, `WEEK_COLUMN_HEADING` y
  `RESOLVED_COUNT_HEADING`.
- `src/radar_equipo/web/styles/app.css` y `static/app.css` — reglas `c-bars`, `c-bar`, `c-bar__label`,
  `c-bar__track`, `c-bar__fill` y `c-bar__value` en el bloque "Stats".
- Pruebas:
  - `tests/web/test_stats_team_summary_web.py` (las pruebas de tablas de resueltos pasan a barras).
  - `tests/unit/test_stats_jira_view.py`, si nombra `by_day_header`.
  - `tests/web/test_app_css.py`.
  - `tests/web/test_template_classes.py`, si hace falta.

**Documentación (R-09):**
- `README.md` — Estadísticas: «Tickets resueltos por día» y «…por persona» se muestran como barras
  horizontales con la cifra al lado.
- `AGENTS.md` — Interfaz:
  - Resumen de Jira en `stats.html`: barras, `_resolved_bars` y `SCREEN_BAR_MAX_PERCENT`.
  - Bloque "Stats": clases `c-bar*`.
  - Correo (ruta): las barras salen del ayudante compartido.
  - Agregamos a la «Prueba manual pendiente del usuario» la comparación de `/stats` con el correo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (ayudante y CSS) y de componente (`/stats` y `/stats/summary.html`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Mes con resueltos 4, 2 y 0 por día → `stats-resolved-day-heading` contiene `ul.c-bars` con tres
    `li.c-bar`. Rótulos «lun 09/11»…, cifras `4`, `2` y `0`, y `rect` con `width="100%"`, `width="50%"`
    y sin `rect` en el de 0.
  - Una cifra muy chica frente a la mayor (1 frente a 200) → `width="2%"` (mínimo de `bar_rows`).
  - Año actual → las filas son semanas («Semana del …») con sus barras.
  - Resueltos por persona con datos → una barra por persona, en el orden de la vista.
  - Estados degradados, un caso por estado del bloque:
    - Por persona sin filas → «Sin datos», sin `ul`.
    - Sin tickets resueltos → todas las cifras `0` y ningún `rect`.
    - Sección de resueltos caída o sin Jira → las secciones no se dibujan, igual que hoy.
  - La página de `/stats` → no tiene `<table` en las dos secciones de resueltos ni el encabezado «Día»,
    «Semana» o «Tickets resueltos» como `th`.
  - Accesibilidad: cada `svg.c-bar__track` lleva `aria-hidden="true"`. El texto del `li` sin etiquetas es
    «rótulo cifra».
  - `_resolved_bars` con 300 → mismos anchos que hoy en el correo. `test_stats_email_web.py` sigue en
    verde sin modificarse.
  - `_context` sin informe (período inválido, `400`) → listas vacías y la página no falla.
  - `JiraSummaryView` → ya no tiene `by_day_header`. `ui_messages` → ya no tiene las tres constantes.
  - CSS, una aserción por valor:
    - `.c-bar` → `display: grid` con tres columnas (rótulo de ancho acotado en `rem`, `1fr`, `auto`) y
      `align-items: center`.
    - `.c-bar__fill` → `fill: var(--c-report-primary)`.
    - `.c-bar__track` → altura `1.0667rem` (16 px del correo) y `width: 100%`.
    - `.c-bar__value` → `color: var(--c-report-primary)` y `font-weight: 700`.
    - `.c-bar__label` → `white-space: nowrap`.
    - `.c-bars` → lista sin viñetas ni margen.
    - Solo tokens y `rem`, sin media queries.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y después
  `uv run python -m pytest tests/web/test_stats_team_summary_web.py tests/web/test_stats_email_web.py tests/unit/test_stats_jira_view.py tests/unit/test_email_view.py tests/web/test_app_css.py tests/web/test_template_classes.py`
- `grep -rn "by_day_header\|RESOLVED_COUNT_HEADING\|WEEK_COLUMN_HEADING" src` → sin resultados.
- Suite completa, diff-cover, ruff y mypy.
- **Prueba manual (la hace el usuario):** `uv run radar-equipo`, abrir `/stats` (Mes actual), descargar
  «Exportar resumen para correo» y abrirlo al lado. Comprobar:
  - Mismos colores en las tarjetas (las dos filas y las de Historias en curso).
  - Barras azules con su largo y su cifra.
  - Avisos con borde rojo, violeta y ámbar.
  - Total azul y Finalizadas verde.

  Después, cambiar a tema oscuro con el botón del menú y comprobar que todo se lee bien y no queda
  ningún bloque claro.

**Lista para aprobar cuando:**
- Las dos secciones de resueltos se ven como barras: rótulo y cifra en texto, barra decorativa oculta a
  lectores de pantalla y ancho calculado en Python.
- `_resolved_bars` es la única construcción de barras, la usan la pantalla y el correo, y el correo no
  cambia.
- `by_day_header` y las tres constantes no existen.
- Los valores visuales de las barras están en el compilado, cada uno con su aserción.
- `static/app.css` está recompilado.
- El usuario confirmó la prueba manual en claro y oscuro.
- Documentación al día: `README.md` (Estadísticas, barras) y `AGENTS.md` (Interfaz, Correo (ruta) y
  prueba manual).

## Riesgos y cosas a vigilar

- **Prefijos de clase dinámicos.** `c-stat--{{ … }}` deja un token suelto que hoy rompería
  `test_component_classes_…`. La etapa 2 lo resuelve con `DYNAMIC_CLASS_PREFIXES`, que es más estricto
  que una excepción. El revisor comprueba que no se debilitó la prueba.
- **Especificidad.** `.c-card` y `.c-table th` podrían ganar a los tonos. Se usan selectores de dos
  clases y las pruebas comprueban los valores en el compilado.
- **Dos paletas en la misma página.** El menú, los botones y los enlaces siguen en ámbar «Piedra y
  ámbar», y las cifras de Estadísticas van en el azul del correo. Es lo que se decidió (solo
  Estadísticas). La prueba manual lo deja a la vista.
- **Valores oscuros elegidos por nosotros.** Están probados a AA. Si al usuario no le gustan, se ajustan
  en una corrección sin tocar la estructura.
- **Pruebas web existentes que miran la estructura vieja** (`ARTICLE_PATTERN`, tablas de resueltos,
  `PROGRESS_NOTE`). Se modifican en el 🔴 de su etapa y cuentan como pruebas nuevas que deben fallar.
- **Que el correo cambie sin querer** (etapa 5 toca `export_summary_html`). `test_stats_email_web.py`
  debe pasar sin modificarse.
- **Que `rect width="N%"` choque con alguna prueba de colores** (`COLOR_CHECKED_TEMPLATES`). No lleva
  `fill` ni `style`: el color sale de la clase.

## Fuera de alcance

- Cambiar el menú, `layout.html` u otras pantallas, o los tokens existentes.
- Llevar a la pantalla la franja azul con la marca y el título del correo (el usuario sí pidió los títulos de sección azules: etapa 3).
- Cambiar los colores de la tabla Historias finalizadas (el correo no la tiene).
- Cambiar el correo, `email_style.py`, `/stats/summary.json` o las cifras de cualquier vista.
- Modo oscuro del correo.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261124_estadisticas-estilo-correo.md`.
- Tanda 1 (E1, E2) — base `305a160`. E1 APROBADA (reviewer 0.90, test-reviewer 0.95); E2 APROBADA (reviewer 0.88, test-reviewer 0.93). Cobertura global 99.83 %. Menores: docstring de `CardTone` dice que solo lo lee el correo (E3); texto de las tablas dentro del aviso sin par en `REPORT_TEXT_PAIRS`; `KindRecords.tone` por defecto `primary` sin regla `c-notice--primary`; pruebas de CSS atadas a la forma del minificado. Tiempos en el reporte.
  - SHA base de la tanda 2: `209747b`.
- Tanda 2 (E3) — base `209747b`. E3 APROBADA (reviewer 0.88, test-reviewer 0.93). Incluye menor de E2. Cobertura global 99.83 %. Desvío aceptado: token 22 `report-primary-soft` (la Decisión 1 listaba 21). Menores: AGENTS.md (bloque Stats dice «solo rem» pero el título usa `2px`; `-primary-soft` sí corresponde a `PALETTE["primary-soft"]`); el rótulo perdió la aserción de `letter-spacing`; pruebas web actualizadas fallan en rojo por `IndexError` en vez de nombrar el tono. Tiempos en el reporte.
  - SHA base de la tanda 3: `8d528a0`.
- Tanda 3 (E4) — base `8d528a0`. E4 APROBADA tras 1 rechazo (ronda 1: reviewer RECHAZADA 0.88 por `AGENTS.md`; test-reviewer 0.93. Ronda 2, solo docs: reviewer 0.92). Incluye menores de E3. Cobertura global 99.83 %. Menores: `specificity()` de las pruebas es aproximada; `AGENTS.md:201` podría remitir a la condición «solo con filas». Tiempos en el reporte.
  - SHA base de la tanda 4: `13770bf`.
- Tanda 4 (E5) — base `13770bf`. E5 APROBADA (reviewer 0.88, test-reviewer 0.93). Cobertura global 99.83 %. Menores: docstring de `BarRow` dice solo píxeles; rótulo con elipsis sin `title` para nombres largos; dos pruebas fallan en rojo por `IndexError`; falta prueba de barras ausentes con solo `tickets_resolved` caída. Pendiente del usuario: prueba manual en claro y oscuro. Tiempos en el reporte.
