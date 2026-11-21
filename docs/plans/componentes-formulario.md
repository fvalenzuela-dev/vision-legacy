# componentes-formulario — Formulario Registrar rediseñado y librería de componentes para todo el sitio

**Rama sugerida:** `feature/componentes-formulario` (ya existe, creada desde `feature/quitar-issues-registros` en `e3c3f83`, PR #4 sin mergear)
**Fecha:** 2026-11-21
**Estado:** 🟡 En curso

## ¿Qué queremos lograr?

Que **Registrar** sea más rápido de llenar y ocupe menos pantalla. Tipo pasa a un control segmentado, Fecha y Duración van en una línea junto a los atajos, las personas se muestran como fichas en 4 columnas, Solicitante e Impacto van lado a lado y Guardar queda a la derecha. Ese estilo no se copia pantalla por pantalla: lo convertimos en una pequeña librería de macros Jinja y una hoja `components.css`, y migramos a ella los formularios de Registros, Estadísticas, Jira y Configuración. El comportamiento no cambia: HTMX, nombres de campos y rutas quedan iguales.

## Lo que sabemos hoy

- **Diseño aprobado:** mockup `Main.dc.html` (scratchpad de la sesión, carpeta `registrar-design/project/`). Es una referencia visual con estilos en línea y runtime propio; no se copia. Medidas que tomamos de él: etiquetas de 14 px semibold, controles de 40 px de alto, separación vertical de unos 18 px entre bloques, segmentado con borde común y el seleccionado en color primario, fichas de 40 px con borde que se resalta al marcarlas.
- **Registrar** (`src/radar_equipo/web/templates/record_form.html:8-57`) usa hoy radios sueltos en un `fieldset` (`:9-14`), Fecha en un `<p>` (`:16-18`), Duración con atajos `role="group" class="secondary"` y `onclick` en línea que escribe `duration_min` (`:20-30`), checkboxes sueltos (`:32-38`), Solicitante `<input>` sin `type` (`:40-44`), Impacto `<textarea rows="2">` (`:45-49`) y Descripción `<textarea rows="4" required>` (`:50-54`).
- **Impacto no tiene `maxlength` hoy**, como ningún campo del sitio. El límite (`IMPACT_MAX_LENGTH = 500`) se valida en el servidor (`src/radar_equipo/domain/records.py:38,80-81`). "Mismo `maxlength` y misma validación" significa entonces: sin `maxlength` en el HTML y la misma validación del servidor. Las macros aceptan `attrs`, así que agregarlo después es trivial (ver "Fuera de alcance").
- **Otras pantallas con controles:**
  - `records_list.html:7-30`: filtro `GET` con `hx-get`, `hx-target="#records-table"`, `hx-trigger="change"` y `hx-push-url="true"`; dos fechas y dos `select` dentro de `<div class="grid">`.
  - `records_table.html:27-30`: formulario de borrado con `style="display: inline"` y `onsubmit="return confirm(...)"`. Es el único estilo en línea del sitio.
  - `stats.html:7-31`: filtro `GET` con dos fechas, el `select` de persona con `hx-get`/`hx-trigger`/`hx-target="#member-detail"`/`hx-include="closest form"` (solo si hay `report`) y el `select` `jira_filter`.
  - `incidents.html:37-63`: filtro `GET` (`filter`, `from`, `to`) y el formulario Refrescar con tres campos ocultos.
  - `settings_people.html:2-13,37-44`: filtro con `<label for="status-filter">` y `<select name="status" id="status-filter">`, dos ocultos, `<noscript>` con Filtrar; y por fila un `POST` con `hx-post`, cuatro ocultos y el botón `secondary outline`.
  - `settings.html:13-15`: formulario de Sincronizar con un único botón.
- **Estilos propios:** el `<style>` de `base.html:10-18` (`.error`, `.notice`, `.inactive` y el menú en móvil). `AGENTS.md` ("Interfaz") dice que viven ahí.
- **Jinja:** hay dos entornos (`routes_settings.templates` y `routes_records.templates`). Starlette los crea con `autoescape=True`. Cada ruta pasa `ui` en el contexto (`routes_records.py:106`, etc.). Jinja es 3.1.6: el filtro `xmlattr` escapa los valores y rechaza claves con espacios, `/`, `>` o `=`.
- **Las pruebas afirman cadenas exactas del HTML.** Las macros tienen que producirlas tal cual:
  - `<input type="hidden" name="sort" value="account">` (`tests/web/test_people_grid_web.py:28`);
  - `<option value="all" selected>Todas</option>` (`:29-30`) y `<option value="week" selected>` (`test_stats_summary_web.py:167`);
  - `<select name="status"` (`test_people_grid_web.py:222`);
  - `value="emergency" checked` y `value="<id>" checked` (`test_record_form_web.py:196-198,403-404`; `test_records_list_web.py:376`).
- **Pruebas de forma que cambian con este trabajo** (se modifican en el commit rojo de su etapa; cuentan como nuevas, `T-12`):
  - `test_layout_web.py:307-341`: buscan los atajos por `data-minutes` y exigen la clase `secondary` en el `role="group"`;
  - `test_layout_web.py:371-390`: exige que el padre de cada `<label>` del filtro de Registros tenga la clase `grid`.
- Lenguaje: Python (skill `lang-python`). Comandos comunes a todas las etapas:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`
  - Revisión visual: `uv run radar-equipo` y abrir la pantalla en tema claro, en tema oscuro (preferencia del sistema) y a 375 px de ancho (herramientas de desarrollo del navegador).
- Diff-cover mide Python. Casi todo el diff es plantilla y CSS, así que la calidad la sostienen las pruebas de renderizado de cada etapa.

### Decisiones de diseño que fija este plan

Todas las etapas las respetan. Por eso las etapas que las aplican en archivos distintos no dependen entre sí para revisarse.

1. **Dónde viven.** Macros en `src/radar_equipo/web/templates/components/forms.html`. Cada plantilla las importa con `{% import "components/forms.html" as forms %}`. Las macros **no leen el contexto** (ni `ui` ni `request`): todo texto entra por parámetro y sale de `ui_messages.py` en la plantilla que llama. Así funcionan igual en los dos entornos Jinja.
2. **API de las macros** (parámetros en inglés; los atributos se emiten en el orden indicado, porque las pruebas afirman cadenas exactas):

   | Macro | Firma | HTML que produce |
   |---|---|---|
   | `field` | `field(label, name, value="", type="text", control="input", options=(), rows=3, id=none, width=none, required=false, placeholder=none, attrs={})` | `<label class="c-field[ c-field--<width>]"[ for="<id>"]><label> <control>…</label>`. El control va **dentro** de la etiqueta; si hay `id`, también lleva `for`. `control`: `"input"` → `<input type name[ id] value[ required][ placeholder]<attrs>>`; `"textarea"` → `<textarea name[ id] rows[ required][ placeholder]<attrs>>value</textarea>`; `"select"` → `<select name[ id][ required]<attrs>>` con `<option value="v"[ selected]>texto</option>` por cada par `(v, texto)` de `options`. Una opción queda `selected` si `v` y `value` coinciden como texto (`None` cuenta como `""`). `width`: `none`, `"narrow"` (duración, unos 6 rem) o `"date"` (unos 10 rem). |
   | `field_row` | `field_row(layout="auto")` con `{% call %}` | `<div class="c-row c-row--<layout>">{{ caller() }}</div>`. `layout`: `"auto"` (grilla que se reparte sola; filtros), `"split"` (2 columnas iguales) o `"inline"` (una línea, alineada abajo, que se envuelve). |
   | `segmented` | `segmented(legend, name, options, selected=none, required=false)` | `<fieldset class="c-segmented"><legend>…</legend><div class="c-segmented__options">` y, por cada `(v, texto)`, `<label class="c-segmented__option"><input type="radio" name value[ checked][ required]> texto</label>`. |
   | `chips` | `chips(legend, name, options, selected=(), columns=4, empty_text=none)` | `<fieldset class="c-chips c-chips--<columns>"><legend>…</legend>`. Si `options` está vacío y hay `empty_text`, un `<p>`. Por cada `(v, texto)`: `<label class="c-chip"><input type="checkbox" name value[ checked]> texto</label>`. `checked` si `v` (como texto) está en `selected` (cada elemento como texto). `columns`: 2, 3 o 4. |
   | `button_group` | `button_group(label, items, target)` | `<div role="group" class="c-button-group" aria-label="<label>">` y, por cada `(v, texto)`, `<button type="button" class="secondary outline" data-target="<target>" data-value="<v>" onclick="this.form.elements[this.dataset.target].value = this.dataset.value">texto</button>`. |
   | `hidden_fields` | `hidden_fields(fields)` | Por cada par `(name, value)`: `<input type="hidden" name="<name>" value="<value>">`. |
   | `actions` | `actions()` con `{% call %}` | `<div class="c-actions">{{ caller() }}</div>` (botones alineados a la derecha). |

   `attrs` es un `dict` que se emite con `|xmlattr`: así los `hx-*` y demás atributos extra pasan escapados, sin duplicar HTML. Ninguna macro usa `|safe` ni `Markup` con datos.
3. **Atajos de duración: se mantiene el `onclick` en línea, pero genérico.** El texto del `onclick` es una constante dentro de la macro y no interpola datos: lee `data-target` y `data-value`, que pasan escapados. Así la macro sirve para cualquier campo y se elimina el `data-minutes` específico. Alternativas sin JS descartadas:
   - botones `submit` con `formaction` o `name`: guardarían el formulario;
   - `<datalist>` sobre `type="number"`: no se ven como botones y el soporte en Safari y Firefox es irregular;
   - radios ocultos con `name` propio: enviarían un campo extra y no escriben en `duration_min`.
4. **Estilos en `src/radar_equipo/web/static/components.css`**, enlazado en `base.html` justo después de `pico.min.css`.
   - Clases con prefijo `c-`: `c-form`, `c-field`, `c-field--narrow`, `c-field--date`, `c-row` (`--auto`, `--split`, `--inline`), `c-segmented`, `c-segmented__options`, `c-segmented__option`, `c-chips` (`--2`, `--3`, `--4`), `c-chip`, `c-button-group`, `c-actions` y `c-inline-form`.
   - Solo variables `--pico-*`: ningún `#hex`, `rgb(` ni `hsl(`.
   - El seleccionado del segmentado y la ficha marcada se resuelven con `:has(:checked)`. El foco de teclado se ve con `:has(:focus-visible)`, porque el radio queda oculto visualmente pero sigue siendo focusable.
   - Bajo 576 px: `c-row` apila sus hijos, `c-chips` pasa a 2 columnas y `c-row--inline` se envuelve.
   - `c-form` compacta los formularios: gap vertical de unos 14 px y `--pico-form-element-spacing-vertical` reducido (controles de unos 36 px). Además, el `margin-bottom` de Pico en los controles de `c-field` vale 0 y las etiquetas `c-field` usan unos 13 px (en `rem`) y peso 600. *(Ajustado el 2026-11-21 tras la revisión visual del usuario: densidad compacta global en `components.css`.)*
5. **El `<style>` de `base.html` se muda entero a `components.css`** (`.error`, `.notice`, `.inactive` y la regla del menú en móvil, sin cambios). Queda un solo lugar para los estilos propios y `base.html` sin `<style>`. `pico.min.css` no se toca.
6. **La clase `c-form` va al final de los atributos del `<form>`** (`<form method=… action=… hx-…= class="c-form">`), para no alterar las cadenas que afirman las pruebas.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Las dos construyen la librería (sin pantallas) con la API fijada en la decisión 2. Son 6 archivos y unas 450 líneas, dentro del tope de 600 líneas y 8 archivos del encargo, y no requieren prueba manual. |
| 2 | 3 | Va sola: necesita prueba manual (revisión visual de Registrar) y tiene una ❓ decisión pendiente. |
| 3 | 4 | Va sola: necesita prueba manual (revisión visual de Registros). |
| 4 | 5 | Va sola: necesita prueba manual (revisión visual de Estadísticas y Jira). |
| 5 | 6 | Va sola: necesita prueba manual (revisión visual de Configuración). |

## Etapas

### Etapa 1 — Hoja `components.css` y macros de campo
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** creamos `components.css` y lo enlazamos en `base.html` después de Pico. Mudamos ahí el `<style>` actual (decisión 5) y agregamos las clases de layout: `c-form`, `c-field` con sus anchos, `c-row`, `c-actions` y `c-inline-form`. Creamos `components/forms.html` con `field`, `field_row`, `actions` y `hidden_fields` (decisión 2). Ninguna pantalla las usa todavía, así que nada cambia a la vista.

**Archivos que se tocan:**
- `src/radar_equipo/web/static/components.css` — se crea.
- `src/radar_equipo/web/templates/components/forms.html` — se crea con las cuatro macros.
- `src/radar_equipo/web/templates/base.html` — `<link rel="stylesheet" href="/static/components.css">` después de Pico; se quita el `<style>`.
- `tests/web/test_components_web.py` — se crea: renderiza las macros con el entorno real (`routes_settings.templates.env.from_string('{% import "components/forms.html" as forms %}…')`) y las analiza con `HTMLParser`.
- `tests/web/test_layout_web.py` — enlace y servicio de `components.css`; ausencia de `<style>`.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura": `templates/components/forms.html` (macros) y `static/… · components.css`. "Interfaz": reemplazar "los estilos propios viven en el `<style>` de `base.html`" por la regla nueva. Los estilos propios viven en `web/static/components.css`, se enlazan después de Pico, usan el prefijo `c-` y solo variables `--pico-*`. Las macros de formulario están en `components/forms.html` y se importan con `{% import %}`. No leen el contexto (los textos entran por parámetro desde `ui_messages.py`), los atributos extra pasan por `attrs` con `|xmlattr` y está prohibido usar `|safe` con datos.
- `README.md` — sin cambios de documentación: no cambia nada visible ni de instalación; `components.css` es código propio, no una dependencia.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (renderizado de macros) y funcionales web (`TestClient`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /static/components.css` → `200` y `content-type` que empieza con `text/css`.
  - Cada página de `PAGES` → contiene `<link rel="stylesheet" href="/static/components.css">` **después** del enlace a `pico.min.css`, y no contiene `<style>`.
  - El contenido de `components.css` define `.error`, `.notice` e `.inactive`, y no contiene colores fijos (regex `#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(` sin coincidencias).
  - `field(label="Fecha", name="date", type="date", value="2026-11-21")` → un `<label class="c-field">` que contiene el texto `Fecha` y un `<input type="date" name="date" value="2026-11-21">`; sin `for` ni `id`.
  - `field(..., id="status-filter")` → la etiqueta lleva `for="status-filter"` y el control `id="status-filter"`.
  - `field(..., width="narrow")` → clase `c-field c-field--narrow`.
  - `field(..., required=true, placeholder="Opcional")` → el control tiene `required` y `placeholder="Opcional"`; con los valores por defecto no tiene ninguno de los dos.
  - `field(control="textarea", name="description", rows=3, value="hola")` → `<textarea name="description" rows="3">hola</textarea>`.
  - `field(control="select", name="status", id="status-filter", options=[("all","Todas"),("inactive","Solo inactivas")], value="all")` → empieza con `<select name="status" id="status-filter"` y contiene `<option value="all" selected>Todas</option>` y `<option value="inactive">Solo inactivas</option>`.
  - `select` con `value=7` (int) y opción `("7", …)` → `selected`; con `value=None` → solo la opción `""` queda `selected`.
  - `field(..., attrs={"hx-get": "/stats", "hx-trigger": "change"})` → el control lleva `hx-get="/stats" hx-trigger="change"`.
  - Escape: `label`, `value`, texto de opción y valor de `attrs` con `<script>alert(1)</script>` o `"><script>` → salen como `&lt;script&gt;…` / `&#34;&gt;`, nunca como etiqueta.
  - `attrs` con una clave inválida (`{"a b": "x"}`) → lanza error de Jinja (`xmlattr` la rechaza).
  - `field_row()` con `caller` → `<div class="c-row c-row--auto">` que envuelve el contenido; `field_row("split")` → `c-row c-row--split`.
  - `actions()` con un botón → `<div class="c-actions">` que lo envuelve.
  - `hidden_fields([("sort","account"),("order","desc")])` → exactamente `<input type="hidden" name="sort" value="account"><input type="hidden" name="order" value="desc">` (salvo espacios entre etiquetas); lista vacía → nada.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (casi sin Python en el diff).

**Cómo lo comprobamos:**
- Comandos comunes.
- `uv run radar-equipo`: las cinco páginas se ven igual que antes, porque el `<style>` solo se mudó.

**Lista para aprobar cuando:**
- `components.css` existe, se sirve con `200` y todas las páginas lo enlazan después de `pico.min.css`; `base.html` ya no tiene `<style>`.
- `.error`, `.notice`, `.inactive` y la regla del menú móvil están en `components.css` con las mismas declaraciones que tenían en `base.html`.
- `components.css` no contiene colores fijos y todas sus clases nuevas empiezan por `c-`.
- `field`, `field_row`, `actions` y `hidden_fields` existen con la firma de la decisión 2 y producen el HTML de los casos (orden de atributos incluido).
- Ninguna macro usa `|safe`, `Markup` ni variables del contexto (`grep -n "safe\|ui\.\|request" components/forms.html` solo encuentra parámetros).
- La suite completa, ruff y mypy pasan.
- Documentación al día: `AGENTS.md` ("Estructura" e "Interfaz") describe `components.css` y `components/forms.html` con sus reglas.

### Etapa 2 — Macros `segmented`, `chips` y `button_group`
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos a `components/forms.html` las tres macros de selección (decisión 2) y a `components.css` sus estilos (decisión 4). El seleccionado se pinta con `--pico-primary-background` / `--pico-primary-inverse`, y la ficha marcada con el borde `--pico-primary-border` y el fondo `--pico-primary-focus`. Todo con `:has(:checked)` y sin JavaScript nuevo. Seguimos sin tocar pantallas.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/components/forms.html` — tres macros nuevas.
- `src/radar_equipo/web/static/components.css` — estilos de `c-segmented`, `c-chips`, `c-chip` y `c-button-group`, y su versión móvil.
- `tests/web/test_components_web.py` — casos nuevos.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz": una línea. El segmentado y las fichas son radios y checkboxes reales estilizados con `:has()`, sin JS. `button_group` usa el único `onclick` permitido: una constante que copia `data-value` al campo `data-target` del mismo formulario y no interpola datos.
- `README.md` — sin cambios de documentación: nada visible cambia todavía.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (renderizado de macros).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `segmented("Tipo", "kind", [("meeting","Reunión"),("emergency","Emergencia")], selected="emergency", required=true)` → un `<fieldset class="c-segmented">` con `<legend>Tipo</legend>` y dos `<input type="radio" name="kind">` dentro de `<label class="c-segmented__option">`; contiene `value="emergency" checked`; el de `meeting` no tiene `checked`; ambos tienen `required`.
  - `segmented` con `selected=None` → ningún radio `checked`.
  - `chips("Personas", "person_ids", [(1,"Ana"),(2,"Bea"),(3,"Carla")], selected=["1","3"])` → `<fieldset class="c-chips c-chips--4">`, tres `<input type="checkbox" name="person_ids">` dentro de `<label class="c-chip">`; `value="1" checked` y `value="3" checked`; el 2 sin `checked`.
  - `chips` con `selected=[1]` (enteros) → el 1 queda `checked` (compara como texto).
  - `chips` con `options=[]` y `empty_text="No hay personas activas."` → un `<p>` con ese texto y ningún checkbox; con `options=[]` y sin `empty_text` → ningún `<p>`.
  - `chips(..., columns=2)` → clase `c-chips--2`.
  - `button_group("Duraciones frecuentes", [(15,"15 min"),(60,"1 h")], target="duration_min")` → `<div role="group" class="c-button-group" aria-label="Duraciones frecuentes">` con dos `<button type="button" class="secondary outline">`, `data-target="duration_min"`, `data-value="15"` / `"60"` y el mismo `onclick` constante en ambos.
  - Escape: `legend`, textos de opción, `target` y `label` con `<script>` → salen escapados; el `onclick` no contiene ningún valor recibido.
  - `components.css` contiene `:has(` en las reglas de `.c-segmented__option` y `.c-chip`, y sigue sin colores fijos (la prueba de la etapa 1 cubre el archivo entero).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.

**Lista para aprobar cuando:**
- Las tres macros existen con la firma de la decisión 2 y producen el HTML de los casos.
- `segmented` y `chips` usan `<input type="radio">` y `<input type="checkbox">` reales, con el orden `type name value [checked]`.
- El `onclick` de `button_group` es una constante sin interpolaciones Jinja.
- `components.css` resalta el seleccionado y la ficha marcada con `:has(:checked)`, muestra el foco con `:has(:focus-visible)` y solo usa variables `--pico-*`.
- La suite completa, ruff y mypy pasan.
- Documentación al día: `AGENTS.md` ("Interfaz") describe el segmentado, las fichas y la regla del `onclick`.

### Etapa 3 — Registrar con el diseño aprobado
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** reescribimos `record_form.html` con las macros y sin tocar las rutas. La estructura:

```text
<form method="post" action="…" class="c-form">
  field_row("split"):  segmented(Tipo)  |  field_row("inline"): Fecha (date) · Duración (narrow, required) · button_group(atajos → duration_min)
  chips(Personas, columns=4, empty_text=NO_ACTIVE_PEOPLE_TEXT)
  field_row("split"):  Solicitante (placeholder)  |  Impacto (<input>, placeholder)
  Descripción (textarea, rows=3, required)
  actions(): Guardar registro
</form>
```

Agregamos `OPTIONAL_PLACEHOLDER = "Opcional"` a `ui_messages.py` para Solicitante e Impacto, como en el diseño. Impacto pasa de `<textarea>` a `<input type="text">`, sin `maxlength` (como hoy) y con la misma validación del servidor. El alta y la edición usan la misma plantilla, así que las dos quedan con el diseño nuevo.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/record_form.html` — reescrita con las macros.
- `src/radar_equipo/web/ui_messages.py` — `OPTIONAL_PLACEHOLDER`.
- `src/radar_equipo/web/static/components.css` — solo si hace falta ajustar una medida tras la revisión visual.
- `tests/web/test_record_form_web.py` — casos nuevos de estructura.
- `tests/web/test_layout_web.py` — las pruebas de atajos (`:307-341`) pasan a buscar `data-value` dentro de `c-button-group`.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso", párrafo de Registrar: el tipo se elige en una fila de botones, las personas como fichas, y el impacto se escribe en una sola línea.
- `AGENTS.md` — sin cambios de documentación: las reglas de componentes ya quedaron en las etapas 1 y 2.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`) sobre el HTML renderizado; las pruebas de guardado existentes siguen como regresión.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /records/new` → el formulario tiene `class="c-form"`, un `fieldset.c-segmented` con 3 radios `name="kind"` (uno por `ui.KIND_LABELS`, con `required`) y un `fieldset.c-chips.c-chips--4` con un checkbox `name="person_ids"` por persona activa.
  - `GET /records/new` → el `<input type="date" name="date">`, el `<input type="number" name="duration_min" required>` y el `div.c-button-group` están dentro del mismo `div.c-row--inline`, y ese `div` está dentro de un `div.c-row--split` junto con el segmentado.
  - Atajos: 4 botones con `data-target="duration_min"` y `data-value` 15, 30, 60 y 120, `type="button"`, clase `secondary`, `onclick` presente, dentro del `form` y con `aria-label` igual a `ui.DURATION_SHORTCUTS_LABEL` en su grupo (reemplazan a las pruebas de `data-minutes`).
  - Impacto: `<input type="text" name="impact"` con `placeholder="Opcional"`; la página no contiene `<textarea name="impact"`.
  - Solicitante e Impacto están en el mismo `div.c-row--split`.
  - Descripción: `<textarea name="description" rows="3" required>`.
  - El botón `type="submit"` con `ui.SAVE_RECORD_BUTTON` está dentro de `div.c-actions`.
  - Sin personas activas → se muestra `ui.NO_ACTIVE_PEOPLE_TEXT` y ningún checkbox.
  - Edición (`/records/<id>/edit`) de un registro con tipo `emergency`, dos personas e impacto `Orders stopped` → `value="emergency" checked`, ambas personas `checked` y `value="Orders stopped"` en el `<input name="impact">`.
  - Error de validación (sin personas) → se conservan tipo, fechas e impacto en el `<input>` (las pruebas actuales siguen pasando).
  - Impacto con `<script>alert(1)</script>` en un registro editado → sale escapado en el atributo `value`.
  - Los siete `name` de `FORM_FIELDS` siguen presentes.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- Manual con `uv run radar-equipo` en `/records/new` y en `/records/<id>/edit`:
  - en tema claro y oscuro: el tipo elegido se ve en color primario, las fichas marcadas se resaltan y el foco de teclado se ve en el segmentado y en las fichas;
  - el atajo "1 h" escribe 60 en Duración;
  - a 375 px: las filas se apilan y las fichas pasan a 2 columnas;
  - guardar funciona como antes.
- Comparar con `Main.dc.html`: Tipo a la izquierda; Fecha, Duración y atajos en una línea a la derecha; Guardar a la derecha.

**✅ Decisión del usuario (2026-11-21):** Impacto se muestra como `<input type="text" name="impact">`, salvo que el valor a mostrar ya contenga saltos de línea (`\n` o `\r`): en ese caso se muestra `<textarea name="impact" rows="2">` con el valor, en la misma posición de la fila `split` y con el mismo placeholder. La condición se calcula en la ruta o en el formulario (Python), no en la plantilla, y se prueba: (a) edición de un registro con impacto `"línea 1\nlínea 2"` → `<textarea name="impact"` con el texto y sin `<input ... name="impact"`; (b) impacto de una línea → `<input type="text" name="impact"`; (c) alta vacía → `<input>`. La validación del servidor no cambia.

**Lista para aprobar cuando:**
- `/records/new` y `/records/<id>/edit` usan `segmented`, `chips`, `button_group`, `field`, `field_row` y `actions`, con la estructura de los casos.
- Los `name` (`kind`, `date`, `duration_min`, `person_ids`, `requester`, `impact`, `description`), `method` y `action` del formulario no cambian, y las pruebas de alta, edición y errores existentes pasan.
- Impacto es `<input type="text" name="impact">` sin `maxlength` y la validación del servidor no cambió (`routes_records.py` y `domain/records.py` sin diff).
- No queda `data-minutes` en el sitio y el único `onclick` del formulario es el de `button_group`.
- El texto "Opcional" sale de `ui_messages.OPTIONAL_PLACEHOLDER`.
- El usuario (o el revisor, con capturas) confirma la revisión visual en claro, oscuro y 375 px.
- Documentación al día: `README.md` ("Uso", Registrar) describe tipo en botones, personas como fichas e impacto en una línea.

### Etapa 4 — Registros: filtros y botón Eliminar
**Estado:** ⬜ Pendiente
**Tanda:** 3

**Qué vamos a hacer:** el filtro de `records_list.html` pasa a `c-form` con `field_row()` y cuatro `field`: dos fechas y dos `select`. El botón Filtrar queda dentro de `actions()`. Los `hx-*` del `<form>` siguen escritos en la etiqueta, idénticos. En `records_table.html` cambiamos `style="display: inline"` por `class="c-inline-form"`. El `onsubmit` de confirmación queda igual.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/records_list.html` — filtro con macros.
- `src/radar_equipo/web/templates/records_table.html` — `c-inline-form` en lugar del estilo en línea.
- `tests/web/test_records_list_web.py` — casos nuevos.
- `tests/web/test_layout_web.py` — `test_records_filter_form_groups_its_labels_in_a_grid_and_keeps_htmx` pasa a exigir `c-row` en lugar de `grid`.

**Documentación (R-09):**
- Sin cambios de documentación — misma funcionalidad y mismos filtros; las reglas de componentes ya están en `AGENTS.md`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`), página completa y parcial HTMX.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /records` → el `<form>` de filtros conserva `method="get"`, `action="/records"`, `hx-get="/records"`, `hx-target="#records-table"`, `hx-trigger="change"` y `hx-push-url="true"`, y además tiene `class="c-form"`.
  - Cada `<label>` del filtro tiene clase `c-field` y su padre es `div.c-row`; los controles son `date_from`, `date_to`, `kind` y `person_id`.
  - Con `?kind=meeting&person_id=<id>` → `<option value="meeting" selected>` y `<option value="<id>" selected>`; sin filtros → la opción vacía (`ui.ALL_OPTION`) es la `selected` en ambos `select`.
  - Filtrar queda dentro de `div.c-actions`.
  - Con un registro → su formulario de borrado tiene `class="c-inline-form"`, no tiene `style=` y conserva `onsubmit`; la página no contiene `style="`.
  - Nombre de persona con `<script>` en el `select` → escapado.
  - El parcial HTMX (`HX-Request`) sigue sin `<html>` ni `<nav>`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- Manual con `uv run radar-equipo` en `/records`: cambiar un filtro recarga la tabla sin recargar la página y actualiza la URL; Eliminar pide confirmación. Revisar en claro, oscuro y 375 px (los filtros se apilan).

**Lista para aprobar cuando:**
- El filtro usa `field_row`, `field` y `actions`, y sus atributos `hx-*`, `name`, `method` y `action` son idénticos a los de antes.
- Las selecciones de los `select` se conservan según la URL.
- No queda ningún `style=` en las plantillas.
- Las pruebas existentes de Registros pasan.
- La revisión visual en claro, oscuro y 375 px está confirmada.
- Documentación al día: sin cambios de documentación — misma funcionalidad.

### Etapa 5 — Estadísticas y Jira: filtros y Refrescar
**Estado:** ⬜ Pendiente
**Tanda:** 4

**Qué vamos a hacer:** migramos los filtros de `stats.html` e `incidents.html` a `c-form` + `field_row()` + `field`, con Filtrar en `actions()`. En Estadísticas, el `select` de persona recibe sus cuatro `hx-*` por `attrs` y sigue apareciendo solo si hay `report`. En Jira, el formulario Refrescar usa `hidden_fields` para `filter`, `from` y `to`. Las tarjetas y tablas no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — filtro con macros.
- `src/radar_equipo/web/templates/incidents.html` — filtro con macros y Refrescar con `hidden_fields`.
- `tests/web/test_stats_web.py` — casos nuevos.
- `tests/web/test_incidents_web.py` — casos nuevos.

**Documentación (R-09):**
- Sin cambios de documentación — mismos filtros y comportamiento.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`, con `FakeJira` donde aplique).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats?from=…&to=…` con datos → el filtro tiene `class="c-form"` y sus `label.c-field` están dentro de `div.c-row`; el `<select name="person_id"` lleva `hx-get="/stats"`, `hx-trigger="change"`, `hx-target="#member-detail"` y `hx-include="closest form"`.
  - `GET /stats` con error de fecha (`400`) → no hay `select name="person_id"` y sí `from`, `to` y `jira_filter`.
  - `?jira_filter=week` → `<option value="week" selected>` (la prueba existente sigue pasando).
  - `?person_id=<id>` → `<option value="<id>" selected>` en el `select` de persona.
  - `GET /incidents` con Jira → el filtro tiene `class="c-form"`, el `select name="filter"` marca la opción elegida, y `from` y `to` son `type="date"` dentro de `div.c-row`.
  - Con datos de Jira → el formulario Refrescar contiene exactamente `<input type="hidden" name="filter" value="…">`, `…name="from"…` y `…name="to"…` con los valores de la consulta, y su botón está dentro de `div.c-actions`.
  - Valor de fecha inválido devuelto en `from` → escapado en el `value` del campo.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- Manual con `uv run radar-equipo` en `/stats` y `/incidents`:
  - cambiar Persona en Estadísticas recarga solo el detalle de miembros;
  - Refrescar conserva el filtro y las fechas;
  - revisar en claro, oscuro y 375 px.

**Lista para aprobar cuando:**
- Ambos filtros usan `field_row`, `field` y `actions`, con `name`, `method`, `action` y `hx-*` idénticos.
- Refrescar usa `hidden_fields` y envía los mismos tres campos.
- Las tarjetas (`<div class="grid">` con `<article>`) y las tablas no cambiaron.
- Las pruebas existentes de Estadísticas, resumen, tarjetas y Jira pasan.
- La revisión visual en claro, oscuro y 375 px está confirmada.
- Documentación al día: sin cambios de documentación — mismos filtros.

### Etapa 6 — Configuración: filtro de personas, acciones por fila y Sincronizar
**Estado:** ⬜ Pendiente
**Tanda:** 5

**Qué vamos a hacer:** migramos `settings_people.html`:
- el filtro pasa a `c-form` con `field(control="select", id="status-filter", …)` y `hidden_fields` para `sort` y `order`; el `<noscript>` con Filtrar sigue igual;
- cada formulario de fila usa `hidden_fields` para `action`, `status`, `sort` y `order`, y suma `class="c-inline-form"`;
- el botón conserva `secondary outline`.

En `settings.html`, Sincronizar va dentro de `actions()` y el `<form>` recibe `c-form`.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/settings_people.html` — filtro y filas con macros.
- `src/radar_equipo/web/templates/settings.html` — Sincronizar con `actions()`.
- `tests/web/test_people_grid_web.py` — casos nuevos.
- `tests/web/test_settings_jira_web.py` — caso de Sincronizar.

**Documentación (R-09):**
- `AGENTS.md` — "Interfaz", párrafo de la grilla de personas: agregar que el filtro y los campos ocultos salen de `field` y `hidden_fields`. La regla de `hx-*`, los `StrEnum` y la redirección `303` no cambia.
- `README.md` — sin cambios de documentación: el uso no cambia.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`), página completa y parcial HTMX de la grilla.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /settings` → el filtro tiene `class="c-form"` y conserva `hx-get="/settings"`, `hx-trigger="change"`, `hx-target="#people-grid"`, `hx-swap="outerHTML"` y `hx-push-url="true"`; contiene `<label class="c-field" for="status-filter">` que envuelve `<select name="status" id="status-filter"`.
  - Con `?status=inactive&sort=account&order=desc` → `<option value="inactive" selected>Solo inactivas</option>` y los ocultos exactos `sort=account` y `order=desc` antes de la tabla (pruebas existentes).
  - Cada formulario de fila tiene `class="c-inline-form"`, `hx-post="/settings/people/<id>"`, `hx-target="#people-grid"` y `hx-swap="outerHTML"`, y los cuatro ocultos exactos (`action`, `status`, `sort`, `order`) con los valores de la vista.
  - Persona activa → botón `Desactivar` con `class="secondary outline"`; inactiva → `Activar`.
  - El `<noscript>` con el botón Filtrar sigue presente.
  - `POST /settings/people/<id>` con HTMX → el parcial devuelto usa las mismas clases y ocultos.
  - `GET /settings` → el botón Sincronizar está dentro de `div.c-actions`, en un `<form method="post" action="/settings/jira/sync"`.
  - Nombre de persona con `<script>` → escapado en la fila.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Comandos comunes.
- Manual con `uv run radar-equipo` en `/settings`:
  - el filtro y los encabezados recargan solo la grilla;
  - Activar/Desactivar actualiza la fila conservando filtro y orden;
  - sin JavaScript, el `POST` redirige con `303`;
  - revisar en claro, oscuro y 375 px.

**Lista para aprobar cuando:**
- El filtro y las filas usan `field` y `hidden_fields`, con `hx-*`, `name`, `id` y valores ocultos idénticos.
- Las pruebas existentes de la grilla, de Configuración y de Sincronizar pasan.
- La revisión visual en claro, oscuro y 375 px está confirmada.
- Documentación al día: `AGENTS.md` ("Interfaz", grilla de personas) menciona `field` y `hidden_fields`.

## Riesgos y cosas a vigilar

- **Cadenas exactas en las pruebas** (orden de atributos, espacio antes de `selected`/`checked`, formato de los ocultos) → la decisión 2 fija el orden y la etapa 1 lo prueba en las macros. Si una prueba existente falla por formato, se corrige la macro, no la prueba.
- **Pico estiliza `[role="group"]`** (botones unidos y ancho 100 %) y `fieldset`/`label` con márgenes propios → `components.css` los neutraliza solo dentro de `.c-button-group`, `.c-segmented`, `.c-chips` y `.c-field`, sin reglas globales que cambien otras pantallas.
- **`:has()`** necesita navegadores de 2023 en adelante (Firefox 121+) → la app es local y de un solo usuario; sin `:has()` los radios y checkboxes siguen visibles y funcionales, solo pierden el resaltado.
- **Radio oculto y accesibilidad** → se oculta con opacidad, no con `display: none`, para que siga siendo focusable y anunciado; el foco se ve con `:has(:focus-visible)` (criterio manual en la etapa 3).
- **Impacto de varias líneas en registros antiguos** → resuelto en la etapa 3: se muestra `<textarea>` cuando el valor ya tiene saltos de línea.
- **Dos entornos Jinja** → las macros no dependen de globals ni del contexto. La etapa 1 las prueba sobre el entorno real, no sobre uno inventado.
- **`|xmlattr` con claves inválidas** lanza error al renderizar → las claves de `attrs` son literales de las plantillas, nunca datos; una prueba lo documenta.
- **El PR #4 (`feature/quitar-issues-registros`) aún no se mergea** → si cambia antes de mergearse, esta rama debe traer esos cambios con un merge (sin rebase, para no reescribir los commits 🔴/🟢). `record_form.html` es el archivo con más riesgo de conflicto.
- **La estética no se prueba en pytest** → cada etapa de pantalla va sola y lleva una revisión visual manual en claro, oscuro y 375 px.

## Fuera de alcance

- Cambiar rutas, validaciones del servidor, `messages.py`, el middleware o el modelo de datos.
- Agregar `maxlength` u otra validación nueva en el navegador (las macros lo permiten por `attrs`; sería otro trabajo).
- Resaltar el atajo de duración que coincide con el valor escrito (el mockup lo muestra, pero exige JS que reaccione a cada cambio).
- Rediseñar tablas, tarjetas de Estadísticas, el menú o los mensajes `.error`/`.notice` (solo se mudan de archivo).
- Reemplazar el `onsubmit="return confirm(...)"` de Eliminar.
- Editar o actualizar `pico.min.css`.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261121_componentes-formulario.md`.
- Tanda 1 (base `ec2d5ca`): E1 APROBADA (reviewer 0.90, test-reviewer 0.90) · E2 APROBADA (reviewer 0.90, test-reviewer 0.90) · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Menores: faltan pruebas de escape de `textarea`, `placeholder` e `id` en `field` (mutantes `|safe` sobreviven); el `onclick` de `button_group` se prueba solo por subcadena; dos `@media (max-width: 576px)` seguidos en `components.css`; `legend { grid-column }` de `.c-chips` posiblemente sin efecto (confirmar en la revisión visual).
- Tanda 2 (base `331ca1f`): E3 APROBADA tras 2 rechazos (revisión visual del usuario: demasiado grande; reviewer: letra fija en px, `h1` < `h2`, atajos desbordados) · revisión final reviewer 0.88, test-reviewer 0.93 · cobertura global 100 % (líneas y ramas) · tiempos en el reporte. Se agregó una densidad compacta global en `components.css` (`--pico-font-size: 93.75%`). El usuario aprobó la revisión visual final. Menores: en anchos medios "Tipo" queda más abajo que "Fecha" (`align-items: end`); `.c-chip` sigue en `HEIGHT_SELECTORS` solo por subcadena; `tests/html_tree.py` sin type hints; `_impact_control` sin Args/Returns y con literales `"input"`/`"textarea"`; `README.md:68` largo.
