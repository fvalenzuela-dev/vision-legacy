# radar-equipo — MVP de Radar Equipo: registro de interrupciones, estadísticas e incidencias de Jira

**Rama sugerida:** `feature/radar-equipo` (ya existe)
**Fecha:** 2026-11-20
**Estado:** ✅ Completado
**Nota 2026-11-21:** el resumen del período de la etapa 17 ya no trae issues (`stats.issues` ni `records[].issues`); ver el plan `quitar-issues-registros`. Las etapas históricas no se reescriben.

## ¿Qué queremos lograr?

El líder del equipo tendrá una app web local (solo en `127.0.0.1`) para anotar en segundos las reuniones, emergencias y tareas extraoficiales de cada persona, ver cuánto tiempo consumen y quién las origina, y exportarlo en CSV y JSON. Además verá, sin salir de la app, las incidencias de Jira Cloud de cada miembro según una JQL que él define, y podrá seguir trabajando aunque Jira falle. Este plan cubre **solo el MVP**: nada de IA ni de `claude -p`.

## Lo que sabemos hoy

- El repo está vacío: solo hay `.gitignore` (con `.DS_Store`) y la arquitectura aprobada en `docs/architecture/radar-equipo.md`. No hay `README.md` ni `AGENTS.md`.
- La arquitectura fija el stack: Python 3.15, FastAPI + Jinja2 + HTMX, SQLAlchemy 2.1 + Alembic + SQLite (WAL), httpx para Jira, Pydantic, uv + `pyproject.toml` (`docs/architecture/radar-equipo.md:280-293`).
- Tres piezas y una regla: la web nunca accede directo a la base ni a Jira; pasa por el dominio y el servicio de incidencias (`radar-equipo.md:34-40`).
- Red: solo `127.0.0.1`, sin login ni HTTPS; se rechaza un `Host` distinto de `127.0.0.1`/`localhost` y los `POST` con un `Origin` ajeno (`radar-equipo.md:71-75`).
- Pantallas del MVP: Registrar actividad, Registros, Incidencias Jira, Estadísticas y Configuración (`radar-equipo.md:77-88`).
- `resumen_periodo` es un objeto Pydantic con estadísticas, registros, tickets del snapshot y metadatos, exportable como JSON (`radar-equipo.md:90-99`).
- Jira: variables `JIRA_*`, JQL final `(<JIRA_JQL>) AND <cláusula> ORDER BY priority DESC, <campo> DESC`, filtros cerrados, rango con `hasta + 1 día` exclusivo y un máximo de 2 años, paginación con `nextPageToken` y tope de páginas, caché `sha256(JQL final)` con 20 claves como máximo, un reintento y modo degradado (`radar-equipo.md:101-161`).
- Modelo de datos del MVP en `radar-equipo.md:163-188`. Sin tipos exclusivos de SQLite (JSON como texto).
- En la máquina hay `uv 0.13.7`, pero no `python3.15`: la etapa 1 lo instala con `uv python install 3.15`.
- Lenguaje: Python (skill `lang-python`). Comandos de verificación que usan todas las etapas:
  - `uv run python -m pytest --cov --cov-branch --cov-report=xml`
  - `uv run diff-cover coverage.xml --compare-branch=<SHA base de la tanda> --fail-under=80`
  - `uv run ruff check .`, `uv run ruff format --check .` y `uv run mypy src`

### Decisiones de diseño que fija este plan

Todas las etapas las respetan. Así, las etapas que las aplican en archivos distintos no dependen entre sí para revisarse.

1. **Identificadores en inglés (`R-01`).** Los nombres en español de la arquitectura pasan al inglés en código, tablas y endpoints:
   - Tablas: `person`, `area`, `record`, `record_person`, `record_issue`, `jira_snapshot`.
   - Columnas: `name`, `email`, `jira_account_id`, `active`, `created_at`, `kind`, `date`, `duration_min`, `requester`, `area_id`, `impact`, `description`, `updated_at`, `deleted_at`, `issue_key`, `relation`, `cache_key`, `filter_label`, `final_jql`, `fetched_at`, `used_at`, `success`, `error`, `issues_json`.
   - Valores: tipos `meeting` | `emergency` | `unofficial`; relación `related` | `blocked`; filtros de Jira `open` | `week` | `month` | `year` | `range`.
   - `resumen_periodo` pasa a ser `build_period_summary()`, que devuelve `PeriodSummary`.
   - En pantalla todo se muestra en español formal (`R-02`).
   - **Excepción:** las variables de entorno se mantienen como las define la arquitectura (`JIRA_CAMPO_FECHA` incluida), porque son la interfaz documentada para el líder.
2. **Estructura de carpetas:**
   ```text
   src/radar_equipo/
     app.py            # create_app(): FastAPI, routers, middleware
     main.py           # entry point `radar-equipo`: migrate + uvicorn on 127.0.0.1
     config.py         # Settings (pydantic-settings)
     security.py       # Host/Origin middleware
     messages.py       # backend message constants (R-06, R-07)
     db.py · models.py
     domain/  catalog.py · records.py · stats.py · summary.py
     jira/    jql.py · client.py · incidents.py
     web/     routes_*.py · csv_export.py · templates/ · static/htmx.min.js
   migrations/         # Alembic
   tests/  unit/ · integration/ · web/
   ```
3. **Pruebas de persistencia** contra SQLite real (el mismo motor que producción, `T-03`/`T-07`): un archivo temporal en `tmp_path`, migrado con Alembic por la propia fixture. No hacen falta Testcontainers.
4. **Pruebas de Jira:** nunca llaman a Jira real. El `JiraClient` recibe un `httpx.MockTransport` (mock en la frontera HTTP, `T-07`). El reloj (`now`) y la espera (`sleep`) se inyectan para que sean deterministas (`T-06`).
5. **Fechas:** "hoy" y "Actualizado a las HH:MM" se calculan en `America/Santiago` (`zoneinfo` + dependencia `tzdata`), con un reloj inyectable.
6. **Jira es opcional para arrancar.** Si faltan `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` o `JIRA_JQL`, la app arranca y las pantallas de Jira muestran "Jira no está configurado". Si están definidas pero son inválidas (`ORDER BY` en la JQL base, `JIRA_CAMPO_FECHA` fuera de la lista, TTL o timeout no positivos), la app **no arranca** y muestra un error claro. Por qué: el registro de actividades nunca debe depender de Jira, pero una configuración mal escrita debe notarse de inmediato.
7. **`Origin`:** en los métodos que cambian estado (`POST`, `PUT`, `PATCH`, `DELETE`) se exige que `Origin` (o, si falta, `Referer`) apunte a `http://127.0.0.1:<puerto>` o `http://localhost:<puerto>`. Si faltan los dos, se rechaza con `403`. Los formularios del navegador siempre envían `Origin`.
8. **Las migraciones se aplican solas al arrancar** (`alembic upgrade head` desde `main.py`). Por qué: es una app de un solo usuario y así no hay un paso manual que olvidar.
9. **CSV compartido:** un único helper `web/csv_export.py` (`R-10`) que neutraliza fórmulas (celdas que empiezan con `=`, `+`, `-`, `@`, tabulador o retorno de carro se prefijan con `'`). Lo usan Registros y Estadísticas.
10. **Cobertura:** `source = ["src/radar_equipo"]`. `migrations/` no se mide porque es código generado (`T-09`), pero sí se ejercita, porque todas las pruebas de integración migran la base.
11. **Sin pruebas de carga:** hay un solo usuario, en local, sin endpoints de alto tráfico (`T-10` no aplica).

## Tandas

| Tanda | Etapas | Por qué juntas |
|---|---|---|
| 1 | 1 | Va sola: crea la base de todo y requiere verificación manual de Python 3.15 y sus wheels; ya usa el tope de 8 archivos. |
| 2 | 2 | Va sola: con la etapa 3 (crítica) no puede ir, y la 4 supera el tope de archivos. |
| 3 | 3 | Va sola: es crítica (`T-11`, mutación); es la única protección de la app. |
| 4 | 4 | Va sola: ya usa el tope de 8 archivos (Alembic, `db.py`, arranque y documentación). |
| 5 | 5, 6 | El modelo y el dominio de catálogos son pequeños (8 archivos, ~350 líneas) y el modelo está fijado en este plan, así que el catálogo se juzga sin esperar la aprobación del modelo. |
| 6 | 7 | Va sola: el dominio de registros con sus validaciones y pruebas ronda las 400 líneas. |
| 7 | 8 | Va sola: layout base, HTMX y la pantalla de Configuración ya suman 8 archivos. |
| 8 | 9 | Va sola: el formulario de registro supera el tope si se suma al listado. |
| 9 | 10 | Va sola: tiene una ❓ decisión pendiente (formato del CSV). |
| 10 | 11, 12 | Por autorización del usuario (tope de ~1500 líneas y ~20 archivos, sin contar `uv.lock` ni `*.min.js`, y críticas agrupables): el dominio de estadísticas y su pantalla forman un bloque (~11 archivos); la 11 sigue siendo crítica, con su mutación (`T-11`) y su veredicto propio, y la 12 solo consume `compute_stats`, cuya forma fija la etapa 11. |
| 11 | 13, 14, 15 | Por autorización del usuario (mismo tope ampliado; críticas agrupables): las tres piezas internas de Jira sin pantalla (~9 archivos, todo con `httpx.MockTransport` y SQLite temporal); la 13 conserva su mutación sobre `jql.py` y su veredicto propio, y la 15 usa las interfaces de la 13 y la 14 que este plan ya fija. |
| 12 | 16, 17 | Por autorización del usuario (mismo tope ampliado; la etapa con prueba manual puede compartir tanda): cierre de las pantallas de Jira (~16 archivos). La 17 no depende de la 16 (usa la 12 y la 15), así que la prueba manual del líder de la 16 se hace al final de la ronda de revisión de la tanda, después de las verificaciones automáticas de ambas; cada etapa tiene su veredicto propio. Si el diff supera ~1500 líneas, la 17 pasa a una tanda 13. |

