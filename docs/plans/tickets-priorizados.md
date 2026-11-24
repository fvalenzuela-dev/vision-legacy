# tickets-priorizados — Tarjeta «Tickets priorizados» en el Resumen de Jira

**Rama sugerida:** `feature/tickets-priorizados`
**Fecha:** 2026-11-24
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Algunos tickets de Jira llevan la etiqueta `LLT_Priorizado`. Agregamos una quinta tarjeta, **Tickets
priorizados**, al Resumen de Jira de Estadísticas y del correo (`/stats/summary.html`). Muestra una sola
cifra: los tickets pendientes ahora con la etiqueta más los resueltos en el período con la etiqueta. El
nombre de la etiqueta sale de una variable de entorno nueva, `JIRA_PRIORITY_LABEL`. Si la variable no
está definida, la tarjeta no aparece.

## Lo que sabemos hoy

- `JiraIssue` (`src/radar_equipo/jira/client.py:135`) no guarda etiquetas. `SEARCH_FIELDS`
  (`client.py:34`) no pide `labels`. `_parse_issue` (`client.py:332`) arma el issue; los campos
  opcionales (`status_category`, `epic_key`) tienen valor por defecto y una forma inesperada no es error.
- `PAYLOAD_VERSION = 6` (`src/radar_equipo/jira/incidents.py:41`). Un snapshot de otra versión no se
  reutiliza dentro del TTL (`incidents.py:610`), pero sí se sirve como dato viejo si Jira falla.
- `build_team_summary` (`src/radar_equipo/jira/team_summary.py:378`) es puro. Ya tiene las piezas que
  necesitamos:
  - `_resolved_in_period` (`:167`): resueltos en el período, en hora de Santiago.
  - `_is_dismissed` (`:179`), sobre `is_dismissed_status`.
  - `_pending` (`:265`), que salta los desestimados.
  - `_normalized` (`:139`): `strip()` + `casefold()`.
  - `_state` (`:144`): disponibilidad de cada sección.
- `TeamSummary` (`team_summary.py:110`) deja en `None` las cifras de una sección no utilizable.
- `stats_jira_view._cards` (`src/radar_equipo/web/stats_jira_view.py:196`) arma las 4 tarjetas en este
  orden: Tickets resueltos (`PRIMARY`), Historias finalizadas (`SUCCESS`), Tickets desestimados
  (`NEUTRAL`) y Tickets pendientes (`WARNING`). `_figure(None)` da «—». `build_jira_summary` (`:357`)
  devuelve solo `problem` cuando no hay Jira.
- Las dos plantillas recorren la misma lista sin contar:
  - `stats.html:73`: `{% for card in jira_summary.cards %}` dentro de `c-card-grid`, que usa
    `auto-fit, minmax(14rem, 1fr)` y admite 5 tarjetas (la fila de historias ya tiene 5).
  - `email_templates/stats_summary.html:109`: `stat_cards(jira_summary.cards)`, una fila `CARD_ROW`
    con `table-layout: fixed` que ya dibuja 5 celdas en `story_cards`.
  - Por eso **ninguna plantilla cambia** y no hay que recompilar `static/app.css`.
- `routes_stats.load_stats_page` (`src/radar_equipo/web/routes_stats.py:158`) llama a
  `build_team_summary` y tiene `settings` a mano. La pantalla y el correo pasan por ahí.
- Configuración (`src/radar_equipo/config.py`): las variables opcionales de Jira se validan con un
  `field_validator`. Por ejemplo, `jira_project` usa `PROJECT_KEY_PATTERN`, escribe el error en inglés
  con constante y no hace conversión de mayúsculas. Una variable definida sin Jira no es un error
  (`JIRA_JQL_HISTORY`).
- Regla de `jira/jql.py` (AGENTS.md, Jira): ningún texto del navegador ni de configuración entra en la
  JQL, salvo `JIRA_PROJECT` en `build_project_assignees_jql`.
