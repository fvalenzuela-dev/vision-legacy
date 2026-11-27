# tickets-resueltos-agente — Tarjeta «Tickets resueltos por agentes» en el Resumen de Jira

**Rama sugerida:** `feature/tickets-resueltos-agente` (ya creada, base `1ff3646`)
**Fecha:** 2026-11-27
**Estado:** ✅ Completado

## ¿Qué queremos lograr?

Algunos tickets que resuelven los agentes llevan la etiqueta `LLT_Agent_Resolved`. Sumamos una tarjeta
nueva, **Tickets resueltos por agentes**, al final del Resumen de Jira de Estadísticas y del correo
(`/stats/summary.html`). Muestra cuántos de los tickets resueltos en el período tienen esa etiqueta. El
nombre de la etiqueta sale de una variable nueva, `JIRA_AGENT_LABEL`; sin ella (o sin Jira) la tarjeta no
aparece. Copiamos el precedente de **Tickets priorizados** (`JIRA_PRIORITY_LABEL`, plan
`docs/plans/tickets-priorizados.md`).

## Lo que sabemos hoy

- Configuración (`src/radar_equipo/config.py`):
  - `JIRA_PRIORITY_LABEL_VAR` (`:37`), `LABEL_PATTERN = \S{1,255}` (`:38`) e
    `INVALID_PRIORITY_LABEL_MESSAGE` (`:54`), que nombra la variable.
  - `jira_priority_label` (`:90`) y su validador `_validate_priority_label` (`:150`) con `fullmatch`.
    Es opcional, fuera del grupo de cuatro y definida sin Jira no es error.
  - `INVALID_PRIORITY_LABEL_MESSAGE` también lo usa `JiraClient.set_label`
    (`tests/unit/test_jira_client.py:1496`): no se cambia su texto.
  - `.env.example:26-28` documenta `JIRA_PRIORITY_LABEL` (comentada, con ejemplo).
- Dominio (`src/radar_equipo/jira/team_summary.py`, funciones puras):
  - `TeamSummary` (`:131-132`) termina con `prioritized_enabled` y `prioritized_count`.
  - `_resolved_in_period` (`:167`), `_is_dismissed` (`:184`) y `_has_label` (`:188`, sobre
    `has_label` de `jira/incidents.py`: `strip()` + `casefold()`, igualdad exacta).
  - `_prioritized_count` (`:193`) filtra «no desestimado y con etiqueta» y cuenta claves distintas.
  - `build_team_summary` (`:411`) recibe `priority_label` keyword-only y calcula `counted_tickets`
    (resueltos del período sin desestimados), que es justo la base de «Tickets resueltos».
  - Las etiquetas ya se piden a Jira (`labels` en `SEARCH_FIELDS`, `PAYLOAD_VERSION` 7): no hace falta
    ninguna búsqueda nueva ni subir la versión.
- Vista (`src/radar_equipo/web/stats_jira_view.py:197`): `_cards` arma 4 tarjetas y agrega
  «Tickets priorizados» (`CardTone.ACCENT`) si `team.prioritized_enabled`. `_figure(None)` da «—».
- Ruta (`src/radar_equipo/web/routes_stats.py:204`): `load_stats_page` pasa
  `priority_label=settings.jira_priority_label` a `build_team_summary`. Pantalla y correo pasan por ahí.
- Plantillas: `stats.html` y `email_templates/stats_summary.html` recorren `jira_summary.cards` sin
  contar. **Ninguna plantilla cambia** y no hay que recompilar `static/app.css`.
  - Pantalla: `.c-card-grid` usa `repeat(auto-fit, minmax(14rem, 1fr))` (`styles/app.css:814`), así que
    una sexta tarjeta pasa sola a la fila siguiente.
  - Correo: `stat_cards` dibuja una sola fila `CARD_ROW` (`table-layout: fixed`).
- Textos: `ui_messages.TICKETS_PRIORITIZED_CARD_TITLE` (`ui_messages.py:284`).
- Pruebas de precedente: `tests/unit/test_config.py:249-317`, `tests/unit/test_team_summary.py:1155+`,
  `tests/unit/test_stats_jira_view.py:181-290`, `tests/web/test_stats_email_web.py:1584-1711`
  (`labeled_jira_block(..., priority_label=...)`, `PRIORITIZED_POSITION`).

