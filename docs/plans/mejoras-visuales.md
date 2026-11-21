# mejoras-visuales — Pico CSS, menú con página activa y tarjetas de totales en Estadísticas

**Rama sugerida:** `feature/mejoras-visuales` (ya existe, creada desde `main` en `90305eb`)
**Fecha:** 2026-11-21
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Que Radar Equipo se vea ordenada y legible, también en un teléfono, sin agregar Node ni pasos de build. Adoptamos Pico CSS v2 copiada dentro del repo, como ya se hace con HTMX. Rehacemos el menú para que marque la página actual. En Estadísticas, arriba de las tablas, agregamos una fila de tarjetas con los totales del período: horas-persona, registros, personas con registros y tickets de Jira.

## Lo que sabemos hoy

- `templates/base.html:8-19` trae un `<style>` inline que define `body`, `nav`, `main`, `table`, `td/th`, `.error`, `.notice`, `fieldset` e `.inactive`. El menú (`base.html:22-28`) es una fila de `<a>` sueltos, sin título de la app y sin marcar la página actual.
- `/static` se sirve con `StaticFiles` desde `web/static/` (`app.py:19-21, 64`). Hoy solo contiene `htmx.min.js`. El README lo declara en "Requisitos" (`README.md:11`: "HTMX 2.0.11 incluido en `web/static/`; no se descarga nada de internet").
- Hay **dos** instancias de `Jinja2Templates`: `routes_settings.templates` (`routes_settings.py:29`, que también usan `routes_stats` y `routes_incidents`) y `routes_records.templates` (`routes_records.py:54`). Todas las respuestas usan `TemplateResponse(request, ...)`, así que `request` está disponible en `base.html`.
- Las rutas del menú ya existen como constantes: `RECORDS_PATH` y `NEW_RECORD_PATH` (`routes_records.py:25-26`), `INCIDENTS_PATH` (`routes_incidents.py:23`), `STATS_PATH` (`routes_stats.py:29`) y `SETTINGS_PATH` (`routes_settings.py:24`). Los textos del menú están en `ui_messages.py` (`APP_TITLE`, `MENU_*`). No existe una ruta `/`.
- Estadísticas (`templates/stats.html:31`) muestra hoy los totales en una línea de texto (`ui.TOTALS_TEXT`: registros, minutos de reloj y minutos-persona) tomados de `report.team` (`domain/stats.py:39-45`).
- `StatsReport` ya trae `team.record_count`, `team.minutes` y `team.person_minutes`. **No** trae "personas con registros". Se puede derivar de `report.members` (`_members`, `stats.py:162-197`, incluye a los inactivos con registros y a los activos sin registros).
- Los tickets de Jira de la pantalla salen de `service.get_incidents(...)` (`routes_stats.py:394-396`). `_jira_counts` los cuenta por sección. El total no existe en ningún lado. `summary._summary_tickets` (`summary.py:131-150`) ya aplana las tres secciones de un `IncidentsView` (`unassigned`, `people`, `outside`).
- `PeriodSummary` es el contrato de la fase 2 (`AGENTS.md`, "Dominio"). Este plan **no** cambia sus campos ni los de `StatsReport`, que va dentro de él.
- Pico CSS: la última versión estable en npm es **2.1.1** (`dist-tags.latest = 2.1.1`, verificado el 2026-11-21). Licencia MIT. El archivo `css/pico.min.css` trae en su primera línea el aviso de copyright y licencia.
- Lenguaje: Python (skill `lang-python`). Comandos que usan todas las etapas:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check`, `uv run ruff format --check` y `uv run mypy src`

### Decisiones de diseño que fija este plan

Todas las etapas las respetan. Por eso las etapas que las aplican en archivos distintos no dependen entre sí para revisarse.

1. **Pico vendorizado.** `src/radar_equipo/web/static/pico.min.css` es la copia exacta de `package/css/pico.min.css` del paquete npm `@picocss/pico@2.1.1`. Se baja el tarball `https://registry.npmjs.org/@picocss/pico/-/pico-2.1.1.tgz` y se comprueba contra el `dist.integrity` del registro antes de extraer. El archivo no se edita y conserva su línea de licencia. No se usa CDN en tiempo de ejecución.
2. **Estilos propios mínimos.** Sigue el `<style>` inline de `base.html`, pero solo con lo que Pico no trae: `.error`, `.notice`, `.inactive` y el ajuste del menú en móvil. Los colores usan variables de Pico (`--pico-del-color`, `--pico-ins-color`, `--pico-muted-color`, `--pico-border-radius`, etc.), así funcionan en tema claro y oscuro (decisión tomada 1).
3. **Maquetación Pico.** `<header class="container"><nav>…</nav></header>` y `<main class="container">`. Las tarjetas son `<article>` dentro de `<div class="grid">`. Las tablas van dentro de `<div class="overflow-auto">` para que se desplacen en un ancho de móvil.
4. **Menú.** Un `<ul>` a la izquierda con el título (`ui.APP_TITLE` en `<strong>`, sin enlace porque no hay ruta `/`, ver decisión tomada 4). Otro `<ul>` a la derecha con los cinco enlaces. El enlace activo lleva `aria-current="page"`. Se elige con la regla "el prefijo de ruta más largo que coincide por segmento completo": `/records/7/edit` marca Registros, `/records/new` marca solo Registrar y `/recordsx` no marca nada. Esa lógica vive en Python, en `web/navigation.py`, y no en la plantilla (`R-05`).
5. **Registro del menú en Jinja.** `navigation.install(env)` agrega a `env.globals` la lista `menu_items` y la función `current_menu_path`. `create_app` la llama sobre los dos entornos (`routes_settings.templates.env` y `routes_records.templates.env`). Así no se crea un ciclo de imports: `navigation.py` importa las constantes de ruta de los `routes_*` y ningún `routes_*` importa `navigation`. Las rutas se reutilizan; no se repiten como literales (`R-07`, `R-10`).
6. **Totales en el dominio.** No se recalcula nada en la web ni en la plantilla:
   - `domain/stats.py`: modelo nuevo `PeriodTotals` (`record_count`, `minutes`, `person_minutes`, `people_with_records`) y función `period_totals(report: StatsReport) -> PeriodTotals`. Toma las cifras de `report.team` y cuenta los `report.members` con `record_count > 0`. `StatsReport` no cambia.
   - `jira/incidents.py`: `all_tickets(view) -> list[IncidentTicket]` (las tres secciones) y `ticket_total(view) -> int | None` (`None` si `view.status` no es `OK`). `summary._summary_tickets` pasa a usar `all_tickets` (`R-10`), sin cambiar `PeriodSummary`.
