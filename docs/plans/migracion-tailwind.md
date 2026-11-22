# migracion-tailwind — Pasar la interfaz de Pico CSS a Tailwind CSS v4 con tokens semánticos

**Rama sugerida:** `feature/migracion-tailwind` (ya existe, HEAD en `663f728`)
**Fecha:** 2026-11-21
**Estado:** 🟡 En curso

## ¿Qué queremos lograr?

Cambiamos Pico CSS por Tailwind CSS v4, sin Node y sin CDN. Con Pico cuesta llegar a algo bonito en tablas densas, pestañas e insignias. Todos los colores pasan a ser **tokens semánticos** definidos en un solo lugar (`primary`, `secondary`, `success`, `danger`, `warning`, `info`, superficies y texto): si se cambia un token, cambia en todo el sitio y en los dos temas. Para quien usa la app no se rompe nada: el mismo HTMX, el mismo botón de tema, las mismas pestañas sin JavaScript. Solo cambia el aspecto, pantalla por pantalla.

## Lo que sabemos hoy

- `base.html:10-11` enlaza `/static/pico.min.css` y `/static/components.css`. La franja del menú es `<header class="c-app-header"><nav class="container">` con tres `ul` (`base.html:15-36`) y el contenido va en `<main class="container">` (`base.html:37`). El botón de tema lleva `class="c-theme-toggle secondary outline"` (`base.html:28`).
- `components.css` tiene 551 líneas: componentes `c-*` (líneas 1-404) y el bloque "Palette" con los tres selectores de tema de Pico (líneas 405-551). La densidad compacta fija `--pico-font-size: 93.75%` en `:root` y en cinco media queries (líneas 34-47).
- Las macros de `components/forms.html` (`field`, `field_row`, `actions`, `hidden_fields`, `segmented`, `chips`, `tabs`, `button_group`) solo usan clases `c-*`, salvo `button_group`, que usa `secondary outline` (`forms.html:79`). `segmented`, `chips` y `button_group` solo se usan en `record_form.html`; `tabs`, solo en `incidents.html`.
- Las plantillas usan clases de Pico: `container` (base), `overflow-auto` en todas las tablas, `secondary outline` en los botones de fila (`records_table.html:37`, `settings_people.html:36`, `incidents.html:73`), `grid` + `<article>` en las tarjetas de Estadísticas (`stats.html:28-52`), y `.error`, `.notice`, `.inactive` (`components.css:3-5`). Tablas, botones, campos y enlaces reciben su estilo de Pico por elemento, sin clase.
- Hay cinco plantillas de página que extienden `base.html` (`settings.html`, `records_list.html`, `record_form.html`, `stats.html`, `incidents.html`) y tres parciales incluidos o devueltos por HTMX (`settings_people.html`, `records_table.html`, `stats_member.html`), que no extienden nada.
- El tema sale de `theme_toggle(request)` (`routes_theme.py`); `data-theme` en `<html>` solo vale `light`/`dark` y se omite en `system`. Este plan **no** toca `routes_theme.py`, `navigation.py` ni ninguna ruta. Ningún `.py` de `web/` arma clases CSS: todas viven en las plantillas.
- Pruebas que leen `components.css` o `pico.min.css`: `test_palette_css.py` (tokens y AA), `test_density_css.py` (densidad; también lee los breakpoints de Pico), `test_layout_web.py` (enlaces, versión de Pico, `container`, `overflow-auto`), `test_theme_web.py:292-350` (estilos del menú), `test_components_web.py:223-250, 400-549` (componentes, pestañas, `c-links`), `test_incidents_web.py:62, 632, 1518` (columna de resumen y fondo de la tabla). Pruebas que miran clases de Pico en el HTML: `test_incidents_web.py:618,661`, `test_components_web.py:359`, `test_people_grid_web.py:522-539` (e `inactive` en varias), `test_stats_cards_web.py:20` (`grid`), `test_record_form_web.py:516`, `test_layout_web.py:312`.
- Lenguaje: Python (skill `lang-python`). Comandos de todas las etapas:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`
  - Desde la etapa 1: `uv run python tools/build_css.py` (compila el CSS; decisión 2).

### Decisiones de diseño que fija este plan

Todas las etapas las respetan; por eso las etapas que las aplican en archivos distintos no dependen entre sí para revisarse.

1. **Tailwind v4 sin Node.** `pytailwindcss` entra como dependencia de desarrollo de uv. Ese paquete descarga el ejecutable oficial de Tailwind la primera vez y **no fija su versión por sí mismo**: la fija la variable de entorno `TAILWINDCSS_VERSION`, que pone el script de la decisión 2 desde su constante `TAILWIND_VERSION` (la última v4 estable al implementar). La etapa 1 comprueba que el paquete respeta esa variable (si no, ❓ 3). Sin CDN y sin `package.json`.
2. **El CSS compilado se commitea y lleva sello.** Fuente: `src/radar_equipo/web/styles/app.css`. Salida: `src/radar_equipo/web/static/app.css`, minificada. La genera `tools/build_css.py`: llama a `tailwindcss -i … -o … --minify` y antepone `/*! radar-css tailwind=<versión> inputs=<sha256> output=<sha256> */`. `inputs` es el hash de la fuente, de todas las plantillas (ruta relativa más contenido, en orden) y de la versión; `output`, el del CSS generado. Una prueba recalcula los dos hashes **sin ejecutar Tailwind** y falla si alguien tocó una plantilla o la fuente sin recompilar, o si editó el compilado a mano. Por qué así: correr el binario en las pruebas pediría red la primera vez y haría la suite lenta y dependiente del entorno; el sello es determinista y rápido. `tools/` entra en `ruff`, en `[tool.mypy] files` y en el `pythonpath` de pytest. Consecuencia: **toda etapa que toca una plantilla recompila** y su diff incluye `static/app.css`.
3. **Tokens semánticos en un solo lugar.** El bloque "Palette" al final de `styles/app.css` es el único lugar con colores fijos (hex de 6 u 8 dígitos). Usa los mismos selectores que hoy: `:root:not([data-theme=dark]), [data-theme=light]`, la media query `prefers-color-scheme: dark` con `:root:not([data-theme])`, y `[data-theme=dark]`. Cada bloque declara `color-scheme` (`light` o `dark`) para que los controles nativos (calendario, `select`, barras de desplazamiento) sigan el tema. Variables:
   - Por tipo `T` en `primary`, `secondary`, `success`, `danger`, `warning`, `info`: `--c-T` (fondo sólido), `--c-T-foreground` (texto sobre el sólido), `--c-T-soft` (fondo suave de alertas e insignias) y `--c-T-soft-foreground` (texto sobre el suave).
   - Superficies y texto: `--c-background`, `--c-surface` (tablas y tarjetas), `--c-surface-alt` (franja del menú y campos), `--c-border`, `--c-text`, `--c-muted`, `--c-selected`, `--c-selected-foreground`, `--c-focus` (8 dígitos, translúcido) y `--c-shadow` (capas cortas con hex de 8 dígitos, como la sombra de hoy).
   - `@theme inline` mapea cada una a `--color-<nombre>: var(--c-<nombre>)`; Tailwind genera así `bg-primary`, `text-danger-soft-foreground`, `border-border`, `bg-surface`, `text-muted`… El mismo `@theme` anula la paleta por defecto con `--color-*: initial` (y `--shadow-*: initial`): `bg-red-500` ni siquiera se genera.
   - Valores iniciales: "Grafito y ámbar" de hoy (`primary` `#b45309`/`#f59e0b`, `background` `#ffffff`/`#121212`, `surface-alt` `#f6f5f3`/`#1c1b19`, `surface` `#faf9f7`/`#1a1917`, `border` `#dcd9d3`/`#34312c`, `text` `#1f1d1a`/`#ece9e4`, `muted` `#625d55`/`#a39d93`, `selected` y su texto como `--c-selected-*` de hoy; `success` y `danger` desde `notice`/`error`). `warning`, `info` y los "soft" los propone la etapa 2 y deben pasar AA (❓ 1). La etapa 7 reemplaza estos valores por la paleta "Piedra y ámbar" (decisión del usuario tras la etapa 6), sin cambiar nombres de tokens ni selectores.