## Decisiones de diseño (fijas para todas las etapas)

1. **Variable `JIRA_AGENT_LABEL`** (`Settings.jira_agent_label: str | None`, alias en la constante
   `JIRA_AGENT_LABEL_VAR`). Opcional, fuera del grupo de cuatro, definida sin Jira no es error ni se usa,
   nunca entra en la JQL. Se valida igual que `JIRA_PRIORITY_LABEL` (`LABEL_PATTERN` con `fullmatch`).
   El error es una constante nueva, `INVALID_AGENT_LABEL_MESSAGE`, que nombra `JIRA_AGENT_LABEL`.
   Para no duplicar el validador (`R-10`), un solo `field_validator("jira_priority_label",
   "jira_agent_label")` elige el mensaje con un mapa campo → mensaje, como `JQL_VARS` hace con las JQL.
   `INVALID_PRIORITY_LABEL_MESSAGE` conserva su texto.
2. **Cifra** (`TeamSummary.agent_resolved_enabled: bool = False` y
   `agent_resolved_count: int | None = None`, con `agent_label` keyword-only en `build_team_summary`):
   claves distintas de `counted_tickets` (resueltos en el período, sin desestimados, misma regla que
   «Tickets resueltos») cuya etiqueta coincide según `has_label`. Historias no aportan. `None` si
   `tickets_resolved` no está disponible o sin `agent_label`. Es siempre ≤ `resolved_count`.
   El filtro «no desestimado + etiqueta + claves distintas» se extrae a un ayudante común
   (por ejemplo `_labeled_keys(issues, label) -> set[str]`) que usan `_prioritized_count` y la cifra
   nueva (`R-10`), sin cambiar el resultado de priorizados.
3. **Tarjeta:** título `ui_messages.TICKETS_AGENT_RESOLVED_CARD_TITLE = "Tickets resueltos por agentes"`
   (sigue el patrón «Tickets …» de las otras cuatro), sin nota, tono `CardTone.PRIMARY` (es un
   subconjunto de «Tickets resueltos», que también es azul; no se crea ningún tono). Va al final de la
   lista, después de «Tickets priorizados» si existe. Aparece en `/stats` y en el correo; **no** en
   `/stats/summary.json`.
4. **Correo con 6 celdas.** Lo evaluamos y **cabe en una sola fila, sin cambiar estilos**:
   - Ancho útil: 640 px − 2 × 24 px de `BLOCK_CELL` ≈ 592 px. Con `table-layout: fixed`, cada celda
     mide ≈ 98 px; menos 5 px de `CARD_CELL` por lado y 6 px de `CARD_INNER` por lado quedan ≈ 76 px de
     contenido.
   - Una cifra de 30 px en negrita mide ≈ 17–18 px por dígito: hasta 4 dígitos (≈ 72 px) entran. Con
     las cifras de un mes o un año del equipo (2–3 dígitos) sobra espacio.
   - Los rótulos de 12 px pasan a 2–3 líneas («Tickets resueltos por agentes» ≈ 3). La nota de
     «Tickets pendientes» (10 px) ya se envuelve hoy con 5 celdas; con 6 la fila crece algo en alto
     (`height="118"` es un mínimo), pero las celdas siguen alineadas porque comparten la fila.
   - Por eso **no** abrimos una segunda fila ni tocamos `CARD_ROW`, `CARD_FIGURE_SIZE` ni `CARD_INNER`.
     La prueba manual de la etapa 3 lo confirma en Gmail y Outlook. Si allí se viera mal, la solución
     mínima sería partir `stat_cards` en filas de hasta 5 celdas, como trabajo aparte.

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1, 2 | Configuración y cálculo puro, sin efecto visible; el diseño ya está fijado arriba y tocan archivos distintos (7 archivos, < 250 líneas). |
| 2 | 3 | Va sola: requiere una prueba manual del usuario (pantalla y correo en Gmail y Outlook). |