7. **Tarjeta de Jira** (decisión tomada 2). Cuenta los tickets del **filtro de Jira elegido en la pantalla** (por defecto `open`; con `range` usa el período). Es el mismo dato que ya alimenta la tabla "Tickets de Jira por persona". Sin Jira configurado o con error muestra el mismo texto que esa tabla (`jira_counts.problem`).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Las dos tocan solo el layout común (`base.html`) en bloques distintos, con el diseño fijado en las decisiones 1-5. Suman 8 archivos y unas 250 líneas, sin contar el CSS vendorizado. |
| 2 | 3 | Va sola por el tope de tamaño: junto con la etapa 4 suma 10 archivos. Además cambia `summary.py`, que está bajo contrato. |
| 3 | 4 | Va sola por el tope de tamaño (ver tanda 2), y la etapa 5 necesita prueba manual. |
| 4 | 5 | Va sola: incluye una revisión visual manual del usuario en ancho de escritorio y de móvil. |

## Etapas

### Etapa 1 — Pico CSS vendorizado y layout base
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** copiamos `pico.min.css` 2.1.1 en `web/static/` (decisión 1) y lo enlazamos en `base.html` antes del `<style>` propio. Envolvemos el contenido en `<main class="container">`. Reducimos el `<style>` inline a `.error`, `.notice` e `.inactive`, reescritos con variables de Pico (decisión 2). Quitamos las reglas de `body`, `nav`, `main`, `table`, `td/th` y `fieldset`, porque Pico ya las cubre. El menú todavía no cambia de forma; eso es la etapa 2.

