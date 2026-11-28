# stats-semana-y-tickets-agente — Estadísticas parte en la semana actual y lista los tickets resueltos por agente

**Rama sugerida:** `feature/stats-semana-y-tickets-agente` (ya creada desde `main`, `d724986`)
**Fecha:** 2026-11-28
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Dos cambios en Estadísticas. Primero, al abrir `/stats` (o descargar el correo o el JSON) sin elegir
período se muestra la **Semana actual**, no el Mes actual. Segundo, justo debajo de «Tickets resueltos
por persona» aparece una grilla nueva, **«Tickets resueltos por agente»**, con las claves de los tickets
que cuenta la tarjeta «Tickets resueltos por agentes», cada una con su enlace a Jira, cinco por fila. La
grilla también va en el correo (`/stats/summary.html`).

## Lo que sabemos hoy

- Período por defecto (`src/radar_equipo/web/routes_stats.py`):
  - `DEFAULT_PERIOD = periods.RecordPeriod.CURRENT_MONTH` (`:45`).
  - Lo usan `_resolve_period` (`:76`, que sirve a `/stats`, `/stats/summary.html` y `/stats/summary.json`
    vía `_run_for_period`) y `load_stats_page` (`:193`, el período que se pinta en el selector y el
    subtítulo del correo). Cambiar la constante cubre las tres rutas.
  - Los docstrings dicen «blank means the current month» (`:70`, `:183`, `show_stats`).
  - Pruebas que fijan el mes por defecto: `tests/web/test_stats_web.py:83`, `:200`, `:214`;
    `tests/web/test_stats_email_web.py:252` (`MONTH_FILENAME`); `tests/web/test_stats_summary_web.py:141`
    y `:148` (el JSON sin período y con `from`/`to` ignorados). Las demás pasan `period` explícito y no
    cambian.
  - Documentación: `README.md:120-121` («por defecto, Mes actual») y `AGENTS.md`, «Dominio» (períodos:
    «por defecto `current_month`»).
- Tickets resueltos por agentes (`src/radar_equipo/jira/team_summary.py`):
  - `_labeled_keys` (`:196`) devuelve el `set` de claves no desestimadas con la etiqueta (`has_label`).
  - `build_team_summary` (`:552-556`) calcula `agent_resolved_count = len(_labeled_keys(counted_tickets))`
    solo con `agent_label` y `tickets_resolved` disponible; si no, `None`.
  - `_Resolved` (`:139`) guarda el issue y su día de resolución en Santiago.
- Vista (`src/radar_equipo/web/stats_jira_view.py`): `JiraSummaryView` (`:121`) es un `NamedTuple` que se
  arma por posición en la rama sin Jira (`:375`) y por nombre en el resto. `StoryRowView` ya resuelve
  `browse_url(base_url, clave)` (`:336`). `show_resolved` vale `tickets_resolved` disponible.
- Pantalla (`src/radar_equipo/web/templates/stats.html:91-103`): «por día» y «por persona» son
  `section.c-card` con `h2.c-stats-heading`, dentro de `{% if jira_summary.show_resolved %}`. Historias
  finalizadas dibuja la clave como `<a href target="_blank" rel="noopener noreferrer">` (`:116`).
- `tables.table(headers=(), ...)` (`components/tables.html`) no dibuja `thead` sin `headers`: sirve para
  la grilla sin encabezado y respeta «toda tabla se dibuja con `tables.table`».
- Correo (`src/radar_equipo/web/email_templates/stats_summary.html:115-127`): los bloques «por día» y «por
  persona» también van dentro de `{% if jira_summary.show_resolved %}`. Las tablas usan
  `email_style.TABLE` y `TD`. La ruta ya pasa `jira_summary` entero: no hace falta tocar
  `export_summary_html`.
- `email_style._NORMAL_TEXT_PAIRS` ya trae `primary` sobre `surface` (4.5:1): un enlace azul sobre la celda
  blanca tiene su par.
- `tests/web/test_stats_email_web.py:105` prohíbe `class=`, `<style>`, `hx-`, etc.; un `href` no está
  prohibido, pero `AGENTS.md` («Correo (ruta)») enumera los atributos permitidos y hay que sumarlo.
