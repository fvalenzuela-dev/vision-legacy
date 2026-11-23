# exportar-resumen-html — Exportar el resumen de Estadísticas en HTML para correo

**Rama sugerida:** `feature/exportar-resumen-html` (ya creada desde `main` en 96a20c0)
**Fecha:** 2026-11-22
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Hoy, en Estadísticas, el botón «Exportar resumen (JSON)» descarga un archivo que nadie puede pegar en
un correo. Lo reemplazamos por una descarga `.html` autónoma, con estilos en línea y tablas simples:
el usuario la abre en el navegador, copia todo y lo pega en Outlook o Gmail sin perder el formato.
El archivo trae las mismas cifras que la pantalla para el período elegido. `/stats/summary.json`
sigue existiendo (contrato de la fase 2); solo pierde su botón.

## Lo que sabemos hoy
- `show_stats` (`src/radar_equipo/web/routes_stats.py:119`) valida el período con `_load_report`,
  pide `service.get_summary_issues`, arma `build_team_summary` con el mapa de personas del catálogo
  y construye `jira_summary`, `warroom` y `other_kind_records` con `stats_jira_view`. Todo eso vive
  dentro de la función: una ruta nueva tendría que copiarlo (R-10).
- `export_summary` (`routes_stats.py:178`) es el modelo de descarga: `_run_for_period`, `400` con
  `HTTPException` si el período no se ofrece, nombre con `ui_messages.SUMMARY_FILENAME` y la cabecera
  `Content-Disposition: attachment; filename="…"` escrita a mano. La misma cabecera está copiada en
  `src/radar_equipo/web/csv_export.py:65`.
- El enlace del JSON está en `stats.html:62-65`, dentro de `#stats-results` (`c-stats-toolbar`), con
  `href="{{ summary_url }}"` que arma `_summary_url(period)` (`routes_stats.py:89`). Como el filtro
  HTMX reemplaza `#stats-results` entero, el enlace ya sigue el período elegido; basta con cambiar
  la URL. Texto: `ui_messages.EXPORT_SUMMARY_LINK` (`ui_messages.py:182`), que solo usa `stats.html`.
- `stats_jira_view.py` ya deja todo formateado (`JiraSummaryView`, `SummaryCard`, `CountRow`,
  `ProgressRowView`, `KindRecords`); las alertas son pares `(kind, text)` con `ALERT_DANGER` y
  `ALERT_WARNING` (`stats_jira_view.py:24-25`).
- Tailwind solo escanea `web/templates/` (`styles/app.css:2`, `@source "../templates"`) y el sello de
  `static/app.css` hashea todo ese directorio (`tools/build_css.py:27` y `:84`). Una plantilla dentro
  de `templates/` obliga a recompilar y Tailwind generaría utilidades a partir de palabras sueltas.
- `tests/web/test_template_classes.py:17-47` prohíbe `style=` y `<style>` en las plantillas de
  `MIGRATED_TEMPLATES`/`COLOR_CHECKED_TEMPLATES` (listas explícitas, no un `glob`).
- La paleta clara aprobada está en `styles/app.css:899-939` (`--c-text #1c1917`, `--c-muted #57534e`,
  `--c-surface #ffffff`, `--c-surface-alt #f5f5f4`, `--c-border #e7e5e4`, `--c-danger*`,
  `--c-warning*`, `--c-table-stripe`…), ya con contraste AA vigilado por `tests/web/test_tokens_css.py`.
- `tests/web/test_stats_summary_web.py:166-177` fija hoy el enlace al JSON en la pantalla.
- `docs/architecture/radar-equipo.md` no cambia: `PeriodSummary` y `/stats/summary.json` quedan igual.