4. **Breakpoint y densidad.** `@theme` fija `--breakpoint-sm: 36rem` (576 px), el mismo corte que hoy. La capa `base` fija `html { font-size: 93.75% }`: porcentaje, nunca px, así respeta la letra del usuario, y todo el espaciado en `rem` de Tailwind queda compacto. Los títulos cumplen `h1 > h2 > h3`.
5. **Componentes `c-*` en `@layer components`.** Lo repetido se define una vez con `@apply` sobre utilidades semánticas. Se conservan los nombres `c-*` que ya existen (`c-field`, `c-row--*`, `c-actions`, `c-tabs`, `c-chip`, `c-badge`…), así las macros casi no cambian. Se agregan: `c-btn` con `c-btn--primary|secondary|danger` y `c-btn--sm`; `c-alert` con `c-alert--success|danger|warning|info`; `c-badge--<tipo>`; `c-table` y `c-table-wrap` (reemplaza a `overflow-auto`); `c-card` y `c-card-grid` (reemplazan a `<article>` y `grid`); `c-container`. Las plantillas pueden usar utilidades de maquetación (`flex`, `gap-2`), pero para color solo utilidades semánticas.
6. **Convivencia con `layout.html`.** Una página no puede cargar Pico y Tailwind a la vez: la base de Tailwind (preflight) borra los estilos de Pico y Pico, sin capa, les gana a las utilidades. Por eso, desde la etapa 3, `base.html` pone sus enlaces dentro de `{% block styles %}` (por defecto, Pico + `components.css`) y una plantilla nueva `layout.html` extiende `base.html` y cambia ese bloque por `app.css`. Migrar una página es cambiar su `{% extends "base.html" %}` por `{% extends "layout.html" %}`. El menú y `main` son comunes: usan solo clases `c-*` (definidas en los dos archivos mientras convivan) y `container`, que Tailwind también entiende (acompañada de `c-container` para centrar). Al final, `layout.html` pasa a ser el esqueleto completo y `base.html` se borra, sin tocar las páginas otra vez.
7. **Pruebas de CSS en el compilado.** Las pruebas nuevas de estilos leen `static/app.css` (lo que el navegador recibe). Cuando una etapa define en `app.css` un componente que ya tenía pruebas sobre `components.css`, esas pruebas se reapuntan a `app.css` en esa misma etapa. `components.css` deja de estar vigilado a medida que sus componentes se migran; no se edita más allá de la etapa 3.
8. **Macros nuevas.** `forms.alert(kind, text)` dibuja `<p class="c-alert c-alert--<kind>">` con `role="alert"` para `danger` y `warning` y `role="status"` para `success` e `info`; un tipo que no es uno de los cuatro no dibuja nada. `forms.button(text, variant="primary", type="submit", size=none, attrs={})` dibuja `<button class="c-btn c-btn--<variant>">` con los atributos extra por `|xmlattr`. Ninguna usa `|safe`. Errores → `danger`, avisos de Jira → `warning`, confirmaciones (`notice`) → `success`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por el tope de tamaño: ya usa 8 archivos. |
| 2 | 2 | Va sola: necesita la confirmación de la paleta (❓ 1), aunque tiene valor por defecto para no frenar. |
| 3 | 3 | Va sola por el tope de tamaño: ya usa 8 archivos. |
| 4 | 4, 5 | Las dos solo agregan componentes y macros que ninguna pantalla usa todavía, con el diseño fijado en las decisiones 5, 7 y 8. Suman 7 archivos y unas 400 líneas sin contar el CSS compilado. |
| 5 | 6 | Va sola: primera pantalla visible con Tailwind; pide revisión visual manual en escritorio y móvil, en los tres temas. |
| 6 | 7 | Va sola: cambia la paleta de todo el sitio y pide revisión visual manual de `/settings` (claro y oscuro, escritorio y 375 px). |
| 7 | 8 | Va sola: revisión visual manual del listado de registros. |
| 8 | 9 | Va sola: revisión visual manual del formulario (`segmented`, `chips`, atajos). |
| 9 | 10 | Va sola: revisión visual manual de tarjetas y tablas de Estadísticas. |
| 10 | 11 | Va sola: revisión visual manual de pestañas, tabla de tickets y celdas con `details`. |
| 11 | 12 | Va sola: retira el layout de Pico y pide una prueba de humo manual de todas las pantallas. |
| 12 | 13 | Va sola: con la etapa 12 suma 10 archivos. |

## Etapas

### Etapa 1 — Herramienta de Tailwind y compilación con sello
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `pytailwindcss` como dependencia de desarrollo y el script `tools/build_css.py` (decisiones 1 y 2). Creamos una fuente mínima `styles/app.css` (`@import "tailwindcss" source(none);` y `@source "../templates";`, para que solo mire las plantillas) y su compilado con sello. `app.css` **todavía no se enlaza** en ninguna página: todo sigue con Pico.

**Archivos que se tocan:**
- `pyproject.toml` — `pytailwindcss` en `[dependency-groups] dev`; `tools` en `[tool.mypy] files` y en el `pythonpath` de pytest.
- `uv.lock` — se actualiza con `uv lock`.
- `tools/build_css.py` — se crea: `TAILWIND_VERSION`, `inputs_digest(source, templates_dir, version)`, `stamp_line(...)`, `parse_stamp(text)` y `build(runner=...)`, que ejecuta Tailwind con `TAILWINDCSS_VERSION` fijado y escribe el compilado con su sello. El `runner` (la llamada a `subprocess`) se inyecta para probar sin el binario.
- `src/radar_equipo/web/styles/app.css` — se crea (fuente mínima).
- `src/radar_equipo/web/static/app.css` — se crea (compilado con sello).
- `tests/unit/test_build_css.py` — se crea (funciones del script y sello del repo al día).
- `README.md` y `AGENTS.md`.

**Documentación (R-09):**
- `README.md` — "Requisitos": Tailwind CSS v4 vía `pytailwindcss`, solo para desarrollo; la app arranca sin compilar porque el CSS va en el repo. Sección corta nueva "Estilos": recompilar con `uv run python tools/build_css.py` (la primera vez descarga el ejecutable).
- `AGENTS.md` — "Stack" (`pytailwindcss` en desarrollo), "Estructura" (`tools/build_css.py`, `web/styles/app.css`, `web/static/app.css`), "Comandos" (compilar CSS y "si tocas una plantilla o `styles/app.css`, recompila") e "Interfaz" (el sello y por qué existe).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `inputs_digest` con la misma fuente y plantillas → mismo hash dos veces seguidas.
  - Cambiar un carácter de una plantilla, de la fuente o la versión → hash distinto (parametrizada).
  - Las mismas plantillas creadas en distinto orden en `tmp_path` → mismo hash.
  - Renombrar una plantilla sin cambiar su contenido → hash distinto.
  - `parse_stamp(stamp_line(...) + css)` → devuelve la versión, `inputs` y `output` originales.
  - `parse_stamp` sobre un texto sin sello o con sello mal formado → `ValueError` con mensaje en constante.
  - `build` con un `runner` falso que escribe un CSS → el archivo final empieza con el sello y `output` es el hash del CSS escrito; el `runner` recibió `--minify`, `-i`, `-o` y `TAILWINDCSS_VERSION` igual a `TAILWIND_VERSION`.
  - `build` con un `runner` que falla → lanza excepción y no deja un `app.css` a medias.
  - Repo: el sello de `static/app.css` coincide con `inputs_digest` de la fuente y de las plantillas reales, y `output`, con el resto del archivo; si no, el mensaje dice qué comando correr.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv sync` y `uv run python tools/build_css.py` generan `static/app.css` con el sello.
- La salida del script muestra la versión fijada de Tailwind, no "latest".
- Tocar una plantilla sin recompilar → `uv run python -m pytest tests/unit/test_build_css.py` falla; recompilar → pasa.

**Lista para aprobar cuando:**
- `pytailwindcss` está solo en el grupo `dev` y `uv.lock` lo refleja.
- La versión de Tailwind sale de una sola constante y el script la pasa por `TAILWINDCSS_VERSION`.
- `static/app.css` existe, está minificado, empieza con el sello y la prueba del sello pasa.
- Ninguna página enlaza `app.css`; `test_layout_web.py` pasa sin cambios.
- `ruff` y `mypy` cubren `tools/build_css.py` sin errores.
- Documentación al día: `README.md` explica cómo recompilar y `AGENTS.md` lista el comando, los archivos nuevos y la regla de recompilar.

### Etapa 2 — Tokens semánticos y contraste AA
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** escribimos en `styles/app.css` el bloque "Palette" con los tres selectores de tema y todos los tokens de la decisión 3, el `@theme inline` que los mapea, los reseteos `--color-*: initial` y `--shadow-*: initial`, el breakpoint `sm` y `color-scheme`. Proponemos `warning`, `info` y los pares "soft". Llevamos a una prueba nueva las comprobaciones de `test_palette_css.py` (que sigue mirando `components.css` hasta la etapa 12). Recompilamos. Sigue sin enlazarse.

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — bloque "Palette", `@theme inline`, reseteos y breakpoint.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_tokens_css.py` — se crea.
- `.gitattributes` — se crea: `src/radar_equipo/web/static/app.css -diff linguist-generated`, para que el minificado no ensucie los diffs.
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": párrafo nuevo de tokens (dónde viven, nombres, `@theme inline`, `--color-*: initial`, `color-scheme`, breakpoint de 36rem, pares AA vigilados por `test_tokens_css.py`) y `.gitattributes`. El párrafo de la paleta de Pico se queda hasta la etapa 12.
- `README.md` — sin cambios de documentación: nada cambia para quien usa la app.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (análisis de la fuente y del compilado).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Cada token de la decisión 3 está en los cuatro contextos de tema y es un hex válido (parametrizada por token).
  - La media query oscura y `[data-theme=dark]` declaran exactamente lo mismo.
  - Valores aprobados en claro/oscuro (parametrizada): `primary`, `background`, `text`, `surface`, `surface-alt`, `border`.
  - Contraste ≥ 4.5:1 en los dos temas (parametrizada): `text` sobre `background`, `surface` y `surface-alt`; `muted` sobre `background` y `surface`; `primary` sobre `background` y `surface-alt` (enlaces y menú); `selected-foreground` sobre `selected`; y, para los seis tipos, `T-foreground` sobre `T` y `T-soft-foreground` sobre `T-soft`.
  - `--c-focus` es hex de 8 dígitos; `--c-shadow` tiene como mucho 3 capas cortas (desplazamiento ≤ 2 px, desenfoque ≤ 6 px) con hex de 8 dígitos.
  - Fuera del bloque "Palette" no hay hex, `rgb(`, `hsl(`, `oklch(` ni nombres de color; dentro, los colores solo están en variables `--c-*`.
  - `@theme` tiene `--color-*: initial` y `--breakpoint-sm: 36rem`, y cada token tiene su `--color-<nombre>: var(--c-<nombre>)`.
  - Cada bloque de tema declara `color-scheme` (`light` en el claro, `dark` en los oscuros).
  - Compilado: no aparece ninguna variable de la paleta por defecto (`--color-red-500` y similares).
  - Borde: con un CSS de ejemplo al que le falta un token en un contexto, el analizador de la prueba lo detecta.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (no hay código de producción nuevo; el CSS se valida con las pruebas).

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y `uv run python -m pytest tests/web/test_tokens_css.py tests/unit/test_build_css.py`.
- Cambiar a mano `--c-danger-foreground` por un gris claro y recompilar: la prueba de contraste falla.