- Precedentes: `docs/plans/tickets-resueltos-agente.md` y `docs/plans/resueltos-ia-por-persona.md`
  (mismo reparto: cálculo puro primero, pantalla sola y correo solo, por la prueba manual).

## Decisiones de diseño (fijas para todas las etapas)

1. **Lista de claves en el dominio.** `TeamSummary` gana `agent_resolved_keys: tuple[str, ...] | None = None`.
   Se arma a partir de `_labeled_keys` (sin copiar la regla «no desestimado y con etiqueta») filtrando
   `counted_tickets`, sin repetidos. `agent_resolved_count` pasa a ser `len(agent_resolved_keys)`, así
   la tarjeta y la grilla nunca difieren. Ambas son `None` en los mismos casos.
2. **Orden estable:** por día de resolución en Santiago ascendente (`_Resolved.day`) y, a igual día, por
   clave en orden natural: prefijo de proyecto y luego número por longitud y texto (`LLT-9` antes que
   `LLT-10`), sin convertir a entero para no fallar con claves raras. Lo hace un ayudante con nombre
   (por ejemplo `_issue_key_order`).
3. **Filas en Python.** `stats_jira_view` arma las filas: `AGENT_KEYS_PER_ROW = 5`, `KeyLink(NamedTuple)`
   con `issue_key` y `url` (de `browse_url`), y una función pura `key_rows(keys, base_url, per_row)` que
   devuelve tuplas de largo fijo `per_row`, con `None` en las casillas sobrantes de la última fila.
   `JiraSummaryView` gana, al final y con valor por defecto, `show_agent_keys: bool = False` y
   `agent_key_rows: tuple[tuple[KeyLink | None, ...], ...] = ()`. La plantilla no cuenta, no parte filas y
   no compara: solo pregunta `{% if cell %}`.
4. **Cuándo se ve.** `show_agent_keys` es verdadero solo con Jira, con `JIRA_AGENT_LABEL` y con
   `tickets_resolved` disponible (`agent_resolved_keys is not None`). La grilla vive dentro del bloque
   `show_resolved`, igual que «por día» y «por persona».
   - Sin tickets etiquetados: el título y «Sin datos» (`NO_DATA_TEXT`).
   - Si `tickets_resolved` falla, la grilla desaparece junto con «por día» y «por persona»: el error ya
     está en las alertas del Resumen de Jira y la tarjeta muestra «—». No se agrega aviso nuevo.
   - Sección truncada: muestra lo recibido (el aviso de truncado ya existe).
5. **Título:** `ui_messages.AGENT_RESOLVED_KEYS_HEADING = "Tickets resueltos por agente"` (en singular,
   tal como lo pidió el usuario; la tarjeta sigue diciendo «por agentes»).
6. **Pantalla:** `section.c-card[aria-labelledby=stats-agent-keys-heading]` con
   `h2#stats-agent-keys-heading.c-stats-heading` y `tables.table()` sin `headers` (sin `thead`). Cada
   casilla es `td.c-nowrap` con `<a href target="_blank" rel="noopener noreferrer">clave</a>`; la vacía es
   `<td></td>`. **Sin CSS nuevo:** `c-table` ya da celdas, franjas y el desplazamiento horizontal en móvil
   (`c-table-wrap`); solo se recompila `static/app.css` porque cambia el sello de las plantillas.
7. **Correo:** bloque nuevo tras «por persona», con `SECTION_HEADING`, una tabla `email_style.TABLE`, celdas
   `email_style.TD` y el enlace `<a href="…" style="{{ email_style.KEY_LINK }}">` (constante nueva:
   color `primary`, `font-weight: 600`; el par `primary`/`surface` ya existe). Las casillas vacías son
   `<td style="{{ email_style.TD }}"></td>` para mantener la línea de la fila. Sin `target`, sin `class`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Cambios chicos sin decisión ni prueba manual que tocan archivos distintos (período en la ruta; lista de claves en el dominio): 8 archivos, ≈ 150 líneas. |
| 2 | 3 | Va sola: necesita prueba manual del usuario en pantalla (tema claro y oscuro, ancho de móvil). |
| 3 | 4 | Va sola: necesita prueba manual del usuario pegando el correo en Gmail y Outlook. |

## Etapas