- `/stats/summary.json` (`domain/summary.py`, `SummaryTicket`) copia campos uno por uno y no expone
  `JiraIssue`. Agregar `labels` a `JiraIssue` **no cambia** ese contrato.

## Decisiones de diseño (fijas para todas las etapas)

1. **Variable `JIRA_PRIORITY_LABEL`** (campo `Settings.jira_priority_label: str | None`, alias en la
   constante `JIRA_PRIORITY_LABEL_VAR`):
   - Es opcional, fuera del grupo de cuatro. Definida sin Jira no es error, pero no se usa.
   - Se valida tal como está escrita, igual que `JIRA_PROJECT`: `LABEL_PATTERN = re.compile(r"\S{1,255}")`
     con `fullmatch`. Una etiqueta de Jira no admite espacios y mide hasta 255 caracteres.
   - Vacía, en blanco, con espacios internos o de más de 255 caracteres da error con
     `INVALID_PRIORITY_LABEL_MESSAGE`, que nombra la variable.
2. **Comparación:** la etiqueta de Jira y la configurada se comparan tras `strip()` y `casefold()`, como
   los nombres de estado. Igualdad exacta de la cadena normalizada, nunca subcadena.
3. **Datos:**
   - `SEARCH_FIELDS` suma `"labels"` y `JiraIssue` gana `labels: tuple[str, ...] = ()`.
   - `_parse_labels` conserva las cadenas no vacías tal como llegan. Si el campo no es lista, queda `()`.
     Las entradas que no son texto se omiten.
   - `PAYLOAD_VERSION` sube a **7**. Un snapshot v6 se pide de nuevo dentro del TTL. Servido como dato
     viejo, trae las etiquetas vacías.
4. **Filtro en Python:** la etiqueta nunca entra en la JQL y no hay búsquedas nuevas. La carga en frío
   sigue haciendo 4 búsquedas con `JIRA_JQL_HISTORY` (2 sin ella).
5. **Conteo** (en `team_summary.py`, puro):
   - `build_team_summary(..., *, priority_label: str | None = None)` y `TeamSummary` gana
     `prioritized_enabled: bool = False` y `prioritized_count: int | None = None`.
   - Cuentan los tickets de `tickets_open` no desestimados con la etiqueta, más los de `tickets_resolved`
     resueltos en el período, no desestimados y con la etiqueta. Es la misma regla que «Tickets
     resueltos» y que `_pending`.
   - **Deduplicamos por `issue_key`** (contamos un conjunto de claves). En Jira un ticket no está en las
     dos secciones a la vez, pero cada sección tiene su propio snapshot y TTL (`tickets_open` se comparte
     con Incidencias). Un ticket resuelto entre dos snapshots podría aparecer en ambas.
   - `prioritized_count` vale `None` si cualquiera de las dos secciones no está disponible (error, no
     configurada o sin Jira).
   - Con `priority_label=None`: `prioritized_enabled=False`, `prioritized_count=None` y el resto del
     resumen no cambia.
   - Una sección truncada cuenta igual. El aviso de dato cortado ya lo muestran las alertas existentes.
6. **Vista** (`stats_jira_view._cards`):
   - Con `prioritized_enabled`, la tarjeta va **quinta, al final**:
     `SummaryCard(TICKETS_PRIORITIZED_CARD_TITLE, _figure(prioritized_count), tone=CardTone.ACCENT)`, sin
     nota ni nota al pie.
   - Al final, porque no se mueven las cuatro que la gente ya conoce ni sus pruebas por posición.
   - Sin la variable, la tarjeta no se dibuja (ni en pantalla ni en correo). Sin Jira, no hay bloque
     (como hoy).
   - El texto `ui_messages.TICKETS_PRIORITIZED_CARD_TITLE = "Tickets priorizados"`.
