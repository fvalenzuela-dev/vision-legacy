# menu-pildoras — Menú superior con íconos, logo y píldora activa

**Rama sugerida:** `feature/menu-pildoras` (ya creada desde `main` y activa)
**Fecha:** 2026-11-22
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?

El menú superior se ve pobre. Lo rehacemos con el estilo que eligió el usuario: el título lleva un pequeño logo de radar, cada enlace lleva un ícono antes del texto y el enlace activo se marca con una píldora de fondo ámbar suave. El título y el botón de tema quedan en una fila superior; los enlaces, en una segunda fila separada por una línea. Se ve igual (o casi igual) en las pantallas de Tailwind y en las que siguen con Pico (Incidencias y Estadísticas).

```
│ ◉ Radar Equipo                                       [☀] │
│ ──────────────────────────────────────────────────────── │  ← separación
│  ☰ Registros  (✎ Registrar)  ⚠ Incidencias  ▥ Estad.  ⚙ Conf. │
│               ╰─ activo: píldora ámbar ─╯                 │
```

Interpretación de "agrega una separación en medio": dos filas (título + tema arriba, enlaces abajo) con una línea divisoria entre ambas. El orquestador se la informa al usuario.

## Lo que sabemos hoy

- `src/radar_equipo/web/navigation.py:20-35`: `NavItem(path, label)` y `MENU_ITEMS` (Registros, Registrar, Incidencias Jira, Estadísticas, Configuración); `install` expone `menu_items` y `current_menu_path` a los dos entornos Jinja. Textos en `ui_messages.py` (`APP_TITLE`, `MENU_*`).
- `src/radar_equipo/web/templates/base.html:16-41` dibuja la franja para los dos mundos: `<header class="c-app-header"><nav class="container c-container">` con tres `ul` en este orden: título (`<strong>`), enlaces (`aria-current="page"` en el activo) y formulario del tema (SVG inline con `data-icon` `system`/`light`/`dark`). `layout.html` solo cambia el bloque `styles`, así que **el HTML del menú ya vive en un solo lugar**.
- `src/radar_equipo/web/styles/app.css:97-185` (Tailwind): `.c-app-header`, columna en móvil y grilla `1fr auto 1fr` desde `sm` (36rem); enlaces por `nav ul:nth-of-type(2) a` con `selected` en `:hover`, y el activo con `selected` + barra inferior `inset 0 -2px 0 var(--c-primary)` + anillo `--c-focus` en `:focus-visible`. La capa `base` ya fija `:focus-visible { outline: 2px solid var(--c-focus); outline-offset: 2px }` (`app.css:83-86`).
- `src/radar_equipo/web/static/components.css:6-32` (Pico): las mismas reglas con `--c-selected-background`, `--c-selected-color`, `--pico-primary` y `--pico-primary-focus`, más un `@media (max-width: 576px)` que apila la franja.
- Paleta Tailwind (`styles/app.css:805+`): `--c-primary-soft` = `#fef3c7`/`#3a2a12` y `--c-primary-soft-foreground` = `#92400e`/`#fcd9a0` (claro/oscuro); el par ya está en `CONTRAST_PAIRS` de `tests/web/test_tokens_css.py:117-131`. Paleta Pico (`components.css:386+`): **no** tiene `primary-soft`; su `--c-selected-background` es `#fdf3e7` (un tono distinto del ámbar de Tailwind).
- `src/radar_equipo/web/templates/components/icons.html`: `icon(name)` con conjunto cerrado `pencil`, `trash`, `download`; SVG decorativo `1em`, `currentColor`, `aria-hidden`, con al menos un `<path>`. Está en `COLOR_CHECKED_TEMPLATES` (`tests/web/test_template_classes.py:23`). Documentado en `AGENTS.md:128-135`.
- Pruebas que dependen del menú actual (hay que ajustarlas en los commits 🔴, nunca en los 🟢):
  - `tests/web/test_layout_web.py:31` (`MENU_LINKS` con `ul:nth-of-type(2)`), `:146-260` (`NavParser`; `test_menu_shows_title_without_link_and_five_links_in_order` exige 3 `ul` en orden título, enlaces, tema), `:430-470` (franja y contenedores).
  - `tests/web/test_theme_web.py:287-372`: `LINKS`, `NAV`, grilla `1fr auto 1fr`, `nth-of-type(3)`, padding/margen negativo, barra inferior, anillo de foco. `THEME_ICONS` (`:17`, `:196`) filtra por `data-icon`, así que los íconos nuevos no la afectan.
  - `tests/web/test_palette_css.py:40-85` (`KEY_VARIABLES`, `APPROVED_VALUES`, `CONTRAST_PAIRS` de Pico) y `:246-255` (regla `.c-app-header`).
  - `tests/web/test_records_cards_web.py:185-189`: `test_listing_without_records_has_no_action_icons` busca `pencil` en **toda** la página; con el lápiz de "Registrar" en el menú fallaría.
  - `tests/unit/test_navigation.py:27-31` construye `NavItem(path, label)`.
  - `tests/web/test_components_web.py:576-625`: `ICON_NAMES` y pruebas de `icon`.