## Decisiones de diseño (fijas para todas las etapas)
- **Un solo armador de la vista.** `routes_stats.load_stats_page(session, clock, service, settings,
  raw_period) -> StatsPage` (un `NamedTuple` con `report`, `period`, `jira_summary`, `warroom` y
  `other_kind_records`) concentra lo que hoy hace `show_stats` y lanza `StatsRequestError` si el
  período no vale. `/stats` y la ruta nueva lo llaman; la plantilla del correo recibe los mismos
  objetos de `stats_jira_view` y no cuenta ni suma.
- **Una sola cabecera de descarga.** `web/downloads.py` con `attachment_headers(filename) ->
  dict[str, str]`; la usan el CSV de Registros, el JSON y el HTML (hoy está copiada dos veces).
- **La plantilla del correo vive fuera de `templates/`:** `web/email_templates/stats_summary.html`,
  con su propio `Jinja2Templates` (autoescape activo, sin `navigation` ni tema). Por qué: no es una
  página Tailwind; así Tailwind no la escanea, el sello de `static/app.css` no cambia y las reglas de
  `MIGRATED_TEMPLATES` (sin `style=`) siguen intactas sin excepciones. Una prueba fija que está fuera
  del directorio que escanea Tailwind.
- **Los colores del correo viven solo en `web/email_style.py`.** Un mapa `PALETTE` (nombre del token
  → hex) con los valores exactos de la paleta clara de `styles/app.css`, y constantes de estilo por
  elemento (`BODY`, `HEADING`, `TABLE`, `TH`, `TD`, `CARD_LABEL`, `CARD_VALUE`, `NOTE`,
  `ALERT_STYLES` por tipo de alerta…) armadas con f-strings desde `PALETTE`. La plantilla solo
  escribe `style="{{ email_style.X }}"`, nunca un color. Por qué: un solo lugar para los colores fijos
  del correo; la prueba que compara `PALETTE` con `styles/app.css` evita que se desvíen de la paleta
  aprobada (y hereda su contraste AA). Se usan `px` y fuentes de sistema porque varios clientes de
  correo no respetan `rem`; solo tema claro.
- **Formato del correo:** `<!DOCTYPE html>`, `<html lang="es">`, `<meta charset="utf-8">`, `<title>`,
  y un cuerpo con tablas simples (las grillas de tarjetas son una tabla de una fila con una celda por
  tarjeta). Sin `<link>`, `<script>`, `<style>`, `class=`, `hx-*`, `var(--`, menú, formulario ni botón
  de tema.
- **Ruta:** `GET /stats/summary.html?period=` (`SUMMARY_HTML_PATH`), mismas reglas que `/stats`
  (`STATS_PERIODS`, vacío = mes actual, `400` con `INVALID_STATS_PERIOD_ERROR` vía `HTTPException`
  como el JSON; `person_id`, `from`, `to` y `jira_filter` ignorados). Responde `text/html;
  charset=utf-8` con `attachment` y nombre `resumen_<desde>_<hasta>.html`. Hace las mismas búsquedas
  de Jira que la página (comparte caché) y ninguna de rango.
- **Nombres de archivo sin duplicar:** `ui_messages.SUMMARY_FILENAME_STEM = "resumen_{date_from}_{date_to}"`
  y de ahí salen el `.json` y el `.html`.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | El refactor va primero (su "antes" es la base) y los estilos del correo son un módulo nuevo e independiente; 7 archivos y un diff chico. |
| 2 | 3 | Va sola: crea la ruta y la plantilla que la etapa 4 amplía; el tope de tamaño no deja sumar otra. |
| 3 | 4 | Va sola: amplía la plantilla de la etapa 3 (sus macros) y pide una prueba manual de pegado en un correo. |
| 4 | 5 | Va sola: con la etapa 4 suma más de 8 archivos (plantilla de la pantalla, CSS compilado, pruebas, README y AGENTS). |

## Etapas