7. **Tono del correo: `ACCENT`.**
   - Es el único tono plano que no usa ninguna otra tarjeta del Resumen de Jira (`primary`, `success`,
     `neutral` y `warning` ya están tomados), así que la tarjeta se distingue.
   - No usamos `danger`: en el correo significa error o Warroom.
   - Su contraste (cifra/fondo ≥ 3:1, rótulo y nota/fondo ≥ 4.5:1) ya lo vigila
     `tests/unit/test_email_style.py`.
8. **`/stats/summary.json` no cambia.**

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola por tamaño: con la etapa 2 suma 10 archivos distintos (tope 8). Es configuración pura y no depende de nada. |
| 2 | 2, 3 | La 3 solo lee el campo `labels` que fija la sección de decisiones, así que se juzgan juntas. Suman 7 archivos y unas 250 líneas. |
| 3 | 4 | Va sola por tamaño: toca 8 archivos distintos. Une el conteo con la pantalla y el correo. |

## Etapas

### Etapa 1 — Variable `JIRA_PRIORITY_LABEL`
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos la variable opcional con su validador y su documentación. Todavía nadie
la usa.

**Archivos que se tocan:**
- `src/radar_equipo/config.py`: `JIRA_PRIORITY_LABEL_VAR`, `LABEL_PATTERN`,
  `INVALID_PRIORITY_LABEL_MESSAGE`, campo `jira_priority_label` y su `field_validator`.
- `tests/unit/test_config.py`: casos nuevos.
- `.env.example`: la variable comentada, con su explicación (opcional, sin espacios, hasta 255
  caracteres, sin uso si Jira no está configurado), justo después de `JIRA_PROJECT`.

**Documentación (R-09):**
- `README.md`: una fila nueva en la tabla de variables y una frase en el párrafo de variables opcionales
  (fuera del grupo de cuatro, cómo se valida). Si no está, la tarjeta no aparece; esto se menciona aquí y
  se describe en la etapa 4.