## Etapas

### Etapa 1 — Variable `JIRA_AGENT_LABEL`
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** agregamos la variable opcional `JIRA_AGENT_LABEL` a `Settings`, validada como
`JIRA_PRIORITY_LABEL` con un validador compartido. Todavía nadie la lee: solo se carga y se valida.

**Archivos que se tocan:**
- `src/radar_equipo/config.py` — `JIRA_AGENT_LABEL_VAR`, `INVALID_AGENT_LABEL_MESSAGE`, campo
  `jira_agent_label`, mapa campo → mensaje y el validador compartido para las dos etiquetas.
- `.env.example` — bloque comentado junto a `JIRA_PRIORITY_LABEL`: «Optional and independent of the
  four above: Jira label that marks tickets resolved by agents, written exactly as in Jira (no spaces,
  up to 255 characters). It is not used unless Jira is configured» y `# JIRA_AGENT_LABEL=LLT_Agent_Resolved`.
- `tests/unit/test_config.py` — pruebas nuevas.

**Documentación (R-09):**
- `README.md` — tabla de variables (junto a `JIRA_PRIORITY_LABEL`, línea ~41): fila `JIRA_AGENT_LABEL`,
  «Etiqueta de Jira que marca los tickets resueltos por agentes, tal como está en Jira (sin espacios,
  hasta 255 caracteres); opcional, fuera del grupo de cuatro. Si no está, la tarjeta de tickets resueltos
  por agentes no aparece», por defecto «sin definir»; y el párrafo de la línea ~52 menciona también esta
  variable.
- `AGENTS.md` — «Configuración»: viñeta `JIRA_AGENT_LABEL` (`Settings.jira_agent_label`, `LABEL_PATTERN`,
  error `INVALID_AGENT_LABEL_MESSAGE`, nunca entra en la JQL, sin Jira no es error ni se usa; validador
  compartido con `JIRA_PRIORITY_LABEL`). La viñeta dice «aún no la usa ninguna pantalla» hasta la etapa 3.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `config.JIRA_AGENT_LABEL_VAR == "JIRA_AGENT_LABEL"` y el texto de `INVALID_AGENT_LABEL_MESSAGE`
    contiene `JIRA_AGENT_LABEL`.
  - Sin la variable → `settings.jira_agent_label is None`.
  - `JIRA_AGENT_LABEL=LLT_Agent_Resolved` con Jira completo → se guarda tal cual (sin cambiar mayúsculas).
  - Definida sin las cuatro variables de Jira → no hay error y se guarda.
  - Vacía, en blanco, con un espacio interno, con un salto de línea o de 256 caracteres →
    `ValidationError` con `INVALID_AGENT_LABEL_MESSAGE` (parametrizado).
  - Exactamente 255 caracteres sin espacios y un solo carácter → válida (bordes).
  - Una `JIRA_PRIORITY_LABEL` inválida sigue fallando con `INVALID_PRIORITY_LABEL_MESSAGE` y no con el
    mensaje del agente (regresión del validador compartido).
  - Las dos variables definidas con el mismo valor → ambas válidas (no se exige que difieran).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_config.py`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `Settings` expone `jira_agent_label` con alias `JIRA_AGENT_LABEL` y la valida con `LABEL_PATTERN`.
- Hay un solo validador para las dos etiquetas y cada error nombra su propia variable;
  `INVALID_PRIORITY_LABEL_MESSAGE` conserva su texto y las pruebas existentes de config y cliente pasan.
- `.env.example` trae `# JIRA_AGENT_LABEL=LLT_Agent_Resolved` comentada con su explicación en inglés.
- Ningún módulo fuera de `config.py` lee todavía la variable.
- Documentación al día: `README.md` (tabla de variables) y `AGENTS.md` («Configuración») describen
  `JIRA_AGENT_LABEL`.

### Etapa 2 — Cifra de resueltos por agentes en `build_team_summary`
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** `build_team_summary` gana el parámetro keyword-only `agent_label` y `TeamSummary`
los campos `agent_resolved_enabled` y `agent_resolved_count`. Extraemos el filtro común con priorizados a
un ayudante. Nada lo llama todavía con la etiqueta, así que la pantalla no cambia.