**Archivos que se tocan:**
- `src/radar_equipo/web/static/pico.min.css` — se crea (archivo vendorizado, sin editar).
- `src/radar_equipo/web/templates/base.html` — `<link rel="stylesheet" href="/static/pico.min.css">`, `<main class="container">` y `<style>` reducido.
- `tests/web/test_layout_web.py` — se crea con las pruebas del layout.
- `README.md`, `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Requisitos": una línea junto a la de HTMX: "Pico CSS 2.1.1 (licencia MIT) incluido en `web/static/pico.min.css`; no se descarga nada de internet".
- `AGENTS.md` — "Estructura": `static/htmx.min.js · pico.min.css`. Sección nueva "Interfaz": de dónde sale el archivo (paquete npm `@picocss/pico@2.1.1`, `css/pico.min.css`, comprobado con `dist.integrity`), que no se edita ni se reemplaza por un CDN, cómo actualizarlo (cambiar archivo, versión en README y prueba de versión) y que los estilos propios viven en el `<style>` de `base.html` y usan variables `--pico-*`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`) sobre el HTML renderizado y el archivo estático.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /static/pico.min.css` → `200`, `content-type` empieza con `text/css` y el cuerpo contiene `v2.1.1` y `MIT` (en el rojo da `404`).
  - Cada página completa (`/records`, `/records/new`, `/incidents`, `/stats`, `/settings`; parametrizada) → contiene `<link rel="stylesheet" href="/static/pico.min.css">` y `<main class="container">`.
  - Cada página completa → ningún `href=` ni `src=` del `<head>` empieza con `http` (sin CDN).
  - Una página con error (`/stats?from=no-es-fecha`, `400`) → sigue mostrando el mensaje en un elemento `class="error"` con `role="alert"`, ya con Pico cargado.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (esta etapa casi no cambia Python; el diff es de plantilla y estático).

**Cómo lo comprobamos:**
- Corremos los comandos comunes de "Lo que sabemos hoy".
- `head -c 200 src/radar_equipo/web/static/pico.min.css` muestra `Pico CSS ✨ v2.1.1` y `Licensed under MIT`.
- El implementer informa el `sha256` del archivo y la comprobación del `dist.integrity` del tarball.
- `uv run radar-equipo` y abrir `/records`: se ve la tipografía y las tablas de Pico, sin errores 404 en la consola del navegador.

**Lista para aprobar cuando:**
- `web/static/pico.min.css` es idéntico al `css/pico.min.css` de `@picocss/pico@2.1.1` y conserva su línea de licencia.
- Las cinco páginas enlazan `/static/pico.min.css` y no cargan nada desde `http(s)://`.
- El `<style>` de `base.html` solo define `.error`, `.notice` e `.inactive` (y nada de `body`, `nav`, `main`, `table`, `td`, `th` ni `fieldset`), con colores de variables `--pico-*`.
- Las pruebas existentes siguen verdes sin cambios.
- Documentación al día: `README.md` ("Requisitos") nombra Pico 2.1.1 y su licencia MIT. `AGENTS.md` ("Estructura" e "Interfaz") dice de dónde sale el archivo, que no se edita y cómo se actualiza.