**Lista para aprobar cuando:**
- Todos los tokens existen en los cuatro contextos, con los mismos selectores de hoy.
- Todos los pares de la lista pasan AA en claro y oscuro.
- El compilado no trae la paleta por defecto de Tailwind.
- El sello está al día.
- Documentación al día: `AGENTS.md` describe los tokens, dónde viven y qué prueba los vigila.

### Etapa 3 — Layout en Tailwind, menú, tema y convivencia
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** agregamos a `styles/app.css` la capa `base` (letra al 93.75 %, fondo y texto de los tokens, enlaces en `primary`, foco visible con `--c-focus`, títulos `h1 > h2 > h3`, `details`/`summary`) y los componentes del layout: `c-container`, `c-app-header` (grilla `1fr auto 1fr` desde `sm`, apilado debajo; enlace activo con `aria-current="page"` en `selected`, negrita y barra inferior de 2 px en `primary`; `hover` en `selected`) y `c-theme-toggle`. Aplicamos la decisión 6: `base.html` pone sus enlaces en `{% block styles %}` y creamos `layout.html`. Quitamos `secondary outline` del botón de tema (en Tailwind `outline` es una utilidad que dibujaría un borde) y dejamos en `components.css` lo mínimo para que con Pico se vea igual. `main` y `nav` pasan a `container c-container`. Ninguna página extiende `layout.html` todavía.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/base.html` — `{% block styles %}`, clases del botón de tema, `c-container`.
- `src/radar_equipo/web/templates/layout.html` — se crea: extiende `base.html` y enlaza solo `app.css`.
- `src/radar_equipo/web/styles/app.css` — capa `base` y componentes del layout.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `src/radar_equipo/web/static/components.css` — `.c-theme-toggle` sin depender de `secondary outline` (fondo transparente y borde con variables de Pico).
- `tests/web/test_layout_web.py` — enlaces, `layout.html`, CSS del layout en el compilado y envoltura de tablas tolerante.
- `tests/web/test_theme_web.py` — clases del botón; las pruebas del CSS del menú (líneas 292-350) se reapuntan a `app.css` (decisión 7).
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": la convivencia (`layout.html`, `{% block styles %}`, cómo se migra una página, que lo común usa solo `c-*`), la densidad nueva (`html` al 93.75 %, nunca px) y los párrafos de la franja del menú y del botón de tema con sus clases y tokens nuevos. "Estructura": `layout.html`.
- `README.md` — sin cambios de documentación: el aspecto no cambia todavía para quien usa la app.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML renderizado con `TestClient` y con el entorno Jinja de la app) y unitarias sobre el CSS compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Cada una de las cinco páginas enlaza **exactamente uno** de los dos juegos: `pico.min.css` seguido de `components.css`, o `app.css` solo; nunca los dos, y sin `<style>`. (Esta forma no cambia cuando las páginas migren.)
  - Una plantilla de prueba que extiende `layout.html`, renderizada con el entorno Jinja de la app, enlaza solo `/static/app.css` y conserva menú, `htmx-config` y botón de tema.
  - La envoltura de tablas acepta `overflow-auto` o `c-table-wrap` como padre directo (transitorio; la etapa 12 exige solo `c-table-wrap`).
  - `main` y el `nav` del menú llevan `container` y `c-container`; el `header` sigue sin `container`.
  - El botón de tema lleva `c-theme-toggle` y no lleva `secondary` ni `outline`; `aria-label`, `title`, `next` e ícono siguen iguales en los tres estados de `ThemeChoice`.
  - Compilado: `html` tiene `font-size:93.75%`; ninguna regla usa `font-size` en `px`.
  - Compilado: `.c-app-header` usa `var(--c-surface-alt)` y `var(--c-border)`; la grilla `1fr auto 1fr` está dentro de la media query de 36rem.
  - Compilado: el enlace `[aria-current=page]` del menú usa `var(--c-selected)`, `var(--c-selected-foreground)` y `var(--c-primary)`, y su `:focus-visible` mantiene la barra y suma el anillo de `var(--c-focus)`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa en verde; con `uv run radar-equipo`, las cinco páginas siguen con el aspecto de hoy, incluido el botón de tema.
- Prueba del sello en verde tras `uv run python tools/build_css.py`.

**Lista para aprobar cuando:**
- Ninguna página real cambia de aspecto ni de comportamiento.
- `base.html` enlaza un solo juego de estilos por página y `layout.html` solo cambia el bloque `styles`.
- El compilado trae el menú en grilla desde 36rem, el enlace activo con los tokens y el foco visible.
- Documentación al día: `AGENTS.md` explica la convivencia, cómo migrar una página y la densidad nueva.

### Etapa 4 — Componentes de formulario y botones
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** definimos en `@layer components` `c-form`, `c-form--toolbar`, `c-field` (con `--narrow` y `--date`), `c-row--auto|split|inline|toolbar`, `c-actions`, `c-inline-form`, `c-row-actions`, `c-segmented`, `c-chips`/`c-chip`, `c-button-group`, `c-btn` y variantes, y los `input`/`select`/`textarea` dentro de `c-field` (borde `border`, fondo `surface-alt`, foco `focus`, altura común 2.4rem). `segmented` y `chips` siguen con radios y checkboxes reales y `:has(:checked)`, sin JS. Agregamos la macro `forms.button` (decisión 8). Reapuntamos a `app.css` las pruebas de densidad y de componentes de formulario (decisión 7). Ninguna pantalla usa esto aún.

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — componentes de formulario y botones.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `src/radar_equipo/web/templates/components/forms.html` — macro `button`.
- `tests/web/test_app_css.py` — se crea: lector del compilado y reglas de estos componentes.
- `tests/web/test_components_web.py` — macro `button`; las pruebas de `components.css` servido (líneas 223-250) pasan a `app.css`.
- `tests/web/test_density_css.py` — se reapunta a `app.css`; se quita la lectura de los breakpoints de Pico.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": componentes de formulario en `app.css` y la macro `button` (variantes, tamaño, `attrs`).
- `README.md` — sin cambios de documentación: no hay cambio visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (macros renderizadas) y unitarias sobre el CSS compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `forms.button("Guardar")` → `<button type="submit" class="c-btn c-btn--primary">Guardar</button>`.
  - `variant="danger"`, `size="sm"`, `type="button"` → `class="c-btn c-btn--danger c-btn--sm"` y `type="button"`.
  - `attrs={"formaction": "/x", "formmethod": "post"}` salen como atributos; un texto o atributo con `<script>` sale escapado.
  - Compilado: `.c-btn--primary` usa `var(--c-primary)` y `var(--c-primary-foreground)`; `--secondary` y `--danger`, sus tokens (parametrizada).
  - Compilado: `.c-segmented__option:has(:checked)` y `.c-chip:has(:checked)` existen y usan tokens; las entradas ocultas miden 1 px con `opacity:0` (no `display:none`).
  - Compilado: `:focus-visible` en `c-segmented__option`, `c-chip` y `c-btn` dibuja contorno con `var(--c-focus)` o `var(--c-primary)`.
  - Compilado: los inputs de `c-field`, `.c-segmented__option` y `.c-button-group>button` comparten `height:2.4rem`; etiqueta `.8667rem`, opción `.9333rem`, control `1rem`; ningún `font-size` en px.
  - Compilado: por debajo de 36rem `c-row--auto` y `c-row--split` van en una columna y `c-chips--3|4` en dos (mobile-first: las columnas anchas solo dentro de la media query `sm`).
  - Compilado: ninguna regla de componentes usa colores que no sean `var(--c-*)` o `var(--c-*)`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_app_css.py tests/web/test_components_web.py tests/web/test_density_css.py` y la prueba del sello.

**Lista para aprobar cuando:**
- Todas las clases `c-*` de `forms.html` están definidas en el compilado.
- Ningún componente usa colores fuera de los tokens.
- La macro `button` escapa texto y atributos y no usa `|safe`.
- Las pantallas reales no cambian.
- Documentación al día: `AGENTS.md` lista los componentes de formulario y la macro `button`.