**Archivos que se tocan:**
- `src/radar_equipo/jira/team_summary.py` — campos nuevos, parámetro, ayudante común
  (`_labeled_keys` o similar) y `_prioritized_count` reescrito sobre él; docstring de
  `build_team_summary` con `agent_label`.
- `tests/unit/test_team_summary.py` — pruebas nuevas.

**Documentación (R-09):**
- `AGENTS.md` — «Dominio», lista de `build_team_summary`: viñeta «Tickets resueltos por agentes
  (`agent_resolved_count`, solo con `agent_label` keyword-only, de `JIRA_AGENT_LABEL`)» con la regla de
  la decisión 2 (resueltos del período sin desestimados, `has_label`, claves distintas, historias no
  aportan, `None` sin `tickets_resolved`, la etiqueta no entra en la JQL).
- `README.md` — sin cambios de documentación — todavía no hay nada visible para quien usa la app.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no (cifra informativa, sin dinero ni autorización).
- Casos de prueba (se escriben primero):
  - Sin `agent_label` → `agent_resolved_enabled is False` y `agent_resolved_count is None`.
  - Con la etiqueta: 3 tickets resueltos en el período, 2 con `LLT_Agent_Resolved` → `2`.
  - Comparación: `" llt_agent_resolved "` en Jira con `LLT_Agent_Resolved` configurada → cuenta;
    `LLT_Agent_Resolved_Old` o `Agent` → no cuenta (igualdad exacta, nunca subcadena).
  - Ticket con la etiqueta pero resuelto fuera del período (antes, después o sin `resolutiondate`) → no
    cuenta.
  - Ticket con la etiqueta y estado «Desestimado» o «Rechazado» → no cuenta.
  - Ticket pendiente (`tickets_open`) con la etiqueta → no cuenta (solo resueltos).
  - Historia resuelta con la etiqueta (`stories_resolved`) → no cuenta.
  - La misma clave dos veces en `tickets_resolved` → cuenta una vez.
  - Ningún resuelto con la etiqueta → `0` (no `None`).
  - `tickets_resolved` con error o sin Jira → `None` con `agent_resolved_enabled` verdadero.
  - `tickets_open` con error → la cifra se calcula igual (no depende de pendientes).
  - `tickets_resolved` truncada → cuenta lo recibido.
  - La cifra nunca supera `resolved_count` (mismo conjunto de entrada).
  - Regresión de priorizados: con `priority_label` y `agent_label` a la vez, `prioritized_count` da lo
    mismo que sin `agent_label`, y las pruebas existentes de priorizados siguen pasando.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest tests/unit/test_team_summary.py`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`.

**Lista para aprobar cuando:**
- `build_team_summary(..., agent_label="LLT_Agent_Resolved")` devuelve en `agent_resolved_count` las
  claves distintas de tickets resueltos en el período, no desestimados, con la etiqueta.
- Sin `agent_label`, `TeamSummary` queda igual que antes (`agent_resolved_enabled=False`, cifra `None`).
- `_prioritized_count` y la cifra nueva comparten el mismo ayudante; no hay dos copias del filtro.
- No cambia ninguna JQL, ni `SEARCH_FIELDS`, ni `PAYLOAD_VERSION`.
- Documentación al día: `AGENTS.md` («Dominio», `build_team_summary`) describe la cifra; `README.md` sin
  cambios — no hay efecto visible aún.

### Etapa 3 — Tarjeta en `/stats` y en el correo
**Estado:** ✅ Aprobada
**Tanda:** 2
**Depende de:** etapas 1 y 2.

**Qué vamos a hacer:** conectamos la variable con la cifra y dibujamos la tarjeta. `load_stats_page`
pasa `agent_label=settings.jira_agent_label`; `_cards` agrega la tarjeta al final si
`team.agent_resolved_enabled`. Las plantillas no cambian.