### Etapa 2 — Menú Pico con la página actual marcada
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** creamos `web/navigation.py` con `NavItem` (ruta y texto), `MENU_ITEMS` (los cinco enlaces, con las constantes de ruta y los textos `ui_messages.MENU_*` existentes), `current_menu_path(path, items=MENU_ITEMS) -> str | None` (decisión 4) e `install(env)` (decisión 5). `create_app` llama a `install` sobre los dos entornos Jinja. En `base.html` el menú queda como `<header class="container"><nav><ul><li><strong>…</strong></li></ul><ul>…enlaces…</ul></nav></header>`, generado con un `for` sobre `menu_items`. El enlace activo lleva `aria-current="page"`. Agregamos al `<style>` propio una regla para anchos de hasta 576 px: el `nav` pasa a columna y los `ul` hacen `flex-wrap: wrap`, así los cinco enlaces caben en un teléfono sin desplazamiento horizontal.

**Archivos que se tocan:**
- `src/radar_equipo/web/navigation.py` — se crea.
- `src/radar_equipo/app.py` — llama a `navigation.install(...)` sobre los dos entornos de plantillas.
- `src/radar_equipo/web/templates/base.html` — nuevo `<header>`/`<nav>` y regla de móvil en el `<style>`.
- `tests/unit/test_navigation.py` — se crea (casos de `current_menu_path`).
- `tests/web/test_layout_web.py` — casos del menú renderizado.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Estructura": agregar `navigation.py (menú y enlace activo)` en `web/`. "Interfaz": los enlaces del menú se agregan en `MENU_ITEMS` de `web/navigation.py`, con textos en `ui_messages.py`.
- `README.md` — sin cambios de documentación: el menú tiene los mismos destinos; solo cambia su aspecto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (`current_menu_path`) y funcionales web (menú renderizado).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `current_menu_path("/stats")` → `"/stats"`; `"/stats/export.csv"` → `"/stats"`.
  - `"/records"` → `"/records"`; `"/records/7/edit"` → `"/records"`; `"/records/new"` → `"/records/new"` (gana el prefijo más largo).
  - `"/settings/people"` → `"/settings"`; `"/incidents"` → `"/incidents"`.
  - Bordes: `"/"` → `None`; `"/recordsx"` → `None` (coincide por segmento, no por texto); `""` → `None`.
  - `GET /stats` → el enlace `href="/stats"` lleva `aria-current="page"` y el `<nav>` tiene exactamente un `aria-current`.
  - `GET /records/new` → `aria-current` en `href="/records/new"` y no en `href="/records"`.
  - `GET /settings` y `GET /incidents` (sin Jira configurado) → `aria-current` en su enlace.
  - `GET /stats?from=no-es-fecha` (`400`) → el enlace de Estadísticas sigue marcado.
  - Cualquier página → el primer `<ul>` del `<nav>` contiene `ui_messages.APP_TITLE` y el segundo los cinco textos `MENU_*` en el orden actual (Registros, Registrar, Incidencias Jira, Estadísticas, Configuración).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos los comandos comunes.
- `uv run radar-equipo`. En el navegador, recorremos las cinco páginas: el enlace actual se ve distinto. Con la ventana a 375 px de ancho, el menú se reacomoda en varias líneas sin barra horizontal.

**Lista para aprobar cuando:**
- En cada página del menú, exactamente un enlace tiene `aria-current="page"`, y es el que corresponde según la decisión 4 (incluida `/records/<id>/edit` → Registros).
- `base.html` no repite rutas ni textos a mano: los toma de `menu_items` y `ui`.
- `navigation.py` reutiliza las constantes de ruta existentes y no crea ciclos de import (la app arranca y las pruebas pasan).
- La regla de móvil está en el `<style>` de `base.html` y usa solo propiedades de layout (sin colores fijos).
- Documentación al día: `AGENTS.md` ("Estructura" e "Interfaz") explica dónde se define el menú. `README.md` sin cambios: los destinos del menú no cambian.