- `AGENTS.md`, sección Configuración: una viñeta con `JIRA_PRIORITY_LABEL`, que es opcional, que se
  valida con `LABEL_PATTERN` y que nunca entra en la JQL.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Sin la variable → `jira_priority_label is None`.
  - `LLT_Priorizado` → se conserva igual (sin cambiar mayúsculas).
  - `LLT Priorizado` (espacio interno) → `ValidationError` cuyo texto nombra `JIRA_PRIORITY_LABEL`.
  - Cadena vacía → `ValidationError`.
  - Solo espacios → `ValidationError`.
  - Tabulación o salto de línea dentro → `ValidationError`.
  - Espacio al inicio o al final (` LLT_Priorizado`) → `ValidationError`.
  - 255 caracteres sin espacios → válida.
  - 256 caracteres → `ValidationError`.
  - Definida sin ninguna variable de Jira → no es error y conserva el valor.
  - El mensaje de error no contiene el valor rechazado (`hide_input_in_errors`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_config.py`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`

**Lista para aprobar cuando:**
- `Settings(JIRA_PRIORITY_LABEL="LLT_Priorizado").jira_priority_label == "LLT_Priorizado"`.
- Cualquier valor con espacios, vacío o de más de 255 caracteres falla con un error que nombra
  `JIRA_PRIORITY_LABEL`, en inglés y desde una constante de módulo.
- La variable definida sin Jira no rompe la carga de `Settings`.
- `.env.example` trae la variable comentada con su explicación.
- Documentación al día: `README.md` (tabla y párrafo de variables) y `AGENTS.md` (Configuración)
  describen `JIRA_PRIORITY_LABEL`.

### Etapa 2 — Pedir y guardar las etiquetas de Jira (`PAYLOAD_VERSION` 7)
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** la búsqueda pide `labels`, `JiraIssue` las guarda y subimos la versión del
payload para que los snapshots viejos se pidan de nuevo.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py`: `"labels"` en `SEARCH_FIELDS`, campo `labels` en `JiraIssue`,
  `_parse_labels` y su uso en `_parse_issue`.
- `src/radar_equipo/jira/incidents.py`: `PAYLOAD_VERSION = 7`.
- `tests/jira_fakes.py`: `issue_json(..., labels=None)` agrega el campo crudo solo si se pasa.
- `tests/unit/test_jira_client.py`: casos de parseo y de campos pedidos.
- `tests/integration/test_incidents.py`: casos de versión del snapshot.

**Documentación (R-09):**
- `AGENTS.md`, sección Jira: «La búsqueda también pide `labels`…» (se guardan tal como llegan, forma
  inesperada → `()`).
- `AGENTS.md`, sección Dominio: `PAYLOAD_VERSION` vale 7 y qué agregó la 7 (snapshot v6 → se pide de
  nuevo; como dato viejo, etiquetas vacías).
- `README.md`: sin cambios de documentación. No hay comportamiento visible todavía.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (cliente sobre `httpx.MockTransport`) e integración con SQLite temporal (la
  caché de snapshots).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - El cuerpo de la búsqueda incluye `labels` en `fields`.
  - `labels: ["LLT_Priorizado", "otra"]` → `("LLT_Priorizado", "otra")`, en el mismo orden.
  - Sin el campo `labels` → `()`.
  - `labels: null` → `()`.
  - `labels: "LLT_Priorizado"` (texto, no lista) → `()`, sin `JiraUnavailableError`.
  - `labels: {"a": 1}` → `()`, sin error.
  - `labels: [1, null, "", "LLT_Priorizado"]` → `("LLT_Priorizado",)`.
  - `PAYLOAD_VERSION == 7`.
  - Un snapshot v6 dentro del TTL → se vuelve a pedir a Jira (una búsqueda más) y el nuevo trae `labels`.
  - Un snapshot v6 con Jira caído → se sirve como dato viejo (`stale`), con `labels == ()` en sus issues.
  - Un snapshot v7 guardado y leído → conserva `labels`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_jira_client.py tests/integration/test_incidents.py`
- `uv run mypy src`, `uv run ruff check`

**Lista para aprobar cuando:**
- La búsqueda pide `labels` y `JiraIssue.labels` refleja lo que manda Jira, con `()` ante cualquier forma
  inesperada y sin lanzar error.
- `PAYLOAD_VERSION` vale 7 y un snapshot v6 no se reutiliza dentro del TTL.
- La JQL enviada no cambia: ninguna prueba existente de JQL se modifica.
- Documentación al día: `AGENTS.md` (Jira y Dominio) menciona `labels` y `PAYLOAD_VERSION` 7. README
  declarado sin cambios porque no hay efecto visible.

### Etapa 3 — Contar los tickets priorizados en `build_team_summary`
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** `build_team_summary` recibe la etiqueta y calcula `prioritized_enabled` y
`prioritized_count` con la regla de la decisión 5. Todavía nadie la llama con etiqueta.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py`:
  - el parámetro keyword-only `priority_label` y los dos campos de `TeamSummary`;
  - `_has_label(issue, label)`, que reutiliza `_normalized`;
  - `_prioritized_count(open_section, resolved, label)`, que reutiliza `_resolved_in_period` e
    `_is_dismissed` (sin duplicar la lógica de `_pending`).
- `tests/unit/test_team_summary.py`: casos nuevos.

**Documentación (R-09):**
- `AGENTS.md`, sección Dominio, viñeta `build_team_summary`: una subviñeta «Tickets priorizados» con la
  regla (pendientes + resueltos del período, sin desestimados, deduplicados por clave, etiqueta
  comparada con `strip`/`casefold`, `None` si alguna sección falla, deshabilitado sin etiqueta).
- `README.md`: sin cambios de documentación. Todavía no se ve en pantalla (se documenta en la etapa 4).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no. Es una cifra informativa, no dinero ni autorización.
- Casos de prueba (se escriben primero; período fijo y `today` fijo):
  - Sin `priority_label` → `prioritized_enabled is False`, `prioritized_count is None` y el resto de
    `TeamSummary` igual que sin el parámetro.
  - Pendiente con la etiqueta, no desestimado → cuenta 1.
  - Pendiente con la etiqueta y estado «Desestimado» → 0.
  - Pendiente sin la etiqueta → 0.
  - Resuelto en el período con la etiqueta → 1.
  - Resuelto en el período con la etiqueta y estado «Rechazado» → 0.
  - Resuelto el día anterior al período (dentro del margen de la JQL) con la etiqueta → 0.
  - Resuelto con `resolutiondate` vacía o sin zona → 0.
  - Resuelto el día siguiente al período a las 01:30 UTC (todavía es el último día en Santiago) →
    cuenta 1, igual que `resolved_count`.
  - Etiqueta de Jira ` llt_priorizado ` con la configurada `LLT_Priorizado` → cuenta.
  - Etiqueta `LLT_Priorizado2` o `XLLT_Priorizado` → 0 (no es subcadena).
  - Issue con varias etiquetas, entre ellas la buscada → cuenta 1.
  - La misma clave en `tickets_open` y en `tickets_resolved` (del período) → cuenta 1.
  - Dos pendientes y un resuelto, todos con la etiqueta → 3.
  - Secciones vacías y disponibles → 0.
  - `tickets_open` con error → `None` (con `prioritized_enabled` verdadero).
  - `tickets_resolved` con error → `None`.
  - Sin Jira (`reason=NO_JIRA` en ambas) → `None`.
  - `tickets_open` truncada → cuenta lo recibido (número, no `None`).
  - Las secciones de historias no aportan: una historia con la etiqueta en `stories_open` o
    `stories_resolved` → 0.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py`
- `uv run mypy src`, `uv run ruff check`

**Lista para aprobar cuando:**
- `prioritized_count` cumple todos los casos anteriores. La plantilla no participa: el cálculo vive solo
  en `team_summary.py`.
- No hay lógica copiada de `_pending` ni de `_resolved_in_period` (R-10). Las constantes nuevas, si las
  hay, van a nivel de módulo.
- Las pruebas existentes de `test_team_summary.py` pasan sin modificarse.
- Documentación al día: `AGENTS.md` (Dominio, `build_team_summary`) describe la regla de tickets
  priorizados. README declarado sin cambios.

### Etapa 4 — Tarjeta en pantalla y en correo
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:**
- `load_stats_page` pasa `settings.jira_priority_label` a `build_team_summary`.
- `_cards` agrega la quinta tarjeta cuando `prioritized_enabled`.
- Las plantillas no cambian: las dos recorren `jira_summary.cards`.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py`: pasar `priority_label=settings.jira_priority_label`.
- `src/radar_equipo/web/stats_jira_view.py`: la tarjeta en `_cards` (decisión 6). El docstring pasa de
  «four cards» a decir que la quinta es opcional.
- `src/radar_equipo/web/ui_messages.py`: `TICKETS_PRIORITIZED_CARD_TITLE`.
- `tests/unit/test_stats_jira_view.py`: casos de la vista.
- `tests/web/test_stats_cards_web.py`: casos de pantalla.
- `tests/web/test_stats_email_web.py`: casos de correo.

**Documentación (R-09):**
- `README.md`, Estadísticas → Resumen de Jira: «cuatro tarjetas» pasa a cuatro más **Tickets
  priorizados** (solo con `JIRA_PRIORITY_LABEL`). Se explica qué cuenta (pendientes ahora + resueltos en
  el período con la etiqueta, sin desestimados, la etiqueta sin distinguir mayúsculas) y que también va
  en el correo.
- `AGENTS.md`, Interfaz:
  - En «Resumen de Jira en `stats.html`»: 4 o 5 `c-stat`, con la quinta solo con la variable y «—» si
    `tickets_open` o `tickets_resolved` falla.
  - En «Correo»: la lista de tonos del Resumen de Jira suma `accent` para Tickets priorizados.
- Sin cambios en `static/app.css`: no se tocan plantillas ni `styles/app.css`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (vista) y funcionales de API (`TestClient` sobre `/stats` y
  `/stats/summary.html`, con Jira sobre `httpx.MockTransport` de `tests/jira_fakes.py`).
- Crítica: no.
- Casos de prueba (se escriben primero). Un caso por estado degradado en cada bloque y una aserción por
  cada valor visual fijado:
  - **Vista (`build_jira_summary`):**
    - Con etiqueta y cifra 3 → `cards` tiene 5 elementos. El quinto tiene título
      `TICKETS_PRIORITIZED_CARD_TITLE` (`"Tickets priorizados"`), `value == "3"`, sin nota ni nota al pie y
      `tone is CardTone.ACCENT`.
    - Con etiqueta, el orden de las cuatro primeras no cambia (resueltos, finalizadas, desestimados,
      pendientes).
    - Sin etiqueta → `cards` tiene 4 elementos y ninguno con ese título.
    - Con etiqueta y `prioritized_count=None` → quinto `value == "—"`, también sin nota.
    - Sin Jira → `problem` es `JIRA_NOT_CONFIGURED_TEXT` y `cards == []`.
  - **Pantalla (`GET /stats`):**
    - Con `JIRA_PRIORITY_LABEL` y tickets etiquetados (1 pendiente, 1 resuelto del período, 1 resuelto
      desestimado y 1 sin la etiqueta) → la sección `stats-jira-summary-heading` tiene 5
      `article.c-card.c-stat`. El quinto tiene `c-stat__label` «Tickets priorizados», `c-stat__value`
      «2» y ningún `c-stat__note`.
    - Sin la variable → 4 `c-stat` y el texto «Tickets priorizados» no aparece en la página.
    - `tickets_open` con error (Jira responde 500 a esa JQL) → quinta tarjeta con «—».
    - `tickets_resolved` con error → quinta tarjeta con «—».
    - Sin Jira configurado (variable definida) → la sección solo trae `JIRA_NOT_CONFIGURED_TEXT` y no
      aparece «Tickets priorizados».
    - Con la variable, ninguna JQL enviada contiene el texto de la etiqueta (`FakeJira.jqls`) y la
      cantidad de búsquedas en frío es la misma que sin la variable (4 con `JIRA_JQL_HISTORY`).
    - Etiqueta en Jira con otras mayúsculas (`llt_priorizado`) → cuenta.
  - **Correo (`GET /stats/summary.html`):**
    - Con la variable → la primera fila `CARD_ROW` tiene 5 celdas `CARD_CELL`. La quinta usa
      `CARD_BOX_STYLES["accent"]`, su cifra «2» va con `CARD_VALUE_STYLES["accent"]`, su rótulo
      «Tickets priorizados» con `CARD_LABEL_STYLES["accent"]` y no hay elemento con
      `CARD_NOTE_STYLES["accent"]` en esa celda.
    - Sin la variable → la primera fila `CARD_ROW` tiene 4 celdas y «Tickets priorizados» no aparece.
    - `tickets_open` con error → quinta celda con «—».
    - `tickets_resolved` con error → quinta celda con «—».
    - Sin Jira configurado → no aparece «Tickets priorizados».
  - **Contrato:** `GET /stats/summary.json` con la variable → las claves de cada `jira.tickets[]` son las
    mismas de hoy (sin `labels`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_stats_jira_view.py tests/web/test_stats_cards_web.py tests/web/test_stats_email_web.py`
- Suite completa: `uv run python -m pytest --cov --cov-branch --cov-report=xml` y
  `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`.
- `uv run python -m pytest tests/unit/test_build_css.py` sigue verde (prueba de que no se tocó ninguna
  plantilla).
- Manual (opcional): con `JIRA_PRIORITY_LABEL=LLT_Priorizado` en el `.env`, abrir `/stats` y ver la
  quinta tarjeta. Descargar el correo y ver la quinta tarjeta en la fila del Resumen de Jira.

**Lista para aprobar cuando:**
- Con la variable, el Resumen de Jira de `/stats` y del correo muestra «Tickets priorizados» en quinto
  lugar, con la cifra de `prioritized_count`, sin nota y en el correo con tono `accent`.
- Sin la variable, pantalla y correo quedan idénticos a hoy (4 tarjetas).
- Con `tickets_open` o `tickets_resolved` caída, la tarjeta muestra «—». Sin Jira no hay tarjeta.
- No cambian `stats.html`, `stats_summary.html`, `styles/app.css`, `static/app.css` ni
  `/stats/summary.json`.
- La plantilla no cuenta: la cifra llega formateada desde `stats_jira_view`.
- Documentación al día: `README.md` (Estadísticas) describe la quinta tarjeta y su condición.
  `AGENTS.md` (Interfaz: Resumen de Jira y Correo) suma la tarjeta y el tono `accent`.

## Riesgos y cosas a vigilar

- **Snapshot v6 servido como dato viejo** → trae etiquetas vacías y la tarjeta mostraría 0 junto al aviso
  de dato viejo. Es raro (solo si Jira falla justo tras desplegar) y queda documentado en AGENTS.md. No
  forzamos «—» para no complicar el estado.
- **Nombre real de la etiqueta distinto** (mayúsculas, espacios alrededor en Jira) → la comparación con
  `strip`/`casefold` lo absorbe.
- **Snapshots desfasados entre secciones** → la deduplicación por clave evita contar dos veces un ticket.
  La cifra sigue siendo una mezcla de foto del momento (pendientes) y período (resueltos), tal como
  pidió el usuario.
- **Ancho de 5 tarjetas en el correo** (640 px, `table-layout: fixed`) → ya probado por la fila de
  historias. Si se ve apretado, lo detecta la prueba manual pendiente del correo.
- **Pruebas existentes que fijan «4 tarjetas»** → con la variable sin definir en los ajustes de prueba
  por defecto (`jira_settings`), siguen igual. La implementación no debe definirla por defecto en los
  dobles.

## Fuera de alcance

- Desglose de priorizados (pendientes frente a resueltos, por persona o por estado) o nota en la tarjeta.
- Marcar los tickets priorizados en Incidencias o Historias.
- Exponer etiquetas en `/stats/summary.json`.
- Etiquetas en historias (solo cuentan las secciones de tickets).
- Varias etiquetas configurables.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->

- Reporte de telemetría: `<dir>/vision-legacy/20261124_tickets-priorizados.md`.
- Tanda 1 (E1) — base `b0c9b46`. E1 APROBADA (reviewer 0.93, test-reviewer 0.95). Cobertura global 99.83 %. Menores: `_validate_priority_label` repite la forma de `_validate_project` (trivial); el README ya menciona la tarjeta (confirmar en E4); `MAX_LABEL_LENGTH` declarado a mitad del archivo de pruebas. Tiempos en el reporte.
  - SHA base de la tanda 2: `7a41269`.
- Tanda 2 (E2, E3) — base `7a41269`. E2 APROBADA (reviewer 0.92, test-reviewer 0.95); E3 APROBADA (reviewer 0.92, test-reviewer 0.95). Incluye menor de E1. Cobertura global 99.83 %. Menores: «`PAYLOAD_VERSION` sigue en 7» en AGENTS.md (decir «vale 7»); `_prioritized_count` sin `Args:`/`Returns:`; truncado solo probado en `tickets_open`. Tiempos en el reporte.
  - SHA base de la tanda 3: `b96c384`.
- Tanda 3 (E4) — base `b96c384`. E4 APROBADA (reviewer 0.93, test-reviewer 0.95). Incluye menores de E2 y E3. Cobertura global 99.83 %. Sin menores pendientes. Tiempos en el reporte.