**Archivos que se tocan:**
- `src/radar_equipo/web/ui_messages.py` — `TICKETS_AGENT_RESOLVED_CARD_TITLE = "Tickets resueltos por agentes"`.
- `src/radar_equipo/web/stats_jira_view.py` — `_cards` agrega la tarjeta (`CardTone.PRIMARY`, sin nota)
  después de priorizados; docstring actualizado.
- `src/radar_equipo/web/routes_stats.py` — pasa `agent_label` en `load_stats_page`.
- `tests/unit/test_stats_jira_view.py` — pruebas de la tarjeta.
- `tests/web/test_stats_cards_web.py` (o el archivo de pantalla donde están las de priorizados) —
  pruebas de `/stats`.
- `tests/web/test_stats_email_web.py` — pruebas del correo (el ayudante `labeled_jira_block` gana
  `agent_label`).

**Documentación (R-09):**
- `README.md` — sección de Estadísticas (líneas ~127-133): «cuatro tarjetas (una más por cada etiqueta
  configurada)» y un párrafo de **Tickets resueltos por agentes**: cuenta los tickets resueltos en el
  período con la etiqueta de `JIRA_AGENT_LABEL` (sin distinguir mayúsculas), sin desestimados ni
  rechazados, cada ticket una vez; va al final, después de **Tickets priorizados**; «—» si falla la
  búsqueda de resueltos; sin la variable no aparece; viaja en el correo pero no en `/stats/summary.json`.