- `tools/build_css.py` hashea todas las plantillas: tocar `icons.html` o `base.html` obliga a recompilar y commitear `static/app.css` aunque el CSS no cambie (`tests/unit/test_build_css.py`).
- Lenguaje: Python (skill `lang-python`). Pruebas con `pytest`; las de CSS leen el compilado con `tests/css_rules.py` (Tailwind) o `components.css` como texto (Pico).

### Decisiones de diseño que fija este plan

1. **Ícono por entrada: campo `icon` en `NavItem`.** `NavItem(path, label, icon)` con `icon: str` obligatorio, un nombre del conjunto cerrado de `icons.html`. Los nombres viven como constantes de módulo en `navigation.py` (`R-05`/`R-07`), junto con `APP_ICON` para el logo, que `install` expone como global `app_icon`. Por qué: el menú ya es dato en Python; así la plantilla no decide qué ícono va con qué ruta y una prueba cruza cada nombre con la macro.
2. **Íconos nuevos:** `list` (Registros), `pencil` (Registrar, ya existe), `alert` (Incidencias, triángulo de alerta), `chart` (Estadísticas, barras), `gear` (Configuración) y `radar` (logo: círculos concéntricos y un barrido). Todos con al menos un `<path>`, mismo formato que los actuales. La macro pasa de una cadena de `or` a un `set` con la tupla de nombres y una rama por ícono.
3. **HTML compartido sin duplicar:** el menú sigue en `base.html`, que ya usan los dos mundos. Solo el CSS se escribe dos veces (`styles/app.css` con tokens `--c-*` de Tailwind y `components.css` con variables de Pico y tokens `--c-*` de su Palette); es la convivencia que ya fija `AGENTS.md`. No se crea un parcial nuevo.
4. **Estructura en dos filas, orden del DOM = orden visual:** `nav` con tres `ul` con clase: `c-app-brand` (logo + título), `c-app-tools` (botón de tema) y `c-app-menu` (enlaces). El orden del DOM pasa a ser marca → tema → enlaces, para que el foco con Tab siga el orden visual (WCAG 2.4.3). El `nav` es una grilla `1fr auto` en todos los anchos; `c-app-menu` ocupa `grid-column: 1 / -1` y lleva `border-top: 1px solid` (`--c-border` en Tailwind, `--c-header-border` en Pico). La línea va al ancho del contenedor, no de la ventana. Los selectores `nth-of-type` desaparecen: se usan las clases.
5. **Móvil (bajo 36rem):** el mismo diseño de dos filas; la fila de enlaces es `flex` con `flex-wrap: wrap` y cada enlace `white-space: nowrap` (ícono y texto nunca se separan). Se envuelve en vez de desplazarse: con 5 enlaces cortos caben en 2 líneas y no se esconde ninguno. Sin desplazamiento horizontal de la página. Se elimina el `@media (max-width: 576px)` de Pico y el `@media sm` de la grilla de Tailwind.
6. **Píldora activa:** fondo `primary-soft` y texto `primary-soft-foreground`, `border-radius: 9999px`, `font-weight: 600`, sin barra inferior. En Pico se agregan a su Palette `--c-primary-soft` y `--c-primary-soft-foreground` con **los mismos valores** que en Tailwind, para que se vea igual; su par AA se suma a `CONTRAST_PAIRS` de `test_palette_css.py` (en Tailwind ya está). Por qué no `selected`: en Tailwind tiene el mismo valor, pero en Pico `#fdf3e7` es otro tono; `primary-soft` es además el nombre de "ámbar suave".
7. **Enlaces no activos:** texto `text` (Tailwind) / `--pico-color` (Pico), píldora también en `:hover` con fondo `surface` / `--pico-background-color` (contrasta con la franja `surface-alt` / `--c-header-background` en claro y oscuro). Pares ya probados AA: `text`/`surface`, `text`/`surface-alt`, `--pico-color`/`--pico-background-color`, `--pico-color`/`--c-header-background`. El activo conserva su fondo en `:hover` (su regla va después).
8. **Foco visible:** en Tailwind, los enlaces del menú no declaran `outline` ni `box-shadow` y usan el `:focus-visible` global (`outline 2px var(--c-focus)`, que sigue el redondeo). En Pico, `.c-app-menu a:focus-visible` declara `box-shadow: 0 0 0 var(--pico-outline-width) var(--pico-primary-focus)` (el equivalente de `--c-focus` en ese mundo, como hoy).
9. **Logo:** `<strong class="c-app-title">` con `icons.icon(app_icon)` antes de `APP_TITLE`, `inline-flex` con `gap`; el SVG en color `primary` (`--c-primary` / `--pico-primary`) y `1.25em`. Sigue sin enlace.
10. **Recompilar** `static/app.css` con `uv run python tools/build_css.py` en toda etapa que toque una plantilla o `styles/app.css` (etapas 1, 3, 4 y 5).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por tope de tamaño: sumada a la tanda 2 serían 11 archivos (tope 8); es la base de íconos que usan las demás. |
| 2 | 2, 3 | El campo `icon` y su uso en `base.html` se revisan juntos; el diseño está fijado en las decisiones 1 y 9. 8 archivos, ~170 líneas. |
| 3 | 4 | Va sola: necesita prueba manual (dos filas en Pico y Tailwind, escritorio y móvil) y reordena el HTML de la etapa 3. |
| 4 | 5 | Va sola: necesita prueba manual (aspecto de la píldora en claro y oscuro) y cambia las reglas que retarguetea la etapa 4. |

