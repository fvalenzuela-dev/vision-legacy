# ocultar-desestimados — Ocultar los desestimados en Incidencias e Historias

**Rama sugerida:** `fix/ocultar-desestimados` (ya activa)
**Fecha:** 2026-11-23
**Estado:** ✅ Completado

## ¿Qué queremos lograr?
Las pantallas Incidencias Jira (`/incidents`) e Historias (`/history`) dejan de mostrar los issues
en estado «Desestimado» o «Rechazado», en todos los filtros, y tampoco los cuentan en las pestañas.
Estadísticas no cambia: la tarjeta «Tickets desestimados» los sigue contando y el resumen del
período (`build_period_summary`, contrato de la fase 2) los conserva.

## Lo que sabemos hoy
- El trabajo empezó por el camino directo y escaló al flujo completo por tamaño (4 archivos de
  código y unas 290 líneas con pruebas y documentación). Los commits ya hechos se conservan: los de
  ámbito `(ocultar-desestimados)` sin `-E<N>` cuentan como commits de la etapa 1. **SHA base de la
  tanda 1: `d5acf5e`.**
  - `e3994df` 🔴 / `2bec124` 🟢: filtro en `IncidentService._build_view` y nombres de estado
    movidos a `jira/incidents.py`.
  - Revisión 1 (el `reviewer` rechazó porque el filtro también alcanzaba a `build_period_summary` y
    a `/stats/summary.json`): `e1a9abd` 🔴 / `ef8571c` 🔵 / `11aa768` 🟢. La revisión 1 aún no se
    revisó.
- `DISMISSED_STATUS_NAMES` y `is_dismissed_status` viven en `src/radar_equipo/jira/incidents.py:91-105`;
  `team_summary._is_dismissed` (`src/radar_equipo/jira/team_summary.py:179-181`) delega en
  `is_dismissed_status`.
- `get_incidents`, `get_stories` y `_get_view` reciben `hide_dismissed: bool = False`
  (keyword-only); `_build_view` descarta los desestimados antes de `_distribute`, así que las
  cifras de las pestañas ya salen sin ellos (`src/radar_equipo/jira/incidents.py:689-701`).
- Solo `routes_incidents.show_incidents` (`src/radar_equipo/web/routes_incidents.py:186`) y
  `routes_history.show_history` (`src/radar_equipo/web/routes_history.py:94`) pasan `True`.
  `build_period_summary` y `get_summary_issues` usan el valor por defecto y conservan los
  desestimados. El payload y la caché no cambian (`PAYLOAD_VERSION` sigue en 6).
- Los enlaces rechazados (`link_state` → `LinkState.REJECTED`, `REJECTED_STATUS_NAMES`) son otra
  cosa: insignias de la columna Enlazados, que no se tocan.
- Decisión confirmada con el usuario: solo cambian las dos pantallas; Estadísticas queda igual.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: es la única etapa; absorbe los commits del camino directo y la revisión 1. |

## Etapas

### Etapa 1 — Incidencias e Historias sin desestimados
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** ya está hecho en los commits del camino directo. La etapa los revisa
como unidad desde `d5acf5e`: un filtro opcional en la vista de Jira que solo activan las dos
pantallas, con una única definición de los nombres desestimados compartida con el resumen de
Jira. Si el revisor pide correcciones, van como commits nuevos `(ocultar-desestimados-E1)` con
descripción `revisión <k>: …`, sin reescribir historia.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — `DISMISSED_STATUS_NAMES`, `is_dismissed_status`,
  parámetro `hide_dismissed` en `get_incidents`, `get_stories`, `_get_view` y `_build_view`.
- `src/radar_equipo/jira/team_summary.py` — quita su copia de `DISMISSED_STATUS_NAMES` y usa
  `is_dismissed_status`.
- `src/radar_equipo/web/routes_incidents.py` — `get_incidents(..., hide_dismissed=True)`.
- `src/radar_equipo/web/routes_history.py` — `get_stories(..., hide_dismissed=True)`.
- `tests/integration/test_dismissed_hidden.py` — nuevo.
- `tests/web/test_incidents_web.py`, `tests/web/test_history_web.py` — pruebas de pantalla.
- `AGENTS.md`, `README.md` — ver abajo.

**Documentación (R-09):**
- `README.md` — secciones de Incidencias e Historias: no se muestran los estados «Desestimado» ni
  «Rechazado»; Estadísticas sí los cuenta.
- `AGENTS.md` — "Interfaz" (pantallas y `hide_dismissed`) y "Dominio" (`build_team_summary`: los
  nombres desestimados vienen de `jira/incidents.py`). Ojo: hoy dice que `team_summary` importa
  `DISMISSED_STATUS_NAMES`, pero importa `is_dismissed_status`; el texto debe decir lo que hace el
  código.

**Pruebas:**
- TDD: sí (commits 🔴 `e3994df` y `e1a9abd` antes de sus 🟢).
- Tipos exigidos: integración con base (SQLite temporal, Jira con `httpx.MockTransport`),
  funcionales de pantalla (`TestClient`) y regresión (T-05).