- `AGENTS.md` — «Interfaz», «Resumen de Jira en stats.html» (la grilla tiene 4 a 6 `c-stat`; la sexta,
  `TICKETS_AGENT_RESOLVED_CARD_TITLE`, va al final, sin nota, solo con `JIRA_AGENT_LABEL`, tono
  `primary`, «—» si falla `tickets_resolved`) y «Correo» (lista de tonos del Resumen de Jira: «más
  `primary` para Tickets resueltos por agentes, solo con `JIRA_AGENT_LABEL`: hasta seis celdas en la fila»;
  y la prueba manual pendiente de abajo). En «Configuración», quitar «aún no la usa ninguna pantalla».

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (vista) y funcionales de API (`TestClient` sobre `/stats` y
  `/stats/summary.html`, Jira simulado con `httpx.MockTransport`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Vista: con `agent_resolved_enabled` y cifra 2 → la última tarjeta es «Tickets resueltos por agentes»,
    valor «2», sin nota ni nota al pie, tono `PRIMARY`.
  - Vista: con las dos etiquetas → 6 tarjetas, priorizados en la posición 4 y agentes en la 5.
  - Vista: solo agentes → 5 tarjetas y agentes al final.
  - Vista: cifra `None` → valor «—».
  - Vista: sin la etiqueta → 4 tarjetas, ninguna con ese título.
  - `/stats` con `JIRA_AGENT_LABEL` y Jira simulado (resueltos con y sin la etiqueta, uno desestimado
    con la etiqueta) → `#stats-results` muestra la tarjeta con la cifra esperada y `c-stat--primary`.
  - `/stats` sin la variable → el texto «Tickets resueltos por agentes» no aparece.
  - `/stats` con la búsqueda de resueltos caída → la tarjeta muestra «—».
  - `/stats` sin Jira y con la variable definida → solo `JIRA_NOT_CONFIGURED_TEXT`, sin tarjeta.
  - Correo con las dos etiquetas → la primera fila `CARD_ROW` tiene 6 celdas, la última con la cifra,
    `CARD_VALUE_STYLES[PRIMARY]` y el rótulo; los estilos de la fila no cambian (`CARD_ROW` sigue con
    `table-layout: fixed`).
  - Correo sin `JIRA_AGENT_LABEL` → la fila conserva 4 (o 5 con priorizados) celdas y no trae el título.
  - Correo con resueltos caídos → la celda muestra «—».
  - `/stats/summary.json` con la variable → mismas claves que antes (la cifra no se expone).
  - Las pruebas de plantillas (`test_template_classes.py`, `test_build_css.py`) siguen pasando sin
    recompilar CSS.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=1ff3646 --fail-under=80`
- `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run mypy tools`.
- Prueba manual pendiente del usuario (`uv run radar-equipo`, Jira real, `JIRA_PRIORITY_LABEL` y
  `JIRA_AGENT_LABEL=LLT_Agent_Resolved` en el `.env`):
  1. Abrir `/stats` (Mes actual): la tarjeta **Tickets resueltos por agentes** aparece al final del
     Resumen de Jira, azul, con una cifra que no supera **Tickets resueltos**; contrastarla con una
     búsqueda en Jira (`labels = LLT_Agent_Resolved AND resolved` en el mes, sin desestimados).
  2. Cambiar a Semana y Año: la cifra cambia con el período.
  3. Tema oscuro: la tarjeta se lee bien.
  4. Descargar «Exportar resumen para correo», abrirlo en el navegador, copiar y pegar en un borrador de
     Gmail y otro de Outlook: la primera fila tiene seis tarjetas del mismo ancho, las cifras no se
     cortan y los rótulos se leen (se acepta que la fila sea algo más alta).
  5. Quitar `JIRA_AGENT_LABEL` y reiniciar: la tarjeta desaparece de `/stats` y del correo.

**Lista para aprobar cuando:**
- Con `JIRA_AGENT_LABEL`, `/stats` y `/stats/summary.html` muestran «Tickets resueltos por agentes» como
  última tarjeta del Resumen de Jira (después de «Tickets priorizados» si existe), con tono `primary` y
  la cifra de `agent_resolved_count` (o «—» si falla `tickets_resolved`).
- Sin la variable, o sin Jira, la tarjeta no aparece en ninguna de las dos salidas.
- Ninguna plantilla, `styles/app.css`, `static/app.css` ni `email_style.py` cambia.
- `/stats/summary.json` no cambia sus claves.
- El título vive en `ui_messages.py` y el router no calcula la cifra.
- Documentación al día: `README.md` (Estadísticas) y `AGENTS.md` («Resumen de Jira en stats.html»,
  «Correo» con la prueba manual pendiente y «Configuración») describen la tarjeta.

## Riesgos y cosas a vigilar

- **Seis celdas en el correo** → la cuenta de la decisión 4 dice que caben (≈ 76 px de contenido por
  celda); la prueba manual 4 lo confirma en Gmail y Outlook. Si no, se parte `stat_cards` en filas de
  hasta 5 celdas en un trabajo aparte, sin rediseñar.
- **Validador compartido rompe el mensaje de priorizados** → prueba de regresión en la etapa 1 y las
  pruebas existentes de `test_config.py` y `test_jira_client.py`.
- **El ayudante común cambia la cifra de priorizados** → la etapa 2 deja las pruebas de priorizados sin
  tocar y suma una de regresión con las dos etiquetas.
- **Nombre real de la etiqueta en Jira** → se compara sin distinguir mayúsculas y se configura tal como
  está en Jira; la prueba manual 1 lo contrasta con Jira.

## Fuera de alcance

- Exponer la cifra en `/stats/summary.json` o en `PeriodSummary`.
- Una columna, filtro o botón para marcar tickets como resueltos por agentes en Incidencias.
- Contar pendientes con la etiqueta o desglosar por agente o por persona.
- Cambiar el diseño de las tarjetas del correo o partir la fila en dos.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261127_tickets-resueltos-agente.md`.
- Tanda 1 (E1, E2) · base `50c9a04` · E1 APROBADA (reviewer 0.92, test-reviewer 0.95) · E2 APROBADA (reviewer 0.92, test-reviewer 0.95) · cobertura global 99.87 % · tiempos en el reporte. Menores: E1 concordancia en `README.md:53` («tal como están escritas»); E2 `_labeled_keys` vuelve a filtrar desestimados (sin efecto).
- SHA base de la tanda 2: `8ddcbca`.
- Tanda 2 (E3) · base `8ddcbca` · E3 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 99.87 % · tiempos en el reporte. Menores: E3 la prueba manual quedó en el punto de Incidencias de `AGENTS.md` y no en «Correo (ruta)»; las pruebas de vista fuerzan la cifra con `model_copy`; la prueba de `summary.json` solo compara claves de `jira`.