### Etapa 1 — Semana actual por defecto en Estadísticas
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** cambiamos `DEFAULT_PERIOD` a `RecordPeriod.CURRENT_WEEK`. Así `/stats`,
`/stats/summary.html` y `/stats/summary.json` sin `period` (o con `period` vacío) usan la semana ISO
actual (lunes a domingo, día de Santiago). Actualizamos los docstrings que dicen «current month».

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — `DEFAULT_PERIOD` y docstrings de `_resolve_period`,
  `load_stats_page` y `show_stats`.
- `tests/web/test_stats_web.py` — las pruebas del período por defecto (`:83`, `:200`, `:214`) esperan
  `current_week`.
- `tests/web/test_stats_email_web.py` — `test_blank_period_is_the_current_month` pasa a semana (nombre de
  archivo `resumen_<lunes>_<domingo>.html` y subtítulo «Semana actual · …»).
- `tests/web/test_stats_summary_web.py` — el JSON sin período y con `from`/`to` ignorados da las fechas de
  la semana.

**Documentación (R-09):**
- `README.md` — sección de Estadísticas (`:120-121`): «por defecto, Semana actual»; revisar cualquier otra
  mención del período por defecto del correo o del JSON.
- `AGENTS.md` — «Dominio», párrafo de períodos: «por defecto `current_week`».

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`).
- Crítica: no.
- Casos de prueba (se escriben primero; con el reloj de las pruebas en el viernes 20 de noviembre de 2026,
  la semana va del lunes 16 al domingo 22):
  - `GET /stats` sin parámetros → `200` y el selector marca `current_week`.
  - `GET /stats?period=` → `200` y `current_week`.
  - `GET /stats?from=hola&to=2020-01-01` → `200` y `current_week` (parámetros ignorados).
  - `GET /stats?period=current_month` → sigue marcando `current_month` (caracterización de que el mes se
    puede elegir).
  - `GET /stats/summary.html?period=` → `content-disposition` con `resumen_2026-11-16_2026-11-22.html` y
    subtítulo «Semana actual · …».
  - `GET /stats/summary.json` sin período → `resumen_<lunes>_<domingo>.json` de la semana del reloj de la
    prueba; con `from`/`to` basura, lo mismo.
  - `GET /stats?period=all` → sigue en `400` (borde: el valor por defecto no abre períodos no ofrecidos).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_web.py tests/web/test_stats_email_web.py tests/web/test_stats_summary_web.py`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- A mano: `uv run radar-equipo`, abrir `/stats` y ver «Semana actual» en el selector.

**Lista para aprobar cuando:**
- `routes_stats.DEFAULT_PERIOD` es `RecordPeriod.CURRENT_WEEK` y no queda ningún docstring que diga que el
  vacío es el mes.
- `/stats`, `/stats/summary.html` y `/stats/summary.json` sin `period` usan lunes a domingo de la semana
  actual; con `period=current_month` siguen mostrando el mes.
- Ninguna prueba sigue afirmando que el valor por defecto es el mes.
- Documentación al día: `README.md` (Estadísticas) y `AGENTS.md` («Dominio», períodos) dicen que el
  período por defecto es la Semana actual.

### Etapa 2 — Lista de claves resueltas por agente en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos `TeamSummary.agent_resolved_keys` (decisiones 1 y 2) y hacemos que
`agent_resolved_count` salga de su largo. No cambia nada visible.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — campo nuevo en `TeamSummary`, ayudante que ordena las claves
  (reutiliza `_labeled_keys`) y ayudante de orden natural de clave; `build_team_summary` y su docstring.
- `tests/unit/test_team_summary.py` — casos nuevos.