### Etapa 5 — Alertas, insignias, tablas, tarjetas y pestañas
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** definimos `c-alert` y sus cuatro tipos (fondo `T-soft`, texto `T-soft-foreground`, borde izquierdo en `T`), `c-badge` y `c-badge--<tipo>`, `c-table` (celdas compactas, línea inferior `border`, encabezado en negrita), `c-table-wrap` (desplazamiento horizontal propio), `c-card`/`c-card-grid` (fondo `surface`, sombra `--c-shadow`) y `c-tabs` con el comportamiento de hoy (`:checked + label + panel`, rótulo en mayúsculas `muted`, barra que envuelve, separación con el panel). Agregamos la macro `forms.alert` (decisión 8) y reapuntamos las pruebas de pestañas a `app.css`.

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — estos componentes.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `src/radar_equipo/web/templates/components/forms.html` — macro `alert`.
- `tests/web/test_app_css.py` — reglas de estos componentes.
- `tests/web/test_components_web.py` — macro `alert`; las pruebas de CSS de pestañas (líneas 400-540) leen `app.css`.
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": la macro `alert` (tipos y `role` de cada uno) y los componentes de tabla, tarjeta, insignia y pestañas; el párrafo de `tabs` con sus reglas en `app.css`.
- `README.md` — sin cambios de documentación: no hay cambio visible.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente y unitarias sobre el CSS compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `forms.alert("danger", "Falló")` → `<p class="c-alert c-alert--danger" role="alert">Falló</p>`; `warning` → `role="alert"`; `success` e `info` → `role="status"`.
  - Un texto con `<b>` sale escapado.
  - `forms.alert("otro", "x")` → no dibuja nada (borde).
  - Compilado: cada `.c-alert--T` usa `var(--c-T-soft)`, `var(--c-T-soft-foreground)` y `var(--c-T)`; igual cada `.c-badge--T` (parametrizada por los cuatro tipos y `primary`).
  - Compilado: el panel de `c-tabs` está oculto por defecto y `.c-tabs__radio:checked+.c-tabs__tab+.c-tabs__panel` lo muestra; la pestaña marcada usa `selected`, `selected-foreground` y la barra en `primary`; `:focus-visible+.c-tabs__tab` dibuja contorno.
  - Compilado: `.c-table-wrap` tiene `overflow-x:auto`; las celdas de `.c-table` usan `var(--c-border)`.
  - Compilado: `.c-card` usa `var(--c-surface)`, `var(--c-border)` y `var(--c-shadow)`; `.c-card-grid` es una columna bajo 36rem y varias desde 36rem.
  - Las pruebas actuales de `forms.tabs` (ids, primer radio marcado, sin `items` no dibuja nada) siguen pasando sin cambios.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_app_css.py tests/web/test_components_web.py` y la prueba del sello.

**Lista para aprobar cuando:**
- Las cuatro alertas y las insignias usan solo los tokens de su tipo.
- `alert` pone `role="alert"` o `role="status"` según el tipo, escapa el texto e ignora tipos desconocidos.
- Las pestañas siguen sin JavaScript y el compilado conserva las reglas `:checked`.
- Documentación al día: `AGENTS.md` describe `alert` y los componentes nuevos.

### Etapa 6 — Configuración en Tailwind
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** `settings.html` extiende `layout.html` y usa `forms.alert` (error → `danger`, aviso → `success`) y `forms.button`. En `settings_people.html`, la tabla pasa a `c-table-wrap` + `c-table`, las filas inactivas a `text-muted` (en vez de `inactive`) y Activar/Desactivar a `c-btn c-btn--secondary c-btn--sm`. Creamos la prueba que recorre las plantillas migradas y prohíbe colores crudos y clases de Pico. HTMX, campos ocultos, `aria-sort` y redirecciones no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/settings.html`
- `src/radar_equipo/web/templates/settings_people.html`
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_template_classes.py` — se crea: `MIGRATED_TEMPLATES`, `MIGRATED_PAGES` y las reglas de clases.
- `tests/web/test_people_grid_web.py` — `text-muted` y `c-btn--secondary`.
- `tests/web/test_settings_web.py` y `tests/web/test_settings_jira_web.py` — alertas por tipo.
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": el párrafo de la grilla de personas con las clases nuevas y la regla "las plantillas migradas solo usan colores semánticos", vigilada por `test_template_classes.py`.
- `README.md` — sin cambios de documentación: el README no describe el aspecto de las pantallas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /settings` enlaza solo `/static/app.css` (parametrizada sobre `MIGRATED_PAGES`).
  - Error de sincronización → `p.c-alert.c-alert--danger[role=alert]`; sincronización correcta → `p.c-alert.c-alert--success[role=status]`.
  - Persona inactiva → su fila lleva `text-muted`; activa → no.
  - Botón de fila → `c-btn c-btn--secondary c-btn--sm`, sin `secondary` ni `outline`; el `POST` con y sin HTMX se comporta igual (siguen las pruebas de `303` y del parcial).
  - Toda tabla de `/settings` (y del parcial `#people-grid`) es hija directa de `.c-table-wrap` y lleva `c-table`.
  - Plantillas migradas: ninguna clase es un color crudo de Tailwind (`(bg|text|border|ring|outline|fill|stroke|divide|from|via|to|accent|caret|decoration|shadow|placeholder)-(slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|black|white)…`), ni un valor arbitrario de color (`-[#`, `-[rgb`, `-[hsl`), ni una clase de Pico (`secondary`, `outline`, `overflow-auto`, `grid` suelto, `error`, `notice`, `inactive`); sin `style=` ni `<style>`.
  - Borde: el analizador rechaza un texto de ejemplo con `bg-red-500` o `text-[#fff]` y acepta `bg-danger-soft`.
  - Toda clase `c-*` de las plantillas migradas está definida en el compilado.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa y prueba del sello.
- Manual: `uv run radar-equipo`, abrir `/settings` en escritorio y a 375 px, en tema claro, oscuro y sistema; filtrar, ordenar, activar/desactivar y sincronizar (con y sin Jira configurado).

**Lista para aprobar cuando:**
- `/settings` se ve con Tailwind y las otras pantallas siguen con Pico.
- Los mensajes son alertas por tipo con el `role` correcto.
- La grilla funciona igual con HTMX y sin él.
- `test_template_classes.py` cubre las dos plantillas y pasa.
- El usuario confirma la revisión visual en los dos anchos y los tres temas.
- Documentación al día: `AGENTS.md` describe la grilla con las clases nuevas y la regla de colores semánticos.

### Etapa 7 — Paleta Piedra y ámbar y tabla de datos
**Estado:** ✅ Aprobada
**Tanda:** 6

**Qué vamos a hacer:** cambiamos los valores del bloque "Palette" de `styles/app.css` por la paleta "Piedra y ámbar" (stone + amber de Tailwind) que el usuario aprobó en la propuesta B del artifact de estilos, en los cuatro contextos de tema. Los nombres de los tokens y los selectores no cambian (decisión 3), así que ninguna plantilla se toca. Agregamos dos tokens para la tabla, `--c-table-stripe` (filas alternas) y `--c-table-hover` (fila bajo el puntero), con su mapeo en `@theme inline`. Y le damos a `c-table` el aspecto de tabla de datos: encabezado sombreado, zebra, hover, bordes suaves y contenedor con borde y radio; los botones de fila pasan a un `secondary` con borde. Solo CSS y tokens, sin JavaScript. Se ve en `/settings` y lo heredan las pantallas que faltan, que ya usan `c-table` y `c-btn`.

"Lógicas de datatable" lo interpretamos como el **aspecto visual**: no hay paginación, búsqueda ni orden en el cliente (la grilla de personas ya ordena y filtra en el servidor con HTMX). Ver ❓ 5.

**Valores de la paleta** (claro / oscuro). Los del usuario, tal cual:

| Token | Claro | Oscuro |
|---|---|---|
| `background` | `#fafaf9` | `#121110` |
| `surface` | `#ffffff` | `#1c1a18` |
| `surface-alt` | `#f5f5f4` | `#262321` |
| `border` | `#e7e5e4` | `#33302c` |
| `text` | `#1c1917` | `#ece9e4` |
| `muted` | `#57534e` | `#a8a29e` |
| `primary` / `primary-foreground` | `#b45309` / `#ffffff` | `#f59e0b` / `#1c1917` |
| `selected` / `selected-foreground` | `#fef3c7` / `#92400e` | `#3a2a12` / `#fcd9a0` |
| `danger` / `danger-foreground` | `#b91c1c` / `#ffffff` | `#f87171` / `#1f0707` |
| `danger-soft` / `danger-soft-foreground` | `#fee2e2` / `#7f1d1d` | `#7f1d1d` / `#fee2e2` |
| `success-soft` / `success-soft-foreground` | `#dcfce7` / `#14532d` | `#14532d` / `#dcfce7` |
| `warning-soft` / `warning-soft-foreground` | `#fef9c3` / `#713f12` | `#3f2e05` / `#fef08a` |
| `info-soft` / `info-soft-foreground` | `#dbeafe` / `#1e3a8a` | `#1e3a8a` / `#dbeafe` |
| `shadow` | `0 1px 2px #1c19170f, 0 2px 8px #1c19170a` | `0 1px 2px #00000099` |