### Etapa 3 — Totales del período en el dominio
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** agregamos al dominio los totales que faltan para las tarjetas (decisión 6). En `domain/stats.py`: `PeriodTotals` y `period_totals(report)`. En `jira/incidents.py`: `all_tickets(view)` y `ticket_total(view)`. `summary._summary_tickets` pasa a usar `all_tickets` para no duplicar el aplanado. La salida JSON del resumen no cambia.

**Archivos que se tocan:**
- `src/radar_equipo/domain/stats.py` — `PeriodTotals` y `period_totals`.
- `src/radar_equipo/jira/incidents.py` — `all_tickets` y `ticket_total`.
- `src/radar_equipo/domain/summary.py` — `_summary_tickets` usa `all_tickets` (sin cambiar campos).
- `tests/integration/test_stats.py` — casos de `period_totals` con SQLite temporal.
- `tests/integration/test_incidents.py` — casos de `all_tickets` y `ticket_total`.
- `AGENTS.md` — ver Documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Dominio": una viñeta. Los totales de la pantalla salen de `period_totals` (`domain/stats.py`) y de `ticket_total` (`jira/incidents.py`). La web y las plantillas no suman cifras. `period_totals` deriva de `StatsReport` sin cambiar `PeriodSummary`.
- `README.md` — sin cambios de documentación: todavía no hay cambio visible (las tarjetas llegan en la etapa 4).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con base (SQLite temporal en `tmp_path`, mismo motor que producción) para `period_totals`; unitarias para `all_tickets`/`ticket_total` (construyen `IncidentsView` a mano). El resumen JSON se protege con las pruebas existentes de `test_summary.py` y `test_stats_summary_web.py`, que deben seguir verdes sin cambios.
- Crítica: no. Son cifras de lectura que ya se calculan en `compute_stats`; no hay dinero, autorización ni reglas nuevas.
- Casos de prueba (se escriben primero):
  - Período con 3 registros (60 min con Ana y Luis, 30 min con Ana, 15 min con Eva inactiva) → `record_count=3`, `minutes=105`, `person_minutes=165`, `people_with_records=3`.
  - Persona activa sin registros en el período → no cuenta en `people_with_records`.
  - Registro borrado (`deleted_at`) → no suma en ningún total, y su única participante no cuenta como persona con registros.
  - Período vacío → todos los totales en `0`.
  - `period_totals(report)` da los mismos `record_count`, `minutes` y `person_minutes` que `report.team` (sin recálculo).
  - `IncidentsView` `OK` con 2 sin asignar, 3 repartidos entre dos personas y 1 fuera del catálogo → `ticket_total == 6` y `all_tickets` devuelve esas 6 claves.
  - `IncidentsView` `OK` sin tickets → `ticket_total == 0`.
  - `IncidentsView` `NOT_CONFIGURED` → `ticket_total is None`; `ERROR` → `None`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos los comandos comunes.
- `git diff <base> -- src/radar_equipo/domain/summary.py` solo muestra el cambio de `_summary_tickets` hacia `all_tickets`. Ninguna clase `Summary*`, `PeriodSummary` ni `StatsReport` cambia de campos.

**Lista para aprobar cuando:**
- `period_totals` y `ticket_total` existen con type hints y docstrings Google, y pasan los casos anteriores.
- `StatsReport` y `PeriodSummary` tienen exactamente los mismos campos que en `main` (`90305eb`).
- El aplanado de tickets existe en un solo lugar (`all_tickets`) y lo usa `summary.py`.
- `test_summary.py` y `test_stats_summary_web.py` pasan sin modificaciones.
- Documentación al día: `AGENTS.md` ("Dominio") nombra `period_totals` y `ticket_total` como fuente de los totales. `README.md` sin cambios: todavía no hay cambio visible.