**Documentación (R-09):**
- `AGENTS.md` — «Dominio», viñeta «Tickets resueltos por agentes» de `build_team_summary`: describe
  `agent_resolved_keys` (mismas claves que la cifra, orden por día y clave natural, `None` en los mismos
  casos). `README.md` sin cambios de documentación — no hay efecto visible todavía.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Con `agent_label` y tres tickets resueltos en el período, dos etiquetados → `agent_resolved_keys`
    trae esas dos claves y `agent_resolved_count == 2`.
  - Orden: etiquetados resueltos el 18 (`LLT-10`), el 17 (`LLT-30`) y el 18 (`LLT-9`) → `("LLT-30",
    "LLT-9", "LLT-10")`.
  - Un etiquetado desestimado → no está en la lista.
  - Un etiquetado resuelto fuera del período → no está.
  - Etiqueta con otras mayúsculas y espacios (`" llt_agent_resolved "`) → cuenta; subcadena
    (`LLT_Agent_Resolved_old`) → no cuenta.
  - La misma clave dos veces en la sección → aparece una vez.
  - Sin etiquetados → `()` y cifra `0`.
  - Sin `agent_label` → `None` y `agent_resolved_enabled` falso.
  - `tickets_resolved` con error o sin Jira → `None` (lista y cifra).
  - Sección truncada → lista lo recibido.
  - Las pruebas existentes de `agent_resolved_count` siguen pasando (la cifra es el largo de la lista).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `TeamSummary.agent_resolved_keys` existe, con valor por defecto `None`, y en cada caso
  `agent_resolved_count == len(agent_resolved_keys)` o ambos son `None`.
- La regla «no desestimado y con etiqueta» vive solo en `_labeled_keys` (no hay una copia nueva).
- El orden es por día de resolución y luego por clave natural (`LLT-9` antes que `LLT-10`), y no hay
  claves repetidas.
- Documentación al día: `AGENTS.md` («Dominio», `build_team_summary`) describe `agent_resolved_keys`.

### Etapa 3 — Grilla «Tickets resueltos por agente» en la pantalla
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** armamos las filas de 5 en `stats_jira_view` (decisión 3) y las dibujamos en
`stats.html` debajo de «por persona» (decisiones 4 a 6).

**Archivos que se tocan:**
- `src/radar_equipo/web/ui_messages.py` — `AGENT_RESOLVED_KEYS_HEADING`.
- `src/radar_equipo/web/stats_jira_view.py` — `AGENT_KEYS_PER_ROW`, `KeyLink`, `key_rows`, campos nuevos de
  `JiraSummaryView` y su armado en `build_jira_summary` (también la rama sin Jira).
- `tests/unit/test_stats_jira_view.py` — casos de `key_rows` y de los campos nuevos.
- `src/radar_equipo/web/templates/stats.html` — la sección nueva.
- `src/radar_equipo/web/static/app.css` — recompilado (`uv run python tools/build_css.py`; solo cambia el
  sello, porque no hay clases nuevas).
- `tests/web/test_stats_team_summary_web.py` — casos de la pantalla.

**Documentación (R-09):**
- `README.md` — sección de Estadísticas: la grilla nueva, qué muestra y que solo aparece con
  `JIRA_AGENT_LABEL`.