## Etapas

### Etapa 1 — Esqueleto del proyecto Python
**Estado:** ✅ Aprobada
**Tanda:** 1

**Qué vamos a hacer:** dejamos el proyecto listo para hacer TDD. Creamos `pyproject.toml` con uv (`requires-python = ">=3.15"`, `PY-04`), las dependencias del stack (incluidas `pydantic-settings` y `tzdata`) y las de desarrollo (`pytest`, `pytest-cov`, `diff-cover`, `ruff`, `mypy`), y la configuración de pytest, coverage (`branch = true`, `fail_under = 80`), ruff (incluida la regla `D` con convención Google, `PY-03`) y mypy (`strict`). Agregamos una app mínima, `create_app()`, con `GET /health`, para que haya algo que probar. Antes de fijar versiones, verificamos con `uv python install 3.15` y `uv sync` que todas las dependencias tienen wheels para 3.15. Si alguna no las tiene, se usa 3.14 temporalmente y la excepción a `PY-04` se documenta en `AGENTS.md` (lo prevé la arquitectura).

**Archivos que se tocan:**
- `pyproject.toml` — se crea: metadatos, dependencias y configuración de herramientas.
- `uv.lock` — se crea (lo genera uv).
- `.gitignore` — agrega `.venv/`, `.env`, `data/`, `coverage.xml`, `.coverage`, `htmlcov/`, `.pytest_cache/`, `.mypy_cache/` y `.ruff_cache/`.
- `src/radar_equipo/__init__.py` — paquete.
- `src/radar_equipo/app.py` — `create_app()` con `GET /health`.
- `tests/web/test_health.py` — pruebas de `/health`.
- `README.md` — se crea.
- `AGENTS.md` — se crea.

**Documentación (R-09):**
- `README.md` — se crea con: qué es Radar Equipo (dos líneas), requisitos (uv, Python 3.15), instalación (`uv python install 3.15`, `uv sync`) y cómo correr las pruebas.
- `AGENTS.md` — se crea con: stack, estructura de carpetas (la de "Decisiones de diseño"), comandos de prueba, cobertura sobre el diff, lint y tipos, y las convenciones (identificadores en inglés y textos de pantalla en español formal).