### Etapa 1 — Extraer el armado de la vista y la cabecera de descarga
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** refactor puro. Movemos el cuerpo de `show_stats` (desde el período hasta los
`KindRecords`) a `load_stats_page`, que devuelve `StatsPage`; `show_stats` solo atrapa
`StatsRequestError` y arma el contexto con `_context`. Creamos `web/downloads.py` con
`attachment_headers(filename)` y lo usan `export_summary` y `csv_export`. Agregamos
`SUMMARY_FILENAME_STEM` y `SUMMARY_FILENAME` pasa a armarse desde él (mismo valor). La pantalla, el
JSON y el CSV responden exactamente igual.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — `StatsPage`, `load_stats_page`; `show_stats` y `export_summary` lo usan.
- `src/radar_equipo/web/downloads.py` — se crea, con `attachment_headers`.
- `src/radar_equipo/web/csv_export.py` — usa `attachment_headers`.
- `src/radar_equipo/web/ui_messages.py` — `SUMMARY_FILENAME_STEM`.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura": agregar `downloads.py` (cabecera `Content-Disposition` de las descargas) en `web/`; "Interfaz", párrafo de Estadísticas: `show_stats` arma la vista con `load_stats_page`.
- `README.md` — sin cambios de documentación — refactor interno sin efecto visible.

**Pruebas:**
- TDD: no — refactor puro (`T-12`, casos especiales): sin rojo; la suite pasa antes y después.
- Tipos exigidos: las existentes de `/stats`, `/stats/summary.json` y `/records/export.csv` (funcionales de API) sirven de red. Opcional, como caracterización en un commit `test(...)` previo sin 🔴: `attachment_headers("a.csv") == {"Content-Disposition": 'attachment; filename="a.csv"'}`.
- Crítica: no.
- Casos de prueba: no hay nuevos obligatorios; deben seguir verdes sin tocarlas `tests/web/test_stats_*.py`, `tests/web/test_stats_summary_web.py` y las de exportación CSV de Registros.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml` verde, sin pruebas modificadas.
- `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `show_stats` ya no llama a `build_team_summary` ni a `stats_jira_view.build_*` directamente: lo hace solo `load_stats_page`.
- `grep -rn "attachment; filename" src` solo encuentra `web/downloads.py`.
- `ui_messages.SUMMARY_FILENAME` sigue valiendo `resumen_{date_from}_{date_to}.json`, derivado de `SUMMARY_FILENAME_STEM`.
- Ninguna prueba existente se modificó y toda la suite pasa; el commit es `refactor(exportar-resumen-html-E1): 🔵 …`.
- Documentación al día: `AGENTS.md` menciona `downloads.py` en "Estructura" y `load_stats_page` en el párrafo de Estadísticas.