Propuesta para los que el usuario no fijó (misma familia de Tailwind; contraste calculado con la fórmula de `test_tokens_css.py`, todos ≥ 4.5:1). La implementación puede ajustarlos si alguno no pasa, pero los deja fijados en `APPROVED_VALUES`:

| Token | Claro | Oscuro | Contraste (claro / oscuro) |
|---|---|---|---|
| `secondary` / `-foreground` (stone) | `#57534e` / `#ffffff` | `#a8a29e` / `#1c1917` | 7.6 / 6.9 |
| `secondary-soft` / `-soft-foreground` | `#f5f5f4` / `#1c1917` | `#292524` / `#ece9e4` | 16.0 / 12.5 |
| `primary-soft` / `-soft-foreground` (amber) | `#fef3c7` / `#92400e` | `#3a2a12` / `#fcd9a0` | 6.4 / 10.3 |
| `success` / `-foreground` (green) | `#15803d` / `#ffffff` | `#4ade80` / `#052e16` | 5.0 / 8.6 |
| `warning` / `-foreground` (yellow) | `#a16207` / `#ffffff` | `#facc15` / `#422006` | 4.9 / 9.5 |
| `info` / `-foreground` (blue) | `#1d4ed8` / `#ffffff` | `#60a5fa` / `#172554` | 6.7 / 5.8 |
| `focus` (8 dígitos) | `#b4530966` | `#f59e0b66` | — |
| `table-stripe` (nuevo) | `#fafaf9` (stone-50) | `#211f1c` | `text` 16.7 / 13.6 · `muted` 7.3 / 6.5 · `primary` 4.8 / 7.7 |
| `table-hover` (nuevo) | `#fffbeb` (amber-50) | `#2c2721` | `text` 16.9 / 12.2 · `muted` 7.4 / 5.9 · `primary` 4.8 / 6.9 |

Por qué el hover es ámbar muy claro y no otro gris: en claro, la franja (stone-50) y un gris más oscuro casi no se distinguen por luminancia; el tinte cálido lo separa de la franja y queda más claro que `selected` (amber-100), así no se confunde con una fila elegida. En oscuro el hover es más claro que la franja.

**Cómo queda la tabla** (todo en `@layer components`, solo `var(--c-*)`):
- `c-table-wrap`: conserva `overflow-x: auto` y suma `border: 1px solid var(--c-border)` y `border-radius: .625rem` (el desplazamiento recorta las esquinas).
- `c-table th`: fondo `var(--c-surface-alt)`, texto `var(--c-muted)`, mayúsculas pequeñas (`text-transform: uppercase`, `font-size` en `rem` menor que 1 rem, `letter-spacing` leve), línea inferior `var(--c-border)`. Los enlaces de orden del encabezado heredan ese color (`color: inherit`) y se subrayan en `:hover`; `aria-sort` no cambia.
- Filas: `tbody tr:nth-child(even)` con `var(--c-table-stripe)`; `tbody tr:hover` con `var(--c-table-hover)`, **declarado después** de la franja (misma especificidad: el orden decide que el hover gane en las filas pares). La última fila no lleva línea inferior (el borde del contenedor ya cierra).
- Radios: tarjeta `.625rem` (era `.5rem`), botones `.5rem` (levemente menor), insignias en píldora (`border-radius: 9999px`). Son medidas de forma, no colores: van en las reglas de componentes, no en "Palette".
- `c-btn--secondary` pasa a botón con borde: fondo `var(--c-surface)`, texto `var(--c-text)`, borde `var(--c-border)`; en `:hover`, fondo `var(--c-surface-alt)` y borde `var(--c-muted)`. Es el estilo de los botones de fila (Activar/Desactivar) y, más adelante, de Refrescar y de los atajos de duración, que hoy con Pico son `secondary outline` (ver ❓ 4). `c-btn--danger` (Eliminar, etapa 8) conserva sus tokens y suma el radio nuevo.

**Archivos que se tocan:**
- `src/radar_equipo/web/styles/app.css` — valores de "Palette" (comentario `/* Palette "Stone and amber" … */`, sigue empezando por `/* Palette`), tokens `table-stripe` y `table-hover` en los cuatro contextos y en `@theme inline`, reglas de `c-table`, `c-table-wrap`, `c-btn`, `c-btn--secondary`, `c-badge` y `c-card`.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py`.
- `tests/web/test_tokens_css.py` — tokens nuevos, `APPROVED_VALUES` con todos los valores de arriba, pares AA nuevos y `MAX_SHADOW_BLUR_PX` de 6 a 8 (la sombra aprobada usa 8 px de desenfoque).
- `tests/web/test_app_css.py` — reglas de tabla, radios y `c-btn--secondary` en el compilado.
- `tests/web/test_settings_web.py` — la tabla de `/settings` tiene `thead` y `tbody` (de eso dependen la zebra y el encabezado).
- `AGENTS.md`.

Unas 200 líneas sin contar el compilado; 6 archivos.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", párrafo de tokens: la paleta se llama "Piedra y ámbar", se suman `--c-table-stripe` y `--c-table-hover` (y sus `--color-*`), y `test_tokens_css.py` vigila además los valores aprobados de todos los tokens y el contraste sobre la franja y el hover. Párrafo de `c-table`/`c-badge`/`c-card`: encabezado sombreado en `surface-alt` con texto `muted` en mayúsculas pequeñas, zebra y hover con sus tokens (el hover gana por orden), contenedor con borde y radio, insignias en píldora, radios de tarjeta y botón. Párrafo de botones: `c-btn--secondary` es un botón con borde sobre `surface`.
- `README.md` — sin cambios de documentación: el README no describe colores ni aspecto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (tokens y CSS compilado) y componente (marcado de la tabla de `/settings`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Valores aprobados en claro y oscuro (parametrizada por token): todos los de las dos tablas de arriba. Las filas de `APPROVED_VALUES` que hoy fijan "Grafito y ámbar" se modifican y deben fallar en el rojo.
  - `--c-table-stripe` y `--c-table-hover` existen en los cuatro contextos, son hex de 6 dígitos y la media query oscura y `[data-theme=dark]` los declaran igual (los casos actuales, al sumarlos a la lista de tokens).
  - `@theme inline` tiene `--color-table-stripe: var(--c-table-stripe)` y `--color-table-hover: var(--c-table-hover)`.
  - Contraste ≥ 4.5:1 en los dos temas (pares nuevos): `text`, `muted` y `primary` sobre `table-stripe` y sobre `table-hover`; `muted` sobre `surface-alt` (texto del encabezado); `primary` sobre `surface` (enlaces en celdas). Los pares que ya existen siguen pasando.
  - Distinguibles: en cada tema, `surface`, `table-stripe`, `table-hover` y `selected` son cuatro valores distintos.
  - Sombra: la clara tiene 2 capas con desenfoque ≤ 8 px y la oscura 1 capa; todas con hex de 8 dígitos.
  - Compilado: `.c-table th` usa `var(--c-surface-alt)` y `var(--c-muted)`, tiene `text-transform:uppercase` y un `font-size` en `rem` menor que `1rem`.
  - Compilado: existe la regla de filas pares de `.c-table tbody tr` (`:nth-child(2n)` o `:nth-child(even)`, según minifique Tailwind) con `var(--c-table-stripe)` y la de `.c-table tbody tr:hover` con `var(--c-table-hover)`, y la de hover aparece **después** que la de la franja.
  - Compilado: `.c-table-wrap` tiene `overflow-x:auto`, borde `1px solid var(--c-border)` y `border-radius:.625rem`; la última fila de `tbody` no tiene `border-bottom`.
  - Compilado: `.c-btn` tiene `border-radius:.5rem`, `.c-card` `.625rem` y `.c-badge` `9999px`.
  - Compilado: `.c-btn--secondary` usa `var(--c-surface)`, `var(--c-text)` y `var(--c-border)`, y `.c-btn--secondary:hover` usa `var(--c-surface-alt)` y `var(--c-muted)` (se modifica el caso parametrizado de variantes de la etapa 4 para `secondary`); `primary` y `danger` siguen con sus tokens.
  - Compilado: ninguna regla nueva usa colores que no sean `var(--c-*)` (la prueba existente de colores fuera de "Palette" sigue pasando).
  - Componente: cada `table.c-table` de `/settings` tiene un `thead` con `th` y un `tbody`; los botones de fila siguen siendo `c-btn c-btn--secondary c-btn--sm` (siguen las pruebas de la etapa 6).
  - Borde: el analizador de la paleta detecta un CSS de ejemplo al que le falta `--c-table-hover` en un contexto.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (no hay código Python de producción nuevo; el CSS se valida con estas pruebas).

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y `uv run python -m pytest tests/web/test_tokens_css.py tests/web/test_app_css.py tests/web/test_settings_web.py tests/unit/test_build_css.py`.
- Suite completa, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src` y `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda 6> --fail-under=80`.
- Manual: `uv run radar-equipo`, abrir `/settings` en tema claro y oscuro, en escritorio y a 375 px. Mirar la grilla con varias personas: encabezado sombreado en mayúsculas, filas alternas, hover distinto de la franja, botones de fila con borde y hover visible, tabla con borde y esquinas redondeadas que se desplaza dentro de su contenedor a 375 px; alertas y tarjetas con la paleta nueva. Comparar con la propuesta B del artifact.