- `AGENTS.md` — «Resumen de Jira en `stats.html`»: la sección `stats-agent-keys-heading` tras «por persona»
  (`tables.table` sin encabezado, `td.c-nowrap`, enlace con `target`/`rel`, casillas vacías, «Sin datos»,
  oculta si falla `tickets_resolved`), `key_rows`/`AGENT_KEYS_PER_ROW`/`KeyLink` en `stats_jira_view`; y la
  prueba manual pendiente del usuario (abajo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (vista) y de componente (HTML de `/stats` con `TestClient` y
  `tests/html_tree.py`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `key_rows([], url, 5)` → `[]`.
  - 5 claves → una fila de 5 `KeyLink`, sin `None`.
  - 7 claves → dos filas; la segunda con 2 `KeyLink` y 3 `None`; todas las filas miden 5.
  - 10 claves → dos filas completas (borde: múltiplo exacto).
  - La URL de cada `KeyLink` es `browse_url(base_url, clave)`.
  - `build_jira_summary` con `agent_resolved_keys=None` → `show_agent_keys` falso; con `()` → verdadero y
    sin filas; sin Jira → falso.
  - `/stats` con `JIRA_AGENT_LABEL` y 7 tickets etiquetados → `section[aria-labelledby=stats-agent-keys-heading]`
    justo después de la de «por persona», con `h2.c-stats-heading` «Tickets resueltos por agente», una tabla
    sin `thead`, 2 filas de 5 `td`, 7 enlaces con `href` a `<base>/browse/<clave>`, `target="_blank"` y
    `rel="noopener noreferrer"`, en el orden de la decisión 2, y 3 `td` vacíos.
  - Con la etiqueta y sin etiquetados → el título y «Sin datos», sin tabla.
  - Sin `JIRA_AGENT_LABEL` → no hay sección.
  - Sin Jira → no hay sección.
  - `tickets_resolved` falla → no hay sección (y tampoco «por día» ni «por persona»).
  - Un cambio de período con HTMX (`HX-Request`) trae la sección dentro de `#stats-results`.
  - `tests/web/test_template_classes.py` y `tests/unit/test_build_css.py` siguen pasando (sin clases nuevas,
    sello al día).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py`
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=<base de la tanda> --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`.
- Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): abrir
  `/stats` (Semana actual) y ver la grilla bajo «Tickets resueltos por persona», con 5 claves por fila y
  casillas vacías al final; pulsar una clave y comprobar que abre el ticket en otra pestaña; contrastar la
  cantidad de claves con la tarjeta «Tickets resueltos por agentes»; cambiar al tema oscuro y comprobar
  que se lee; achicar a ancho de móvil y comprobar que la tabla se desplaza dentro de su recuadro sin
  desplazar la página.

**Lista para aprobar cuando:**
- Con `JIRA_AGENT_LABEL`, `/stats` muestra «Tickets resueltos por agente» justo debajo de «Tickets
  resueltos por persona», con las mismas claves que cuenta la tarjeta, 5 por fila, enlazadas a Jira con
  `target="_blank"` y `rel="noopener noreferrer"`, y las casillas sobrantes vacías.
- Sin etiquetados muestra «Sin datos»; sin la etiqueta, sin Jira o con `tickets_resolved` caído no hay
  sección.
- La plantilla no cuenta, no parte filas ni compara: recorre `jira_summary.agent_key_rows`.
- La tabla usa `tables.table` sin encabezado y `styles/app.css` no cambia; `static/app.css` está
  recompilado y `test_build_css.py` pasa.
- Documentación al día: `README.md` (Estadísticas) y `AGENTS.md` («Resumen de Jira en `stats.html`», con
  la prueba manual pendiente) describen la grilla.

### Etapa 4 — Grilla «Tickets resueltos por agente» en el correo
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** agregamos al correo el bloque de la grilla tras «por persona» (decisión 7),
leyendo las mismas `jira_summary.agent_key_rows`. La ruta no cambia.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_style.py` — constante `KEY_LINK`.
- `src/radar_equipo/web/email_templates/stats_summary.html` — el bloque nuevo (`block()`, `h2` con
  `SECTION_HEADING`, tabla `TABLE`, celdas `TD`, enlaces `KEY_LINK`, o `NOTE` con «Sin datos»).
- `tests/web/test_stats_email_web.py` — casos del correo (y `SCREEN_HEADINGS` u orden de bloques si aplica).
- `tests/unit/test_email_style.py` — solo si hace falta fijar el par del enlace (lo descubre sola; ver
  abajo).

**Documentación (R-09):**
- `README.md` — sección del botón «Exportar resumen para correo»: la grilla entra en el orden de bloques.
- `AGENTS.md` — «Correo (ruta)»: el bloque nuevo en la lista de bloques, `KEY_LINK`, y que `<a>` admite
  `href` (el único atributo nuevo, además de `style`); la prueba manual pendiente del usuario (abajo).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: de componente (HTML del correo con `TestClient`) y unitarias (estilos).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Con `JIRA_AGENT_LABEL` y 7 etiquetados → el `h2` «Tickets resueltos por agente» con `SECTION_HEADING`
    va justo después del de «Tickets resueltos por persona»; la tabla tiene 2 filas de 5 `td` con
    `style="{{ TD }}"`, 7 `<a href="<base>/browse/<clave>" style="KEY_LINK">` en el orden de la decisión 2
    y 3 celdas vacías.
  - Sin etiquetados → título y `<p style="NOTE">Sin datos</p>`.
  - Sin `JIRA_AGENT_LABEL`, sin Jira o con `tickets_resolved` caído → el bloque no aparece.
  - Las pruebas generales siguen pasando con el bloque presente: todo `style=` es una constante de
    `email_style`, sin `class=`, `target`, hex ni `|safe`.
  - `test_email_style.py`: `KEY_LINK` se descubre como estilo, su color es de `PALETTE` y tiene par
    (`primary` sobre `surface`, 4.5:1).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_email_web.py tests/unit/test_email_style.py`
- Suite completa con cobertura y `diff-cover` sobre la base de la tanda; `ruff` y `mypy`.
- Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real con `JIRA_AGENT_LABEL`): en
  `/stats` pulsar «Exportar resumen para correo», abrir el archivo en el navegador, seleccionar todo,
  copiar y pegar en un borrador de Gmail y otro de Outlook; comprobar que la grilla sale bajo «Tickets
  resueltos por persona», con 5 claves por fila, las casillas vacías conservan la línea de la fila y
  cada clave abre su ticket en Jira.