### Etapa 2 — Estilos en línea del correo
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** creamos `web/email_style.py` con `PALETTE` (token → hex de la paleta clara),
`FONT_FAMILY` (fuentes de sistema) y las constantes de estilo por elemento armadas desde `PALETTE`,
más `ALERT_STYLES` con una entrada por `stats_jira_view.ALERT_DANGER` y `ALERT_WARNING` (fondo
`-soft`, texto `-soft-foreground` y borde izquierdo del tipo, como `forms.alert`). Todavía no lo usa
nadie; la etapa 3 lo conecta.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_style.py` — se crea.
- `tests/unit/test_email_style.py` — se crea.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura": `email_style.py` en `web/`; "Interfaz": nueva viñeta "Correo" con la regla de que los colores fijos del correo viven solo en `PALETTE` de `email_style.py`, copiados de la paleta clara y vigilados por `tests/unit/test_email_style.py`, en `px` y solo tema claro.
- `README.md` — sin cambios de documentación — todavía no hay nada visible para el usuario.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Cada clave de `PALETTE` es un token de la paleta clara de `styles/app.css` y su valor es idéntico al de ese bloque (leído del archivo, no copiado en la prueba) → pasa; un valor distinto → falla.
  - Cada hex que aparece en cualquier constante de estilo del módulo (`BODY`, `TH`, `TD`, `ALERT_STYLES`…) es un valor de `PALETTE` → no hay colores sueltos.
  - Ninguna constante de estilo contiene `var(`, `rem`, comillas dobles, `<` ni `>` (el texto va dentro de un atributo `style="…"`).
  - Las claves de `ALERT_STYLES` son exactamente `{ALERT_DANGER, ALERT_WARNING}`.
  - `ALERT_STYLES[ALERT_DANGER]` contiene los hex de `danger-soft`, `danger-soft-foreground` y `danger`; el de `warning`, los suyos.
  - `TH` usa `surface-alt` de fondo y `muted` de texto; `TD` lleva borde inferior `border` (mismo aspecto que `c-table`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_email_style.py` y la suite completa con cobertura.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `email_style.py` es el único archivo de `src/` fuera de `styles/app.css` con colores hex, y todos están en `PALETTE`.
- La prueba lee la paleta clara desde `styles/app.css` (no repite los hex) y falla si alguno se desvía.
- Hay un 🔴 `test(exportar-resumen-html-E2)` con solo la prueba antes del 🟢 `feat(exportar-resumen-html-E2)`.
- Documentación al día: `AGENTS.md` describe `email_style.py` en "Estructura" y la regla de colores del correo en "Interfaz".

### Etapa 3 — Ruta `/stats/summary.html` con el Resumen de Jira
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapas 1 y 2.

**Qué vamos a hacer:** agregamos `GET /stats/summary.html`, que llama a `load_stats_page`, renderiza
`email_templates/stats_summary.html` con el `Jinja2Templates` propio y responde la descarga con
`attachment_headers`. La plantilla trae el esqueleto (doctype, `lang`, `charset`, `title`), un `h1`
con el título y una línea con el período y sus fechas, y el bloque **Resumen de Jira**: el texto sin
Jira (`JIRA_NOT_CONFIGURED_TEXT`), las alertas con `ALERT_STYLES`, las 4 tarjetas (etiqueta, cifra o
"—", nota de pendientes y nota "foto del momento") y, si `show_resolved`, **Tickets resueltos por
día** (por semana con `current_year`) y **por persona** ("Sin datos" si no hay filas). Define en la
misma plantilla dos macros que la etapa 4 reutiliza: `stat_cards(cards)` y `count_table(headers, rows)`
o una tabla genérica equivalente. Textos nuevos en `ui_messages.py`: título del correo, línea de
período (`EMAIL_SUMMARY_PERIOD_TEXT`, con `LONG_DATE_FORMAT`) y `SUMMARY_HTML_FILENAME` (desde
`SUMMARY_FILENAME_STEM`). Todavía sin botón en la pantalla.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — `SUMMARY_HTML_PATH`, `email_templates`, `export_summary_html`.
- `src/radar_equipo/web/email_templates/stats_summary.html` — se crea.
- `src/radar_equipo/web/ui_messages.py` — textos del correo y nombre del archivo.
- `tests/web/test_stats_email_web.py` — se crea.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso", tras el párrafo de Estadísticas: nuevo párrafo «Resumen para correo»: `/stats/summary.html?period=` descarga `resumen_<desde>_<hasta>.html`, se abre en el navegador, se selecciona todo y se pega en el correo; por ahora lista el Resumen de Jira y los resueltos por día y por persona.
- `AGENTS.md` — "Estructura": `email_templates/` (fuera de `templates/`, no la escanea Tailwind ni entra en el sello). "Interfaz", viñeta "Correo": la ruta, el `Jinja2Templates` propio, la regla de estilos solo desde `email_style` (`style="{{ email_style.X }}"`), sin `class`, `<link>`, `<script>`, `<style>` ni `|safe`, y que no está en `MIGRATED_TEMPLATES` a propósito.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient`) y unitarias sobre el fuente de la plantilla. Jira siempre con `FakeJira`/`httpx.MockTransport` y reloj fijo.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats/summary.html?period=current_month` (reloj 2026-11-20) → `200`, `content-type` `text/html; charset=utf-8`, `Content-Disposition: attachment; filename="resumen_2026-11-01_2026-11-30.html"`.
  - `period=current_week` → nombre con el lunes y el domingo de esa semana; `period` vacío → mismo nombre que `current_month`.
  - `period=all` y `period=otro` → `400` con el texto de `INVALID_STATS_PERIOD_ERROR`.
  - Con `person_id=1`, `from`, `to` y `jira_filter=week` → `200` y el mismo nombre de archivo que sin ellos.
  - Búsquedas de Jira: en frío, 4 con `JIRA_JQL_HISTORY` y 2 sin ella (las mismas que `/stats`), ninguna con el filtro de rango de `/stats/summary.json`.
  - `POST /stats/summary.html` → `405`; `Host` ajeno → `400` (middleware).
  - Cuerpo autónomo: empieza con `<!DOCTYPE html>`, trae `<html lang="es">` y `<meta charset="utf-8">`, y no contiene `<link`, `<script`, `<style`, `class=`, `hx-`, `var(--`, `<nav`, `<form` ni `/theme`.
  - Cada valor de atributo `style` del cuerpo es una de las constantes de `email_style` (comparando el texto ya escapado).
  - Fuente de la plantilla: sin hex, sin `|safe`, todo `style=` tiene la forma `style="{{ email_style.… }}"`, y su ruta no está bajo `web/templates/` (lo que escanea `@source` de `styles/app.css`).
  - Jira con datos: las 4 etiquetas en orden (`Tickets resueltos`, `Historias finalizadas`, `Tickets desestimados`, `Tickets pendientes`) con las mismas cifras y notas que la pantalla para el mismo fixture.
  - Resueltos por día y por persona: las filas y cantidades del fixture; `current_year` usa el encabezado de semana; sin resueltos por persona → `Sin datos en el período.`.
  - Sin Jira → aparece `Jira no está configurado.` y no aparecen las tarjetas ni las tablas de resueltos.
  - Jira caído (`503`) → la alerta de error con `ALERT_STYLES[danger]` y las tarjetas de tickets con "—".
  - Snapshot viejo → un solo aviso de dato viejo con `ALERT_STYLES[warning]`.
  - Escapado: una persona de Jira llamada `<b>Ana & Co</b>` aparece como `&lt;b&gt;Ana &amp; Co&lt;/b&gt;` en resueltos por persona.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_email_web.py` y la suite completa con cobertura; `diff-cover` contra `main` ≥ 80.
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.
- `tests/unit/test_build_css.py` sigue verde sin recompilar `static/app.css`.
- A mano: `uv run radar-equipo`, abrir `http://127.0.0.1:<puerto>/stats/summary.html?period=current_month`, ver que descarga el archivo y que al abrirlo muestra el resumen con tablas y colores.

**Lista para aprobar cuando:**
- La descarga cumple nombre, tipo y `attachment`, y respeta todas las reglas de período de `/stats`.
- El cuerpo no carga nada externo y cada `style` sale de `email_style`.
- `static/app.css` no cambió en esta etapa.
- La ruta no repite la lógica de `show_stats`: ambas llaman a `load_stats_page`.
- Hay un 🔴 `test(exportar-resumen-html-E3)` antes del 🟢 `feat(exportar-resumen-html-E3)`.
- Documentación al día: `README.md` tiene el párrafo «Resumen para correo» y `AGENTS.md` describe `email_templates/` y la viñeta "Correo".

### Etapa 4 — Historias y tarjetas de registros en el correo
**Estado:** ✅ Aprobada
**Tanda:** 3
**Depende de:** etapa 3.

**Qué vamos a hacer:** completamos el correo con lo que falta, en el orden de la pantalla:
**Resumen de Historias** (las 5 tarjetas de `story_cards` con `stat_cards`), **Historias en curso**
(nota "N En desarrollo · N En QA · N Bloqueadas", desglose por asignado con la fila Total en un
`th scope="row"`, el texto sin `JIRA_JQL_HISTORY`, la alerta si la sección falla y "Sin datos"), el
título **Incidencias no planeadas** con **Warroom**, y luego **Reunión** y **Tarea no oficial**
(cifra, tabla Nombre · Fecha · Duración · Descripción, "y N más" y "Sin datos"). Las tres de
registros se ven también sin Jira; Historias no se dibuja sin Jira.

**Archivos que se tocan:**
- `src/radar_equipo/web/email_templates/stats_summary.html` — los bloques nuevos.
- `tests/web/test_stats_email_web.py` — casos nuevos.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — párrafo «Resumen para correo»: completar el contenido (Resumen de Historias, Historias en curso, Warroom, Reunión y Tarea no oficial) y aclarar que la tabla de Historias finalizadas no va en el correo.
- `AGENTS.md` — viñeta "Correo": lista de bloques y su orden, y que reutiliza `story_cards`, `stories` y `KindRecords` sin contar.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Con historias: las 5 tarjetas en orden (Finalizados, En QA, En Desarrollo, Pendientes con su nota, Bloqueados) con las mismas cifras que la pantalla.
  - Sin `JIRA_JQL_HISTORY` → las 5 sin cifra y con `STORIES_NOT_CONFIGURED_TEXT`; Historias en curso muestra ese texto.
  - Sección de historias abiertas caída → "—" solo en las tarjetas que dependen de ella y la alerta de error en Historias en curso; Finalizados conserva su cifra.
  - Desglose: filas por asignado con desarrollo, QA, bloqueadas, total y finalizadas, y la fila Total como `th scope="row"`; sin filas → `Sin datos en el período.`.
  - Sin Jira → no hay Resumen de Historias ni Historias en curso, pero sí Incidencias no planeadas, Warroom, Reunión y Tarea no oficial.
  - Warroom con 2 emergencias → cifra 2 y 2 filas con personas, fecha `dd/mm/aaaa`, duración y descripción; sin registros → cifra 0 y `Sin datos en el período.`.
  - Más de `PAGE_SIZE` reuniones → `PAGE_SIZE` filas y "y N más".
  - Orden de los títulos en el cuerpo: Resumen de Jira, resueltos por día, por persona, Resumen de Historias, Historias en curso, Incidencias no planeadas, Warroom, Reunión, Tarea no oficial.
  - Escapado: una descripción `<script>alert(1)</script>` sale como `&lt;script&gt;…` y el cuerpo sigue sin `<script`.
  - Las reglas de autonomía y de `style` de la etapa 3 siguen pasando con todos los bloques dibujados.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/web/test_stats_email_web.py` y la suite completa con cobertura; `diff-cover` contra `main` ≥ 80.
- **Prueba manual (la hace el usuario):** descargar el archivo del mes actual, abrirlo en el navegador, seleccionar todo, copiar y pegar en un borrador de Gmail y uno de Outlook; las tablas, los bordes, los encabezados sombreados y las alertas se ven y el texto se lee.

**Lista para aprobar cuando:**
- El correo trae todos los bloques pedidos en el orden de la pantalla y con los mismos estados degradados.
- La plantilla no cuenta ni suma: solo dibuja campos de `jira_summary`, `warroom` y `other_kind_records`.
- `static/app.css` no cambió.
- El usuario confirmó la prueba manual de pegado (o el revisor la deja como `✋ Esperando usuario`).
- Hay un 🔴 `test(exportar-resumen-html-E4)` antes del 🟢 `feat(exportar-resumen-html-E4)`.
- Documentación al día: `README.md` y `AGENTS.md` listan el contenido completo del correo.

### Etapa 5 — Botón «Exportar resumen para correo» en Estadísticas
**Estado:** ✅ Aprobada
**Tanda:** 4
**Depende de:** etapa 3.

**Qué vamos a hacer:** en `c-stats-toolbar` cambiamos el enlace del JSON por uno a
`/stats/summary.html?period=<período>`, con el mismo estilo (`c-btn c-btn--secondary c-btn--sm`) e
ícono de descarga, y el texto nuevo `EXPORT_SUMMARY_EMAIL_LINK = "Exportar resumen para correo"`.
`_summary_url` pasa a apuntar a `SUMMARY_HTML_PATH`. Quitamos `EXPORT_SUMMARY_LINK` (queda sin uso).
`/stats/summary.json` sigue respondiendo igual, sin botón. Recompilamos `static/app.css` porque cambia
una plantilla (no hay clases nuevas).

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/stats.html` — el enlace.
- `src/radar_equipo/web/routes_stats.py` — URL del botón.
- `src/radar_equipo/web/ui_messages.py` — `EXPORT_SUMMARY_EMAIL_LINK`; se quita `EXPORT_SUMMARY_LINK`.
- `src/radar_equipo/web/static/app.css` — recompilado.
- `tests/web/test_stats_summary_web.py` — el caso del enlace pasa a exigir el HTML y la ausencia del JSON.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso", Estadísticas: el botón **Exportar resumen para correo** descarga el HTML; el párrafo de **Exportar resumen (JSON)** pasa a describir `/stats/summary.json?period=` como descarga sin botón en la pantalla (para la fase 2).
- `AGENTS.md` — "Interfaz", `stats.html`: la barra `c-stats-toolbar` lleva «Exportar resumen para correo» a `/stats/summary.html`; "Dominio": la frase "el enlace 'Exportar resumen' lleva solo `period`" pasa a referirse al botón del correo y aclara que `/stats/summary.json` no tiene botón.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API y de componente (HTML renderizado).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /stats?period=current_month` → dentro de `#stats-results` hay un solo enlace en `c-stats-toolbar` con `href="/stats/summary.html?period=current_month"`, clases `c-btn c-btn--secondary c-btn--sm`, el ícono `download` antes del texto `Exportar resumen para correo`.
  - La página no contiene `summary.json` ni `Exportar resumen (JSON)`, ni `jira_filter`, `from=` o `&amp;to=` en el enlace.
  - Petición HTMX (`HX-Request: true`) con `period=current_week` → el `#stats-results` devuelto trae el enlace con `period=current_week` (sigue el filtro).
  - `period=all` → `400` y sin botón.
  - `GET /stats/summary.json?period=current_month` sigue respondiendo `200` con el JSON (sin cambios).
  - `ui_messages` ya no tiene `EXPORT_SUMMARY_LINK`.
  - `tests/unit/test_build_css.py` verde con el `static/app.css` recompilado.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python tools/build_css.py` y commitear `static/app.css`.
- Suite completa con cobertura y `diff-cover` contra `main` ≥ 80; `ruff` y `mypy`.
- A mano: en `/stats`, cambiar el período a Semana actual y comprobar que el botón descarga `resumen_<lunes>_<domingo>.html`.

**Lista para aprobar cuando:**
- La barra de Estadísticas muestra solo «Exportar resumen para correo», con el ícono de descarga, y descarga el HTML del período elegido también tras filtrar con HTMX.
- No queda en `src/` ninguna referencia a `EXPORT_SUMMARY_LINK` ni enlace de la pantalla a `/stats/summary.json`, que sigue funcionando.
- `static/app.css` está recompilado y su sello es válido.
- Hay un 🔴 `test(exportar-resumen-html-E5)` antes del 🟢 `feat(exportar-resumen-html-E5)`.
- Documentación al día: `README.md` describe el botón nuevo y el JSON sin botón; `AGENTS.md` actualiza `stats.html` y la frase de "Dominio".

## Riesgos y cosas a vigilar
- Outlook ignora parte del CSS (márgenes, `border-radius`, sombras) → solo tablas, bordes, fondos y colores de texto en línea; la prueba manual de la etapa 4 lo confirma.
- Copiar desde el navegador puede perder estilos si vienen de una hoja → todo va en `style=`; no hay `<style>` ni clases.
- Clientes de correo en modo oscuro pueden invertir colores → usamos la paleta clara con contraste AA; el modo oscuro del correo queda fuera de alcance.
- Una cifra distinta entre pantalla y correo → ambas salen de `load_stats_page`; las pruebas comparan las mismas cifras con el mismo fixture.
- Inyección de HTML desde Jira o desde las descripciones → autoescape activo, sin `|safe`, y pruebas de escapado en las etapas 3 y 4.
- Costo en Jira → el correo usa la misma caché que `/stats` (sin búsqueda de rango); la prueba cuenta las búsquedas.
- Que alguien mueva la plantilla del correo a `templates/` → la prueba de la etapa 3 lo detecta.

## Fuera de alcance
- Cambiar `PeriodSummary`, `/stats/summary.json` o `docs/architecture/radar-equipo.md`.
- La tabla **Historias finalizadas** (clave, resumen, épica…): no está en la lista pedida para el correo; si se quiere, es una etapa extra.
- Enviar el correo desde la app, copiar al portapapeles con JavaScript o generar PDF.
- Versión oscura del correo.
- Otros formatos o filtros de exportación (por persona, rangos libres).

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261122_exportar-resumen-html.md`.
- Tanda 1 (E1, E2) — base `589df36`. E1 APROBADA (reviewer 0.92, test-reviewer 0.95); E2 APROBADA (reviewer 0.92, test-reviewer 0.93). Cobertura global 99.82 %. Menores: E2 aserciones de color por constante (`CARD_VALUE`, `HEADING`, `BODY`) y por propiedad en alertas; `"rem"` como subcadena; `_alert_style` sin `Args/Returns`; `attachment_headers` sin prueba unitaria propia. Tiempos en el reporte.
  - SHA base de la tanda 2: `c876ae3`.
- Tanda 2 (E3) — base `c876ae3`. E3 APROBADA (reviewer 0.88, test-reviewer 0.93). Cobertura global 99.82 %. Menores: `h1` y `h2` comparten `HEADING`; docstring de `export_summary_html` sin `Args/Returns`; faltan pruebas del aviso de truncado, de `STORIES_NOT_CONFIGURED_TEXT` en el correo y de la etiqueta del período; `test_other_parameters_are_ignored` solo compara el nombre. Tiempos en el reporte.
  - SHA base de la tanda 3: `22c955f`.
- Tanda 3 (E4) — base `22c955f`. E4 APROBADA (reviewer 0.90, test-reviewer 0.93). Incluye menores de E3 (`SECTION_HEADING`, pruebas de caracterización). Cobertura global 99.82 %. Menores: sin prueba de registro con varias personas (`join`); sin prueba de `STORIES_RESOLVED` caída sola; `DANGER_ALERT` fuera de `STYLE_NAMES`; `len(section_styles) >= 3` débil. Prueba manual de pegado en correo: pendiente del usuario. Tiempos en el reporte.
  - SHA base de la tanda 4: `c3e08cf`.
- Tanda 4 (E5) — base `c3e08cf`. E5 APROBADA (reviewer 0.92, test-reviewer 0.95). Incluye menores de E4 (pruebas de caracterización). Cobertura global 99.82 %. Menores: la toolbar no cuenta explícitamente sus enlaces; la prueba de `STORIES_RESOLVED` caída depende del orden de secciones. Pendiente del usuario: prueba manual de pegado en Gmail/Outlook. Tiempos en el reporte.