### Etapa 4 — Tarjetas de totales en Estadísticas
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** en `/stats`, entre el formulario de filtros y las tablas, agregamos `<div class="grid">` con cuatro `<article>`. Cada uno tiene un `<header>` con el título, la cifra grande y un `<footer>` con el detalle:
1. **Horas-persona**: `format_hours(totals.person_minutes)` (por ejemplo `2,8`). Pie: "N minutos-persona".
2. **Registros**: `totals.record_count`. Pie: "N minutos de reloj".
3. **Personas con registros**: `totals.people_with_records`.
4. **Tickets de Jira**: `ticket_total(view)`. Pie: la etiqueta del filtro elegido. Si el snapshot vino truncado, se agrega el aviso "Puede haber más tickets". Si `ticket_total` es `None`, la tarjeta muestra `jira_counts.problem` en lugar de la cifra.

La ruta arma `totals` con `stats.period_totals(report)` y `ticket_total` con el `view` que ya pide (sin una segunda llamada a Jira). La respuesta parcial de HTMX (selector de persona) no incluye tarjetas. La página de error `400` tampoco. Quitamos la línea `ui.TOTALS_TEXT` porque las tarjetas muestran las mismas tres cifras (decisión tomada 3). Los textos nuevos van en `ui_messages.py`, en español formal, y se reutilizan los existentes (`PERSON_HOURS_HEADING`, `RECORDS_HEADING`, `FILTER_OPTION_LABELS`).

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — `_context` recibe y expone `totals`, `ticket_total` y `ticket_truncated`.
- `src/radar_equipo/web/templates/stats.html` — fila de tarjetas; se quita la línea de `TOTALS_TEXT`.
- `src/radar_equipo/web/ui_messages.py` — títulos y pies de las tarjetas; se elimina `TOTALS_TEXT` si ya no se usa.
- `tests/web/test_stats_cards_web.py` — se crea.
- `README.md` — ver Documentación.