**Lista para aprobar cuando:**
- Los cuatro contextos de tema tienen exactamente los valores aprobados (los del usuario y los propuestos, o los ajustes que la implementación justifique) y todos los pares AA pasan.
- `--c-table-stripe` y `--c-table-hover` existen en los cuatro contextos, mapeados en `@theme inline`, distintos de `surface`, de `selected` y entre sí.
- El compilado trae encabezado sombreado en `surface-alt`/`muted` en mayúsculas, zebra, hover que gana a la franja, contenedor con borde y radio, y `c-btn--secondary` con borde y hover; todo con `var(--c-*)`.
- Ninguna plantilla cambia y el sello está al día.
- Las pantallas que siguen con Pico no cambian (no cargan `app.css`).
- El usuario confirma la revisión visual de `/settings` en claro y oscuro, escritorio y 375 px.
- Documentación al día: `AGENTS.md` nombra la paleta "Piedra y ámbar", los tokens de tabla y el aspecto de `c-table` y `c-btn--secondary`.

### Etapa 8 — Listado de Registros en Tailwind
**Estado:** ✅ Aprobada
**Tanda:** 7

**Qué vamos a hacer:** primero creamos la macro de tabla (decisión del usuario, tras la etapa 7): `components/tables.html` con `table(headers, caption=none, attrs={})` usada con `{% call tables.table(headers) %}…filas…{% endcall %}`; dibuja `div.c-table-wrap > table.c-table` con `thead` (encabezados escapados; un encabezado puede ser texto o un par `(texto, attrs)` para enlaces de orden y `aria-sort`, sin `|safe`) y `tbody` con el contenido del `caller()`; sin `headers` no dibuja `thead`. `settings_people.html` pasa a usarla sin cambiar su HTML resultante salvo lo necesario (HTMX, `aria-sort` y enlaces de orden intactos). Luego `records_list.html` extiende `layout.html`; el aviso pasa a `forms.alert("success", …)` y Filtrar a `forms.button`. En `records_table.html`, la tabla usa la macro (`c-table-wrap` + `c-table`) y Eliminar pasa a `c-btn c-btn--danger c-btn--sm` (borra datos; conserva su `confirm`, ver ❓ 2). Filtro y paginación HTMX sin cambios.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/tables.html` — se crea (macro `table`).
- `src/radar_equipo/web/templates/settings_people.html` — usa la macro.
- `src/radar_equipo/web/templates/records_list.html`
- `src/radar_equipo/web/templates/records_table.html`
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_template_classes.py` — agrega las dos plantillas y `/records`.
- `tests/web/test_records_list_web.py` — clases nuevas.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": la macro `tables.table` (firma, encabezados texto o `(texto, attrs)`, sin `|safe`, se importa con `{% import "components/tables.html" as tables %}`) y que toda tabla nueva la usa. El README no describe el aspecto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Macro `tables.table`: dibuja `div.c-table-wrap > table.c-table` con `thead`/`tbody`; escapa los encabezados (`<script>`); un encabezado `(texto, attrs)` pasa sus atributos con `|xmlattr`; sin `headers` no hay `thead`; el contenido del `call` queda en `tbody`.
  - `/settings` (página y parcial HTMX) sigue con la misma tabla, `aria-sort` y enlaces de orden, ahora dibujada por la macro.
  - `GET /records` enlaza solo `app.css`.
  - Volver al listado tras guardar → `c-alert--success[role=status]` con el aviso.
  - Eliminar → `c-btn c-btn--danger c-btn--sm` y conserva `onsubmit` con `confirm`; Editar sigue siendo enlace.
  - La tabla (también en la respuesta HTMX del parcial) es hija directa de `.c-table-wrap` y lleva `c-table`.
  - Paginación y filtro con HTMX siguen con sus `hx-*`.
  - Plantillas migradas sin colores crudos ni clases de Pico.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa y prueba del sello.
- Manual: filtrar, paginar con HTMX y borrar un registro (confirmación incluida); escritorio y 375 px; tres temas.

**Lista para aprobar cuando:**
- El listado se ve con Tailwind y funciona igual que antes.
- Eliminar se distingue como acción de peligro y pide confirmación.
- El usuario confirma la revisión visual.
- Las dos tablas (Configuración y Registros) se dibujan con `tables.table`.
- Documentación al día: `AGENTS.md` describe la macro `tables.table`.

### Etapa 9 — Formulario de registro en Tailwind
**Estado:** ✅ Aprobada
**Tanda:** 8

**Qué vamos a hacer:** `record_form.html` extiende `layout.html`; aviso → `success`, errores → un `danger` por error, Guardar → `forms.button`. `button_group` cambia `secondary outline` por `c-btn c-btn--secondary`; como su única página migra en esta misma etapa, ninguna pantalla con Pico pierde ese estilo. `segmented` y `chips` no cambian de marcado. Decisión del usuario (tras la etapa 8): en modo edición el formulario muestra además **Eliminar** (`forms.button` variante `danger`, con el mismo `confirm` que el listado) en un formulario propio, fuera del de Guardar, que hace `POST` a la ruta existente `/records/{id}/delete`; en modo alta no aparece. El formulario va dentro de una `c-card`, con Guardar/Cancelar/Eliminar en `actions()` (Eliminar separado visualmente a la derecha).

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/record_form.html`
- `src/radar_equipo/web/templates/components/forms.html` — clase de `button_group`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_template_classes.py` — agrega la plantilla, `forms.html`, `/records/new` y la edición.
- `tests/web/test_record_form_web.py`, `tests/web/test_layout_web.py` (línea 312) y `tests/web/test_components_web.py` (línea 359) — clase de los atajos.
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": `button_group` con `c-btn c-btn--secondary` (sigue siendo el único `onclick`).
- `README.md` — sin cambios de documentación: el README no describe el aspecto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /records/new` y `/records/<id>/edit` enlazan solo `app.css`.
  - Formulario con errores → un `c-alert--danger[role=alert]` por error, en orden.
  - Atajos de duración → `c-btn c-btn--secondary`, sin `secondary`/`outline` sueltos, `type="button"`, el mismo `onclick` constante, dentro de `role="group"` con su `aria-label` y fuera de `<p>`.
  - Guardar → `c-btn c-btn--primary`.
  - Las pruebas de `segmented` (radios reales, `required`) y `chips` (checkboxes reales, columnas, texto vacío) siguen pasando.
  - Plantillas migradas sin colores crudos ni clases de Pico.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa y prueba del sello.
- Manual: crear y editar un registro con teclado y ratón (tipo, atajos, personas); provocar un error de validación; escritorio y 375 px; tres temas, incluido el calendario del campo fecha en oscuro.

**Lista para aprobar cuando:**
- Alta y edición se ven con Tailwind y funcionan igual.
- `segmented`, `chips` y atajos funcionan sin JavaScript propio y con foco visible.
- El usuario confirma la revisión visual.
- Documentación al día: `AGENTS.md` describe `button_group` con sus clases nuevas.

### Etapa 10 — Estadísticas en Tailwind
**Estado:** ⬜ Pendiente
**Tanda:** 9

**Qué vamos a hacer:** `stats.html` extiende `layout.html`. Las tarjetas pasan de `<div class="grid"><article>` a `c-card-grid` con `c-card` (título, cifra grande, pie en `text-muted`). Todas las tablas (también la de `stats_member.html`) usan `c-table-wrap` + `c-table`; los miembros inactivos, `text-muted`. Los avisos de Jira pasan a `forms.alert("warning", …)`, el error a `danger` y Filtrar a `forms.button`. El filtro de persona con HTMX no cambia.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html`
- `src/radar_equipo/web/templates/stats_member.html`
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_template_classes.py` — agrega las dos plantillas y `/stats`.
- `tests/web/test_stats_cards_web.py` y `tests/web/test_stats_web.py` — clases nuevas.

**Documentación (R-09):**
- Sin cambios de documentación — `AGENTS.md` no describe las tarjetas ni las tablas de Estadísticas y los componentes ya quedaron documentados en las etapas 5 y 7; el README no describe el aspecto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats` enlaza solo `app.css`.
  - Hay un `c-card-grid` con cuatro `c-card`, cada una con su título y su cifra (siguen las pruebas de cifras); no queda `article` ni `class="grid"`.
  - Jira con error → la tarjeta muestra el texto del problema, como hoy.
  - Aviso de Jira → `c-alert--warning[role=alert]`; fecha inválida (`400`) → `c-alert--danger[role=alert]`.
  - Miembro inactivo → fila con `text-muted`.
  - Toda tabla de `/stats` y del parcial HTMX del miembro es hija directa de `.c-table-wrap` y lleva `c-table`.
  - Plantillas migradas sin colores crudos ni clases de Pico.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa y prueba del sello.
- Manual: `/stats` con un período con datos, cambiar persona (parcial HTMX), exportar CSV; escritorio y 375 px; tres temas.

**Lista para aprobar cuando:**
- Las tarjetas van en grilla en escritorio y apiladas en móvil, con sombra corta y colores de tokens.
- Las tablas se desplazan dentro de su contenedor sin desplazar la página.
- El parcial del miembro se sigue reemplazando con HTMX y se ve con los mismos estilos.
- El usuario confirma la revisión visual.
- Documentación al día: sin cambios de documentación — motivo indicado arriba.

