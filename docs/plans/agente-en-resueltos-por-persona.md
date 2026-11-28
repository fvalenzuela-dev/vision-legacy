# agente-en-resueltos-por-persona — El agente como fila propia en «Tickets resueltos por persona»

**Rama sugerida:** `feature/agente-en-resueltos-por-persona` (creada sobre `feature/correo-historias-finalizadas`, PR #28, base `e4cd3af`)
**Fecha:** 2026-11-28
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Hoy, con `JIRA_AGENT_LABEL`, cada persona de «Tickets resueltos por persona» muestra al inicio de su barra azul un tramo verde con los tickets resueltos por el agente y el texto «N · M con IA». Queremos separar al agente: cada persona muestra solo lo que resolvió sin el agente (barra azul entera) y el agente aparece como una fila más, «Agente», con su barra entera en el mismo verde de hoy y su cifra en verde. La suma de las filas sigue siendo «Tickets resueltos». Pantalla (`/stats`) y correo quedan iguales.

## Lo que sabemos hoy
- `team_summary._by_person` (`src/radar_equipo/jira/team_summary.py:306`) cuenta por persona y ordena con `key=lambda entry: (-entry[1], entry[0].casefold())` (línea 322). `PersonCount.agent_count` (línea 67) usa la misma atribución de persona que `count` (`_agent_count_of`, línea 333), así que `agent_count <= count` y la suma de los `agent_count` es `agent_resolved_count`. Sin etiqueta, `agent_count` es `None` en todas las filas.
- `stats_jira_view.build_jira_summary_view` arma `by_person` como `CountRow(item.name, item.count, item.agent_count)` (`src/radar_equipo/web/stats_jira_view.py:420`). `CountRow` (línea 80) tiene `label`, `amount` y `ai_amount`.
- `email_view.bar_rows` (`src/radar_equipo/web/email_view.py:109`) convierte `CountRow` en `BarRow` (`label`, `amount`, `width`, `rest_width`, `ai_width`, `ai_text`). `_ai_width` (línea 86) ya llena la barra cuando `ai_amount >= amount` y deja un tramo parcial si no; `ai_text` sale de `ui_messages.RESOLVED_WITH_AI_TEXT` («· {count} con IA», `ui_messages.py:308`).
- `routes_stats._resolved_bars` (`routes_stats.py:115`) usa `bar_rows` para la pantalla (porcentaje) y para el correo (px). No cambia en este plan.
- Pantalla: macro `bar_chart` de `stats.html:22-32`: un `rect.c-bar__fill` con `row.width` y encima, si `row.ai_width`, un `rect.c-bar__fill-ai`; la cifra es `strong.c-bar__value` más `span.c-bar__ai`. CSS en el bloque «Stats» de `styles/app.css:1206-1253` (`c-bar__fill-ai` usa `report-success`; `c-bar__ai` es texto `report-success` `600`). `test_tokens_css.py:210` ya prueba `report-success` como texto (4.5:1) y como relleno.
- Correo: macro `bar_chart` de `email_templates/stats_summary.html:26-42`: una celda `BAR_AI` con `ai_width`, otra `BAR` con `rest_width` y la cifra `BAR_VALUE` con un `span` `BAR_AI_VALUE`. Estilos en `email_style.py:137-158` (`_bar_style(color)` ya comparte la forma de la barra).
- Jinja usa el `Undefined` por defecto (no estricto): un atributo que falta se dibuja vacío. Lo evitamos igual: ninguna plantilla queda leyendo un campo que ya no existe.
- Documentación que describe el tramo verde: `README.md:138` y `README.md:173`; en `AGENTS.md`, «Correo (ruta)» (`BarRow`, `ai_width`, `ai_text`, `RESOLVED_WITH_AI_TEXT`, `BAR_AI_VALUE` y las pruebas manuales «tramo con IA en `/stats`» y «tramo con IA en el correo»), «Estadísticas tiene su bloque "Stats"» (`c-bar__fill-ai`, `c-bar__ai`), «Resumen de Jira en `stats.html`» (`bar_chart`) y «Dominio» (`PersonCount.agent_count`).

### Decisiones de diseño (fijas para todas las etapas)
- **Dónde vive la resta:** en la capa web, en `stats_jira_view` (una función nueva, `_person_rows`). El dominio no cambia sus cifras: `PersonCount.count` sigue siendo el total y `agent_count` sigue saliendo de la misma regla de atribución, así que la regla de persona no se duplica. El rótulo «Agente» es un texto de pantalla (`ui_messages.AGENT_ROW_LABEL`) y el dominio no importa `ui_messages`.
- **Orden sin duplicar:** el criterio de orden de `_by_person` se extrae a una función pública de `team_summary`, `person_order_key(name, count)`, que usan `_by_person` y `_person_rows`.
- **Cifra del agente:** la suma de los `agent_count` de las filas (igual a `agent_resolved_count`, pero tomada de las mismas filas para que la suma de todas las barras sea siempre «Tickets resueltos»).
- **Con o sin etiqueta:** si las filas traen `agent_count is None` (sin `JIRA_AGENT_LABEL` o sin Jira), las filas quedan como hoy y no hay fila «Agente».
- **Máquina de barras:** se reutiliza. `BarRow` conserva `width`, `rest_width` y `ai_width`: una fila de agente tiene `ai_width == width` y `rest_width == 0`; una de persona, al revés. Se quitan el tramo parcial, `ai_text`, `RESOLVED_WITH_AI_TEXT` y `CountRow.ai_amount` (que pasa a `agent: bool`). Las plantillas eligen el color por `row.ai_width` / `row.rest_width` (valores ya calculados en Python; no restan ni comparan).
- **Clases y estilos:** la pantalla conserva `c-bar__fill-ai` (el verde) y cambia `c-bar__ai` por el modificador `c-bar__value--ai` (cifra `report-success`, `700`). El correo conserva `BAR_AI` y redefine `BAR_AI_VALUE` como la cifra de la barra en verde (`BAR_VALUE` con el color `success`), con un ayudante compartido `_bar_value_style(color)`.

## Tandas

El tope de 8 archivos por tanda obliga a cuatro tandas: el cambio toca 9 archivos de código, 7 de pruebas y los dos de documentación.

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: las filas nuevas (8 archivos con pruebas y documentación) llenan el tope. |
| 2 | 2 | Va sola: la pantalla (7 archivos) no cabe junto al correo (sumaría 11). |
| 3 | 3 | Va sola: el correo (6 archivos) no cabe junto a la limpieza del modelo (sumaría 11). |
| 4 | 4 | Va sola: quita lo que dejaron muerto las etapas 2 y 3; su revisión depende de que las plantillas ya no lean `ai_text`. |

## Etapas

### Etapa 1 — Personas sin lo del agente y fila «Agente»
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** con `JIRA_AGENT_LABEL`, `by_person` pasa a tener una fila por persona con `count - agent_count` (las que quedan en 0 desaparecen) y una fila «Agente» con la suma de los `agent_count` (si es 0, no aparece), todas ordenadas por cantidad descendente y nombre con `person_order_key`. Sin tocar todavía la máquina de barras: la fila «Agente» lleva `ai_amount == amount`, así `_ai_width` ya llena su barra de verde, y las personas llevan `ai_amount=None` (barra azul entera). Transitorio hasta las etapas 2 y 3: la fila «Agente» todavía muestra «· N con IA».

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — extraemos `person_order_key(name: str, count: int) -> tuple[int, str]` (pública, con docstring) y `_by_person` la usa. Sin cambio de cifras.
- `src/radar_equipo/web/stats_jira_view.py` — `_person_rows(team) -> list[CountRow]` con la resta, la fila del agente y el orden; `build_jira_summary_view` la usa para `by_person`.
- `src/radar_equipo/web/ui_messages.py` — `AGENT_ROW_LABEL = "Agente"`.
- `tests/unit/test_stats_jira_view.py` — casos de `_person_rows` vía `build_jira_summary_view`.
- `tests/web/test_stats_team_summary_web.py` — las pruebas de barras por persona pasan a filas netas más la fila «Agente».
- `tests/web/test_stats_email_web.py` — lo mismo en el correo.

**Documentación (R-09):**
- `README.md` — líneas 138 y 173: por persona se descuentan los tickets del agente y el agente aparece como fila «Agente» con barra verde.
- `AGENTS.md` — «Dominio» (`PersonCount.agent_count`: lo consume `stats_jira_view._person_rows`; nueva `person_order_key`) y «Resumen de Jira en `stats.html`» / «Correo (ruta)»: `by_person` ya trae filas netas y la fila «Agente»; anotar el transitorio de «· N con IA» en la fila del agente.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`stats_jira_view`) y de componente/funcionales web (`/stats` y `/stats/summary.html` con `TestClient` y el doble de Jira de `tests/jira_fakes.py`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Ana 5 (2 del agente), Zoe 3 (0) → filas `[("Ana", 3), ("Zoe", 3), ("Agente", 2)]`; personas con `ai_amount=None`, la del agente con `ai_amount == 2`.
  - Orden: agente con más tickets que todas las personas → «Agente» primero; empate de cantidad → orden por nombre sin distinguir mayúsculas («Agente» antes de «Bruno» con la misma cifra).
  - Persona con todo resuelto por el agente (Ana 3, 3 del agente) → Ana no aparece; «Agente» 3.
  - Ningún ticket del agente (todos los `agent_count` en 0) → no hay fila «Agente» y las personas quedan con su `count`.
  - Sin etiqueta (`agent_count is None` en todas) → filas idénticas a las de hoy (`CountRow(name, count)`), sin «Agente».
  - Sin resueltos → `by_person` vacío (la pantalla y el correo muestran «Sin datos» como hoy).
  - La suma de `amount` de las filas es igual a la suma de `count` de `resolved_by_person`.
  - `/stats` con etiqueta: la fila «Agente» tiene un `rect.c-bar__fill-ai` a todo el ancho de su barra; la fila de una persona con tickets del agente ya no tiene `c-bar__fill-ai` ni «con IA» y su cifra es la neta.
  - Correo con etiqueta: la fila «Agente» tiene la celda `BAR_AI` con `width` igual al de su barra y sin celda `BAR`; la persona solo tiene la celda `BAR` y su cifra neta.
  - `/stats` y correo sin etiqueta: sin fila «Agente» y las barras como hoy.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_stats_jira_view.py tests/unit/test_team_summary.py tests/web/test_stats_team_summary_web.py tests/web/test_stats_email_web.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y `uv run diff-cover coverage.xml --compare-branch=e4cd3af --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- Con `JIRA_AGENT_LABEL`, `JiraSummaryView.by_person` trae cada persona con `count - agent_count`, omite las que quedan en 0 y suma una fila con rótulo `ui_messages.AGENT_ROW_LABEL` y la suma de los `agent_count`, omitida si es 0.
- Las filas se ordenan con `team_summary.person_order_key`, que también usa `_by_person` (no queda otra lambda de orden equivalente; R-10).
- Sin la etiqueta, `by_person` es igual al de hoy.
- La suma de las cifras de `by_person` es igual a la de `resolved_by_person`.
- `team_summary` no cambia ninguna cifra (las pruebas existentes de `test_team_summary.py` pasan sin tocarlas).
- En `/stats` y en el correo, las personas ya no tienen tramo verde y la fila «Agente» tiene la barra entera verde.
- Documentación al día: `README.md` (líneas 138 y 173) y `AGENTS.md` («Dominio», «Resumen de Jira en `stats.html`», «Correo (ruta)») describen las filas netas y la fila «Agente».

### Etapa 2 — Pantalla: barra de un solo color y cifra verde del agente
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** la macro `bar_chart` de `stats.html` dibuja un solo `rect` por fila: `c-bar__fill` con `rest_width` (si lo hay) o `c-bar__fill-ai` con `ai_width` (si lo hay). La cifra de la fila del agente es `strong.c-bar__value.c-bar__value--ai` (verde); quitamos el `span.c-bar__ai` y su regla CSS. Recompilamos `static/app.css`.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — macro `bar_chart` (dos ramas `{% if row.ai_width %}` para la clase de la cifra, sin comparar ni restar).
- `src/radar_equipo/web/styles/app.css` — bloque «Stats»: quitamos `.c-bar__ai`; agregamos `.c-bar__value--ai` (`color: var(--c-report-success)`, `font-weight: 700`).
- `src/radar_equipo/web/static/app.css` — recompilado con `uv run python tools/build_css.py`.
- `tests/web/test_app_css.py` — `.c-bar__value--ai` existe con esos valores y `.c-bar__ai` ya no.
- `tests/web/test_stats_team_summary_web.py` — un solo `rect` por fila y la cifra verde solo en «Agente».

**Documentación (R-09):**
- `AGENTS.md` — «Estadísticas tiene su bloque "Stats"» (`c-bar__value--ai` en lugar de `c-bar__ai`) y «Resumen de Jira en `stats.html`» (macro `bar_chart`: un `rect` por fila, sin «· N con IA» en la pantalla). Prueba manual «tramo con IA en `/stats`» marcada como reemplazada por la nueva de este plan (ver etapa 3).
- `README.md` — sin cambios de documentación — la etapa 1 ya describe la fila «Agente» verde; aquí solo cambia el color de su cifra, que el README ya da por verde.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: componente (HTML de `/stats`) y pruebas del CSS compilado (`tests/css_rules.py`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Fila «Agente» → un único `rect`, `class="c-bar__fill-ai"`, `width` = su `ai_width` %; cifra en `strong` con `c-bar__value c-bar__value--ai`; sin `span.c-bar__ai` ni «con IA».
  - Fila de persona → un único `rect.c-bar__fill` con `width` = `rest_width` %; cifra en `strong.c-bar__value` sin `--ai`.
  - Fila con cifra 0 (por día sin resueltos) → sin `rect`, cifra «0» en `c-bar__value`.
  - Sin etiqueta → ninguna fila tiene `c-bar__fill-ai` ni `c-bar__value--ai`.
  - CSS: `.c-bar__value--ai` tiene `color: var(--c-report-success)` y `font-weight: 700`; no hay regla `.c-bar__ai`; `.c-bar__fill-ai` sigue con `fill: var(--c-report-success)`.
  - `tests/unit/test_build_css.py` y `tests/web/test_template_classes.py` pasan (sello al día y clases existentes).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y luego `uv run python -m pytest tests/web/test_app_css.py tests/web/test_stats_team_summary_web.py tests/unit/test_build_css.py tests/web/test_template_classes.py tests/web/test_tokens_css.py`
- Suite completa con cobertura, `diff-cover` contra la base de la tanda, `ruff` y `mypy`.

**Lista para aprobar cuando:**
- Cada fila de `/stats` tiene a lo sumo un `rect` y la fila «Agente» tiene la barra y la cifra en verde (`report-success`).
- `stats.html` no menciona `ai_text` ni `c-bar__ai`; `styles/app.css` no tiene `.c-bar__ai` y su único CSS nuevo está en el bloque «Stats».
- `static/app.css` está recompilado y `test_build_css.py` pasa.
- Documentación al día: `AGENTS.md` describe `c-bar__value--ai` y la nueva macro `bar_chart` (README sin cambios — motivo indicado arriba).

### Etapa 3 — Correo: barra de un solo color y cifra verde del agente
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** la macro `bar_chart` del correo deja de dibujar el `span` «· N con IA» y elige el estilo de la cifra: `BAR_AI_VALUE` si hay `row.ai_width`, si no `BAR_VALUE`. En `email_style.py`, `BAR_AI_VALUE` pasa a ser la cifra de la barra en verde: extraemos `_bar_value_style(color)` y `BAR_VALUE = _bar_value_style(PALETTE["primary"])`, `BAR_AI_VALUE = _bar_value_style(PALETTE["success"])`. Las celdas de barra (`BAR_AI` con `ai_width`, `BAR` con `rest_width`) no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_templates/stats_summary.html` — macro `bar_chart`.
- `src/radar_equipo/web/email_style.py` — `_bar_value_style` y las dos constantes.
- `tests/unit/test_email_style.py` — `BAR_AI_VALUE` igual a `BAR_VALUE` salvo el color (`success`), con su par de contraste.
- `tests/web/test_stats_email_web.py` — cifra verde solo en «Agente» y sin «con IA».

**Documentación (R-09):**
- `AGENTS.md` — «Correo (ruta)»: `bar_chart` sin `span`, `BAR_AI_VALUE` como cifra verde de la fila del agente; quitamos el transitorio anotado en la etapa 1. Las pruebas manuales «tramo con IA en `/stats`» y «tramo con IA en el correo» se reemplazan por una sola «fila Agente en resueltos por persona» (abajo).
- `README.md` — sin cambios de documentación — la etapa 1 ya describe el correo con la fila «Agente» verde.

Prueba manual pendiente del usuario que se deja en `AGENTS.md` (`uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): abrir `/stats` (Mes actual); en «Tickets resueltos por persona», una persona con tickets etiquetados muestra solo los suyos sin el agente en azul, la fila «Agente» tiene la barra y la cifra verdes y ocupa su lugar por cantidad, y la suma de las cifras es «Tickets resueltos»; tema oscuro: verde, azul y texto se leen; ancho de móvil: la cifra no se corta; «Exportar resumen para correo», abrir en el navegador, copiar y pegar en Gmail y Outlook: lo mismo (en Outlook se aceptan esquinas cuadradas); sin `JIRA_AGENT_LABEL` y reiniciando: no hay fila «Agente» y las personas muestran su total.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`email_style`) y de componente/funcionales web (`/stats/summary.html`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Fila «Agente» → celda de cifra con `style` = `BAR_AI_VALUE`, sin `span` y sin «con IA».
  - Fila de persona y filas por día → celda de cifra con `BAR_VALUE`.
  - `BAR_AI_VALUE` y `BAR_VALUE` comparten todas las propiedades salvo `color`; `BAR_AI_VALUE` usa `PALETTE["success"]` y su par (`success` sobre el fondo del correo) está en `CONTRAST_PAIRS`.
  - Las pruebas generales de `test_email_style.py` (sin hex fuera de `PALETTE`, sin comillas, todo color de texto con su par) siguen pasando.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_style.py tests/web/test_stats_email_web.py`
- Suite completa con cobertura, `diff-cover`, `ruff` y `mypy`.

**Lista para aprobar cuando:**
- En el correo, la fila «Agente» tiene la barra (`BAR_AI`) y la cifra (`BAR_AI_VALUE`) verdes y ninguna fila muestra «con IA».
- `stats_summary.html` no menciona `ai_text`; `BAR_VALUE` y `BAR_AI_VALUE` salen de `_bar_value_style` (sin estilo repetido, R-10).
- Documentación al día: `AGENTS.md` («Correo (ruta)») describe la cifra verde de la fila «Agente», ya no menciona el transitorio y trae la prueba manual nueva en lugar de las dos del tramo con IA.

### Etapa 4 — Quitar el tramo parcial y el texto «con IA» del modelo
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** con las plantillas ya sin `ai_text`, limpiamos lo que quedó muerto. `CountRow.ai_amount` pasa a `agent: bool = False` (la fila «Agente» de `_person_rows` lo lleva en `True`). En `email_view`, `_ai_width` devuelve `width` si `row.agent` y 0 si no (sin tramo parcial ni el ajuste `[1, width - 1]`), `BarRow` pierde `ai_text` y se borra `ui_messages.RESOLVED_WITH_AI_TEXT`. Sin cambio visible.

**Archivos que se tocan:**
- `src/radar_equipo/web/stats_jira_view.py` — `CountRow.agent` y `_person_rows`.
- `src/radar_equipo/web/email_view.py` — `BarRow` (docstring incluida), `_ai_width`, `_bar_row` y docstring de `bar_rows`.
- `src/radar_equipo/web/ui_messages.py` — se borra `RESOLVED_WITH_AI_TEXT`.
- `tests/unit/test_email_view.py` — casos con `agent` en lugar de `ai_amount`; se borran los del tramo parcial y del texto.
- `tests/unit/test_stats_jira_view.py` — la fila del agente lleva `agent=True` y las personas `agent=False`.

**Documentación (R-09):**
- `AGENTS.md` — «Correo (ruta)»: `BarRow` (`width`, `rest_width`, `ai_width`; `ai_width == width` en la fila del agente y 0 en las demás), `CountRow.agent`; sin `ai_text`, `ai_amount` ni `RESOLVED_WITH_AI_TEXT`.
- `README.md` — sin cambios de documentación — refactor interno sin efecto visible.

**Pruebas:**
- TDD: sí (las pruebas nuevas usan `CountRow(..., agent=True)` y fallan con `TypeError: unexpected keyword argument 'agent'`).
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `bar_rows([CountRow("Agente", 4, agent=True), CountRow("Ana", 2)], 100)` → agente `width=100, ai_width=100, rest_width=0`; Ana `width=50, ai_width=0, rest_width=50`.
  - Fila del agente con cifra mínima frente a un máximo grande → `ai_width == width == BAR_MIN_WIDTH`, `rest_width == 0`.
  - Fila del agente con cifra 0 (no debería llegar, borde) → `width == ai_width == rest_width == 0`.
  - `BarRow` no tiene el campo `ai_text` (`"ai_text" not in BarRow._fields`) y `ui_messages` no tiene `RESOLVED_WITH_AI_TEXT`.
  - `build_jira_summary_view` con etiqueta → la fila «Agente» con `agent=True`, personas con `agent=False`; sin etiqueta → todas `agent=False`.
  - Las pruebas web de las etapas 1 a 3 siguen pasando sin tocarlas.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_view.py tests/unit/test_stats_jira_view.py`
- `grep -rn "ai_text\|ai_amount\|RESOLVED_WITH_AI_TEXT" src tests` no devuelve nada.
- Suite completa con cobertura, `diff-cover`, `ruff` y `mypy`.

**Lista para aprobar cuando:**
- `src/` y `tests/` no mencionan `ai_text`, `ai_amount` ni `RESOLVED_WITH_AI_TEXT`, y `_ai_width` no tiene tramo parcial.
- `/stats` y el correo se ven igual que al cerrar la etapa 3 (pruebas web sin cambios y en verde).
- Documentación al día: `AGENTS.md` describe `BarRow` y `CountRow.agent` sin los campos borrados (README sin cambios — refactor interno).

## Riesgos y cosas a vigilar
- Una persona del catálogo llamada «Agente» → dos filas con el mismo rótulo. Lo aceptamos (los nombres son de personas); si molesta, se cambia el texto de `AGENT_ROW_LABEL`.
- Entre las etapas 1 y 3 la fila «Agente» muestra «· N con IA» en la pantalla o el correo. Es transitorio y queda anotado en `AGENTS.md` hasta la etapa 3; no se publica la rama a mitad.
- El orden cambia: una persona puede bajar de lugar al descontar al agente. Es lo pedido; las pruebas fijan el orden con cifras netas.
- Recompilar `static/app.css` en la etapa 2: si alguien toca otra plantilla en paralelo, `test_build_css.py` lo avisa.

## Fuera de alcance
- Cambiar las cifras del dominio (`resolved_by_person`, `agent_resolved_count`) o `/stats/summary.json`.
- La tarjeta «Tickets resueltos por agentes» y la grilla «Tickets resueltos por agente»: no cambian.
- «Tickets resueltos por día»: sigue sin agente.
- Renombrar `c-bar__fill-ai`, `ai_width` o `BAR_AI` a «agent»: se conservan para reutilizar la máquina actual.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261128_agente-en-resueltos-por-persona.md`.
- Tanda 1 (E1): base `c3224ea` · E1 APROBADA (reviewer 0.90, test-reviewer 0.94) · cobertura global 99,87 % · tiempos en el reporte. Menores: una persona llamada «Agente» se confundiría con la fila del agente (improbable); `team_summary.py:488` podría usar `person_order_key`; la prueba del correo de la fila «Agente» usa `startswith("3")` por el transitorio «· N con IA»: **endurecer a igualdad exacta en E2/E3**; anchos literales del correo dependen de `BAR_MAX_WIDTH`.
- Tanda 2 (E2): base `9219ce4` · E2 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 99,87 % · tiempos en el reporte. Menores: `AGENTS.md:123` («Correo (ruta)») aún dice que la pantalla usa `ai_text` (**corregir en E4**); pruebas de ausencia por subcadena.
- Tanda 3 (E3): base `e279209` · E3 APROBADA (reviewer 0.91, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. Desvío aceptado: la cifra del correo se elige con `{% if row.ai_width %}` y dos `<td>` (la regla del correo exige `style="{{ email_style.X }}"` literal). Menores para E4: `AGENTS.md` «Correo (ruta)» aún describe «la barra en dos celdas» y menciona `ai_text` en `BarRow`; README línea 173 podría decir que la cifra del agente también es verde.
- Tanda 4 (E4): base `77af238` · E4 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. README cambió por encargo del orquestador (menor de E3: la cifra de «Agente» también es verde). Menores: 🟢 con prefijo `refactor`; docstring de `BarRow` dice «the two parts»; `ai_width` conserva su nombre. Pendiente: prueba manual del usuario (pantalla, tema oscuro, móvil y correo en Gmail/Outlook).
