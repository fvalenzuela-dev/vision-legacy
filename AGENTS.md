# AGENTS.md

Guía para agentes de IA. Descripción general e instalación: ver `README.md`.

## Stack

Python 3.15 (`requires-python = ">=3.15"`), gestionado con `uv`. FastAPI + Jinja2 + HTMX,
SQLAlchemy + Alembic sobre SQLite, `httpx` para Jira, `pydantic-settings`, `tzdata`.
Desarrollo: `pytest`, `pytest-cov`, `diff-cover`, `ruff`, `mypy`.

## Estructura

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

Los módulos se crean etapa a etapa; ver `docs/plans/radar-equipo.md`.

## Configuración

- `Settings` vive en `src/radar_equipo/config.py` (`load_settings()` lee el archivo de entorno y
  avisa si sus permisos son más abiertos que `600`). Variables en `.env.example`; ver `README.md`.
- Las credenciales (`JIRA_API_TOKEN` es `SecretStr`) nunca se registran en logs ni se muestran.
- No se permite escuchar fuera de `127.0.0.1`: `main.py` lo fija como constante, sin opción.
- Los agentes no leen ni crean el archivo de entorno real; solo `.env.example`.

## Comandos

- Pruebas con cobertura: `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- Cobertura sobre el diff: `uv run diff-cover coverage.xml --compare-branch=<base> --fail-under=80`
- Lint: `uv run ruff check` y `uv run ruff format --check`
- Tipos: `uv run mypy src`

## Convenciones

- Identificadores, comentarios y mensajes del backend en inglés; textos de pantalla en español
  formal.
- Docstrings estilo Google (regla `D` de ruff), type hints obligatorios (`mypy --strict`).
- TDD: commit 🔴 con solo pruebas, luego 🟢; cobertura mínima 80 % de líneas y ramas.

## Seguridad

- `security.py` aplica `HostOriginMiddleware` en `create_app(port)`: un `Host` que no sea
  `127.0.0.1:<puerto>` ni `localhost:<puerto>` recibe `400`; un `POST`/`PUT`/`PATCH`/`DELETE` cuyo
  `Origin` (o `Referer`, si falta `Origin`) no sea la propia app recibe `403`. Las lecturas (`GET`)
  no exigen `Origin`.
- Toda ruta nueva queda detrás del middleware (se registra en `create_app`, no se evita).
- Las acciones que cambian datos se hacen con `POST`/`PUT`/`PATCH`/`DELETE`, nunca con `GET`.
- Los mensajes de error del backend viven en `messages.py` como constantes (R-06, R-07).
