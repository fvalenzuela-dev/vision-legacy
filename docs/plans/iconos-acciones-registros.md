# iconos-acciones-registros — Íconos de lápiz y papelera en las acciones de Registros

**Rama sugerida:** `feature/records-cards` (ya existe, con el PR #8 abierto; el plan se implementa en ella)
**Fecha:** 2026-11-21
**Estado:** ✅ Terminado

## ¿Qué queremos lograr?

En el listado de Registros (`/records`), los botones de cada fila llevan un ícono antes del texto: un lápiz en **Editar** y una papelera en **Eliminar**. Se reconocen de un vistazo y el texto se mantiene, así que nada cambia para lectores de pantalla. De paso dejamos una macro de íconos reutilizable, para no copiar SVG a mano en cada plantilla.

## Lo que sabemos hoy

- `src/radar_equipo/web/templates/records_table.html:17` dibuja Editar como enlace a mano: `<a class="c-btn c-btn--info-soft c-btn--sm" href=…>{{ ui.EDIT_LINK }}</a>`.
- `records_table.html:18-21` dibuja Eliminar con `forms.button(ui.DELETE_BUTTON, variant="danger-soft", size="sm")` dentro de un formulario con `confirm`.
- `components/forms.html:85-89`: `button(text, variant="primary", type="submit", size=none, attrs={})` dibuja `<button …>{{ text }}</button>`; el texto se escapa y no se usa `|safe`.
- `.c-btn` (`web/styles/app.css:186-201`) ya es `inline-flex` con `align-items: center` y `gap: 0.4rem`: un SVG antes del texto queda alineado y separado sin CSS nuevo.
- Único precedente de íconos: los SVG inline del botón de tema en `base.html:32` (`viewBox="0 0 24 24"`, `fill="none" stroke="currentColor" stroke-width="2"`, `stroke-linecap/linejoin="round"`, `aria-hidden="true" focusable="false"`, `data-icon`). No hay archivo de íconos compartido.
- `tests/web/test_components_web.py:31-34` renderiza macros con el entorno Jinja real (`render`); las pruebas de `forms.button` están en `:519-551`. `tests/web/test_records_cards_web.py` ya prueba los botones Editar y Exportar del listado.
- `tests/web/test_template_classes.py:16-23`: `MIGRATED_TEMPLATES` y `COLOR_CHECKED_TEMPLATES` (hoy incluye `components/forms.html`) prohíben colores crudos y clases de Pico.
- `tools/build_css.py` hashea **todas** las plantillas en el sello de `static/app.css`: crear `components/icons.html` o tocar `records_table.html` obliga a recompilar y commitear `static/app.css`, aunque el CSS no cambie (`tests/unit/test_build_css.py` lo vigila).
- `README.md:80-82` describe Editar y Eliminar por su texto; el texto no cambia.
- Lenguaje: Python (skill `lang-python`); las pruebas son de plantilla con `pytest`.

### Decisiones de diseño que fija este plan

1. **Los íconos viven en un archivo nuevo, `components/icons.html`,** con una macro `icon(name)`. Por qué no en `forms.html`: un ícono no es un control de formulario y el enlace Editar, que no es formulario, también lo usa. `forms.html` lo importa para `button`.
2. **Conjunto cerrado:** solo `pencil` y `trash`. Los trazos viven en un mapa `{nombre: contenido}` al inicio de la macro; un nombre fuera del mapa (`""`, `"Pencil"`, `"<script>"`, `none`) no dibuja nada. El nombre sale del código, nunca del usuario.
3. **Forma del SVG:** igual al precedente de `base.html`: `viewBox="0 0 24 24"`, `fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"`, `aria-hidden="true" focusable="false"`, `data-icon="<nombre>"`, más `class="c-icon"` para poder seleccionarlo. Sin colores fijos: toma el color del texto del botón (también en `:hover`, donde el `soft` pasa a sólido).
4. **Tamaño con `width="1em" height="1em"`** en el propio SVG: acompaña la letra del botón (`c-btn--sm` incluido) y respeta la letra del usuario. Así **no hace falta CSS nuevo**: el `gap` de `.c-btn` ya separa ícono y texto. `c-icon` queda como gancho sin reglas propias; la prueba de "clases de componentes existen en el compilado" solo mira `MIGRATED_TEMPLATES`, y `icons.html` no entra en esa lista (ver Riesgos).
5. **`forms.button` gana `icon=none`** como último parámetro con nombre (compatible hacia atrás): con un nombre, antepone `icons.icon(icon)` al texto; sin él, el HTML es idéntico al de hoy.
6. **Editar sigue siendo enlace** y llama a `icons.icon("pencil")` antes de `{{ ui.EDIT_LINK }}`. El texto visible se mantiene en ambos botones.
7. **Alcance:** solo el listado de Registros. El botón Eliminar del formulario de edición (`record_form.html:37`) no cambia (ver "Fuera de alcance").

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Una sola etapa: 8 archivos (incluye el `static/app.css` recompilado) y unas 120 líneas. |

## Etapas

### Etapa 1 — Macro de íconos y lápiz/papelera en Editar y Eliminar
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** creamos `components/icons.html` con la macro `icon(name)` (lápiz y papelera), agregamos `icon=none` a `forms.button` y usamos los dos íconos en la fila del listado de Registros. Recompilamos `static/app.css` para actualizar el sello.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/icons.html` — se crea: macro `icon(name)` con el mapa cerrado `pencil`/`trash` y un comentario Jinja que documenta el contrato (como el de `button`).
- `src/radar_equipo/web/templates/components/forms.html` — importa `components/icons.html`; `button` gana `icon=none` y antepone el ícono al texto; se actualiza su comentario.
- `src/radar_equipo/web/templates/records_table.html` — importa `icons`; Editar lleva `icons.icon("pencil")` y Eliminar pasa `icon="trash"` a `forms.button`.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py` (solo cambia el sello).
- `tests/web/test_components_web.py` — pruebas de `icons.icon` y del parámetro `icon` de `forms.button`.
- `tests/web/test_records_cards_web.py` — pruebas de los íconos en Editar y Eliminar del listado.
- `tests/web/test_template_classes.py` — agrega `components/icons.html` a `COLOR_CHECKED_TEMPLATES`.
- `AGENTS.md` — sección "Interfaz".

**Documentación (R-09):**
- `AGENTS.md`, sección "Interfaz": una viñeta nueva para `components/icons.html` (`icon(name)`, conjunto cerrado `pencil`/`trash`, nombre desconocido no dibuja nada, `currentColor`, `aria-hidden`, `1em`, sin CSS propio; para sumar un ícono se agrega al mapa) y, en la viñeta de `forms.button`, la firma con `icon=none` y que antepone el ícono al texto. Mencionar que Editar y Eliminar del listado de Registros llevan lápiz y papelera.
- `README.md`: sin cambios de documentación — los botones conservan su texto y su comportamiento; el ícono es solo visual.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (render de macros con el entorno Jinja real) y de página (`TestClient` sobre `/records`).
- Crítica: no (cambio visual, sin dinero, reglas de negocio ni autorización; sin mutación).
- Casos de prueba (se escriben primero):
  - `icons.icon("pencil")` → un único `<svg>` con `data-icon="pencil"`, `class="c-icon"`, `aria-hidden="true"`, `focusable="false"`, `viewBox="0 0 24 24"`, `width="1em"`, `height="1em"`, `fill="none"` y `stroke="currentColor"`, con al menos un `path`.
  - `icons.icon("trash")` → lo mismo con `data-icon="trash"`, y su contenido es distinto del de `pencil`.
  - `icons.icon(name)` con `name` en `""`, `"Pencil"`, `"unknown"`, `none` y `"<script>alert(1)</script>"` → salida vacía (parametrizada).
  - El texto de `components/icons.html` no tiene `#` hex, `rgb(` ni `hsl(` y todo trazo usa `currentColor`.
  - `forms.button("Eliminar", variant="danger-soft", size="sm", icon="trash")` → el `<button>` contiene primero el `<svg data-icon="trash">` y después el texto `Eliminar`; la clase sigue siendo `c-btn c-btn--danger-soft c-btn--sm`.
  - `forms.button("Guardar")` sin `icon` → exactamente `<button type="submit" class="c-btn c-btn--primary">Guardar</button>` (la prueba actual `test_button_defaults_to_a_primary_submit_button` lo cubre; no se toca).
  - `forms.button("Ir", icon="unknown")` → botón sin `<svg>`, texto intacto.
  - `forms.button(payload, icon="trash")` con `payload` = `<script>alert(1)</script>` → el texto sale escapado y el SVG se dibuja.
  - `GET /records` con un registro → el enlace Editar (`c-btn--info-soft`) contiene un `<svg data-icon="pencil" aria-hidden="true">` antes del texto "Editar"; el texto accesible sigue siendo "Editar".
  - `GET /records` con un registro → el botón Eliminar (`c-btn--danger-soft`) contiene un `<svg data-icon="trash" aria-hidden="true">` antes de "Eliminar", y su formulario conserva `onsubmit` con `confirm`.
  - `GET /records` con `HX-Request` (parcial) → los mismos dos íconos en la fila.
  - `GET /records` sin registros → ningún `svg` con `data-icon` `pencil` ni `trash` (no hay filas).
  - `test_migrated_templates_use_no_raw_colors_or_pico_classes["components/icons.html"]` pasa (entra por `COLOR_CHECKED_TEMPLATES`; es caracterización, se justifica en el reporte rojo si pasa desde el inicio).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (el cambio es de plantillas; la cobertura Python no debe bajar).

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y luego `git diff --stat src/radar_equipo/web/static/app.css` (solo cambia la primera línea, el sello).
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=2e5804b --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src` y `uv run mypy tools`.
- Manual (opcional): abrir `/records` con un registro y ver lápiz y papelera en tema claro y oscuro; al pasar el mouse el ícono cambia de color junto con el texto.

**Lista para aprobar cuando:**
- Existe `components/icons.html` con `icon(name)` que dibuja solo `pencil` y `trash`; cualquier otro nombre devuelve vacío.
- Cada SVG usa `currentColor`, `fill="none"`, `aria-hidden="true"`, `focusable="false"`, `width/height="1em"`, `data-icon` y `class="c-icon"`; el archivo no tiene colores fijos y está en `COLOR_CHECKED_TEMPLATES`.
- `forms.button` acepta `icon=none`; sin `icon` su HTML es idéntico al de antes (todas las pruebas previas de `button` pasan sin modificarse).
- En `/records` (página y parcial HTMX), Editar muestra el lápiz y Eliminar la papelera, ambos antes del texto, y los textos "Editar" y "Eliminar" siguen visibles; Eliminar conserva su `confirm`.
- No hay `|safe`, `style=` ni `<style>` nuevos, ni CSS nuevo en `styles/app.css`.
- `static/app.css` está recompilado y `tests/unit/test_build_css.py` pasa.
- Hay commits `test(iconos-acciones-registros-E1): 🔴 …` y luego `feat(iconos-acciones-registros-E1): 🟢 …`; la suite completa, ruff y mypy pasan.
- Documentación al día: `AGENTS.md` ("Interfaz") describe `components/icons.html`, la macro `icon(name)` y el parámetro `icon` de `forms.button`; `README.md` sin cambios de documentación — el texto y el comportamiento de los botones no cambian.

## Riesgos y cosas a vigilar

- **Sello del CSS:** olvidar recompilar rompe `test_build_css.py`. → El paso está en "Cómo lo comprobamos" y en los criterios.
- **Clase `c-icon` sin reglas:** si alguien agrega `icons.html` a `MIGRATED_TEMPLATES`, la prueba que exige que cada `c-*` exista en el compilado fallaría. → `icons.html` va solo en `COLOR_CHECKED_TEMPLATES`; `records_table.html` no escribe `c-icon` a mano (lo pone la macro), así que la prueba de clases de esa plantilla no la ve.
- **Ancho del botón:** el ícono suma ~1.3em; `min-width: 7rem` de las variantes `soft` sigue igualando Editar y Eliminar, que ahora pueden ensancharse un poco. → Revisión visual opcional; la columna Acción ya está centrada y `c-row-actions` no envuelve.
- **El SVG se encoge en un flex estrecho:** con `whitespace-nowrap` y `min-width` no debería pasar. Si pasa, se agrega `.c-icon { flex-shrink: 0 }` en `@layer components` en una etapa aparte.

## Fuera de alcance

- El botón Eliminar del formulario de edición (`record_form.html:37`) y los botones de Configuración (Activar/Desactivar, Sincronizar) y Exportar CSV: no llevan ícono en este trabajo; la macro queda lista para sumarlos después.
- Botones solo con ícono (sin texto).
- Íconos en las pantallas con Pico (`base.html`), incluido el botón de tema, que conserva sus SVG.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Tanda 1 (E1) · base `6943aeb` · E1: reviewer APROBADA (0.90), test-reviewer APROBADA (0.93) · cobertura global 99.79 % · tiempos y tokens en `<dir>/vision-legacy/20261121_iconos-acciones-registros.md`.
- Nota E1: `icons.html` usa ramas `if` por nombre en lugar del mapa `{nombre: contenido}` que sugería este plan, para no usar `|safe`; AGENTS.md lo documenta así.