**Lista para aprobar cuando:**
- Con `JIRA_AGENT_LABEL` el correo trae el bloque tras «por persona» con las mismas claves y el mismo
  reparto que la pantalla, enlazadas a Jira.
- Sin etiquetados muestra «Sin datos»; sin la etiqueta, sin Jira o con `tickets_resolved` caído no hay
  bloque.
- La plantilla solo usa `style="{{ email_style.X }}"` y `href`; `KEY_LINK` pasa las reglas de contraste.
- Documentación al día: `README.md` (correo) y `AGENTS.md` («Correo (ruta)», con la prueba manual
  pendiente) describen el bloque y el atributo `href`.

## Riesgos y cosas a vigilar

- Pruebas que asumían el mes sin decirlo (por ejemplo, que esperan registros del día 1 al abrir `/stats`
  sin período) → la etapa 1 corre toda la suite; si alguna se rompe por el cambio de defecto, se le pasa
  `period=current_month` explícito o se actualiza la expectativa, nunca se salta.
- La cifra de la tarjeta y la grilla se desalinean → la cifra sale del largo de la lista (decisión 1) y
  hay prueba que lo fija.
- Tabla sin encabezado y lectores de pantalla → la sección se titula con `aria-labelledby` y las
  casillas son enlaces con texto; sin `thead` no hay encabezados falsos.
- Enlaces en el correo bloqueados por el cliente de correo → son `href` simples a Jira; se revisa en la
  prueba manual.
- Muchas claves (por ejemplo un año) → la grilla crece en filas; no hay tope, igual que Historias
  finalizadas. Si molesta, se decide después (fuera de alcance).

## Fuera de alcance

- Cambiar el período por defecto de Registros (sigue en `all`) o de Incidencias.
- Cambiar el texto de la tarjeta «Tickets resueltos por agentes».
- Tope o paginación de la grilla, y mostrar resumen o asignado junto a la clave.
- `/stats/summary.json` no gana las claves por agente (solo cambia su período por defecto).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261128_stats-semana-y-tickets-agente.md`.
- Tanda 1 (E1, E2): base `d13f290` · E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · E2 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. Menores: `test_an_unusual_key_does_not_break_the_ordering` compara solo como conjunto; README podría decir que la semana llega hasta el domingo; `test_stats_still_lets_the_user_pick_the_current_month` pasa en el 🔴 como caracterización.
- Tanda 2 (E3): base `7df9b46` · E3 APROBADA (reviewer 0.88, test-reviewer 0.93) · cobertura global 99,87 % · tiempos en el reporte. Menores: frase de `AGENTS.md:199` con un «una» suelto (se corrige en E4); el 🟢 cambió un docstring de prueba; el relleno de `key_rows` usa tupla por número negativo (correcto, poco evidente). Pendiente: prueba manual del usuario en pantalla.
- Tanda 3 (E4): base `4e3f207` · E4 APROBADA (reviewer 0.88, test-reviewer 0.95) · cobertura global 99,87 % · tiempos en el reporte. Incluye el menor de E3 (`fa95ee0`). Desvío aceptado por el orquestador: `KEY_LINK` es `primary` subrayado en vez de `primary` con `font-weight: 600` (decisión 7); el subrayado marca mejor el enlace en un correo. Menores: sin prueba de borde con 5 o 10 claves en el correo; literal «Sin datos en el período.» en la prueba. Pendiente: pruebas manuales del usuario (pantalla y correo en Gmail/Outlook).
