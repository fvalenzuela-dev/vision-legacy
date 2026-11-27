# resueltos-ia-por-persona — Tramo «con IA» en las barras de tickets resueltos por persona

**Rama sugerida:** `feature/tickets-resueltos-agente` (rama activa, PR #23 abierto; base `faa7602`)
**Fecha:** 2026-11-27
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

En «Tickets resueltos por persona», cada barra sigue mostrando el total de la persona en azul y suma,
desde el inicio de la barra, un tramo **verde** con los tickets resueltos con IA (los que llevan la
etiqueta `JIRA_AGENT_LABEL`). La cifra también va en texto, por ejemplo «8 · 3 con IA», así que el color
no es la única pista. No cambia a quién se atribuye un ticket. Se ve igual en `/stats` y en el correo
(`/stats/summary.html`). Sin `JIRA_AGENT_LABEL` todo queda como hoy.

## Lo que sabemos hoy

- Plan previo terminado: `docs/plans/tickets-resueltos-agente.md`. Ya existen `JIRA_AGENT_LABEL`
  (`Settings.jira_agent_label`), `TeamSummary.agent_resolved_enabled` / `agent_resolved_count` y la
  tarjeta «Tickets resueltos por agentes». `load_stats_page` ya pasa
  `agent_label=settings.jira_agent_label` (`src/radar_equipo/web/routes_stats.py:205`).
- Dominio (`src/radar_equipo/jira/team_summary.py`):
  - `PersonCount` (`:60`) tiene solo `name` y `count`.
  - `_by_person(resolved, people)` (`:261`) cuenta `counted_tickets` por `_person_name` y ordena por
    cantidad descendente y luego nombre.
  - `_labeled_keys(issues, label)` (`:195`) da las claves distintas no desestimadas con la etiqueta
    (`has_label`: `strip()` + `casefold()`, igualdad exacta).
  - `agent_resolved_count` (`:514`) es `len(_labeled_keys(counted_tickets, agent_label))`, `None` si
    `tickets_resolved` no está disponible o sin etiqueta.
- Vista (`src/radar_equipo/web/stats_jira_view.py`): `CountRow(label, amount)` (`:80`) y
  `build_jira_summary` arma `by_person` (`:411`) desde `team.resolved_by_person`. `by_day` usa el mismo
  `CountRow`.
- Barras (`src/radar_equipo/web/email_view.py`): `BarRow(label, amount, width)` (`:14`),
  `_bar_width` (`:70`, redondeo entero, mínimo `BAR_MIN_WIDTH` = 2) y `bar_rows(rows, max_width)` (`:78`).
  `routes_stats._resolved_bars` (`:113`) la llama para la pantalla (`SCREEN_BAR_MAX_PERCENT` = 100) y para el
  correo (`email_view.BAR_MAX_WIDTH` = 300 px).
- Pantalla (`src/radar_equipo/web/templates/stats.html:22-32`): macro `bar_chart` con
  `li.c-bar` > `span.c-bar__label`, `svg.c-bar__track[aria-hidden]` con un `rect.c-bar__fill`
  (`width` en % como atributo, solo si `row.width`) y `strong.c-bar__value`. CSS en
  `src/radar_equipo/web/styles/app.css:1206-1240` (grilla `minmax(0, 10rem) 1fr auto`; relleno
  `--c-report-primary`).
- Correo (`src/radar_equipo/web/email_templates/stats_summary.html:26-42`): `bar_chart` con una celda
  `BAR_ROW_LABEL`, la celda `BAR_CELL` con una tabla interna: `td width=W height=16 style=BAR` y
  `td style=BAR_VALUE`. Estilos en `src/radar_equipo/web/email_style.py:125-137`; verde de
  `PALETTE["success"]` = `#38761d`, con los pares `(success, surface)` y `(success, primary-soft)` ya en
  `CONTRAST_PAIRS` (`:55-56`).
- Tokens: `--c-report-success` existe (claro `#38761d`, oscuro `#93d07a`) en los cuatro contextos.
  `tests/web/test_tokens_css.py:196-213` ya prueba `report-success` como texto sobre `surface` y las
  filas de tabla (4.5:1); `REPORT_NON_TEXT_PAIRS` solo tiene `report-primary` sobre `surface`.
- Pruebas actuales de las barras: `tests/unit/test_email_view.py`, `tests/unit/test_routes_stats_bars.py`,
  `tests/web/test_stats_team_summary_web.py:51-55` (patrones de `c-bar__*`),
  `tests/web/test_stats_email_web.py:394` (`bar_rows_of`), `tests/web/test_app_css.py:1174+`.

## Decisiones de diseño (fijas para todas las etapas)

1. **Cifra por persona** (dominio): `PersonCount` gana `agent_count: int | None = None`. Con
   `agent_label`, cada fila lleva `len(_labeled_keys(<tickets de esa persona>, agent_label))`; sin
   etiqueta queda `None` en todas las filas. Se calcula sobre los mismos `counted_tickets` y con la misma
   atribución (`_person_name`) que `count`, así que `agent_count ≤ count` y la suma de las filas es
   `agent_resolved_count`. El orden de las filas no cambia. Sin búsquedas nuevas ni cambio de
   `PAYLOAD_VERSION`. `_by_person` recibe `agent_label` keyword-only.
2. **Vista:** `CountRow` gana `ai_amount: int | None = None` (por día siempre `None`). `build_jira_summary`
   copia `agent_count` en `by_person`.
3. **Barra** (`email_view`): `BarRow` gana `ai_width: int = 0`, `rest_width: int` (igual a `width` sin IA)
   y `ai_text: str | None = None`. Regla de `bar_rows`:
   - Sin IA (`ai_amount` `None` o 0): `ai_width = 0`, `rest_width = width`, `ai_text = None`.
   - `ai_amount == amount`: `ai_width = width`, `rest_width = 0` (sin desajuste de redondeo).
   - `0 < ai_amount < amount`: `ai_width = _bar_width(ai_amount, maximum, max_width)` acotado a
     `[1, width - 1]`, así los dos tramos siempre se ven; `rest_width = width - ai_width`.
   - `ai_text = ui_messages.RESOLVED_WITH_AI_TEXT.format(count=ai_amount)`, con
     `RESOLVED_WITH_AI_TEXT = "· {count} con IA"` (incluye el separador para que la plantilla no
     escriba textos).
   La plantilla no resta ni compara cantidades: solo pregunta si cada campo tiene valor.
4. **Pantalla:** el SVG dibuja primero el `rect.c-bar__fill` azul con `width = row.width` (el total, como
   hoy) y, encima y desde `x="0"`, un `rect.c-bar__fill-ai` con `width="{{ row.ai_width }}%"` solo si
   `row.ai_width`. La tercera columna de la grilla pasa a ser `span.c-bar__figures` con
   `strong.c-bar__value` (sin cambios) y, si hay `ai_text`, `span.c-bar__ai`. CSS nuevo en el bloque
   «Stats»: `.c-bar__fill-ai { fill: var(--c-report-success) }`, `.c-bar__ai` en `report-success` con
   `font-weight: 600`, y `.c-bar__figures` sin salto de línea (`white-space: nowrap`). Sin token nuevo.
5. **Correo:** la tabla interna de la barra queda `td width=ai_width style=BAR_AI` (si `ai_width`),
   `td width=rest_width style=BAR` (si `rest_width`) y `td style=BAR_VALUE` con la cifra y, si hay
   `ai_text`, `<span style="{{ email_style.BAR_AI_VALUE }}">`. `BAR` y `BAR_AI` salen de un mismo
   ayudante `_bar_style(color)` (`R-10`): misma altura, `font-size: 0` y radio; solo cambia el color
   (`PALETTE["success"]`). Cada celda conserva su radio de 3 px: la pequeña muesca entre tramos ayuda a
   separarlos (en Outlook, sin radio, quedan pegados y el texto conserva la información).
   `BAR_AI_VALUE` usa `PALETTE["success"]` y negrita 600; su par `(success, surface)` ya existe.
6. **Leyenda:** no se agrega. El texto verde «· 3 con IA» junto a la cifra, del mismo color que el tramo,
   explica el gráfico. Ver ❓ más abajo.
7. «Tickets resueltos por día» no cambia: sus filas tienen `ai_amount = None`, así que su marcado es
   idéntico al de hoy.

❓ **Decisión pendiente (leyenda):** recomendamos **no** agregar leyenda (decisión 6). Si el usuario la
quiere, se suma en la etapa 3 y la 4 una línea bajo el título «Azul: resueltos · Verde: con IA», solo con
`JIRA_AGENT_LABEL`, en `ui_messages.py`.

❓ **Decisión pendiente (vocabulario):** la tarjeta se llama «Tickets resueltos por agentes» y la barra
dirá «con IA». Recomendamos dejarlo así (lo pidió el usuario); si prefiere unificar, se cambia solo el
texto de `RESOLVED_WITH_AI_TEXT` o el título de la tarjeta, sin tocar el diseño.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Python puro sin cambio visible; la decisión 1 fija el contrato entre ambas, así que se revisan juntas (8 archivos, ≈ 200 líneas). |
| 2 | 3 | Va sola: necesita prueba manual del usuario en pantalla (claro y oscuro). |
| 3 | 4 | Va sola: necesita prueba manual del usuario en Gmail y Outlook. |

## Etapas

### Etapa 1 — Cifra «con IA» por persona en el resumen
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `agent_count` a `PersonCount` y lo calculamos en `_by_person` con la
misma regla que `agent_resolved_count` (decisión 1). Reutilizamos `_labeled_keys` para no duplicar el
filtro.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — campo `agent_count` en `PersonCount`; `_by_person(...,
  *, agent_label)`; `build_team_summary` le pasa `agent_label`; docstrings.
- `tests/unit/test_team_summary.py` — casos nuevos.

**Documentación (R-09):**
- `AGENTS.md` — «Dominio» → viñeta de `build_team_summary`: una línea sobre `PersonCount.agent_count`
  (misma regla y atribución, suma igual a `agent_resolved_count`, `None` sin etiqueta).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Ana con 3 resueltos (2 con la etiqueta) y Zoe con 1 (sin etiqueta), `agent_label` definida →
    filas `Ana: count 3, agent_count 2` y `Zoe: count 1, agent_count 0`.
  - Mismo dato sin `agent_label` → `agent_count` `None` en todas las filas.
  - Etiqueta con otras mayúsculas y espacios (`" llt_agent_resolved "`) → cuenta; subcadena
    (`LLT_Agent_Resolved_old`) → no cuenta.
  - Ticket desestimado con la etiqueta → no suma ni en `count` ni en `agent_count`.
  - Ticket con etiqueta resuelto fuera del período → no suma.
  - Ticket sin asignar con etiqueta → suma en la fila «Sin asignar».
  - La suma de `agent_count` de las filas es igual a `agent_resolved_count` (varias personas).
  - El orden de las filas es el mismo con y sin etiqueta (no se ordena por `agent_count`).
  - `tickets_resolved` con error → `resolved_by_person` vacío (sin cambios de hoy).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `PersonCount` tiene `agent_count: int | None = None` y `build_team_summary(..., agent_label=X)` lo
  llena por persona; sin `agent_label` vale `None`.
- La regla de filtrado reutiliza `_labeled_keys` (no hay un segundo filtro «no desestimado + etiqueta»).
- Hay una prueba que comprueba que la suma de `agent_count` es `agent_resolved_count`.
- No cambian `PAYLOAD_VERSION`, la JQL ni el número de búsquedas.
- Documentación al día: `AGENTS.md` («Dominio», `build_team_summary`) describe `agent_count`.

### Etapa 2 — Tramo verde y texto en las filas de barras
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** llevamos la cifra a la vista (`CountRow.ai_amount`) y calculamos en `bar_rows` el
ancho del tramo verde, el resto azul y el texto «· N con IA» (decisiones 2 y 3). Las plantillas todavía
no los usan, así que nada cambia en pantalla.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `CountRow.ai_amount`; `build_jira_summary` copia
  `agent_count` en `by_person`.
- `src/radar_equipo/web/email_view.py` — `BarRow.ai_width`, `rest_width`, `ai_text`; regla en
  `bar_rows` (con un ayudante privado para el ancho del tramo si hace falta).
- `src/radar_equipo/web/ui_messages.py` — `RESOLVED_WITH_AI_TEXT = "· {count} con IA"`.
- `tests/unit/test_email_view.py` — casos nuevos de `bar_rows`.
- `tests/unit/test_stats_jira_view.py` — `by_person` con `ai_amount`.
- `tests/unit/test_routes_stats_bars.py` — ajustar las igualdades de `BarRow` si cambia su forma.

**Documentación (R-09):**
- `AGENTS.md` — «Resumen de Jira en stats.html», donde describe `routes_stats._resolved_bars` /
  `email_view.bar_rows`: una línea con `ai_width`, `rest_width` y `ai_text` y quién los calcula.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `bar_rows([CountRow("Ana", 8, 3), CountRow("Zoe", 4)], 300)` → Ana `width 300, ai_width 113,
    rest_width 187, ai_text "· 3 con IA"`; Zoe `width 150, ai_width 0, rest_width 150, ai_text None`.
  - `ai_amount == amount` (`CountRow("Ana", 5, 5)`) → `ai_width == width`, `rest_width 0`.
  - `ai_amount` 0 → `ai_width 0`, `rest_width == width`, `ai_text None`.
  - `ai_amount` `None` (filas por día) → igual que hoy: `ai_width 0`, `rest_width == width`, sin texto.
  - Borde de redondeo con un máximo grande (`CountRow("Big", 300)`, `CountRow("Ana", 2, 1)`, 300) →
    Ana `width 2`, `ai_width 1`, `rest_width 1` (los dos tramos se ven).
  - Fila con `amount 0` → todo 0 y sin texto.
  - Escala de pantalla (100): `CountRow("Ana", 8, 3)` sola → `ai_width 38`, `rest_width 62`.
  - Siempre `ai_width + rest_width == width`.
  - `build_jira_summary` con un `TeamSummary` cuyo `resolved_by_person` trae `agent_count 2` →
    `by_person == [CountRow("Ana", 3, 2)]`; con `agent_count None` → `ai_amount None`; `by_day` sin
    `ai_amount`.
  - `ui_messages.RESOLVED_WITH_AI_TEXT.format(count=3) == "· 3 con IA"`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_view.py tests/unit/test_stats_jira_view.py tests/unit/test_routes_stats_bars.py`
- Suite completa en verde (las pruebas web de barras no deben cambiar: el marcado aún es el de hoy).
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `bar_rows` cumple la regla de la decisión 3, incluido el acotado `[1, width - 1]`, y
  `ai_width + rest_width == width` en todas las filas.
- El texto vive en `ui_messages.RESOLVED_WITH_AI_TEXT`; ningún módulo arma «con IA» a mano.
- `by_day` no cambia (sin `ai_amount`) y las pruebas de pantalla y correo existentes siguen pasando sin
  tocarlas.
- Documentación al día: `AGENTS.md` describe los campos nuevos de `BarRow` en la viñeta de barras.

### Etapa 3 — Tramo verde y texto en `/stats`
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** la macro `bar_chart` de `stats.html` dibuja el `rect` verde encima del azul y el
texto «· N con IA» junto a la cifra (decisión 4). Agregamos las reglas CSS y recompilamos `static/app.css`.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — macro `bar_chart`: `rect.c-bar__fill-ai` y
  `span.c-bar__figures` > `strong.c-bar__value` + `span.c-bar__ai`.
- `src/radar_equipo/web/styles/app.css` — bloque «Stats»: `.c-bar__fill-ai`, `.c-bar__figures`, `.c-bar__ai`.
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py` (sello nuevo).
- `tests/web/test_stats_team_summary_web.py` — casos de pantalla.
- `tests/web/test_app_css.py` — reglas nuevas.
- `tests/web/test_tokens_css.py` — sumar `("report-success", "surface")` a `REPORT_NON_TEXT_PAIRS`
  (relleno de la barra a 3:1 en ambos temas).

**Documentación (R-09):**
- `README.md` — sección de Estadísticas (línea de «Tickets resueltos por persona», `:137`): con
  `JIRA_AGENT_LABEL`, cada barra pinta en verde los resueltos con IA y muestra «8 · 3 con IA».
- `AGENTS.md` — «Resumen de Jira en stats.html» (macro `bar_chart`) y bloque «Stats» de la interfaz:
  `rect.c-bar__fill-ai`, `span.c-bar__figures`, `span.c-bar__ai` y sus colores; prueba manual pendiente
  del usuario (abajo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (render de la página con `TestClient` y Jira simulado), CSS compilado.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Con `JIRA_AGENT_LABEL` y Ana con 8 resueltos (3 con etiqueta) → su `li.c-bar` tiene
    `rect.c-bar__fill` con `width="100%"`, después `rect.c-bar__fill-ai` con `x="0"` y
    `width="38%"`, y el texto `8` en `strong.c-bar__value` y `· 3 con IA` en `span.c-bar__ai`.
  - Persona sin resueltos con IA → sin `c-bar__fill-ai` ni `c-bar__ai` en su fila.
  - Sin `JIRA_AGENT_LABEL` → ninguna fila tiene `c-bar__fill-ai` ni «con IA».
  - «Tickets resueltos por día» con la etiqueta definida → sin `c-bar__fill-ai` ni «con IA».
  - El `svg.c-bar__track` sigue con `aria-hidden="true"` y ningún `style=` en el bloque.
  - El `rect` verde va después del azul dentro del SVG (se pinta encima).
  - CSS compilado: `.c-bar__fill-ai` tiene `fill: var(--c-report-success)`; `.c-bar__ai` color
    `var(--c-report-success)` y `font-weight: 600`; `.c-bar__figures` `white-space: nowrap`; solo
    `var(--c-*)` y `rem`.
  - `report-success` sobre `surface` ≥ 3:1 como relleno en los dos temas (nuevo par no textual).
  - `test_template_classes.py` y `test_build_css.py` pasan sin cambios (clases fijas, sello al día).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py`
- `uv run python -m pytest tests/web/test_stats_team_summary_web.py tests/web/test_app_css.py tests/web/test_tokens_css.py tests/web/test_template_classes.py tests/unit/test_build_css.py`
- Suite completa, `ruff` y `mypy`.
- Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): abrir
  `/stats` (Mes actual); en «Tickets resueltos por persona», una persona con tickets etiquetados muestra
  el tramo verde al inicio de su barra azul y «N · M con IA» en verde; otra sin etiquetados se ve como
  antes; cambiar al tema oscuro con el botón del menú y comprobar que el verde, el azul y el texto se leen;
  achicar la ventana a ancho de móvil y comprobar que la cifra no se corta en dos líneas.

**Lista para aprobar cuando:**
- La barra de una persona con resueltos con IA tiene los dos `rect` (azul al total, verde encima desde
  `x="0"` con `ai_width`%) y el texto «· N con IA»; sin IA, la fila es igual a la de hoy salvo el
  envoltorio `span.c-bar__figures`.
- Sin `JIRA_AGENT_LABEL`, y en las barras por día, no aparece nada nuevo.
- Las plantillas no restan ni cuentan; no hay `style=` ni colores fijos.
- `static/app.css` recompilado y su sello válido.
- Documentación al día: `README.md` (Estadísticas) y `AGENTS.md` (Resumen de Jira y bloque «Stats»)
  describen el tramo verde y el texto, con la prueba manual pendiente.

### Etapa 4 — Tramo verde y texto en el correo
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** la macro `bar_chart` del correo parte la barra en dos celdas (verde y azul) y suma
el texto verde junto a la cifra (decisión 5), con estilos fijos de `email_style`.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_style.py` — ayudante `_bar_style(color)`; `BAR` (sin cambiar su valor),
  `BAR_AI` y `BAR_AI_VALUE`.
- `src/radar_equipo/web/email_templates/stats_summary.html` — macro `bar_chart`.
- `tests/unit/test_email_style.py` — casos de los estilos nuevos.
- `tests/web/test_stats_email_web.py` — casos del correo (ajustar `bar_rows_of` para leer los tramos).

**Documentación (R-09):**
- `README.md` — línea del correo (`:172`): las barras por persona muestran el tramo verde y «con IA»
  cuando hay `JIRA_AGENT_LABEL`.
- `AGENTS.md` — «Correo (ruta)», descripción de `bar_chart(rows)`: celdas `BAR_AI` (si `ai_width`) y
  `BAR` (si `rest_width`), `BAR_AI_VALUE` para el texto; prueba manual pendiente del usuario (abajo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (estilos) y funcionales de la ruta (`GET /stats/summary.html` con
  `TestClient` y Jira simulado).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `BAR_AI` tiene `background-color` `PALETTE["success"]` y la misma altura, `font-size`, `line-height`
    y radio que `BAR`; `BAR` conserva exactamente su valor actual.
  - `BAR_AI_VALUE` usa `color` `PALETTE["success"]` y `font-weight: 600`; la prueba de «todo color de
    texto tiene par» pasa (par `(success, surface)` ya existente).
  - Ningún hex fuera de `PALETTE` y estilos sin comillas (pruebas existentes de descubrimiento).
  - Correo con Ana 8 (3 con etiqueta) y Zoe 4 → la fila de Ana tiene `td width="113" ... BAR_AI`,
    luego `td width="187" ... BAR` y la celda de cifra con `8` y `<span style="...BAR_AI_VALUE">· 3 con IA</span>`;
    la de Zoe tiene solo `td width="150"` con `BAR` y sin «con IA».
  - Persona con todo resuelto con IA → solo la celda `BAR_AI` (sin celda `BAR`).
  - Sin `JIRA_AGENT_LABEL` → las filas son idénticas a las de hoy.
  - «Tickets resueltos por día» → sin `BAR_AI` ni «con IA».
  - La plantilla no tiene hex, `class`, `<style>` ni `|safe` (pruebas existentes) y solo usa los
    atributos permitidos (`width`, `height`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_style.py tests/web/test_stats_email_web.py`
- Suite completa, `ruff` y `mypy`.
- Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): en
  `/stats` (Mes actual) pulsar «Exportar resumen para correo», abrir el archivo en el navegador,
  seleccionar todo, copiar y pegar en un borrador de Gmail y otro de Outlook; comprobar que la barra de
  una persona con tickets etiquetados muestra el tramo verde al inicio y el azul después, con largo
  proporcional, y «N · M con IA» en verde; que una persona sin etiquetados se ve como antes; en Outlook se
  aceptan esquinas cuadradas y los tramos pegados.

**Lista para aprobar cuando:**
- La barra del correo de una persona con resueltos con IA tiene dos celdas (`BAR_AI` con `ai_width` y
  `BAR` con `rest_width`) y el texto `BAR_AI_VALUE`; sin IA, es igual a la de hoy.
- `BAR` y `BAR_AI` salen del mismo ayudante; el valor de `BAR` no cambia.
- La plantilla solo escribe `style="{{ email_style.X }}"` y no resta ni compara cantidades.
- Las pruebas de contraste de `test_email_style.py` pasan.
- Documentación al día: `README.md` (correo) y `AGENTS.md` («Correo (ruta)») describen los tramos, con
  la prueba manual pendiente.

## Riesgos y cosas a vigilar

- El azul y el verde tienen poco contraste entre sí (≈ 1.4:1 en claro) → el texto «· N con IA» lleva la
  información (no solo el color) y, en el correo, la muesca del radio separa los tramos.
- Redondeo: un tramo verde podría tapar todo el azul en barras chicas → acotado `[1, width - 1]`
  (decisión 3) con su prueba.
- Outlook ignora `border-radius` y puede ensanchar celdas vacías → las celdas tienen `width` y `height`
  explícitos y `font-size: 0`, como la barra actual; se verifica en la prueba manual.
- `PersonCount` gana un campo con valor por defecto → ningún uso existente se rompe; `/stats/summary.json`
  no lo usa.
- La fila de la pantalla gana un envoltorio (`span.c-bar__figures`) → ajustar los patrones de
  `test_stats_team_summary_web.py` en el rojo de la etapa 3.

## Fuera de alcance

- «Tickets resueltos por día» (sin tramo verde).
- `/stats/summary.json` y la tarjeta «Tickets resueltos por agentes» (no cambian).
- Cambiar la atribución de un ticket a una persona o al agente.
- Leyenda del gráfico (salvo que el usuario la pida; ver ❓).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261127_resueltos-ia-por-persona.md`.
- Decisiones pendientes resueltas por defecto (orquestador, sin objeción del usuario): sin leyenda; texto «con IA».
- Tanda 1 (E1, E2) · base `c1238c2` · E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · E2 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.87 % · tiempos en el reporte. Menores: E2 la doc de `BarRow` quedó en «Correo (ruta)» (en E3 la viñeta de pantalla debe remitir a ella); E2 `max(scaled, 1)` sobra en `_ai_width`; E1 `_agent_count_of` es O(personas × tickets).
- SHA base de la tanda 2: `68a3ec9`.
- Tanda 2 (E3) · base `68a3ec9` · E3 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 99.87 % · tiempos en el reporte. Menores: E3 `README.md:138` repite «(sin fila de encabezado)»; la pantalla no usa `rest_width` (solo el correo).
- SHA base de la tanda 3: `0d45e67`.
- Tanda 3 (E4) · base `0d45e67` · E4 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.87 % · tiempos en el reporte. Menores: E4 una prueba del 🔴 se corrigió en el 🟢 (forma de `CONTRAST_PAIRS`, sin debilitarla).
