# Radar Equipo

Aplicación local para que un líder de equipo registre actividades (reuniones, emergencias y
trabajo no oficial), consulte incidencias de Jira y revise estadísticas del período.
Corre solo en su equipo, en `127.0.0.1`.

## Requisitos

- [uv](https://docs.astral.sh/uv/)
- Python 3.15

## Instalación

```bash
uv python install 3.15
uv sync
```

## Pruebas

```bash
uv run python -m pytest --cov --cov-branch
uv run ruff check
uv run ruff format --check
uv run mypy src
```