## Etapas

### Etapa 1 — Íconos nuevos en la macro
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos a `icon(name)` los íconos `list`, `alert`, `chart`, `gear` y `radar` (decisión 2). La macro pasa a comparar contra una tupla de nombres. Todavía nadie los usa.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/icons.html` — cinco ramas nuevas; tupla de nombres; comentario Jinja con el conjunto actualizado.
- `src/radar_equipo/web/static/app.css` — recompilado (solo cambia el sello).
- `tests/web/test_components_web.py` — `ICON_NAMES` con los 8 nombres; nombres desconocidos nuevos.
- `AGENTS.md` — sección "Interfaz", viñeta de `icons.html`.

**Documentación (R-09):**
- `AGENTS.md`, "Interfaz", viñeta de `components/icons.html`: el conjunto cerrado pasa a `pencil`, `trash`, `download`, `list`, `alert`, `chart`, `gear` y `radar`; "para sumar un ícono se agrega su nombre a la tupla y una rama".
- `README.md`: sin cambios de documentación — no hay cambio visible todavía.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (render de la macro con el entorno Jinja real).
- Crítica: no.
- Casos de prueba (se escriben primero, en el commit 🔴):
  - `icon("list")`, `icon("alert")`, `icon("chart")`, `icon("gear")`, `icon("radar")` → un solo `<svg>` con `data-icon` igual al nombre, `class="c-icon"`, `aria-hidden="true"`, `focusable="false"`, `viewBox="0 0 24 24"`, `1em`, `fill="none"`, `stroke="currentColor"` y al menos un `<path>` (se amplía el parametrizado existente `test_icon_draws_a_decorative_stroke_svg`).
  - Los 8 íconos dibujan trazos distintos entre sí (`test_icons_differ_from_each_other` con la lista nueva).
  - `icon("List")`, `icon("radar ")`, `icon("settings")` → nada (se suman a `UNKNOWN_ICON_NAMES`; pasan desde el rojo, son caracterización del conjunto cerrado y se justifican así).
  - `icons.html` sigue sin colores fijos y todos sus `stroke` son `currentColor` (prueba existente, sin cambios).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (la etapa no cambia Python; aplica a la suite).

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_components_web.py tests/web/test_template_classes.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py` y `git status` muestra `static/app.css` modificado solo en el sello.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `icon(name)` dibuja un SVG decorativo para cada uno de los 8 nombres y nada para cualquier otro.
- Los cinco SVG nuevos siguen el formato de los existentes (atributos de la decisión 2, al menos un `<path>`, sin colores fijos, sin `|safe`).
- Los commits muestran 🔴 (solo `tests/`) antes de 🟢.
- `static/app.css` recompilado y `tests/unit/test_build_css.py` en verde.
- Documentación al día: `AGENTS.md` ("Interfaz", viñeta de `icons.html`) lista el conjunto nuevo.