**Documentación (R-09):**
- `README.md` — "Uso", párrafo de Estadísticas: una frase. Arriba se muestran tarjetas con las horas-persona, los registros (con los minutos de reloj), las personas con registros y los tickets de Jira del filtro elegido. Sin Jira, la tarjeta dice el motivo.
- `AGENTS.md` — sin cambios de documentación: la regla de dónde salen los totales ya quedó en la etapa 3.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales web (`TestClient`, SQLite temporal y `FakeJira` sobre `httpx.MockTransport` de `tests/jira_fakes.py`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Datos del caso de la etapa 3 (165 minutos-persona, 3 registros, 105 min, 3 personas) → la página muestra cuatro `<article>` dentro de un `class="grid"`, con `2,8` horas-persona y "165 minutos-persona", `3` registros y "105 minutos de reloj", y `3` personas con registros.
  - Período vacío → tarjetas con `0,0`, `0` y `0`, sin errores.
  - Jira configurado con 4 tickets en el filtro `open` → la tarjeta de Jira muestra `4` y la etiqueta "Incidencias abiertas".
  - `jira_filter=range` → la tarjeta muestra la etiqueta del rango con las fechas del período.
  - Jira sin configurar → la tarjeta muestra "Jira no está configurado." y ninguna cifra de tickets.
  - Jira con error y sin snapshot previo → la tarjeta muestra el mismo texto de problema que la tabla "Tickets de Jira por persona".
  - Snapshot truncado → la tarjeta muestra la cifra y el aviso de posibles faltantes.
  - Petición HTMX con `person_id` → la respuesta no contiene `<article>`.
  - `/stats?from=no-es-fecha` (`400`) → no hay tarjetas.
  - La página ya no contiene la línea "Registros: N · Minutos: …".
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos los comandos comunes.
- `uv run radar-equipo`, cargamos dos o tres registros y abrimos `/stats`: las cuatro tarjetas aparecen en una fila en escritorio y apiladas en móvil, con las mismas cifras que las tablas de abajo.

**Lista para aprobar cuando:**
- Las cifras de las tarjetas salen solo de `period_totals`, `ticket_total` y `format_hours`. Ni la ruta ni la plantilla suman ni cuentan nada.
- Se hace una sola llamada a `get_incidents` por carga de página (la misma de la tabla de Jira).
- Todos los textos de las tarjetas están en `ui_messages.py`, en español formal.
- No queda código ni constante sin uso (`TOTALS_TEXT` se borra si nadie la usa).
- Documentación al día: `README.md` ("Uso", Estadísticas) describe las tarjetas. `AGENTS.md` sin cambios: la regla ya está desde la etapa 3.

### Etapa 5 — Ajustes de las demás pantallas para Pico y revisión visual
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** hacemos ajustes mínimos de marcado para que Pico se vea bien en todas las pantallas, sin cambiar comportamiento:
- Toda `<table>` (también en los parciales `records_table.html` y `stats_member.html`) va dentro de `<div class="overflow-auto">`.
- Los formularios de filtros de Registros, Estadísticas e Incidencias agrupan sus campos en `<div class="grid">` para no apilar seis campos a lo ancho completo.
- Los atajos de duración del formulario van en `<div role="group">` con `class="secondary"`.
- Los botones de acción dentro de tablas (Editar, Eliminar, Desactivar) llevan `class="secondary outline"` si Pico los deja demasiado grandes.

Al final, el usuario recorre las pantallas en escritorio y en 375 px de ancho.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/records_list.html`, `records_table.html`, `record_form.html`
- `src/radar_equipo/web/templates/incidents.html`, `settings.html`
- `src/radar_equipo/web/templates/stats.html`, `stats_member.html`
- `tests/web/test_layout_web.py` — casos de marcado.

**Documentación (R-09):**
- Sin cambios de documentación: solo cambia el marcado de las plantillas. Las convenciones de interfaz ya quedaron en `AGENTS.md` ("Interfaz") en las etapas 1 y 2.

**Pruebas:**
- TDD: sí (las pruebas de marcado fallan antes del cambio).
- Tipos exigidos: funcionales web sobre el HTML renderizado, más una revisión visual manual del usuario.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Cada página completa con datos de prueba (`/records` con un registro, `/stats`, `/settings` con una persona y un área, `/incidents` con `FakeJira` y tickets; parametrizada) → cada `<table>` tiene como padre directo un `<div class="overflow-auto">`. Se analiza con `html.parser` de la biblioteca estándar.
  - Respuesta parcial HTMX de `/records` y de `/stats` con `person_id` → su tabla también está dentro de `overflow-auto`.
  - `/records/new` → los atajos de duración están dentro de un elemento con `role="group"`, y siguen teniendo `data-minutes` y `type="button"`.
  - El formulario de filtros de `/records` → sus `<label>` están dentro de un `class="grid"`, y sigue teniendo los atributos `hx-get`, `hx-target` y `hx-trigger` actuales.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas (no cambia Python; la suite completa debe seguir verde).

**Cómo lo comprobamos:**
- Corremos los comandos comunes.
- Revisión visual manual: el usuario recorre `/records`, `/records/new`, `/incidents`, `/stats` y `/settings` en escritorio y a 375 px, en tema claro y oscuro del sistema. Comprueba que no hay desbordes horizontales fuera de las tablas, que los mensajes `.error` y `.notice` se distinguen y que las filas `.inactive` se ven atenuadas.

**Lista para aprobar cuando:**
- Todas las tablas de la app están envueltas en `overflow-auto` y las pruebas lo verifican en cada pantalla.
- Ninguna prueba web existente cambió de comportamiento (los filtros HTMX, el borrado con confirmación y los atajos de duración funcionan igual).
- El usuario aprueba la revisión visual en escritorio y en móvil.
- Documentación al día: sin cambios de documentación, porque solo cambia el marcado de las plantillas.

## Riesgos y cosas a vigilar

- **Pico pone `width: 100%` a inputs, selects y botones de formulario, y les da margen inferior.** Los formularios en línea dentro de tablas (Configuración, Eliminar en Registros) pueden verse enormes. → La etapa 5 los ajusta con clases de Pico. Si no alcanza, se agrega una regla mínima en el `<style>` propio.
- **Tema oscuro automático.** Pico sigue `prefers-color-scheme`. Colores fijos en el CSS propio se verían mal. → Decisión 2: solo variables `--pico-*` (decisión tomada 1).
- **Contrato de la fase 2.** La etapa 3 toca `summary.py`. → Solo cambia un helper interno. Las pruebas existentes del resumen JSON deben pasar sin modificaciones, y el criterio exige los mismos campos que en `90305eb`.
- **Tarjeta de Jira truncada.** Con el tope de tickets, la cifra puede ser menor que la real. → La tarjeta muestra el aviso de posibles faltantes (etapa 4).
- **Ciclo de imports al registrar el menú.** → Decisión 5: `navigation.py` se registra desde `create_app` y ningún `routes_*` lo importa.
- **Archivo vendorizado manipulado o versión equivocada.** → Se comprueba contra `dist.integrity` del registro npm. Una prueba fija la versión `v2.1.1` del encabezado.
- **Tamaño del diff.** `pico.min.css` pesa unos 80 KB en pocas líneas. → No cuenta para el tope de 400 líneas, porque es un archivo vendorizado que no se revisa línea a línea. Se revisa su procedencia.

## ✅ Decisiones tomadas (2026-11-21)

Aprobadas por el usuario, todas según la recomendación:

1. **Tema:** se respeta el claro/oscuro del sistema (por defecto de Pico); colores propios solo con variables `--pico-*`.
2. **Tarjeta de Jira:** cuenta los tickets del filtro elegido en pantalla, igual que la tabla, sin segunda consulta.
3. **`TOTALS_TEXT`:** se quita.
4. **Título del menú:** texto sin enlace.

## Fuera de alcance

- Agregar una página de inicio en `/` o una ruta nueva.
- Gráficos (la serie semanal sigue en tabla).
- Personalizar el tema de Pico (colores de marca, variante `pico.<color>.min.css`) o cargar archivos CSS propios aparte de `base.html`.
- Cambiar campos de `StatsReport` o `PeriodSummary`.
- Agregar una política CSP o mover los `onclick` y `style` inline existentes.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261121_mejoras-visuales.md`.
- Tanda 1 (E1, E2) · base `8959640` · E1 APROBADA (reviewer 0.87, test-reviewer 0.93) · E2 APROBADA (reviewer 0.90, test-reviewer 0.93) · cobertura global 100 % · tiempos en el reporte. El commit `36c44c9` quedó sin estos estados por un fallo del script; se completan en el commit siguiente, que es la base de la tanda 2.
- Tanda 2 (E3) · base `5c318de` · E3 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: docstrings de una línea en `all_tickets`/`ticket_total`; falta prueba de `ticket_total` con vista truncada.
- Tanda 3 (E4) · base `4ebfc8d` · E4 APROBADA (reviewer 0.88, test-reviewer 0.93) · cobertura global 100 % · tiempos en el reporte. Desvío aceptado: campo de contexto `ticket_label` (etiqueta con fechas del rango). Menores: la prueba del truncado fija 2 por un issue repetido del fake (el cliente no deduplica por `issue_key`, preexistente); falta prueba de Jira OK con 0 tickets. Se corrigen en la tanda 4 con ámbito E4.
- Tanda 4 (E5) · base `47f5cb0` · E5 APROBADA (reviewer 0.88, test-reviewer 0.93) · revisión visual del usuario aprobada (2026-11-21) · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E4 (`1ceb93c`). Menor pendiente: `div role="group"` dentro de `<p>` en `record_form.html`, se corrige a continuación por el camino directo.