**Pruebas:**
- TDD: sí, para `app.py`. La configuración va antes en un commit `chore(radar-equipo-E1): …`.
- Tipos exigidos: funcionales de API (`TestClient`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /health` → `200` con `{"status": "ok"}`.
  - `POST /health` → `405`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- `uv sync` termina sin compilar nada desde el código fuente, y `uv run python --version` muestra 3.15.x (o 3.14.x con la excepción documentada).
- Corremos la suite con cobertura, luego `ruff check`, `ruff format --check` y `mypy src`.

**Lista para aprobar cuando:**
- `uv sync` reproduce el entorno desde `uv.lock` y `pyproject.toml` declara `requires-python = ">=3.15"`, o bien `AGENTS.md` documenta la excepción a 3.14 nombrando la dependencia que la causa.
- `uv run python -m pytest --cov --cov-branch` pasa con cobertura ≥ 80 % y `ruff check`, `ruff format --check` y `mypy src` terminan sin errores.
- `GET /health` responde `200 {"status": "ok"}` en las pruebas.
- `.gitignore` ignora `.env`, `.venv/` y `data/`.
- Hay un commit 🔴 con solo `tests/web/test_health.py` antes del 🟢 de `app.py`.
- Documentación al día: `README.md` explica la instalación y cómo correr las pruebas, y `AGENTS.md` describe el stack, la estructura, los comandos y las convenciones.

### Etapa 2 — Configuración y arranque en 127.0.0.1
**Estado:** ✅ Aprobada
**Tanda:** 2

**Qué vamos a hacer:** agregamos `Settings` (pydantic-settings, lee `.env`) con `RADAR_PORT` (por defecto 8000), `RADAR_DB_PATH` (por defecto `data/radar.db`) y todas las `JIRA_*` de la arquitectura. Aplicamos la decisión 6: Jira es opcional, pero si está definido debe ser válido. `JIRA_API_TOKEN` es `SecretStr`, para que nunca aparezca en `repr` ni en logs. Si `.env` existe con permisos más abiertos que `600`, se registra una advertencia. Agregamos el entry point `radar-equipo` (`main.py`), que levanta uvicorn **siempre** en `127.0.0.1` (constante, sin opción para cambiarla).

**Archivos que se tocan:**
- `src/radar_equipo/config.py` — `Settings`, validaciones y `jira_configured`.
- `src/radar_equipo/main.py` — `run()`: carga la configuración y llama a `uvicorn.run(host="127.0.0.1", port=settings.port)`.
- `pyproject.toml` — `[project.scripts] radar-equipo = "radar_equipo.main:run"` (las dependencias ya están desde la etapa 1).
- `.env.example` — se crea con todas las variables, comentadas y sin valores reales.
- `tests/unit/test_config.py`, `tests/unit/test_main.py` — pruebas.
- `README.md`, `AGENTS.md` — documentación.

**Documentación (R-09):**
- `README.md` — sección "Configuración" (se crea): copiar `.env.example` a `.env`, `chmod 600 .env`, tabla de variables con sus valores por defecto, y "Uso": `uv run radar-equipo` y abrir `http://127.0.0.1:8000`.
- `AGENTS.md` — "Configuración": `Settings` vive en `config.py`; las credenciales nunca se registran en logs; no se permite escuchar fuera de `127.0.0.1`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Sin ninguna `JIRA_*` → arranca con `jira_configured == False`, `JIRA_CAMPO_FECHA == "created"`, TTL 5 y timeout 10.
  - Todas las `JIRA_*` válidas → `jira_configured == True`.
  - `JIRA_CAMPO_FECHA` = `updated` y `resolutiondate` → se aceptan; `duedate` → `ValidationError`.
  - `JIRA_JQL` con `ORDER BY`, `order by` u `Order  By` (espacios múltiples) → `ValidationError` que menciona `ORDER BY`.
  - `JIRA_JQL` vacía o solo espacios con el resto definido → `ValidationError`.
  - Solo una parte de las `JIRA_*` definida (por ejemplo, falta `JIRA_API_TOKEN`) → `ValidationError` que nombra la variable que falta.
  - `JIRA_CACHE_TTL_MIN=0` o `JIRA_TIMEOUT_S=-1` → `ValidationError`.
  - `JIRA_BASE_URL` sin `https://` → `ValidationError`.
  - `repr(settings)` y `settings.model_dump_json()` no contienen el valor del token.
  - `.env` con permisos `644` → se registra una advertencia (`caplog`); con `600`, no hay advertencia.
  - `run()` llama a `uvicorn.run` (mock en la frontera) con `host="127.0.0.1"` y el puerto configurado.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite con cobertura, lint y tipos.
- Manual: `cp .env.example .env && uv run radar-equipo` y `curl http://127.0.0.1:8000/health` responde `ok`; `lsof -iTCP:8000 -sTCP:LISTEN` muestra `127.0.0.1`, no `*`.

**Lista para aprobar cuando:**
- La app arranca sin variables `JIRA_*` y rechaza al arrancar una JQL con `ORDER BY` o un `JIRA_CAMPO_FECHA` fuera de `created`/`updated`/`resolutiondate`.
- El token no aparece en `repr`, en el JSON de `Settings` ni en los logs (lo prueba un test).
- `main.run()` usa siempre `127.0.0.1`, y no existe variable ni argumento para cambiar el host.
- `.env.example` lista todas las variables sin secretos reales, y `.env` sigue ignorado.
- Documentación al día: `README.md` tiene "Configuración" y "Uso", y `AGENTS.md` documenta dónde vive la configuración y la regla de solo `127.0.0.1`.

### Etapa 3 — Protección de Host y Origin
**Estado:** ✅ Aprobada
**Tanda:** 3

**Qué vamos a hacer:** agregamos un middleware propio en `security.py` que aplica la decisión 7. Si el `Host` no es `127.0.0.1:<puerto>` ni `localhost:<puerto>`, responde `400`. En `POST`/`PUT`/`PATCH`/`DELETE`, si el `Origin` (o el `Referer`, si falta) no es la propia app, responde `403`. Los mensajes van en inglés y como constantes en `messages.py`. Así se evitan el DNS rebinding y que otra página del mismo navegador envíe formularios a la app.

**Archivos que se tocan:**
- `src/radar_equipo/security.py` — middleware y funciones puras `is_allowed_host()` e `is_allowed_origin()`.
- `src/radar_equipo/messages.py` — se crea con los mensajes de error.
- `src/radar_equipo/app.py` — registra el middleware con el puerto de `Settings`.
- `tests/unit/test_security.py`, `tests/web/test_security_middleware.py` — pruebas.
- `AGENTS.md` — documentación.

**Documentación (R-09):**
- `AGENTS.md` — "Seguridad" (se crea): toda ruta nueva queda detrás del middleware; las acciones que cambian datos se hacen con `POST` (nunca con `GET`); los mensajes de backend van en `messages.py`.
- `README.md` — sin cambios de documentación: es comportamiento interno y la regla de `127.0.0.1` ya está documentada.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias, funcionales de API y mutación.
- Crítica: **sí** (es la única barrera de acceso de la app). Mutación con `mutmut` sobre `security.py` en una copia en el scratchpad (`PY-07`), con un puntaje ≥ 70 %.
- Casos de prueba (se escriben primero):
  - `Host: 127.0.0.1:8000` y `Host: localhost:8000` → `200` en `GET /health`.
  - `Host: evil.com`, `Host: 127.0.0.1.evil.com`, `Host: 127.0.0.1:9999` (otro puerto) y un `Host` vacío → `400`.
  - `Host: LOCALHOST:8000` → se acepta (el host no distingue mayúsculas).
  - `POST` con `Origin: http://127.0.0.1:8000` → pasa al handler.
  - `POST` con `Origin: http://evil.com`, `Origin: null` o `Origin: https://127.0.0.1:8000` (otro esquema) → `403`.
  - `POST` sin `Origin`, con `Referer: http://localhost:8000/records` → pasa; con `Referer: http://evil.com/x` → `403`.
  - `POST` sin `Origin` ni `Referer` → `403`.
  - `DELETE` y `PATCH` con un `Origin` ajeno → `403`.
  - `GET` con un `Origin` ajeno y un `Host` válido → `200` (las lecturas no exigen `Origin`).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos, y la mutación sobre `security.py` en una copia.
- Manual: `curl -H "Host: evil.com" http://127.0.0.1:8000/health` → `400`.

**Lista para aprobar cuando:**
- Todos los casos anteriores pasan, y el puntaje de mutación de `security.py` es ≥ 70 %.
- Los mensajes de error son constantes en inglés en `messages.py` (`R-02`, `R-06`).
- No hay rutas que queden fuera del middleware.
- Documentación al día: `AGENTS.md` tiene la sección "Seguridad".

### Etapa 4 — SQLite con WAL y Alembic
**Estado:** ✅ Aprobada
**Tanda:** 4

**Qué vamos a hacer:** agregamos `db.py`, que crea el engine de SQLite en `RADAR_DB_PATH` (crea la carpeta si no existe), activa `journal_mode=WAL` y `foreign_keys=ON` en cada conexión, y entrega una fábrica de sesiones. Configuramos Alembic en `pyproject.toml` (`[tool.alembic]`) con `migrations/` y una función `upgrade_to_head(db_path)`. `main.run()` la llama antes de levantar uvicorn (decisión 8). Todavía no hay tablas.

**Archivos que se tocan:**
- `src/radar_equipo/db.py` — engine, pragmas, sesiones y `upgrade_to_head()`.
- `src/radar_equipo/main.py` — migra antes de arrancar.
- `pyproject.toml` — `[tool.alembic]`.
- `migrations/env.py`, `migrations/script.py.mako` — entorno de Alembic.
- `tests/integration/test_db.py` — pruebas.
- `README.md`, `AGENTS.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Datos": dónde queda la base (`data/radar.db`); las migraciones se aplican solas al arrancar; no hay respaldos automáticos, así que se recomienda exportar CSV/JSON.
- `AGENTS.md` — "Base de datos": cómo crear una migración (`uv run alembic revision -m "..."`); sin tipos exclusivos de SQLite; JSON como texto.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con base (SQLite temporal en `tmp_path`).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `create_engine_for(path)` sobre un archivo nuevo → `PRAGMA journal_mode` devuelve `wal` y `PRAGMA foreign_keys` devuelve `1`.
  - Una ruta en una carpeta que no existe → la carpeta se crea.
  - `upgrade_to_head()` sobre una base vacía → existe `alembic_version` y el comando es idempotente (dos llamadas no fallan).
  - `run()` llama a `upgrade_to_head` antes que a `uvicorn.run` (orden verificado con mocks en la frontera).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- Manual: `uv run radar-equipo` crea `data/radar.db` y `sqlite3 data/radar.db "PRAGMA journal_mode"` devuelve `wal`.

**Lista para aprobar cuando:**
- La base se crea sola al arrancar, en modo WAL y con claves foráneas activas.
- `uv run alembic upgrade head` funciona por consola y desde `upgrade_to_head()`.
- `data/` sigue ignorado por git.
- Documentación al día: `README.md` tiene "Datos" y `AGENTS.md` tiene "Base de datos".

### Etapa 5 — Modelo de datos y migración inicial
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** creamos los modelos de SQLAlchemy y la migración `0001_initial` con las seis tablas del MVP, usando los nombres de la decisión 1:
- `person`: `name` único y `jira_account_id` único y opcional.
- `area`: `name` único.
- `record`: `CHECK` de `kind` y de `duration_min` entre 1 y 1440.
- `record_person`: PK compuesta.
- `record_issue`: `CHECK` de `relation` y PK (`record_id`, `issue_key`).
- `jira_snapshot`: `cache_key` como PK e `issues_json` como texto.

**Archivos que se tocan:**
- `src/radar_equipo/models.py` — modelos declarativos.
- `migrations/versions/0001_initial.py` — migración.
- `tests/conftest.py` — se crea: fixture `session` (SQLite temporal migrado con Alembic).
- `tests/integration/test_models.py` — pruebas.

**Documentación (R-09):**
- Sin cambios de documentación: `models.py` y `migrations/` ya figuran en la estructura de `AGENTS.md` (etapa 1), y cómo crear migraciones quedó documentado en la etapa 4.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con base.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Después de migrar, existen exactamente las seis tablas más `alembic_version`.
  - Dos `person` con el mismo `name` → `IntegrityError`; dos con `jira_account_id` `NULL` → se aceptan; dos con el mismo `jira_account_id` → `IntegrityError`.
  - `record` con `duration_min` 0 o 1441 → `IntegrityError`; con 1 y con 1440 → se acepta.
  - `record` con `kind = "party"` → `IntegrityError`.
  - `record_issue` con `relation = "other"` → `IntegrityError`; la misma clave dos veces en un registro → `IntegrityError`.
  - `record_person` que apunta a una `person` inexistente → `IntegrityError` (claves foráneas activas).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos; `uv run alembic upgrade head` sobre una base nueva y `sqlite3 data/radar.db .schema`.

**Lista para aprobar cuando:**
- El esquema coincide con el modelo de la arquitectura, traducido según la decisión 1, y no usa tipos exclusivos de SQLite.
- Las restricciones (`UNIQUE`, `CHECK`, FK) se cumplen en la base, no solo en Python, y lo demuestran las pruebas.
- `alembic downgrade base` elimina las seis tablas.
- Documentación al día: sin cambios de documentación — estructura y migraciones ya documentadas en las etapas 1 y 4.

### Etapa 6 — Dominio de catálogos: personas y áreas
**Estado:** ✅ Aprobada
**Tanda:** 5

**Qué vamos a hacer:** agregamos `domain/catalog.py`, con funciones para crear, editar, listar, activar y desactivar personas y áreas, y para asignar o quitar el `jira_account_id`. Validan nombres (sin espacios sobrantes, 1 a 100 caracteres), detectan duplicados sin distinguir mayúsculas y devuelven errores de dominio con mensajes en inglés (en `messages.py`). No hay borrado físico: se desactiva, para no perder el historial.

**Archivos que se tocan:**
- `src/radar_equipo/domain/__init__.py`, `src/radar_equipo/domain/catalog.py` — servicio de catálogos.
- `src/radar_equipo/messages.py` — mensajes nuevos.
- `tests/integration/test_catalog.py` — pruebas.

**Documentación (R-09):**
- Sin cambios de documentación: es lógica interna sin comando ni configuración nuevos; la carpeta `domain/` ya figura en la estructura de `AGENTS.md`.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias e integración con base.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `create_person("  Ana Pérez ")` → se guarda como `Ana Pérez`, activa.
  - `create_person("ana pérez")` cuando existe `Ana Pérez` → `DuplicateNameError`.
  - Un nombre vacío o de 101 caracteres → `ValidationError`; de 100 → se acepta.
  - `set_jira_account_id(person, "5b10a2844c20165700ede21g")` → se guarda; el mismo id en otra persona → `DuplicateJiraAccountError`; `None` → lo quita.
  - `deactivate_person` → `list_people(active_only=True)` ya no la incluye, pero `list_people()` sí.
  - Lo mismo para áreas: crear, duplicado, desactivar y listar ordenado por nombre.
  - Editar una persona inexistente → `NotFoundError`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.

**Lista para aprobar cuando:**
- Los duplicados (de nombre y de `jira_account_id`) se rechazan con errores de dominio, no con `IntegrityError` crudo.
- La desactivación conserva los datos.
- Documentación al día: sin cambios de documentación — lógica interna, ya cubierta por la estructura descrita en `AGENTS.md`.

### Etapa 7 — Dominio de registros
**Estado:** ✅ Aprobada
**Tanda:** 6

**Qué vamos a hacer:** agregamos `domain/records.py` con `create_record`, `update_record`, `soft_delete_record`, `get_record` y `list_records` (filtros por rango de fechas, tipo, persona, área y clave de issue; páginas de 50; excluye los borrados). Un modelo Pydantic `RecordInput` concentra las validaciones:
- `kind` debe estar en el enum.
- `date` usa por defecto el "hoy" de `America/Santiago`, con un reloj inyectado.
- `duration_min` va de 1 a 1440.
- Hace falta al menos una persona, y al crear todas deben existir y estar activas. Al editar se conservan las inactivas que ya estaban.
- `area_id` es opcional, pero debe existir y estar activa.
- `requester` tiene como máximo 200 caracteres, `impact` 500 y `description` es obligatoria, con un máximo de 2000.
- Las claves de issue cumplen `^[A-Z][A-Z0-9_]+-[1-9][0-9]*$`, se normalizan a mayúsculas, como máximo 10, sin repetir, con `relation` `related` o `blocked`.

**Archivos que se tocan:**
- `src/radar_equipo/domain/records.py` — servicio y `RecordInput`.
- `src/radar_equipo/messages.py` — mensajes nuevos.
- `tests/integration/test_records.py` — pruebas.

**Documentación (R-09):**
- Sin cambios de documentación: es lógica interna; la pantalla que la expone (etapa 9) documenta el uso.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (validaciones) e integración con base (persistencia y filtros).
- Crítica: no (las cifras críticas se calculan en la etapa 11).
- Casos de prueba (se escriben primero):
  - Un registro válido con dos personas, un área y dos issues → se guarda con `created_at` y `updated_at` del reloj falso.
  - Sin `date` → se usa la fecha de Santiago del reloj falso (caso de borde: `2026-11-21T02:30Z`, que en Santiago todavía es `2026-11-20`).
  - `duration_min` 0, 1441 o `"abc"` → error; 1 y 1440 → se acepta.
  - Sin personas, con una persona inexistente o con una inactiva al crear → error.
  - Al editar un registro con una persona que luego se desactivó, sin cambiar personas → se acepta.
  - `issue_key` `"proj-12"` → se guarda como `PROJ-12`; `"PROJ"`, `"PROJ-0"`, `"12-PROJ"` o `"PROJ-12; DROP"` → error; la misma clave dos veces → error; 11 issues → error.
  - `relation = "other"` → error.
  - `description` vacía → error; de 2001 caracteres → error.
  - `soft_delete_record` → `deleted_at` queda con la hora del reloj y `list_records` no lo devuelve; `get_record` sobre un registro borrado → `NotFoundError`.
  - `list_records` con filtros combinados (tipo + persona + rango) devuelve solo los que coinciden; el rango incluye ambos extremos.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.

**Lista para aprobar cuando:**
- Todas las validaciones viven en `RecordInput` o en `domain/records.py`, no en la web, y lo prueban los casos anteriores.
- El borrado es lógico y los listados nunca muestran registros borrados.
- La fecha por defecto respeta `America/Santiago` (prueba de borde con la medianoche UTC).
- Documentación al día: sin cambios de documentación — lógica interna.

### Etapa 8 — Layout base y pantalla de Configuración (personas y áreas)
**Estado:** ✅ Aprobada
**Tanda:** 7

**Qué vamos a hacer:** creamos el layout Jinja2 con un menú (Registrar, Registros, Incidencias, Estadísticas y Configuración; los enlaces a pantallas que aún no existen se agregan en su etapa) y servimos HTMX **vendorizado** en `static/` (sin CDN: la app debe funcionar sin depender de terceros). La pantalla de Configuración permite crear, editar y desactivar personas (con un campo de `accountId` de Jira pegado a mano) y áreas. Los errores del dominio se muestran en español formal. El autoescape de Jinja queda activo.

**Archivos que se tocan:**
- `src/radar_equipo/web/templates/base.html` — layout.
- `src/radar_equipo/web/static/htmx.min.js` — HTMX en la versión vigente verificada (se anota en `README.md`).
- `src/radar_equipo/web/routes_settings.py` — rutas `GET /settings`, `POST /settings/people`, `POST /settings/people/{id}`, `POST /settings/areas`, `POST /settings/areas/{id}`.
- `src/radar_equipo/web/templates/settings.html` — pantalla.
- `src/radar_equipo/web/ui_messages.py` — textos de pantalla en español (constantes, `R-07`).
- `src/radar_equipo/app.py` — monta `static/` y el router.
- `tests/web/test_settings_web.py` — pruebas.
- `README.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Uso": primer paso, cargar personas y áreas en Configuración (con el `accountId` de Jira opcional). En "Requisitos", la línea "HTMX <versión> incluido en `web/static/`; no se descarga nada de internet".
- `AGENTS.md` — sin cambios: `web/static/` ya figura en la estructura (etapa 1).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API (`TestClient` con la cabecera `Origin` correcta) y de componente (HTML renderizado).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /settings` → `200`, lista personas y áreas, y el HTML incluye `/static/htmx.min.js`.
  - `POST /settings/people` con un nombre válido → `303` a `/settings`, y la persona aparece al recargar.
  - Un nombre duplicado → `200` o `422` con el mensaje en español "Ya existe una persona con ese nombre." y sin crearla.
  - Un `accountId` duplicado → mensaje en español y sin cambios.
  - Desactivar → la persona aparece marcada como inactiva.
  - Un nombre con `<script>` → se muestra escapado.
  - `POST /settings/people` sin `Origin` → `403` (el middleware sigue activo).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- Manual: `uv run radar-equipo`, abrir `/settings`, crear una persona y un área y recargar.

**Lista para aprobar cuando:**
- Se pueden crear, editar y desactivar personas y áreas desde la interfaz, y los datos persisten al recargar.
- Los textos visibles están en español formal y vienen de constantes.
- No se carga ningún recurso desde internet (HTMX es local).
- Documentación al día: `README.md` explica cómo cargar el catálogo y anota la versión de HTMX.

### Etapa 9 — Pantalla "Registrar actividad"
**Estado:** ✅ Aprobada
**Tanda:** 8

**Qué vamos a hacer:** creamos el formulario rápido: fecha de hoy por defecto, botones de tipo, atajos de duración (15 min, 30 min, 1 h y 2 h, más un campo libre en minutos), selección de personas activas, área con autocompletado (`<datalist>` de las áreas activas; un nombre que no existe da error), solicitante, impacto, descripción y hasta 10 issues con su relación. Admite `GET /records/new?issue_key=PROJ-123`, que precarga el issue (validado; si no es válido se ignora y se avisa), y `GET /records/new?from_record=<id>`, que precarga una copia de un registro con la fecha de hoy ("duplicar registro"). Al guardar, redirige al formulario vacío con el aviso "El registro se guardó correctamente."

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_records.py` — `GET /records/new` y `POST /records`.
- `src/radar_equipo/web/templates/record_form.html` — formulario.
- `src/radar_equipo/web/ui_messages.py` — textos nuevos.
- `src/radar_equipo/web/templates/base.html` — enlace "Registrar".
- `src/radar_equipo/app.py` — router.
- `tests/web/test_record_form_web.py` — pruebas.
- `README.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Uso": cómo registrar una actividad, los atajos y "duplicar registro".

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API y de componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /records/new` → la fecha precargada es la de hoy en Santiago (reloj falso) y aparecen los cuatro atajos de duración.
  - `GET /records/new?issue_key=proj-7` → precarga `PROJ-7`; `?issue_key=<script>` → no lo precarga y muestra el aviso, escapado.
  - `GET /records/new?from_record=<id>` → copia tipo, personas, área, issues y descripción, con la fecha de hoy; un id borrado o inexistente → aviso "No se encontró el registro."
  - `POST /records` válido → `303` y el registro queda en la base con sus personas e issues.
  - `POST /records` con 0 personas, duración 0 o un área desconocida → el formulario se vuelve a mostrar con los valores ingresados y el mensaje en español, sin guardar nada.
  - Las personas inactivas no aparecen en el selector.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- Manual: registrar una emergencia de 30 min con dos personas y un issue, y verla en la base.

**Lista para aprobar cuando:**
- Un registro completo se guarda desde la interfaz en un solo envío, y los errores conservan lo ingresado.
- `?issue_key=` y `?from_record=` precargan lo esperado y rechazan valores inválidos.
- Las validaciones se delegan al dominio (etapa 7), no se duplican en la web (`R-10`).
- Documentación al día: `README.md` explica cómo registrar actividades.

### Etapa 10 — Pantalla "Registros": listado, edición, borrado y CSV
**Estado:** ✅ Aprobada
**Tanda:** 9

**Qué vamos a hacer:** creamos el listado con filtros (rango de fechas, tipo, persona, área e issue; HTMX actualiza la tabla sin recargar), la paginación, la edición (reutiliza `record_form.html`), el borrado lógico con confirmación y `GET /records/export.csv`, que exporta lo filtrado. Creamos el helper compartido `web/csv_export.py` (decisión 9).

❓ **Decisión pendiente — formato del CSV.** Recomendación: **UTF-8 con BOM y separador `;`**, porque Excel en configuración regional de Chile abre así los archivos sin pasos extra. La alternativa es coma sin BOM, que es más estándar para otras herramientas. Si el usuario no indica otra cosa, se implementa la recomendación, y queda en una constante para cambiarla fácilmente.

**Archivos que se tocan:**
- `src/radar_equipo/web/csv_export.py` — helper de CSV con neutralización de fórmulas.
- `src/radar_equipo/web/routes_records.py` — `GET /records`, `GET /records/{id}/edit`, `POST /records/{id}`, `POST /records/{id}/delete` y `GET /records/export.csv`.
- `src/radar_equipo/web/templates/records_list.html` — listado y parcial de la tabla para HTMX.
- `src/radar_equipo/web/templates/base.html` — enlace "Registros".
- `tests/unit/test_csv_export.py`, `tests/web/test_records_list_web.py` — pruebas.
- `README.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Uso": filtrar, editar, borrar y exportar CSV (indica la codificación y el separador elegidos).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (CSV) y funcionales de API y de componente.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `to_csv` con celdas `=SUM(A1)`, `+1`, `-2`, `@x`, `\tx` → cada una sale prefijada con `'`; `"texto; con punto y coma"` → queda entre comillas correctamente.
  - `to_csv` con una lista vacía → solo la fila de encabezados; el archivo empieza con BOM si así se decide.
  - `GET /records?kind=emergency&person_id=<id>` → solo esas filas; con la cabecera `HX-Request` → devuelve solo el parcial de la tabla.
  - `GET /records?kind=party` → `400`.
  - `POST /records/{id}` con una duración válida → se actualiza `updated_at`; con un id borrado → `404`.
  - `POST /records/{id}/delete` → desaparece del listado y del CSV; sigue en la base con `deleted_at`.
  - `GET /records/export.csv` con filtros → `Content-Type: text/csv`, `Content-Disposition` con el nombre `registros_<desde>_<hasta>.csv` y las mismas filas que el listado (personas e issues separados por `, ` en una sola celda).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- Manual: exportar el CSV y abrirlo en Excel o Numbers; las tildes y columnas se ven bien.

**Lista para aprobar cuando:**
- Filtros, edición y borrado lógico funcionan desde la interfaz, y el CSV coincide con el listado filtrado.
- Ninguna celda del CSV puede ejecutarse como fórmula.
- El formato del CSV es el decidido por el usuario (o la recomendación), definido en una constante.
- Documentación al día: `README.md` explica el listado y la exportación.

### Etapa 11 — Dominio de estadísticas
**Estado:** ✅ Aprobada
**Tanda:** 10

**Qué vamos a hacer:** agregamos `domain/stats.py` con `compute_stats(session, date_from, date_to) -> StatsReport` (Pydantic), calculado con consultas SQL de SQLAlchemy y excluyendo los registros borrados. Reglas (de la arquitectura, `radar-equipo.md:184`):
- **Horas-persona** = `duration_min × participantes`.
- **Del equipo:** cantidad de registros, minutos, minutos-persona y, por tipo, cantidad, minutos-persona y % sobre el total de minutos-persona (redondeado a 1 decimal; con un total de 0, todos los % son 0).
- **Por miembro:** suma de `duration_min` de los registros donde participa, cantidad y desglose por tipo con %. Incluye a las personas activas sin registros (con 0) y a las inactivas que tienen registros en el período.
- **Top 5 de áreas** por minutos-persona (los registros sin área van en una fila "sin área", `area_id = None`).
- **Top 5 de solicitantes** por cantidad y minutos-persona, agrupados sin distinguir mayúsculas y sin espacios sobrantes; los vacíos no cuentan.
- **Top 10 de issues** por cantidad de registros y minutos-persona, con cuántos son `blocked`.
- **Serie semanal** por semana ISO (lunes): minutos-persona por tipo, incluidas las semanas en 0 dentro del rango.
- **Empates:** se ordena por nombre o clave, para que el resultado sea estable.
- **Rango:** `date_from ≤ date_to` y como máximo 731 días (constante compartida `MAX_RANGE_DAYS` en `domain/periods.py`, que reutiliza Jira en la etapa 13, `R-10`).

**Archivos que se tocan:**
- `src/radar_equipo/domain/periods.py` — `validate_period()` y `MAX_RANGE_DAYS`.
- `src/radar_equipo/domain/stats.py` — cálculo.
- `tests/integration/test_stats.py`, `tests/unit/test_periods.py` — pruebas.

**Documentación (R-09):**
- `AGENTS.md` — "Dominio": una línea con la definición de horas-persona y la regla de semanas ISO (es una convención que deben respetar los cambios futuros).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias, integración con base y mutación.
- Crítica: **sí** (son las cifras que el líder reporta). `mutmut` sobre `stats.py` y `periods.py` en una copia en el scratchpad (`PY-07`), con las pruebas de `test_stats.py` y `test_periods.py` como runner y un puntaje ≥ 70 %.
- Casos de prueba (se escriben primero), con datos fijos conocidos:
  - Reunión de 60 min con 3 personas + emergencia de 30 min con 1 persona → minutos-persona 210; reunión 85,7 %; emergencia 14,3 %; cada participante de la reunión suma 60 min.
  - Un período sin registros → totales 0, % en 0, sin división por cero, y las personas activas aparecen con 0.
  - Un registro borrado dentro del rango → no cuenta.
  - Registros en `date_from` y en `date_to` → cuentan; el día anterior y el posterior → no cuentan.
  - Solicitantes `"Gerencia "` y `"gerencia"` → una sola fila; `""` → no aparece.
  - Siete áreas con minutos distintos → solo las 5 con más minutos, en orden; un empate se ordena por nombre.
  - Un issue en 3 registros, 2 de ellos `blocked` → `count=3` y `blocked=2`, con los minutos-persona correctos.
  - Rango del miércoles 2026-11-04 al martes 2026-11-17 → tres semanas ISO (02-nov, 09-nov y 16-nov), incluida una semana vacía en 0 si no hay datos.
  - `date_from > date_to` → `InvalidPeriodError`; rango de 731 días → se acepta; de 732 → error.
  - Una persona inactiva con registros en el período → aparece; una inactiva sin registros → no.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos, y la mutación en una copia.

**Lista para aprobar cuando:**
- Todos los casos con cifras conocidas pasan, y el puntaje de mutación es ≥ 70 % en `stats.py` y `periods.py`.
- Los cálculos se hacen en SQL (agregaciones en la consulta), no recorriendo todos los registros en Python.
- `StatsReport` es un modelo Pydantic tipado, reutilizable por `build_period_summary` (etapa 17).
- Documentación al día: `AGENTS.md` define horas-persona y la semana ISO.

### Etapa 12 — Pantalla "Estadísticas" y exportación CSV
**Estado:** ✅ Aprobada
**Tanda:** 10

**Qué vamos a hacer:** creamos `GET /stats?from=&to=` (por defecto, los últimos 30 días hasta hoy en Santiago), con tablas del equipo, por miembro (selector de persona que filtra con HTMX), top de áreas, solicitantes e issues, y la serie semanal. `GET /stats/export.csv?from=&to=&section=` exporta una sección (`by_kind`, `by_member`, `areas`, `requesters`, `issues`, `weekly`; enum cerrado), reutilizando `csv_export.py`. El conteo de tickets de Jira llega en la etapa 17.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_stats.py` — rutas.
- `src/radar_equipo/web/templates/stats.html` — pantalla.
- `src/radar_equipo/web/ui_messages.py` — textos.
- `src/radar_equipo/web/templates/base.html` — enlace "Estadísticas".
- `src/radar_equipo/app.py` — router.
- `tests/web/test_stats_web.py` — pruebas.
- `README.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Uso": cómo leer las estadísticas (qué es una hora-persona) y exportar cada sección.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API y de componente.
- Crítica: no (el cálculo ya está cubierto por la etapa 11).
- Casos de prueba (se escriben primero):
  - `GET /stats` sin parámetros → muestra el rango por defecto según el reloj falso.
  - Con los datos del caso 1 de la etapa 11 → la tabla por tipo muestra `85,7 %` y `14,3 %` (coma decimal, formato chileno).
  - `GET /stats?from=2026-11-10&to=2026-11-01` → `400` con un mensaje en español en la página; `from=hola` → `400`.
  - `GET /stats/export.csv?section=by_member` → CSV con encabezados en español y una fila por persona; `section=foo` → `400`.
  - `GET /stats?person_id=<id>` con `HX-Request` → devuelve solo el parcial del miembro.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- Manual: con algunos registros cargados, revisar las cifras de un período y exportar dos secciones.

**Lista para aprobar cuando:**
- La pantalla muestra todas las tablas de la arquitectura (salvo Jira, que llega en la etapa 17) y cada sección se exporta a CSV.
- Los parámetros inválidos dan `400` y nunca un error `500`.
- La web solo llama a `compute_stats`, sin SQL propio.
- Documentación al día: `README.md` explica las estadísticas y su exportación.

### Etapa 13 — Composición segura de la JQL
**Estado:** ✅ Aprobada
**Tanda:** 11

**Qué vamos a hacer:** agregamos `jira/jql.py`, sin red, con:
- El enum `JiraFilter` (`open`, `week`, `month`, `year`, `range`).
- `build_filter_clause(filter, date_field, date_from, date_to)`, con las cláusulas de la tabla de la arquitectura (`statusCategory != Done`, `>= -7d`, `-30d`, `-365d` y el rango con `hasta + 1 día` exclusivo, con las fechas reformateadas por la app).
- `build_final_jql(base_jql, clause, date_field)` → `(<base>) AND <clause> ORDER BY priority DESC, <date_field> DESC`.
- `cache_key(final_jql)` = `sha256` en hexadecimal.
- `filter_label(...)`, con la descripción en español para la pantalla.

El rango reutiliza `validate_period()` de la etapa 11.

**Archivos que se tocan:**
- `src/radar_equipo/jira/__init__.py`, `src/radar_equipo/jira/jql.py` — composición.
- `tests/unit/test_jql.py` — pruebas.

**Documentación (R-09):**
- `AGENTS.md` — "Jira": ningún texto del navegador entra en la JQL; solo los valores del enum y las fechas parseadas (regla para cambios futuros).

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias y mutación.
- Crítica: **sí** (evita la inyección de JQL y que un `OR` de la JQL base escape del filtro). `mutmut` sobre `jql.py` en una copia (`PY-07`), con un puntaje ≥ 70 %.
- Casos de prueba (se escriben primero):
  - `open` → `statusCategory != Done`.
  - `week`/`month`/`year` con `created` → `created >= -7d`, `-30d` y `-365d`; con `updated` → usa `updated`.
  - `range` 2026-01-01 a 2026-01-31 → `created >= "2026-01-01" AND created < "2026-02-01"`.
  - `range` 2024-02-28 a 2024-02-29 → el límite superior es `"2024-03-01"` (año bisiesto).
  - `range` con `from > to`, sin fechas o de más de 731 días → error.
  - Un filtro desconocido (`"abiertas"`) → `ValueError` al construir el enum.
  - `date_field = "summary"` → error (lista cerrada).
  - `build_final_jql("project = A OR project = B", ...)` → `(project = A OR project = B) AND statusCategory != Done ORDER BY priority DESC, created DESC`.
  - La misma JQL final → la misma `cache_key`; un solo carácter distinto en la base → otra clave; la clave tiene 64 caracteres hexadecimales.
  - Dos llamadas a `week` en días distintos (reloj distinto) → la misma clave (los filtros relativos no dependen de la fecha).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos, y la mutación en una copia.

**Lista para aprobar cuando:**
- La JQL final siempre pone la base entre paréntesis y el `ORDER BY` lo agrega la app.
- Ningún parámetro de texto libre llega a la JQL: las firmas reciben solo `JiraFilter`, `date` y el campo validado.
- El puntaje de mutación de `jql.py` es ≥ 70 %.
- Documentación al día: `AGENTS.md` tiene la regla de composición de la JQL.

### Etapa 14 — Cliente Jira Cloud de solo lectura
**Estado:** ✅ Aprobada
**Tanda:** 11

**Qué vamos a hacer:** agregamos `jira/client.py` con `JiraClient`, que expone **solo** `search_issues(jql)`, `validate_jql(jql)` y `search_users(query)`. Usa httpx con basic auth, timeout `JIRA_TIMEOUT_S` y un `transport` inyectable para las pruebas.
- **`search_issues`:** `POST /rest/api/3/search/jql`, con `fields` = `summary`, `status`, `assignee`, `priority`, `created`, `updated` y `resolutiondate`, y `maxResults` 100. Pagina con `nextPageToken` hasta que no haya más páginas. Corta con `truncated=True` si llega a 20 páginas o si un token se repite.
- **`validate_jql`:** `POST /rest/api/3/jql/parse?validation=strict`. Si el endpoint responde `404`/`405`, usa una búsqueda con `maxResults=1`.
- **`search_users`:** `GET /rest/api/3/user/search?query=…&maxResults=20`, solo cuentas `atlassian`.
- **Errores:**
  - Red, `5xx` o `429` → un reintento, con una espera de `Retry-After` (máximo 30 s) o, si falta, de 2 s. La espera es inyectada.
  - `401`/`403` → `JiraAuthError`, sin reintento.
  - `400` → `JiraQueryError`, con los `errorMessages` de Jira.
  - Si vuelve a fallar → `JiraUnavailableError`.
- **Token:** nunca aparece en mensajes, excepciones ni logs.

**Archivos que se tocan:**
- `src/radar_equipo/jira/client.py` — cliente, modelos `JiraIssue`/`JiraUser`/`SearchResult` y errores.
- `src/radar_equipo/messages.py` — mensajes de error en inglés.
- `tests/unit/test_jira_client.py` — pruebas con `httpx.MockTransport`.

**Documentación (R-09):**
- `AGENTS.md` — "Jira": el cliente es de solo lectura por diseño; no se agregan métodos que escriban; las pruebas usan `httpx.MockTransport` y nunca llaman a Jira real.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: unitarias (con mock en la frontera HTTP).
- Crítica: no. La garantía de solo lectura se prueba con una lista blanca de rutas en el mock; la mutación queda reservada a la JQL.
- Casos de prueba (se escriben primero):
  - Una página sin `nextPageToken` → devuelve sus issues y `truncated=False`; el cuerpo enviado tiene la JQL, los 7 campos y `maxResults=100`.
  - Tres páginas encadenadas → junta todos los issues en orden.
  - Un token repetido en la página 3 → se detiene con `truncated=True` y no entra en un ciclo.
  - 25 páginas disponibles → hace exactamente 20 peticiones y devuelve `truncated=True`.
  - `503` y luego `200` → devuelve el resultado; `sleep` se llamó una vez con 2 s.
  - `429` con `Retry-After: 7` y luego `200` → `sleep(7)`; con `Retry-After: 120` → `sleep(30)`.
  - `503` dos veces o `httpx.ConnectError` dos veces → `JiraUnavailableError`.
  - `401` → `JiraAuthError` sin reintento (una sola petición).
  - `400` con `errorMessages` → `JiraQueryError` que los contiene.
  - `validate_jql` con errores en `queries[0].errors` → inválida con el mensaje; sin errores → válida; `404` en parse → usa la búsqueda de un resultado.
  - `search_users("ana")` → filtra las cuentas que no son `atlassian` y devuelve `account_id` y `display_name`.
  - Un `assignee` nulo y una `priority` nula en un issue → se parsean como `None` sin fallar.
  - En todas las pruebas, el mock rechaza cualquier método o ruta fuera de la lista blanca (los tres endpoints de lectura); el valor del token no aparece en `caplog` ni en `str(excepción)`.
  - El cliente no tiene métodos públicos fuera de los tres anteriores (introspección).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos, y verificamos que ninguna prueba abre una conexión real (sin `transport` real en los tests).

**Lista para aprobar cuando:**
- El cliente solo usa los tres endpoints de lectura y lo demuestran las pruebas con la lista blanca.
- La paginación tiene tope y detección de tokens repetidos.
- Los reintentos se limitan a uno y respetan `Retry-After` con un máximo, sin esperas reales en las pruebas.
- El token nunca aparece en logs ni en mensajes.
- Documentación al día: `AGENTS.md` documenta la regla de solo lectura y cómo se prueban las llamadas a Jira.

### Etapa 15 — Servicio de incidencias con caché y reparto
**Estado:** ✅ Aprobada
**Tanda:** 11

**Qué vamos a hacer:** agregamos `jira/incidents.py` con `IncidentService.get_incidents(filter, date_from, date_to, force_refresh) -> IncidentsView`.
- **JQL:** compone la JQL final (etapa 13) y busca en `jira_snapshot` por `cache_key`.
- **Caché vigente:** si hay un éxito con menos de `JIRA_CACHE_TTL_MIN` minutos y no se fuerza el refresco, lo usa y actualiza `used_at`.
- **Consulta a Jira:** en otro caso, llama al cliente:
  - Si responde bien, guarda o actualiza el snapshot.
  - Si falla y hay un éxito anterior, devuelve ese snapshot con un aviso de antigüedad y el tipo de error. **Nunca** se sobrescribe un éxito con un error.
  - Si falla sin un éxito anterior, guarda la fila de error y la devuelve.
- **Retención:** como máximo 20 claves; se eliminan las de `used_at` más antiguo.
- **Reparto:** un `assignee` nulo va a "Sin asignar"; un `accountId` de una persona del catálogo va a su sección (todas las personas activas con `jira_account_id` aparecen, aunque tengan 0 tickets); el resto va a "Fuera del catálogo", agrupado por el nombre que muestra Jira.
- **Enlace:** cada ticket lleva `JIRA_BASE_URL/browse/<KEY>`.
- **Jira sin configurar:** devuelve un estado `not_configured` sin consultar nada.

**Archivos que se tocan:**
- `src/radar_equipo/jira/incidents.py` — servicio y `IncidentsView`.
- `tests/integration/test_incidents.py` — pruebas con SQLite temporal, el `JiraClient` real sobre `httpx.MockTransport` y un reloj falso.

**Documentación (R-09):**
- Sin cambios de documentación: es lógica interna; la configuración (`JIRA_CACHE_TTL_MIN`) ya está documentada desde la etapa 2 y la pantalla la documenta en la etapa 16.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con base (más un mock HTTP en la frontera).
- Crítica: no.
- Casos de prueba (se escriben primero):
  - Primera consulta → una llamada a Jira y un snapshot guardado con `success=True`.
  - Segunda consulta 4 min después (TTL 5) → cero llamadas y `used_at` actualizado; 6 min después → una llamada nueva.
  - `force_refresh=True` dentro del TTL → llama a Jira.
  - Jira falla (`503` dos veces) con un éxito previo → devuelve los issues previos con `stale=True` y un aviso con la hora del snapshot; la fila sigue con `success=True`.
  - Jira responde `401` sin snapshot previo → `error` de autenticación y fila con `success=False`.
  - Un éxito posterior a una fila de error → la reemplaza con `success=True`.
  - 21 claves distintas → quedan 20 y se elimina la de `used_at` más antiguo.
  - El reparto con issues sin asignar, de una persona mapeada, de una cuenta desconocida y de una persona inactiva mapeada → cada uno en su sección; una persona activa mapeada sin tickets aparece con 0.
  - `truncated=True` del cliente → la vista lleva el aviso de tope alcanzado.
  - Settings sin Jira → `not_configured` y cero peticiones.
  - Una JQL base distinta con el mismo filtro → otra clave de caché (no se mezclan resultados).
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.

**Lista para aprobar cuando:**
- La caché respeta el TTL, el refresco forzado, la retención de 20 claves y nunca reemplaza un éxito por un error.
- El modo degradado devuelve el último snapshot válido con un aviso, y el reparto en tres secciones es correcto.
- El servicio no hace ninguna petición si Jira no está configurado.
- Documentación al día: sin cambios de documentación — lógica interna, ya cubierta por la configuración documentada.

### Etapa 16 — Pantalla "Incidencias Jira" y estado de la conexión
**Estado:** ✅ Aprobada
**Tanda:** 12

**Qué vamos a hacer:** creamos `GET /incidents?filter=open|week|month|year|range&from=&to=` (un valor fuera del enum o un rango inválido → `400`), con secciones por miembro, "Sin asignar" y "Asignadas a personas fuera del catálogo". Cada fila muestra la clave con su enlace, resumen, estado, prioridad, creación y última actualización. Agregamos el botón "Registrar tiempo" (enlace a `/records/new?issue_key=KEY`), el texto "Actualizado a las HH:MM" (hora de Santiago), los avisos de datos antiguos, tope alcanzado y error (`401`/`403` → "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."; `400` → el error de JQL), y "Refrescar" con `POST /incidents/refresh`.
- **Al arrancar** (lifespan), si Jira está configurado, se valida la JQL base con `validate_jql`. El resultado queda en `app.state`, y un fallo no detiene la app.
- **En Configuración** se muestra el estado de Jira (no configurado / JQL válida / error), con un botón "Probar conexión" (`POST`) y una búsqueda de usuarios de Jira para completar el `accountId` de una persona.

**Archivos que se tocan:**
- `src/radar_equipo/web/routes_incidents.py` — rutas.
- `src/radar_equipo/web/templates/incidents.html` — pantalla.
- `src/radar_equipo/web/routes_settings.py` — estado de Jira, prueba de conexión y búsqueda de usuarios.
- `src/radar_equipo/web/templates/settings.html` — sección Jira.
- `src/radar_equipo/app.py` — lifespan, armado de `JiraClient`/`IncidentService` y router.
- `tests/web/test_incidents_web.py`, `tests/web/test_settings_jira_web.py` — pruebas (el cliente se arma con `httpx.MockTransport` por inyección).
- `README.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Jira" (se crea): cómo generar el API token, cómo escribir `JIRA_JQL` (sin `ORDER BY`), qué hace cada filtro, la caché y "Refrescar", qué pasa si Jira falla y cómo mapear el `accountId` de cada persona.
- `AGENTS.md` — sin cambios: las reglas de Jira ya se documentaron en las etapas 13 y 14.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: funcionales de API y de componente, más una **prueba manual** contra Jira real hecha por el líder.
- Crítica: no.
- Casos de prueba (se escriben primero):
  - `GET /incidents` (por defecto `open`) con un mock de 3 issues → tres secciones con sus filas; el enlace apunta a `<JIRA_BASE_URL>/browse/KEY`; "Registrar tiempo" apunta a `/records/new?issue_key=KEY`.
  - `GET /incidents?filter=abiertas` → `400`; `filter=range&from=2026-02-01&to=2026-01-01` → `400`.
  - Sin Jira configurado → `200` con "Jira no está configurado." y cero peticiones.
  - Jira con `401` → el mensaje "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`." sin el token en el HTML.
  - Un snapshot antiguo con Jira caído → filas visibles y el aviso "Datos de las HH:MM; Jira no respondió."
  - `POST /incidents/refresh` → fuerza la consulta (el mock registra la llamada); sin `Origin` → `403`.
  - Un resumen de ticket con `<img onerror=…>` → se muestra escapado.
  - Lifespan con una JQL inválida (el mock de parse devuelve errores) → la app arranca y `/settings` muestra el error de JQL; `GET /records/new` sigue respondiendo `200`.
  - `POST /settings/jira/user-search` con `query=ana` → lista candidatos; elegir uno guarda el `jira_account_id` en la persona.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- ✋ **Prueba manual del líder** con su `.env` real (resuelve los "A verificar" de la arquitectura):
  1. `uv run radar-equipo`, ir a Configuración: el estado es "JQL válida" (confirma `/rest/api/3/jql/parse`).
  2. Buscar a un compañero y mapear su `accountId` (confirma los parámetros de `user/search`).
  3. En Incidencias, probar los cinco filtros y "Refrescar"; con un filtro amplio, verificar que la paginación trae más de 100 tickets o muestra el aviso de tope (confirma `nextPageToken`).
  4. Cambiar `JIRA_API_TOKEN` a un valor falso, reiniciar y ver el mensaje de credenciales, con los datos antiguos visibles.

**Lista para aprobar cuando:**
- Todos los casos automatizados pasan sin llamar a Jira real.
- Los filtros fuera del enum dan `400`, y las pantallas de registro y estadísticas funcionan con Jira caído o sin configurar.
- El líder confirma la prueba manual (pasos 1 a 4). Si `jql/parse` no existe en su sitio, el respaldo con búsqueda de un resultado funciona y se anota en la bitácora.
- Documentación al día: `README.md` tiene la sección "Jira" completa.

### Etapa 17 — Resumen del período (JSON) y tickets por persona en Estadísticas
**Estado:** ✅ Aprobada
**Tanda:** 12

**Qué vamos a hacer:** agregamos `domain/summary.py` con `build_period_summary(session, date_from, date_to, jira_filter, incident_service) -> PeriodSummary` (Pydantic), que reúne:
- **`stats`:** el `StatsReport` de la etapa 11.
- **`records`:** tipo, fecha, duración, personas, área, impacto, descripción, solicitante e issues.
- **`jira`:** los tickets del snapshot del filtro, vía `IncidentService` sin forzar el refresco (si `jira_filter=range`, usa las mismas fechas del período), con clave, resumen, estado, prioridad, asignado y fechas, o `null` con el estado `not_configured`/`error`.
- **`meta`:** período, filtro, `snapshot_fetched_at`, `stale`, conteos y `generated_at`.

Agregamos `GET /stats/summary.json?from=&to=&jira_filter=` (descarga `resumen_<desde>_<hasta>.json`, con el botón "Exportar resumen (JSON)"). La pantalla de Estadísticas suma la tabla "Tickets de Jira por persona", con un selector de filtro (por defecto `open`) que usa la misma caché. Es la base de la fase 2, pero no agrega nada de IA.

**Archivos que se tocan:**
- `src/radar_equipo/domain/summary.py` — `PeriodSummary` y `build_period_summary`.
- `src/radar_equipo/web/routes_stats.py` — endpoint JSON y datos de Jira.
- `src/radar_equipo/web/templates/stats.html` — tabla de tickets por persona y botón de exportar.
- `src/radar_equipo/web/ui_messages.py` — textos.
- `tests/integration/test_summary.py`, `tests/web/test_stats_summary_web.py` — pruebas.
- `README.md`, `AGENTS.md` — documentación.

**Documentación (R-09):**
- `README.md` — "Uso" → Estadísticas: tickets por persona y "Exportar resumen (JSON)", con una descripción breve de sus campos.
- `AGENTS.md` — "Dominio": `build_period_summary` es el contrato para la fase 2 (`resumen_periodo` en la arquitectura); cambiar sus campos exige actualizar el plan de la fase 2.

**Pruebas:**
- TDD: sí.
- Tipos exigidos: integración con base y funcionales de API.
- Crítica: no (reutiliza los cálculos ya probados con mutación).
- Casos de prueba (se escriben primero):
  - Un período con 2 registros y un snapshot `open` de 3 tickets → `stats` igual a `compute_stats` del mismo período, 2 `records`, 3 tickets en `jira` y los conteos en `meta`.
  - Jira sin configurar → `jira` es `null`, `meta.jira_status == "not_configured"`, y el resto está completo.
  - Jira caído con un snapshot antiguo → los tickets del snapshot y `meta.stale == true`.
  - `jira_filter=range` → la JQL usa las fechas del período (el mock registra la JQL recibida).
  - Un registro borrado → no aparece en `records`.
  - `GET /stats/summary.json` → `Content-Type: application/json`, `Content-Disposition` con el nombre esperado y un JSON que se valida de vuelta con `PeriodSummary.model_validate_json`.
  - `jira_filter=foo` → `400`.
  - `GET /stats` → la tabla "Tickets de Jira por persona" muestra los conteos por persona, "Sin asignar" y "Fuera del catálogo".
  - El JSON nunca contiene el token ni `JIRA_EMAIL`.
- Cobertura mínima sobre lo cambiado: 80 % de líneas y ramas.

**Cómo lo comprobamos:**
- Corremos la suite, lint y tipos.
- Manual: descargar el JSON de un período real y revisar que los totales coinciden con la pantalla.

**Lista para aprobar cuando:**
- `build_period_summary` devuelve un `PeriodSummary` tipado con las cuatro partes de la arquitectura, y el JSON exportado se valida contra el mismo modelo.
- Las cifras del resumen son exactamente las de `compute_stats` (no se recalculan, `R-10`).
- Estadísticas muestra el conteo de tickets por persona, y funciona sin Jira.
- Documentación al día: `README.md` explica el resumen JSON, y `AGENTS.md` lo declara como contrato de la fase 2.

## Riesgos y cosas a vigilar

- **Python 3.15 sin wheels de alguna dependencia** (por ejemplo `pydantic-core`) → la etapa 1 lo verifica antes de seguir; si falla, se usa 3.14 y la excepción se documenta, como prevé la arquitectura.
- **La API de Jira real puede diferir de los mocks** (`jql/parse`, `nextPageToken` repetidos, parámetros de `user/search`; todo figura en "A verificar") → el cliente tiene respaldos (búsqueda de un resultado, detección de tokens repetidos y tope de páginas), y la etapa 16 incluye una prueba manual con Jira real antes de aprobar.
- **El token personal tiene permisos de escritura** → el cliente solo expone métodos de lectura, las pruebas verifican una lista blanca de endpoints y el token es `SecretStr`, nunca registrado en logs. Se recomienda usar un token con alcance limitado si la organización lo permite.
- **Rechazar los `POST` sin `Origin` ni `Referer`** puede bloquear herramientas como `curl` → es intencional y queda documentado en `AGENTS.md` → "Seguridad" (etapa 3).
- **El CSV abierto en Excel puede ejecutar fórmulas** → neutralización centralizada en `csv_export.py` (etapa 10).
- **Cálculos por zona horaria** (registros cerca de la medianoche) → reloj inyectado y pruebas de borde en Santiago (etapas 7 y 11).
- **Sin respaldos** (riesgo aceptado por el usuario) → exportaciones CSV y JSON, y el README lo advierte (etapa 4).
- **Plan largo (17 etapas, 16 tandas)** → el orden permite usar la app para registrar desde la etapa 9, aunque Jira aún no esté.

## Fuera de alcance

- Todo lo de la fase 2 y posteriores: IA, `claude -p`, tabla `informe`, MCP de Atlassian, servidor MCP propio.
- Login, HTTPS, roles, acceso del equipo y respaldos automáticos.
- Cualquier escritura en Jira.
- Calendario, alertas, gráficos e historial de tickets por persona.
- Migración a PostgreSQL (solo se evita impedirla).
- Pruebas de carga (un usuario en local, sin endpoints de alto tráfico).
- Empaquetado o instalación como servicio del sistema operativo.

## Bitácora
<!-- Se completa a medida que se aprueban etapas -->
- Reporte de telemetría: `<dir>/vision-legacy/20261120_radar-equipo.md`.
- Tanda 1 (E1): base `33109ab` · E1 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: agregar `python-multipart` en la primera etapa con formularios; aviso de deprecación httpx/TestClient; dependencias sin cotas (las fija `uv.lock`).
- Tanda 2 (E2): base `f7040be` · E2 APROBADA tras 1 rechazo (reviewer REVISIÓN MANUAL 0.88 por credenciales → aprobada por el usuario; test-reviewer 0.94) · cobertura global 100 % · tiempos en el reporte. Decisión del usuario: con permisos abiertos en el archivo de entorno la app avisa y arranca igual. Menores: pruebas de límites de puerto, `JIRA_TIMEOUT_S=0` y permisos 0o640/0o604; `jira_configured` revisa solo 2 de 4 variables; `le=65535` sin constante.
- Tanda 3 (E3): base `08362da` · E3 APROBADA (reviewer 0.90, test-reviewer 0.95; mutación 97,6 %) · cobertura global 100 % · tiempos en el reporte. Menores: cambiar en el 🔴 las pruebas existentes cuyo comportamiento se altera; mutmut fuera de las dependencias de desarrollo; futuras rutas WebSocket quedarían fuera del middleware.
- Tanda 4 (E4): base `9bca951` · E4 APROBADA (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Menores: `PROJECT_ROOT` asume ejecución desde el repo (no wheel); aclarar en AGENTS.md que `alembic` se corre desde la raíz; `engine.dispose()` sin `finally` en `migrations/env.py`.
- Tanda 5 (E5, E6): base `5fbd5b8` · E5 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.95) · E6 APROBADA (reviewer 0.88, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. En la revisión de E5 se fijó: `description` NOT NULL, `JIRA_ACCOUNT_ID_MAX_LENGTH` y `utc_now()` en UTC sin zona. Menores: E5 prueba de la constante del jira id casi tautológica; E6 mensaje de duplicado dice "record", `create_person` hace dos commits, docstrings sin `Args/Returns` en activar/desactivar.
- Tanda 6 (E7): base `ce39ab1` · E7 APROBADA (reviewer 0.88, test-reviewer 0.93) · cobertura global 100 % · tiempos en el reporte. El campo de issue se llama `issue_key`. Menores: `NOT_FOUND_MESSAGE` dice "Catalog entry" también para registros; declarar `pydantic` explícito en `pyproject.toml`; `list_records` con `kind: str` (tipar `RecordKind`) y sin validar `page >= 1` (validar en la web, etapa 10).
- Tanda 7 (E8): base `1aefb8e` · E8 APROBADA (reviewer 0.86, test-reviewer 0.92) · cobertura global 100 % · tiempos en el reporte. Incluye el menor de E7 (`pydantic` explícito, commit `39978f0`). Menores: atomicidad persona + accountId compensada en la web (mover al dominio: `create_person`/`update_person` con `jira_account_id`); búsqueda 404 duplicada en la ruta; plantillas con literales de acciones y rutas; AGENTS.md sin `web/ui_messages.py` ni `web/deps.py` en "Estructura" y una línea > 100 caracteres.
- Tanda 8 (E9): base `c92dbb8` · E9 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Incluye el menor de E8 (AGENTS.md, commit `3dfc04e`) y la corrección de un bug de E7 (textos opcionales en blanco en `RecordInput`, regresión `ff73c62`). Menores: el tope de 10 issues en la precarga depende solo del recorte de `_render_form`; los issues copiados se ordenan por clave; mensaje poco preciso ante un id de persona no numérico.
- Tanda 9 (E10): base `78bf855` · E10 APROBADA (reviewer 0.85, test-reviewer 0.95) · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E7 (`kind: RecordKind`, `page >= 1`; commits `129f145`, `e6241b2`). Pendiente: prueba manual del CSV en Excel por el usuario. Menores: separador `', '` repetido en la plantilla; README no menciona tab/CR en la neutralización; restauración de historial HTMX sin caché devuelve solo el fragmento; tras editar/borrar se pierden los filtros; página vacía si el total es múltiplo de 50.
- Tanda 10 (E11, E12): base `7e55a16` · E11 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.94; mutación stats.py 94,6 %, periods.py 100 %) · E12 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.94) · cobertura global 100 % · tiempos en el reporte. Corregido: OverflowError con fechas extremas (nunca 500), errores de período por tipo. Pendiente: prueba manual de Estadísticas en el navegador por el usuario. Menores: mutante sobreviviente en el cálculo de semanas cuando `date_to` es domingo (falta prueba de claves exactas); `try` de `_load_report` abarca también `compute_stats`; `person_minutes` en `MemberStats.by_kind` guarda minutos simples; solicitante mostrado en minúsculas.
- Tanda 11 (E13, E14, E15): base `545a9af` · E13 APROBADA (reviewer 0.85, test-reviewer 0.95; mutación jql.py 100 % efectiva) · E14 APROBADA (0.88 / 0.95) · E15 APROBADA (0.88 / 0.93) · cobertura global 100 % · tiempos en el reporte. Menores: E14 capturar `httpx.RequestError` (no solo `TransportError`) y validar que `nextPageToken` sea `str`; E13 `DATE_FIELDS` duplica `JiraDateField`; paréntesis desbalanceados en `JIRA_JQL` no se validan; E15 `JIRA_CACHE_TTL_MIN` sin tope superior; prueba del reloj por defecto usa el reloj real.
- Tanda 12 (E16, E17): base `17ab499` · E16 APROBADA tras 1 rechazo (reviewer 0.90, test-reviewer 0.92) · E17 APROBADA tras 1 rechazo (reviewer 0.92, test-reviewer 0.93) · cobertura global 100 % · tiempos en el reporte. Incluye los menores de E14 (commits `52987d2`, `cd41b57`). Corregido: textos en inglés en pantalla (R-02), literales en plantillas (R-05) y duplicación en el dominio (R-10). `74b42cc` quedó sin 🔴 previo; remediado con evidencia de mutación aceptada por el test-reviewer. Prueba manual con Jira real aprobada por el usuario. Menores: `/stats` puede tardar con Jira caído y sin snapshot.