### Etapa 11 — Incidencias en Tailwind
**Estado:** ⏭️ Reemplazada por `docs/plans/migrar-incidencias.md`
**Tanda:** 10

**Qué vamos a hacer:** `incidents.html` extiende `layout.html`. La tabla de tickets pasa a `c-table-wrap` + `c-table c-ticket-table` y conserva su fondo propio (`--c-surface`) y el ancho mínimo del resumen. Refrescar pasa a `c-btn c-btn--secondary` (mismo `formmethod`/`formaction`). La insignia "Nuevo" usa `c-badge c-badge--primary`. Error → `danger`, avisos → `warning`. Definimos en `app.css` las clases propias de la pantalla: `c-ticket-table`, `c-ticket-summary`, `c-comment-cell`, `c-comment-excerpt`, `c-comment-full(-text)`, `c-origin-cell`, `c-origin-list`, `c-links`, `c-nowrap`, y reapuntamos sus pruebas de CSS. Se mantienen el rótulo de las pestañas, la ausencia de barra de estado (cambios de la rama anterior) y `hx-select="#incident-results"`.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/incidents.html`
- `src/radar_equipo/web/styles/app.css` — clases propias de Incidencias.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_template_classes.py` — agrega la plantilla y `/incidents`.
- `tests/web/test_incidents_web.py` — clases nuevas; las pruebas de CSS (líneas 62, 632, 1518) leen `app.css`.
- `tests/web/test_app_css.py` — reglas de las clases propias.
- `tests/web/test_components_web.py` — las pruebas de CSS de `c-links` (líneas 542-549) leen `app.css`.
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": párrafos de Incidencias con las clases nuevas (`c-table-wrap` en vez de `.overflow-auto`, Refrescar con `c-btn c-btn--secondary`, `.c-badge.c-badge--primary` y sus tokens, fondo de la tabla con `--c-surface`).
- `README.md` — sin cambios de documentación: el README no describe el aspecto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente y unitarias sobre el CSS compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /incidents` enlaza solo `app.css`; el cambio de filtro por HTMX pide la página completa y `hx-select` toma `#incident-results`.
  - Cada tabla de tickets es hija directa de `.c-table-wrap` y lleva `c-table c-ticket-table`.
  - Refrescar → `c-btn c-btn--secondary`, `formmethod="post"`, `formaction` a `/incidents/refresh`, fuera de `#incident-results`; no aparece si Jira no está configurado.
  - Comentario no visto → `strong.c-badge.c-badge--primary` con "Nuevo"; visto → sin insignia.
  - Aviso de la vista → `c-alert--warning[role=alert]`; error → `c-alert--danger[role=alert]`.
  - Compilado: `.c-ticket-table` usa `var(--c-surface)`; `.c-ticket-summary` tiene `min-width` en `rem`; `.c-comment-cell`, `min-width` y `max-width` en `rem`; `.c-comment-full-text`, `white-space:pre-line`; `.c-links summary:focus-visible` dibuja contorno.
  - Siguen pasando las pruebas de pestañas, enlaces `target="_blank"` con `rel`, `details` de enlazados y comentario, y orígenes.
  - Plantillas migradas sin colores crudos ni clases de Pico.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa y prueba del sello.
- Manual: `/incidents` con Jira configurado (o con el doble de pruebas), cambiar filtro, cambiar de pestaña con teclado y ratón, abrir "Ver completo" y "Enlazados", Refrescar; escritorio y 375 px; tres temas.

**Lista para aprobar cuando:**
- La tabla se desplaza dentro de su contenedor, con fondo propio, y el resumen no se comprime.
- Las pestañas funcionan sin JS, con foco visible y rótulo, y no hay barra de estado.
- Las cinco páginas extienden `layout.html`; ninguna extiende `base.html`.
- El usuario confirma la revisión visual.
- Documentación al día: `AGENTS.md` describe Incidencias con las clases nuevas.

### Etapa 12 — Layout definitivo sin Pico
**Estado:** ⬜ Pendiente
**Tanda:** 11

**Qué vamos a hacer:** `layout.html` pasa a ser el esqueleto completo (lo que hoy tiene `base.html`), con un solo enlace a `app.css`, sin bloque `styles` y sin la clase `container` (basta `c-container`). Borramos `base.html`, `components.css` y `test_palette_css.py` (todo lo que valía está en `test_tokens_css.py`). `test_layout_web.py` exige un solo juego de estilos y solo `c-table-wrap`. Las páginas no se tocan: ya extienden `layout.html`. `pico.min.css` sigue en el repo, sin uso, hasta la etapa 13.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/layout.html` — esqueleto completo.
- `src/radar_equipo/web/templates/base.html` — se borra.
- `src/radar_equipo/web/static/components.css` — se borra.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_palette_css.py` — se borra.
- `tests/web/test_layout_web.py` — solo `app.css`, sin `container`, solo `c-table-wrap`.
- `AGENTS.md`.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura" (sin `base.html` ni `components.css`) e "Interfaz": se quitan los párrafos de la paleta en `components.css`, de la densidad de Pico y de la convivencia; donde decía `base.html` dice `layout.html` (configuración de htmx, tema, menú).
- `README.md` — sin cambios de documentación: la línea de Pico se quita en la etapa 13, junto con el archivo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Las cinco páginas enlazan solo `/static/app.css` y `/static/htmx.min.js`; ninguna nombra `components.css`.
  - `GET /static/components.css` → `404`.
  - `main` y `nav` llevan `c-container` y no `container`.
  - Toda tabla de las cinco páginas es hija directa de `.c-table-wrap` (ya no se acepta `overflow-auto`).
  - El menú, el botón de tema, `htmx-config` y el `next` del botón siguen iguales (las pruebas de tema y navegación pasan sin cambios).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Suite completa, `ruff`, `mypy` y prueba del sello.
- Manual: prueba de humo de las cinco pantallas en escritorio y móvil, tres temas, recorrido con teclado (foco visible) y "atrás" del navegador (restauración de historial de htmx).

**Lista para aprobar cuando:**
- No existen `base.html` ni `components.css`, y nada los nombra en código, pruebas ni `AGENTS.md`.
- Todas las pantallas se ven y funcionan igual que al final de la etapa 11.
- El usuario confirma la prueba de humo.
- Documentación al día: `AGENTS.md` describe `layout.html` como único layout, sin convivencia.

### Etapa 13 — Borrar Pico y cerrar la regla de colores
**Estado:** ⬜ Pendiente
**Tanda:** 12

**Qué vamos a hacer:** borramos `pico.min.css` y su prueba de versión. `test_template_classes.py` pasa a recorrer **todas** las plantillas (ya no hay lista de migradas). Actualizamos README y AGENTS para que solo hablen de Tailwind.

**Archivos que se tocan:**
- `src/radar_equipo/web/static/pico.min.css` — se borra.
- `tests/web/test_layout_web.py` — sin la prueba de versión de Pico; `GET /static/pico.min.css` → `404`.
- `tests/web/test_template_classes.py` — recorre todas las plantillas.
- `README.md` y `AGENTS.md`.

