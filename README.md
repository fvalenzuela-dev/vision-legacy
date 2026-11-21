# Radar Equipo

Aplicación local para que un líder de equipo registre actividades (reuniones, emergencias y
trabajo no oficial), consulte incidencias de Jira y revise estadísticas del período.
Corre solo en su equipo, en `127.0.0.1`.

## Requisitos

- [uv](https://docs.astral.sh/uv/)
- Python 3.15
- HTMX 2.0.11 incluido en `web/static/`; no se descarga nada de internet.

## Instalación

```bash
uv python install 3.15
uv sync
```

## Configuración

Copie `.env.example` a un archivo `.env` en la raíz y restrinja sus permisos con `chmod 600`
(si están más abiertos, la aplicación registra una advertencia). Ese archivo no se versiona.
Todas las variables son opcionales:

| Variable | Descripción | Por defecto |
|---|---|---|
| `RADAR_PORT` | Puerto local | `8000` |
| `RADAR_DB_PATH` | Ruta de la base SQLite | `data/radar.db` |
| `JIRA_BASE_URL` | Sitio de Jira (debe empezar con `https://`) | sin definir |
| `JIRA_EMAIL` | Correo de la cuenta de Jira | sin definir |
| `JIRA_API_TOKEN` | API token personal (nunca se muestra ni se registra) | sin definir |
| `JIRA_JQL` | JQL base de las incidencias, sin `ORDER BY` | sin definir |
| `JIRA_CAMPO_FECHA` | Campo de fecha del período: `created`, `updated` o `resolutiondate` | `created` |
| `JIRA_CACHE_TTL_MIN` | Minutos de vigencia del caché de Jira (mayor que 0) | `5` |
| `JIRA_TIMEOUT_S` | Timeout por petición a Jira, en segundos (mayor que 0) | `10` |

Jira es opcional: sin ninguna de esas variables la aplicación arranca sin esa función, pero si
define alguna de `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` o `JIRA_JQL`, deben estar las
cuatro.

## Uso

```bash
uv run radar-equipo
```

Abra `http://127.0.0.1:8000` (o el puerto configurado). La aplicación escucha siempre en
`127.0.0.1`; no hay opción para cambiarlo.

Primer paso: abra **Configuración** (`/settings`) y cargue las personas del equipo y las áreas.
Cada persona puede tener un `accountId` de Jira, que se pega a mano (es opcional). Las personas y
las áreas no se borran: se desactivan, y los registros anteriores conservan su referencia.

Para registrar una actividad (reunión, emergencia o tarea no oficial), abra **Registrar**
(`/records/new`). La fecha viene en hoy (hora de Santiago). Elija el tipo, la duración (atajos de
15 min, 30 min, 1 h y 2 h, o escríbala en minutos), las personas activas, el área (escriba o elija
de la lista; un nombre que no existe da error), el solicitante, el impacto, la descripción y hasta
10 issues de Jira con su relación. Al guardar, el formulario queda vacío con el aviso de éxito; si
hay errores, se conservan los valores ingresados. Para precargar un issue use
`/records/new?issue_key=PROJ-123`; para **duplicar un registro**, `/records/new?from_record=<id>`
(copia tipo, personas, área, issues y descripción, con la fecha de hoy).

Para revisar lo registrado, abra **Registros** (`/records`): la tabla se filtra sin recargar la
página por rango de fechas, tipo, persona, área e issue, y se pagina de a 50. Cada fila tiene
**Editar** (el mismo formulario, con los datos del registro) y **Eliminar** (pide confirmación; el
registro deja de mostrarse pero se conserva en la base). **Exportar CSV**
(`/records/export.csv`, con los mismos filtros y todas las páginas) descarga
`registros_<desde>_<hasta>.csv` en UTF-8 con BOM y separador `;`, el formato que Excel abre sin
pasos extra con configuración regional de Chile. Las celdas que empiezan con `=`, `+`, `-` o `@`
se prefijan con `'` para que no se ejecuten como fórmulas. El formato se cambia en las constantes
de `src/radar_equipo/web/csv_export.py`.

Para ver las cifras del equipo, abra **Estadísticas** (`/stats`). Por defecto muestra los últimos
30 días hasta hoy (hora de Santiago); cambie el rango con **Desde** y **Hasta** (máximo 731 días).
Una **hora-persona** es la duración de un registro multiplicada por el número de personas que
participaron: una reunión de 60 min con 3 personas son 180 minutos-persona (3 horas-persona). La
pantalla muestra el equipo por tipo (con su porcentaje, con coma decimal), cada persona (el
selector filtra sin recargar la página), las 5 áreas con más horas-persona (los registros sin área
van en «Sin área»), los 5 solicitantes principales (sin distinguir mayúsculas), los 10 issues más
frecuentes (con cuántos están bloqueados) y la serie semanal por semana ISO (de lunes a domingo,
con las semanas vacías en 0). Los registros eliminados no cuentan. Cada tabla tiene su enlace
**Exportar CSV** (`/stats/export.csv?section=<sección>&from=&to=`, con `section` igual a `by_kind`,
`by_member`, `areas`, `requesters`, `issues` o `weekly`), con el mismo formato que Registros. Una
fecha o sección inválida responde `400` con un mensaje claro.

## Datos

La base SQLite queda en `data/radar.db` (o en `RADAR_DB_PATH`) y se crea sola al arrancar, en modo
WAL. Las migraciones se aplican solas al arrancar. No hay respaldos automáticos: se recomienda
exportar periódicamente los datos en CSV o JSON.

## Pruebas

```bash
uv run python -m pytest --cov --cov-branch
uv run ruff check
uv run ruff format --check
uv run mypy src
```