- Crítica: no (cambia qué se muestra, no cifras de negocio ni autorización).
- Casos de prueba (ya escritos):
  - `test_incidents_omit_dismissed_issues_in_every_filter` (parametrizada por `open`,
    `current_month`, `current_year`) → `get_incidents(..., hide_dismissed=True)` no trae issues
    «Desestimado» ni «Rechazado» (con espacios y mayúsculas distintas).
  - `test_stories_omit_dismissed_issues_in_every_filter` → lo mismo con `get_stories`.
  - `test_tab_counts_leave_out_dismissed_issues` → las cifras de `incident_tabs` no cuentan los
    desestimados.
  - `test_active_person_with_only_dismissed_keeps_a_zero_tab_and_outside_disappears` → la persona
    activa conserva su pestaña con 0 y la pestaña `outside` no aparece si solo tenía desestimados.
  - `test_views_keep_dismissed_issues_by_default` → sin `hide_dismissed` la vista los conserva.
  - `test_summary_issues_still_carry_the_dismissed_issues` → `get_summary_issues` los sigue trayendo.
  - `test_period_summary_keeps_dismissed_tickets_and_counts_them` (regresión de la revisión 1) →
    `build_period_summary` los incluye en `jira.tickets` y `meta.ticket_count`.
  - `test_dismissed_names_are_defined_once_in_incidents` → `team_summary` no define su propia
    `DISMISSED_STATUS_NAMES`.
  - `test_incidents_page_hides_dismissed_tickets_and_does_not_count_them` → `/incidents` no muestra
    la clave desestimada y la etiqueta de la pestaña no la cuenta.
  - `test_incidents_page_with_only_dismissed_keeps_zero_tab_and_no_outside_tab` → pestaña «(0)» y
    sin pestaña `outside`.
  - `test_history_page_hides_dismissed_stories_and_does_not_count_them` → igual en `/history`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=d5acf5e --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`
- `git log --oneline d5acf5e..HEAD --grep "(ocultar-desestimados"` muestra cada 🔴 antes de su 🟢.

**Lista para aprobar cuando:**
- `/incidents` y `/history`, con `open`, `current_month` y `current_year`, no muestran issues cuyo
  estado sea «desestimado» o «rechazado» tras `strip()`/`casefold()`, y las etiquetas «Nombre (n)»
  de las pestañas no los cuentan.
- Una persona activa que solo tenía desestimados conserva su pestaña con 0; la pestaña `outside`
  no aparece si solo la poblaban desestimados.
- Estadísticas no cambia: `/stats`, `/stats/summary.html` y `/stats/summary.json` dan las mismas
  cifras que en `d5acf5e` (la tarjeta «Tickets desestimados» los cuenta; `build_period_summary`
  los conserva en `jira.tickets` y `meta.ticket_count`). Solo las dos rutas de pantalla pasan
  `hide_dismissed=True` (`grep hide_dismissed=True src` da exactamente esas dos líneas).
- `DISMISSED_STATUS_NAMES` existe una sola vez en `src/` (en `jira/incidents.py`).
- Los enlaces rechazados de la columna Enlazados siguen igual (`link_state` y
  `REJECTED_STATUS_NAMES` sin cambios).
- El payload y la caché no cambian: `PAYLOAD_VERSION` sigue en 6.
- La suite completa, ruff, mypy y la cobertura sobre el diff (≥ 80 %) pasan en `HEAD`.
- Documentación al día: `README.md` explica que Incidencias e Historias no muestran esos estados y
  que Estadísticas sí los cuenta; `AGENTS.md` describe `hide_dismissed` y dice con exactitud qué
  importa `team_summary` de `jira/incidents.py`.

## Riesgos y cosas a vigilar
- Que otro llamador de `get_incidents`/`get_stories` herede el filtro → el valor por defecto es
  `False` y una prueba lo fija.
- Los nombres reales de estado en Jira pueden diferir → la lista sigue cerrada y revisable en un
  solo lugar.

## Fuera de alcance
- Unificar el `strip().casefold()` repetido en `team_summary._normalized`, `incidents.link_state`
  e `is_dismissed_status` (R-10): son una línea cada una (coincidencia trivial); queda como
  observación `[menor]` para otro trabajo.
- Cambios en Estadísticas, el correo o `/stats/summary.json`.
- Cambiar el payload, la caché o `PAYLOAD_VERSION`.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261123_ocultar-desestimados.md`.
- Tanda 1 (E1) — base `d5acf5e` (absorbe los commits del camino directo). E1 APROBADA tras 1 rechazo en el plan (ronda 1: reviewer RECHAZADA 0.88 por `AGENTS.md`; test-reviewer 0.95. Ronda 2: reviewer 0.92, test-reviewer 0.95). Cobertura global 99.83 %. Menores: docstring de `build_team_summary` aún cita `DISMISSED_STATUS_NAMES`; `strip().casefold()` repetido (fuera de alcance). Tiempos en el reporte.