### Etapa 2 — Cada entrada del menú declara su ícono
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** agregamos `icon: str` (obligatorio) a `NavItem`, las constantes de nombre en `navigation.py` y `APP_ICON = "radar"`, que `install` publica como `app_icon`. La plantilla todavía no los usa.

**Archivos que se tocan:**
- `src/radar_equipo/web/navigation.py` — campo `icon`, constantes (`RECORDS_ICON`, `RECORD_FORM_ICON`, `INCIDENTS_ICON`, `STATS_ICON`, `SETTINGS_ICON`, `APP_ICON`), `MENU_ITEMS` con su ícono, global `app_icon` en `install`; docstrings.
- `tests/unit/test_navigation.py` — pruebas nuevas y ajuste de `NavItem(...)` en `test_current_menu_path_uses_given_items`.
- `AGENTS.md` — "Interfaz", viñeta del menú.

**Documentación (R-09):**
- `AGENTS.md`, "Interfaz", viñeta "El menú se define en `MENU_ITEMS`…": cada `NavItem` lleva `icon` (nombre del conjunto de `icons.html`) y el logo sale de `APP_ICON` (global `app_icon`).
- `README.md`: sin cambios de documentación — no hay cambio visible en esta etapa.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero, en el commit 🔴):
  - Los íconos de `MENU_ITEMS` en orden son `list`, `pencil`, `alert`, `chart`, `gear`.
  - `navigation.APP_ICON == "radar"`.
  - Para cada ícono de `MENU_ITEMS` y para `APP_ICON`, `icons.icon(nombre)` renderizado con `routes_settings.templates.env` dibuja exactamente un `<svg>` con ese `data-icon` (cruza el dato con la macro; un nombre mal escrito fallaría).
  - Después de `install(env)` en un `Environment()` nuevo, `env.globals["app_icon"] == "radar"` y `menu_items`/`current_menu_path` siguen publicados.
  - `NavItem(path="/a", label="A")` sin `icon` lanza `TypeError` (borde: el campo es obligatorio).
  - Ajuste en el mismo 🔴: `test_current_menu_path_uses_given_items` construye `NavItem` con `icon`; falla en rojo por `unexpected keyword argument 'icon'` (razón válida de `T-12`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_navigation.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `NavItem` tiene `icon: str` sin valor por defecto y `MENU_ITEMS` asigna `list`, `pencil`, `alert`, `chart`, `gear` en ese orden.
- Los nombres son constantes de módulo (nada de literales sueltos en `MENU_ITEMS`), con docstrings y tipos (`mypy --strict` en verde).
- Una prueba cruza cada nombre con la macro real de `icons.html`.
- Las rutas, textos y la regla de `current_menu_path` no cambian.
- Documentación al día: `AGENTS.md` ("Interfaz", viñeta del menú) menciona `icon` y `APP_ICON`.

### Etapa 3 — Íconos y logo dibujados en el menú
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** `base.html` importa `components/icons.html` y dibuja `icons.icon(item.icon)` antes del texto de cada enlace y `icons.icon(app_icon)` antes del título. No cambia el orden ni las clases ni el CSS: el ícono y el texto quedan separados por un espacio en el flujo del enlace (`inline-block`), así que se ve bien desde ya. El enlace conserva su texto como nombre accesible.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/base.html` — import de `icons`; ícono en cada enlace y logo en el título.
- `src/radar_equipo/web/static/app.css` — recompilado (sello).
- `tests/web/test_layout_web.py` — pruebas de íconos en el menú.
- `tests/web/test_records_cards_web.py` — `test_listing_without_records_has_no_action_icons` mira solo dentro de `<main>`.
- `tests/web/test_template_classes.py` — `base.html` entra en `COLOR_CHECKED_TEMPLATES`.
- `AGENTS.md` — "Interfaz", viñeta del menú.

**Documentación (R-09):**
- `AGENTS.md`, "Interfaz", viñeta del menú: cada enlace dibuja su ícono antes del texto y el título lleva el logo (`app_icon`); `base.html` importa `icons` y está en `COLOR_CHECKED_TEMPLATES`.
- `README.md`: sin cambios de documentación — las entradas, rutas y el botón de tema no cambian; el ícono es decorativo.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (páginas completas con `TestClient`, parametrizadas por `PAGES`: cubre Tailwind y Pico).
- Crítica: no.
- Casos de prueba (se escriben primero, en el commit 🔴):
  - En cada página de `PAGES`, cada enlace del menú empieza con `<svg … data-icon="<icon del item>" … aria-hidden="true">` seguido del texto del item (regex al estilo de `EDIT_WITH_PENCIL`).
  - El título dentro del `nav` contiene `<svg data-icon="radar" aria-hidden="true">` antes de "Radar Equipo" y sigue sin enlace.
  - El texto de cada enlace (sin el SVG) sigue siendo exactamente `Registros`, `Registrar`, `Incidencias Jira`, `Estadísticas`, `Configuración` (prueba existente de `NavParser`, sin cambios: protege el nombre accesible).
  - El parcial HTMX de `/records` no trae menú ni íconos de menú (borde: un parcial no hereda `base.html`).
  - Ajuste en el mismo 🔴: `test_listing_without_records_has_no_action_icons` busca `pencil`/`trash` solo dentro de `<main>`. Pasa en rojo porque solo acota el alcance, no cambia comportamiento; se justifica como ajuste de caracterización (sin él, la prueba fallaría en el 🟢 por el lápiz de "Registrar").
  - `base.html` en `COLOR_CHECKED_TEMPLATES`: sin colores crudos, sin clases de Pico de la lista negra y sin `style=` (caracterización, pasa desde el rojo; se justifica).
  - La prueba de `THEME_ICONS` sigue viendo exactamente un ícono de tema (sin cambios).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_layout_web.py tests/web/test_records_cards_web.py tests/web/test_template_classes.py tests/web/test_theme_web.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py`; suite completa con cobertura.
- Abrir `/records` y `/stats` con `uv run radar-equipo`: cada enlace muestra su ícono y el título, el radar.

**Lista para aprobar cuando:**
- Las cinco entradas muestran su ícono antes del texto en las páginas de Tailwind y en las de Pico, y el título muestra el logo.
- Los íconos son `aria-hidden` y el texto de cada enlace no cambia.
- `test_listing_without_records_has_no_action_icons` mira solo `<main>` y sigue protegiendo el listado vacío.
- `static/app.css` recompilado; `test_build_css.py` en verde.
- Documentación al día: `AGENTS.md` ("Interfaz", menú) describe íconos y logo.

### Etapa 4 — Dos filas con separación
**Estado:** ✅ Aprobada
**Tanda:** 3
**Depende de:** etapa 3 (reordena su HTML).

**Qué vamos a hacer:** reordenamos los `ul` del `nav` a marca → tema → enlaces, con las clases `c-app-brand`, `c-app-tools` y `c-app-menu` (decisión 4), y cambiamos el CSS en los dos archivos: grilla `1fr auto` en todos los anchos, enlaces en una segunda fila a todo el ancho con línea divisoria arriba, `flex-wrap` para móvil (decisión 5). Los selectores `nth-of-type` se reemplazan por las clases. El resaltado del activo **se conserva como está hoy** (selected + barra), solo con el selector nuevo; la píldora llega en la etapa 5. Se quita el margen negativo de los enlaces (servía para alinear con el título en la grilla de una fila).

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/base.html` — orden y clases de los `ul`.
- `src/radar_equipo/web/styles/app.css` — reglas de `.c-app-header > nav`, `.c-app-brand`, `.c-app-tools`, `.c-app-menu`, `.c-app-menu a`; se borra el `@media sm` de la franja.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `src/radar_equipo/web/static/components.css` — las mismas reglas con variables de Pico; `margin: 0` en los `ul` del `nav` (Pico les pone márgenes), se borra el `@media (max-width: 576px)` de la franja.
- `tests/web/test_layout_web.py` — `MENU_LINKS`, `NavParser` por clase, orden nuevo.
- `tests/web/test_theme_web.py` — `LINKS`/`NAV`/`CURRENT` con clases; grilla nueva; fuera las pruebas de `1fr auto 1fr`, `nth-of-type(3)` y margen negativo.
- `tests/web/test_palette_css.py` — reglas de la franja en `components.css`.
- `AGENTS.md` — "Interfaz", viñetas de la franja y del `nav`.

**Documentación (R-09):**
- `AGENTS.md`, "Interfaz": se reescriben las viñetas "La franja del menú…" y "El `nav` de la franja es una grilla `1fr auto 1fr`…": tres `ul` con clase (`c-app-brand`, `c-app-tools`, `c-app-menu`) en orden de foco, grilla `1fr auto`, fila de enlaces con `border-top` (`--c-border` / `--c-header-border`), `flex-wrap` en móvil, sin `nth-of-type`.
- `README.md`: sin cambios de documentación — el botón de tema sigue en el extremo derecho (lo que dice `README.md:75`) y las entradas no cambian.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML de las páginas) y pruebas de CSS (compilado de Tailwind y texto de `components.css`).
- Crítica: no.
- Casos de prueba (se escriben primero, en el commit 🔴; los ajustes a pruebas existentes van en este mismo commit):
  - HTML, en cada página de `PAGES`: el `nav` de la franja tiene exactamente tres `ul`, con clases `c-app-brand`, `c-app-tools` y `c-app-menu` en ese orden; el formulario de tema está en `c-app-tools`; los cinco enlaces están en `c-app-menu` y en ningún otro `ul`.
  - `test_menu_shows_title_without_link_and_five_links_in_order` se reescribe por clase: marca con "Radar Equipo" sin enlace, menú con los cinco enlaces en orden.
  - Tailwind (compilado), fuera de toda media query: `.c-app-header>nav` con `display:grid`, `grid-template-columns:1fr auto`, `align-items:center`; `.c-app-tools` con `justify-self:end`; `.c-app-menu` con `grid-column:1/-1` (o `1 / -1` normalizado), `display:flex`, `flex-wrap:wrap`, `border-top` con `var(--c-border)`; `.c-app-menu a` con `display:inline-flex`, `align-items:center`, `gap` y `white-space:nowrap`.
  - Tailwind: el compilado no contiene `1fr auto 1fr` ni ningún selector `.c-app-header` con `nth-of-type`; ninguna media query tiene reglas de `.c-app-header`.
  - Tailwind: el activo `.c-app-menu a[aria-current=page]` conserva `var(--c-selected)`, `var(--c-selected-foreground)`, `font-weight:600` y la barra (pruebas existentes con selector nuevo).
  - Tailwind: `.c-app-menu a` no declara `margin` negativo (borra `test_menu_link_margin_cancels_its_padding_to_align_with_the_title`; se justifica en el reporte).
  - Pico (`components.css`): las mismas reglas de grilla, segunda fila y `flex-wrap`; `border-top: 1px solid var(--c-header-border)` en `.c-app-menu`; los `ul` del `nav` de la franja con `margin: 0`; no hay `nth-of-type` en reglas de la franja ni `@media (max-width: 576px)` con `.c-app-header`; sin hex en esas reglas.
  - La regla `.c-app-header` de Pico no cambia (prueba existente en `test_palette_css.py:246`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_layout_web.py tests/web/test_theme_web.py tests/web/test_palette_css.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py`; suite completa con cobertura; `ruff` y `mypy`.
- Prueba manual (`uv run radar-equipo`): `/records` (Tailwind) y `/stats` (Pico) a 1280 px y a 360 px, en claro y oscuro: fila 1 con logo + título a la izquierda y botón de tema a la derecha; línea divisoria; fila 2 con los enlaces, que se envuelven en móvil sin desplazamiento horizontal de la página. Tab recorre: botón de tema y luego los enlaces.

**Lista para aprobar cuando:**
- En las cinco páginas, el DOM del `nav` es marca → tema → enlaces con las tres clases.
- En los dos mundos, título y tema comparten la primera fila y los enlaces ocupan la segunda, separados por una línea de 1 px con token (sin hex).
- No queda ningún `nth-of-type` ni media query de la franja en `styles/app.css` ni en `components.css`.
- En 360 px los enlaces se envuelven y la página no se desplaza a lo ancho (prueba manual confirmada por el usuario o el revisor).
- El activo se sigue marcando como antes (selected + barra) en ambos mundos.
- `static/app.css` recompilado.
- Documentación al día: `AGENTS.md` ("Interfaz") describe la franja de dos filas y las clases.

### Etapa 5 — Píldora activa, hover y logo en ámbar
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapa 4 (cambia las reglas `.c-app-menu a` que ella crea).

**Qué vamos a hacer:** cambiamos el aspecto de los enlaces en los dos CSS (decisiones 6 a 9): píldora (`border-radius: 9999px`), texto neutro, hover con fondo `surface`, activo con `primary-soft`/`primary-soft-foreground` y peso 600, sin barra inferior; foco según la decisión 8; logo en `primary` a `1.25em` con `gap` en `.c-app-title`. En Pico agregamos `--c-primary-soft` y `--c-primary-soft-foreground` a la Palette en los cuatro contextos, con los valores de Tailwind.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/base.html` — clase `c-app-title` en el `<strong>` del título.
- `src/radar_equipo/web/styles/app.css` — reglas de `.c-app-menu a` (`:hover`, `[aria-current=page]`), `.c-app-title`; se borra la regla `[aria-current=page]:focus-visible` con `box-shadow`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `src/radar_equipo/web/static/components.css` — las mismas reglas con variables de Pico; tokens nuevos en Palette (cuatro contextos).
- `tests/web/test_theme_web.py` — pruebas de píldora, hover y foco (Tailwind).
- `tests/web/test_palette_css.py` — tokens nuevos de Pico, valores aprobados, par AA y reglas del menú (Pico).
- `AGENTS.md` — "Interfaz", viñeta de los enlaces y Palette de `components.css`.

**Documentación (R-09):**
- `AGENTS.md`, "Interfaz": la viñeta de los enlaces describe la píldora (`primary-soft` / `primary-soft-foreground`, `9999px`, 600), el hover en `surface` / `--pico-background-color`, el foco (global en Tailwind, `--pico-primary-focus` en Pico) y el logo en `primary`; la viñeta de la Palette de `components.css` suma `--c-primary-soft` y `--c-primary-soft-foreground`.
- `README.md`: sin cambios de documentación — cambia solo el aspecto; entradas, rutas y botón de tema siguen igual.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML) y pruebas de CSS; contraste AA.
- Crítica: no.
- Casos de prueba (se escriben primero, en el commit 🔴; las pruebas existentes de la barra y del anillo se reescriben en este mismo commit):
  - Tailwind `.c-app-menu a`: `border-radius:9999px` (o `calc(infinity*1px)` si Tailwind lo emite así; la prueba acepta el valor que use la fuente escrita a mano), `color:var(--c-text)`, padding en `rem`, sin `box-shadow` ni `outline`.
  - Tailwind `.c-app-menu a:hover`: `background-color:var(--c-surface)`, sin `font-weight`.
  - Tailwind `.c-app-menu a[aria-current=page]`: `background-color:var(--c-primary-soft)`, `color:var(--c-primary-soft-foreground)`, `font-weight:600`, sin `box-shadow` (ya no hay barra).
  - Tailwind: la regla del activo aparece después de la de `:hover` en el compilado (así conserva su fondo al pasar el mouse).
  - Tailwind: no hay regla `.c-app-menu a…:focus-visible`; la regla global `:focus-visible` sigue con `outline:2px solid var(--c-focus)` (el foco del menú sale de ahí).
  - Tailwind `.c-app-title`: `display:inline-flex`, `gap`; `.c-app-title svg` (o `.c-app-title .c-icon`) con `color:var(--c-primary)` y `1.25em`.
  - HTML, en cada página de `PAGES`: el `<strong>` del título lleva `c-app-title` y contiene el SVG `radar`.
  - Pico: `--c-primary-soft` y `--c-primary-soft-foreground` declaradas en los cuatro contextos (`KEY_VARIABLES`), con valores aprobados `#fef3c7`/`#3a2a12` y `#92400e`/`#fcd9a0` (`APPROVED_VALUES`), y el par (`--c-primary-soft-foreground`, `--c-primary-soft`) cumple AA en claro y oscuro (`CONTRAST_PAIRS`).
  - Pico: `.c-app-menu a` con `border-radius: 9999px` y `color: var(--pico-color)`; `:hover` con `var(--pico-background-color)`; activo con `var(--c-primary-soft)`, `var(--c-primary-soft-foreground)`, 600 y sin barra; `:focus-visible` con `0 0 0 var(--pico-outline-width) var(--pico-primary-focus)`; `.c-app-title svg` con `var(--pico-primary)`. Sin hex en ninguna de esas reglas.
  - Ninguna regla del menú en los dos archivos usa colores fijos (prueba existente `test_menu_link_rules_use_no_fixed_colors` con selector nuevo).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_theme_web.py tests/web/test_palette_css.py tests/web/test_tokens_css.py tests/web/test_layout_web.py tests/unit/test_build_css.py`
- `uv run python tools/build_css.py`; suite completa con cobertura; `ruff` y `mypy`.
- Prueba manual: en `/records` y `/stats`, claro y oscuro (botón de tema), el activo es una píldora ámbar suave igual en ambos mundos; el hover marca una píldora clara; con Tab el foco se ve alrededor de la píldora; el logo se ve ámbar.

**Lista para aprobar cuando:**
- El enlace activo es una píldora con `primary-soft`/`primary-soft-foreground` (mismos valores en Tailwind y Pico), peso 600 y sin barra inferior, en claro y oscuro.
- Los enlaces no activos usan texto neutro y muestran una píldora `surface` / `--pico-background-color` en `:hover`; el activo no cambia al pasar el mouse.
- El foco con teclado es visible en todos los enlaces (`--c-focus` en Tailwind, `--pico-primary-focus` en Pico).
- Todos los pares texto/fondo usados por el menú están en las pruebas AA y pasan.
- El logo del título se ve en `primary`, sin colores fijos fuera de la Palette.
- `static/app.css` recompilado.
- Revisión manual del aspecto aprobada (es lo que pidió el usuario).
- Documentación al día: `AGENTS.md` ("Interfaz") describe la píldora, el hover, el foco, el logo y los tokens nuevos de Pico.

## Riesgos y cosas a vigilar

- **Estilos de Pico sobre `nav`** (`nav ul:first-of-type`/`:last-of-type` con márgenes negativos, `nav li` con padding, `nav a` con margen y padding propios) → la etapa 4 fija `margin: 0` en los `ul` de la franja y el padding de los enlaces con las clases nuevas; la prueba manual en `/stats` lo confirma.
- **Selectores viejos en pruebas** (`ul:nth-of-type(2)` en `test_layout_web.py` y `test_theme_web.py`) → se cambian en el 🔴 de la etapa 4; un `grep nth-of-type` en `src/` y `tests/` al cerrar la etapa debe dar vacío para la franja.
- **Prueba del listado vacío** (`test_records_cards_web.py:185`) rompería por el lápiz del menú → se acota a `<main>` en el 🔴 de la etapa 3.
- **Sello de `static/app.css`**: cualquier cambio de plantilla sin recompilar rompe `test_build_css.py` → recompilar en las etapas 1, 3, 4 y 5 (decisión 10).
- **Diferencia visual entre mundos** (fuente, espaciado de Pico) → se usan las mismas medidas en `rem` en los dos CSS y los mismos valores de color para la píldora; se acepta una diferencia mínima de tipografía.
- **Foco con orden distinto al visual** si se dejara el tema al final del DOM → decisión 4 lo evita (orden marca → tema → enlaces).
- **Redondeo del foco**: `outline` sigue el `border-radius` en navegadores actuales; si un navegador antiguo lo dibuja cuadrado, el foco sigue visible (aceptable).
- **Tailwind puede reescribir `9999px`** al compilar → la prueba lee el valor tal como queda en el compilado; el `implementer` lo confirma en el 🔴 con el compilado actual de otra regla en píldora (`c-badge`).

## Fuera de alcance

- Migrar Incidencias y Estadísticas a Tailwind (siguen con Pico).
- Cambiar textos, rutas u orden de las entradas del menú, o el ciclo del botón de tema.
- Menú desplegable o "hamburguesa" en móvil, y menú fijo (`sticky`) al desplazarse.
- Cambiar los íconos del botón de tema (siguen inline en `base.html`) o moverlos a `icons.html`.
- Otros usos de los íconos nuevos fuera del menú.
- Borrar `base.html` o fusionarlo con `layout.html`.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Tanda 1 (E1) · base `5bb0e96` · E1: reviewer APROBADA (0.90), test-reviewer APROBADA (0.93) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_menu-pildoras.md`.
- Tanda 2 (E2, E3) · base `a640ccc` · E2: reviewer APROBADA (0.92), test-reviewer APROBADA (0.95) · E3: reviewer APROBADA (0.88), test-reviewer APROBADA (0.95) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_menu-pildoras.md`.
- Tanda 3 (E4) · base `4167831` · E4: reviewer APROBADA (0.90, tras 1 rechazo por especificidad CSS en Pico), test-reviewer APROBADA (0.95) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_menu-pildoras.md`.
- Tanda 4 (E5) · base `1633d02` · E5: reviewer APROBADA (0.92), test-reviewer APROBADA (0.96); antes, REVISIÓN MANUAL del aspecto: el usuario pidió los enlaces en la fila del título (revisión 1) y el reviewer rechazó una vez por `36rem` literal (R-07, revisión 2) · cobertura global 99.79 % · tiempos en `<dir>/vision-legacy/20261122_menu-pildoras.md`.