**Documentación (R-09):**
- `README.md` — "Requisitos": se quita Pico CSS; queda Tailwind CSS v4 (solo desarrollo, compilado en el repo).
- `AGENTS.md` — "Stack" y el inicio de "Interfaz": se quitan las menciones a Pico (archivo, versión, cómo actualizarlo); la regla de colores semánticos aplica a todas las plantillas.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /static/pico.min.css` → `404`.
  - Ninguna plantilla ni respuesta de las cinco páginas contiene `pico`.
  - Todas las plantillas (incluidas `components/forms.html` y los parciales) pasan la regla de colores semánticos y de clases de Pico, y todas sus clases `c-*` existen en el compilado.
  - El sello sigue al día.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `rg -i pico src tests README.md AGENTS.md` no encuentra nada.
- Suite completa, `ruff`, `mypy` y prueba del sello.

**Lista para aprobar cuando:**
- No queda archivo, enlace, clase ni mención de Pico en código, pruebas o documentación (fuera de los planes).
- `test_template_classes.py` recorre todas las plantillas sin lista de excepciones.
- Documentación al día: `README.md` y `AGENTS.md` describen solo Tailwind, los tokens y cómo recompilar.

## Riesgos y cosas a vigilar

- **La versión de Tailwind no queda fija** si `pytailwindcss` ignora `TAILWINDCSS_VERSION` → la etapa 1 lo comprueba; si falla, ❓ 3.
- **La primera compilación necesita red** (descarga el ejecutable desde GitHub) → las pruebas no lo necesitan gracias al sello; el README lo avisa.
- **Olvidar recompilar** tras tocar una plantilla → la prueba del sello falla y su mensaje dice qué comando correr. Vale también para trabajos futuros: queda en "Comandos" de `AGENTS.md`.
- **Choque de nombres Pico/Tailwind** (`outline`, `container`, `grid` existen en los dos) → lo común usa solo `c-*`, el botón de tema pierde `secondary outline` en la etapa 3 y `button_group` cambia junto con su única página (etapa 9).
- **`components.css` queda sin pruebas** a medida que sus componentes se migran (decisión 7) → no se edita después de la etapa 3 y se borra en la 12.
- **Navegadores viejos**: Tailwind v4 pide Safari 16.4+, Chrome 111+ o Firefox 128+ → app local; se asume navegador al día.
- **Controles nativos en oscuro** (calendario, `select`) → `color-scheme` en cada bloque de tema (etapa 2) y revisión manual.
- **Regresiones de accesibilidad** al perder los estilos de Pico (foco, contraste de enlaces, `details`) → foco y pares AA probados en las etapas 2 a 5 y recorrido con teclado en cada pantalla.
- **El cambio de paleta afecta pantallas ya aprobadas** (`/settings`) y los pares AA probados → la etapa 7 fija todos los valores en `APPROVED_VALUES`, amplía los pares AA y termina con revisión visual de `/settings`; las pantallas con Pico no cargan `app.css` y no cambian.
- **Hover poco visible en claro** (la franja y el hover difieren poco en luminancia) → el hover usa un tinte ámbar distinto de la franja y de `selected`; la revisión visual de la etapa 7 decide, y el valor se ajusta en `APPROVED_VALUES` sin cambiar el plan.
- **Diff del compilado ilegible** → `.gitattributes` lo marca como generado; los revisores juzgan la fuente y las pruebas del compilado, no el minificado. Las estimaciones de líneas por tanda no lo cuentan.
- **Muchas tandas con revisión manual** (siete) → es el precio de ver cada pantalla antes de seguir; si el usuario prefiere, las etapas 8 y 9 (Registros) pueden revisarse juntas aunque sumen 10 archivos.

## Preguntas abiertas para el usuario

- ❓ **1. Paleta inicial.** Recomendación: partir de "Grafito y ámbar" (ámbar como `primary`, el verde y el rojo actuales para `success` y `danger`) y que la etapa 2 proponga `warning` (amarillo oscuro) e `info` (azul) que pasen AA. Si tiene una referencia de estilo (por ejemplo GitHub, Linear o shadcn/ui) o colores de marca, se cargan en la etapa 2 sin cambiar el plan. Sin respuesta, se sigue con la recomendación.
- ❓ **2. Botón Eliminar en rojo.** Recomendación: `c-btn--danger` en Registros, porque borra datos. Alternativa: dejarlo `secondary` como hoy.
- ❓ **3. Si `pytailwindcss` no permite fijar la versión del ejecutable.** Recomendación: que el script descargue el ejecutable de la versión exacta a una carpeta ignorada por git y verifique su SHA-256 publicado. Solo se decide si la etapa 1 encuentra el problema.
- ❓ **4. `c-btn--secondary` con borde en todo el sitio.** Recomendación: cambiar la variante `secondary` en sí (fondo `surface`, borde, hover), no solo dentro de `c-table`: hoy solo la usan los botones de fila de `/settings`, y Refrescar y los atajos de duración, que la usarán después, son `secondary outline` con Pico, o sea, el mismo aspecto con borde. Alternativa: limitarlo a `.c-table .c-btn--secondary` y dejar `secondary` sólido fuera de las tablas. Sin respuesta, se sigue con la recomendación.
- ❓ **5. Alcance de "lógicas de datatable".** Recomendación: solo el aspecto (encabezado, zebra, hover, bordes, botones). Lo funcional que podría entrar más adelante, cada cosa en su propio trabajo: encabezado fijo al desplazar (`position: sticky`, sin JS) y orden por columna en Registros y Estadísticas (en el servidor, como la grilla de personas). Paginación o búsqueda en el cliente quedan descartadas porque exigirían JavaScript propio.

## Fuera de alcance

- Cambiar textos, rutas, HTMX, lógica de dominio o de Jira.
- Rediseñar la navegación o agregar pantallas (por ejemplo, una guía de estilos).
- Plugins de Tailwind (`@tailwindcss/forms`, `typography`): los controles se estilizan con componentes propios.
- Pruebas end-to-end en navegador real: no hay flujo crítico nuevo; la revisión visual es manual por pantalla.
- Temas adicionales o modo de alto contraste.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261122_migracion-tailwind.md`.
- Tanda 1 (E1): base `bac155b` · E1 APROBADA (reviewer 0.88, test-reviewer 0.93) · cobertura global 100 % (`src`; `tools/build_css.py` 93 % medido aparte) · tiempos en el reporte. Menores anotados: `tools` fuera de `[tool.coverage.run] source`; `inputs_digest` incluye archivos ocultos (`.DS_Store`); `STAMP_PATTERN` repite `STAMP_PREFIX`; pruebas de orden/primera línea mejorables.
- Tanda 2 (E2): base `82a6dd7` · E2 APROBADA (reviewer 0.88, test-reviewer 0.95) · cobertura global 99 % (con `tools`; `src` 100 %) · tiempos en el reporte. Incluye menores de E1 corregidos (cobertura de `tools`, archivos ocultos). Menores anotados: prueba del compilado débil hasta que haya utilidades de color; en oscuro las alertas deben usar la variante `soft` para verse como hoy; docstring de `is_tracked_candidate` sin `Args`/`Returns`.
- Tanda 3 (E3): base `3091670` · E3 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.79 % · tiempos en el reporte. `.c-inline-form` se adelantó de E4 a E3 (lo necesita el botón de tema). El CSS propio usa `var(--c-*)` (con `@theme inline` no existen `--color-*` en ejecución): se reemplazó en el plan `var(--color-…)` por `var(--c-…)`. Menores: pruebas con varias aserciones en un cuerpo; `test_compiled_headings_shrink_from_h1_to_h3` depende del orden del compilado.
- Tanda 4 (E4, E5): base `efac5b7` · E4 APROBADA (reviewer 0.86, test-reviewer 0.93) · E5 APROBADA (reviewer 0.88, test-reviewer 0.95) · cobertura global 99.79 % · tiempos en el reporte. Menores: regex `\bwhite\b` de `test_tokens_css.py` confunde `white-space` (corregir la regex); regla de entradas ocultas repetida en segmented/chips y `c-tabs__radio` (R-10); AGENTS.md ambiguo sobre `c-badge` por defecto (sólido) vs `c-badge--primary` (soft); `button_group` debe dejar `secondary outline` al migrar `record_form.html` (E8); aserciones de tokens por subcadena.
- Tanda 5 (E6): base `3bd6230` · E6 APROBADA (reviewer 0.88, test-reviewer 0.95) tras dos ajustes pedidos por el usuario en la revisión visual (Personas y Jira en tarjetas `c-card` dentro de `c-card-stack`; más espacio: `gap`/`margin-top` 1.5rem, `padding` 1.25→1.5rem, `h2` con `margin-bottom` 1rem) · cobertura global 99.79 % · el usuario confirmó la revisión visual · tiempos en el reporte. Decisiones del usuario: paleta "Piedra y ámbar" (propuesta B del artifact de estilos) y tabla de datos con hover, filas alternas y botones con estilo; se agregan al plan antes de Registros. Menores: `layout.html` hereda `container` de Pico desde `base.html` (se resuelve en E11).
- Replanificación tras la tanda 5: se inserta la etapa 7 "Paleta Piedra y ámbar y tabla de datos" (tanda 6). Las etapas 7 a 12 pasan a ser 8 a 13 y las tandas 6 a 11, 7 a 12. En las líneas anteriores de esta bitácora, "E8" y "E11" se refieren a la numeración vieja: hoy son E9 (formulario de registro) y E12 (layout definitivo).
- Tanda 6 (E7): base `b64b64e` · E7 APROBADA (reviewer 0.90, test-reviewer 0.92) · cobertura global 99.79 % · el usuario confirmó la revisión visual · tiempos en el reporte. Decisiones: ❓4 `c-btn--secondary` con borde en todo el sitio; ❓5 "datatable" = solo aspecto visual. Menores: `opacity: 1` del hover secundario sin comentario; en claro `table-stripe` = `background` (se distingue sobre `surface`).
- Tanda 7 (E8): base `1071c8a` · E8 APROBADA (reviewer 0.88, test-reviewer 0.93) tras un ajuste pedido por el usuario (botones de Acción: `c-btn--success-soft`/`c-btn--danger-soft`, `min-width` común 7rem, columna centrada con `c-cell-center`; `tables.table` acepta encabezado mapa `{"text","class"}` y une `class` de `attrs`) · cobertura global 99.79 % · el usuario confirmó la revisión visual · tiempos en el reporte. Menores: AGENTS.md dice que `forms.button` no lo usa ninguna pantalla (falso) y "toda tabla usa la macro" (faltan Estadísticas e Incidencias); líneas largas en AGENTS.md; renombrar `test_row_buttons_are_small_secondary_buttons_with_the_action_text`; rojo por `TypeError` indirecto en la prueba de encabezado mapa.
- Tanda 8 (E9): base `0d44a91` · E9 APROBADA (reviewer 0.88, test-reviewer 0.96) tras dos ajustes del usuario (chips con nombre corto y desambiguación, `short_person_name` movido a `web/names.py`; chips compactos con `columns="auto"`) · cobertura global 99.79 % · el usuario confirmó la revisión visual · tiempos en el reporte. Menores pendientes: formulario de Eliminar repetido en listado y edición (R-10 trivial); aviso "No se encontró el registro" sale como `success` (propuesto `warning`, sin decisión del usuario).
- PR abierto a pedido del usuario tras la tanda 8. Pendientes: etapas 10 a 13 (Estadísticas, Incidencias, layout definitivo sin Pico, borrar Pico).
