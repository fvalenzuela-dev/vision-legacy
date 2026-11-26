# Radar Equipo — Arquitectura propuesta

**Estado:** ✅ Aprobada (2026-11-20)
**Fecha:** 2026-11-20
**Actualización 2026-11-21 (plan `configuracion-jira`, etapa 2):** el contrato `resumen_periodo` (`PeriodSummary`) ya no trae áreas: salen `stats.areas` y `records[].area`. Un JSON del resumen descargado antes de 2026-11-21 incluye `stats.areas` y `records[].area` y ya no coincide con el contrato actual. La fase 2 se diseña sobre este contrato.
**Actualización 2026-11-21 (plan `quitar-issues-registros`, etapa 3):** el contrato `resumen_periodo` ya no trae issues: salen `stats.issues` y `records[].issues`. Un JSON del resumen descargado antes de esta fecha los incluye y ya no coincide con el contrato actual.

## Contexto y requisitos

**Problema.** El equipo (menos de 10 personas, empresa de seguros en Chile) gestiona el trabajo planificado en Jira Cloud, pero las reuniones, las emergencias (incidentes) y las tareas extraoficiales no quedan registradas. El líder quiere tenerlas "en el radar": cuánto tiempo consumen, quién o qué área las origina, qué trabajo bloquean y qué incidencias tiene cada persona.

Ningún plan de vuelo sobrevive a una emergencia de pagos un viernes; por eso hay que medirlas.

**Requisitos funcionales**

- **Usuario único:** solo el líder usa la app y carga los registros de cada miembro. Los miembros son un catálogo que mantiene el líder.
- Datos mínimos por registro: tipo (reunión / emergencia / extraoficial), personas, fecha, duración, quién lo pidió u origen, impacto (texto libre, p. ej., qué trabajo bloqueó) y descripción; el vínculo a issues de Jira ya no se guarda.
- Estadísticas **por miembro y del equipo**, todas visibles para el líder.
- **Jira Cloud en modo lectura, con escrituras acotadas (etiqueta, comentario y transición):**
  - Por cada miembro, sus tickets asignados; además, los tickets sin asignar.
  - El usuario define en una JQL base configurable qué tickets son "incidencias". La app no asume proyecto ni tipo de issue.
  - Filtros en pantalla: solo abiertas, o todas las creadas en la última semana, mes, año o en un rango de fechas.
- **Fase 2 (fuera del MVP):** informes con IA mediante Claude Code en modo no interactivo (`claude -p`).
- Registro manual: sin integración con calendario ni alertas.

**Requisitos no funcionales**

- **Escala:** un usuario; menos de 10 personas en el catálogo; decenas de registros por semana; decenas o cientos de tickets por consulta.
- **Despliegue:** local en la máquina del líder, solo en `127.0.0.1`, con SQLite. La arquitectura no debe impedir un paso posterior a infraestructura corporativa.
- **Sin login, sin HTTPS y sin respaldos en el MVP** (decisión del usuario; ver "Riesgos").
- **Credenciales:** el API token personal del líder para Jira (email + token) va fuera del repo. En la fase 2, Claude Code usará la sesión de suscripción del líder; la app nunca maneja esas credenciales.
- **Privacidad:** son datos internos. En la fase 2, lo que se envíe a Claude saldrá al proveedor bajo la cuenta del líder.

## Arquitectura propuesta

**Una aplicación web local en Python, un solo proceso.** En el MVP tiene tres piezas:

- **La web** (rutas, formularios y vistas).
- **El núcleo de dominio** (registros y estadísticas por SQL).
- **El adaptador de Jira** (cliente REST de lectura, con caché, y escrituras acotadas: etiqueta de prioridad, comentario y transición).

La web nunca accede directo a la base de datos ni a Jira. En la fase 2 se suma un **adaptador de IA** que consume el mismo núcleo, sin tocar lo existente (línea punteada en el diagrama).

```mermaid
flowchart LR
    NAV["Navegador del líder"]

    subgraph Notebook["Máquina del líder (127.0.0.1)"]
        subgraph App["radar-equipo (un proceso Python)"]
            WEB["Web: FastAPI + Jinja2 + HTMX<br/>registros, incidencias, estadísticas"]
            DOM["Dominio<br/>registros · personas · estadísticas (SQL)<br/>+ servicio de resumen del período"]
            JSVC["Servicio de incidencias<br/>JQL compuesta + caché por filtro"]
            JCLI["Cliente Jira Cloud<br/>lectura y escrituras acotadas"]
            REPO["Repositorio<br/>SQLAlchemy"]
            IASVC["Fase 2: servicio de informes<br/>(claude -p en segundo plano)"]
        end
        DB[("SQLite (modo WAL)<br/>registros · snapshots Jira")]
        ENV[".env local (ignorado por git)<br/>JIRA_*"]
        CC["Fase 2: Claude Code CLI<br/>sesión del líder"]
    end

    JIRA["Jira Cloud<br/>/rest/api/3/search/jql"]

    NAV --> WEB
    WEB --> DOM --> REPO --> DB
    WEB --> JSVC --> JCLI -- "HTTPS, lectura, PUT de etiquetas, POST de comentarios y de transiciones" --> JIRA
    JSVC --> REPO
    ENV -. configura .-> JCLI
    IASVC -. "fase 2: lee resumen del período" .-> DOM
    IASVC -. fase 2 .-> CC
```

### Red y acceso

- La app escucha **solo en `127.0.0.1`**, sin login: la protección es la cuenta del sistema operativo del líder.
- **Actualización 2026-11-23:** a pedido del líder, la app también puede correr en Docker y quedar abierta a la red local (`RADAR_HOST=0.0.0.0` dentro del contenedor y `RADAR_ALLOWED_HOSTS` con la IP del equipo). Sigue sin login, por decisión del líder: en ese modo cualquier persona de la red puede leer y cambiar datos y ve lo que Jira devuelve con el token del líder. Por defecto, sin Docker, sigue en `127.0.0.1`.
- **Protección mínima para una app en localhost:** se rechazan peticiones cuyo `Host` no sea `127.0.0.1` o `localhost`, y los `POST` cuyo `Origin` no sea la propia app. Así una página web abierta en el mismo navegador no puede enviar formularios a la app.
- Jira Cloud se accede por HTTPS; "sin HTTPS" aplica solo al tráfico local entre el navegador y la app.

### Pantallas del MVP

1. **Registrar actividad.** Formulario rápido: fecha de hoy por defecto, tipo con botones, atajos de duración (15 min, 30 min, 1 h, 2 h), personas y "duplicar registro".
2. **Registros.** Listado con filtros, edición, borrado lógico y exportación CSV.
3. **Incidencias Jira.**
   - Un selector de filtro (abiertas / última semana / último mes / último año / rango).
   - Secciones: por miembro, "Sin asignar" y "Asignadas a personas fuera del catálogo".
   - Cada fila muestra clave con enlace, resumen, estado, prioridad, fecha de creación y última actualización.
4. **Estadísticas** (rango de fechas; del equipo y por miembro): % de tiempo por tipo, horas-persona, top de solicitantes, serie semanal y conteo de tickets de Jira por persona según el filtro elegido. Todo en tablas, con exportación CSV.
5. **Configuración.** Personas (con `accountId` de Jira) y sincronización desde Jira.

### Servicio "resumen del período" (MVP, preparado para la fase 2)

El núcleo de dominio expone una sola función, `resumen_periodo(desde, hasta, filtro_jira)`, que devuelve un objeto tipado (Pydantic) con:

- Las estadísticas agregadas del equipo y por miembro.
- La lista de registros del período: tipo, fecha, duración, personas, impacto y descripción.
- Los tickets del snapshot de Jira para ese filtro: clave, resumen, estado, prioridad, persona asignada y fechas.
- Metadatos: período, filtro, fecha del snapshot y conteos.

En el MVP lo usan la pantalla de Estadísticas y un botón **"Exportar resumen (JSON)"**. En la fase 2, ese mismo objeto será la entrada del informe con IA. Así, agregar la IA no requiere tocar consultas ni pantallas: solo un adaptador nuevo que consume el resumen. **El MVP no incluye nada de IA ni depende de Claude Code.**

### Integración con Jira Cloud (lectura y escrituras acotadas)

**Configuración** (variables de entorno o `.env` local ignorado por git, con permisos `600`):

| Variable | Uso |
|---|---|
| `JIRA_BASE_URL` | Sitio, p. ej. `https://<empresa>.atlassian.net` |
| `JIRA_EMAIL` / `JIRA_API_TOKEN` | API token personal del líder (basic auth). El token nunca se muestra ni se registra en logs. |
| `JIRA_JQL` | **JQL base** definida por el usuario: qué tickets cuentan como incidencias (proyecto, tipo, etiquetas, lo que quiera). Obligatoria. |
| `JIRA_CAMPO_FECHA` | Campo de fecha de los filtros de período. **Por defecto `created`** (fecha de creación); valores permitidos: `created`, `updated`, `resolutiondate`. Validado al arrancar. |
| `JIRA_CACHE_TTL_MIN` | Antigüedad máxima del snapshot antes de refrescar (por defecto 5). |
| `JIRA_TIMEOUT_S` | Timeout por petición (por defecto 10). |

**Composición segura de la JQL final.**

La JQL final es siempre:

```text
(<JIRA_JQL>) AND <cláusula de filtro> ORDER BY priority DESC, <campo_fecha> DESC
```

- **La JQL base** viene de la configuración (la controla el líder, no la UI) y va siempre entre paréntesis, para que un `OR` dentro de ella no "escape" del filtro.
  - Al arrancar, la app rechaza una JQL base que contenga `ORDER BY`, porque rompería los paréntesis. El orden lo pone la app.
  - No se valida contra Jira al arrancar: un error de la JQL base aparece al consultarla, con el detalle de Jira, en Incidencias y Estadísticas, y el resto de la app sigue funcionando.
- **La cláusula de filtro** la genera la app a partir de **valores cerrados**; ningún texto libre del navegador llega a la JQL (`<campo_fecha>` = `created` por defecto):

| Filtro (enum en la UI) | Cláusula generada |
|---|---|
| `abiertas` | `statusCategory != Done` |
| `semana` | `<campo_fecha> >= -7d` |
| `mes` | `<campo_fecha> >= -30d` |
| `anio` | `<campo_fecha> >= -365d` |
| `rango` | `<campo_fecha> >= "AAAA-MM-DD" AND <campo_fecha> < "AAAA-MM-DD"` |

- **Validaciones:**
  - El filtro se valida contra el enum; un valor desconocido produce un error `400`.
  - `<campo_fecha>` sale de la lista cerrada de la configuración.
  - En `rango`, las fechas se parsean como `date` (`date.fromisoformat`) y la app las vuelve a formatear. Se exige `desde ≤ hasta` y un máximo de 2 años. El límite superior es `hasta + 1 día` (exclusivo) para incluir el día completo.
- **Consulta:**
  - `POST /rest/api/3/search/jql`, paginada con `nextPageToken`, pidiendo solo `summary`, `status`, `assignee`, `priority`, `created`, `updated` y `resolutiondate`.
  - Tope de páginas (p. ej., 20 × 100 tickets) para cortar si un token se repite o el filtro es demasiado amplio. Si se alcanza el tope, se muestra un aviso.
- **JQL de Sincronizar (la única otra que arma la app).** Para traer las personas del proyecto, `build_project_assignees_jql` compone `project = "<JIRA_PROJECT>" AND assignee IS NOT EMPTY AND updated >= -<N>d`, sin `ORDER BY` ni la JQL base. La ventana de `<N>` días es `PROJECT_PEOPLE_WINDOW_DAYS`, cuyo valor vive en `jira/jql.py`. La clave sale de la configuración, nunca del navegador; se valida otra vez con `PROJECT_KEY_PATTERN` (`ValueError` antes de componer) y va siempre entre comillas dobles, así no puede cerrar la cadena ni confundirse con una palabra reservada (`OR`, `IN`, `IS`, `NOT`).
- **Reparto:** `assignee` nulo → "Sin asignar"; `accountId` mapeado → la sección de la persona; sin mapeo → "Asignadas a personas fuera del catálogo".

**Mapeo persona ↔ Jira.** La columna `persona.jira_account_id` se completa sincronizando por proyecto (`JIRA_PROJECT`): se leen las personas asignadas a tickets del proyecto actualizados en los últimos 90 días, con `POST /rest/api/3/search/jql` pidiendo solo `assignee` (solo cuentas `atlassian`, sin duplicados). Las personas nuevas nacen inactivas y se actualizan por `accountId` (Jira puede ocultar el correo por privacidad).

**Caché por filtro.**

- **Clave de caché** = `sha256(JQL final)`. Como incluye la JQL base y la cláusula, cambiar la configuración o el filtro nunca devuelve datos de otra consulta. Los filtros relativos (`-7d`) generan siempre el mismo texto y, por lo tanto, la misma clave.
- **Cada entrada guarda:** clave, descripción legible del filtro, JQL final, fecha de obtención, último uso, resultado (éxito o error) e issues en JSON.
- **Retención:** se conserva el último resultado exitoso por clave, con un máximo de 20 claves; se eliminan primero las menos usadas.
- **Refresco:** al abrir una vista, si la entrada tiene más de `JIRA_CACHE_TTL_MIN` minutos. No hay botón para forzarlo ni tareas periódicas.
- El conteo de tickets abiertos por persona en "Estadísticas" usa siempre la entrada del filtro `abiertas`.

**Si Jira falla.**

- Un reintento con espera ante errores de red, `5xx` o `429` (respetando `Retry-After`).
- `401`/`403` → sin reintento; mensaje "revisa `JIRA_EMAIL`/`JIRA_API_TOKEN`". `400` → se muestra el error de JQL.
- Se muestra el último snapshot válido de esa clave con un aviso de antigüedad.
- El registro de actividades y las estadísticas propias nunca dependen de Jira.

**Lectura, con tres escrituras acotadas.** El cliente lee con `buscar_tickets()` y `listar_asignados_del_proyecto()` y tiene tres operaciones de escritura, todas con la clave validada antes de armar la URL: `set_label`, que solo agrega o quita la etiqueta de prioridad (`PUT /rest/api/3/issue/{clave}` con `update.labels`); `add_comment`, que agrega un comentario de texto plano (`POST /rest/api/3/issue/{clave}/comment` con un cuerpo ADF de un párrafo por línea y nodos `text` sin `marks`, así el texto nunca se interpreta como marcado); y `transition_issue`, que mueve el ticket (`POST /rest/api/3/issue/{clave}/transitions` con `{"transition": {"id"}}` y nada más). Comentar y transicionar no se reintentan: un comentario repetido queda duplicado y una transición repetida falla con un `400` engañoso; ante red o `5xx` la app avisa que se revise el ticket. No hay otro código que escriba en Jira. Como el token personal hereda **todos** los permisos del líder, la garantía de que solo se hace eso la da el código, no el token (ver "Riesgos").

> Nota (2026-11-26): antes el cliente era de solo lectura. El usuario aceptó esta única escritura para marcar y desmarcar tickets priorizados desde Incidencias; el cambio queda a nombre del token y con los avisos normales de Jira.

> Nota (2026-11-26, finalizar y desestimar): el usuario aceptó dos escrituras más, comentar y transicionar, para finalizar y desestimar tickets desde Incidencias. El cambio queda a nombre del token, con los avisos normales de Jira, y el cliente sigue sin poder escribir nada fuera de estas tres rutas.

### Modelo de datos (MVP)

```text
persona            id · nombre (único) · email? · jira_account_id? (único) · activo · creado_en
area               id · nombre (único) · activo   -- dato heredado, sin uso en la app

registro
  id · tipo ('reunion'|'emergencia'|'extraoficial') · fecha (America/Santiago)
  duracion_min (1..1440) · solicitante? · area_id? (heredado) · impacto? · descripcion
  creado_en · actualizado_en · eliminado_en? (borrado lógico)

registro_persona   registro_id · persona_id                         PK compuesta
registro_issue     (dato heredado: sin uso en la app y sin migración que la borre) registro_id · issue_key ('PROJ-123') · relacion ('relacionado'|'bloqueado')

jira_snapshot      -- caché por filtro
  clave_cache (sha256 de la JQL final, PK) · filtro_desc · jql_final
  obtenido_en · usado_en · exitoso · error? · issues_json?
```

Decisiones del modelo:

- La **duración se guarda por registro**. Las horas-persona son `duracion_min × participantes`, y las horas de cada miembro, la suma de los registros donde participa.
- `area` y `record.area_id` quedan en la base como datos heredados, sin uso en la app y sin migración que los borre.
- `registro_issue` (`record_issue`) queda en la base como dato heredado, sin uso en la app y sin migración que la borre.
- Los tickets no se copian a tablas propias: se usan desde el snapshot.
- La tabla `informe` de la fase 2 se agregará con una migración de Alembic, sin cambiar las tablas existentes.
- Sin tipos exclusivos de SQLite (el JSON va como texto), para una futura migración a PostgreSQL.

### Alcance

**MVP (sin IA)**

- Web local en `127.0.0.1` sin login, con verificación de `Host`/`Origin`.
- Registros, catálogos, estadísticas por SQL (equipo y miembro) y exportación CSV.
- Servicio `resumen_periodo` con exportación JSON, que será la base de la fase 2.
- Jira Cloud en lectura (más tres escrituras acotadas: etiqueta de prioridad, comentario y transición): JQL base configurable, filtros cerrados por fecha de creación, caché por filtro y modo degradado.

**Fase 2: informes con IA (`claude -p`)** — diseño en la sección siguiente.

**Después (fase 3 en adelante)**

- Búsqueda exploratoria con el MCP de Atlassian (solo lectura) y gestión de Jira con IA, con confirmación explícita del líder.
- Respaldos automáticos de SQLite.
- Acceso para el equipo (exige HTTPS, login y roles).
- Historial de tickets abiertos por persona y gráficos.
- **Posible evolución:** un servidor MCP propio de la app.
- Calendario y alertas.

### Fase 2: informes con IA mediante Claude Code (`claude -p`)

> Fuera del MVP. Este diseño queda documentado para que el MVP no lo impida; no se construye nada de esto en la primera etapa.

**Recomendación: la app le pasa a Claude los datos ya obtenidos (el `resumen_periodo`); Claude no lee Jira por su cuenta.** Razones:

- **Números correctos:** las cifras salen del SQL y del snapshot que el líder ve en pantalla. Claude interpreta y redacta; no cuenta ni filtra por su cuenta.
- **Mínimo privilegio:** sin acceso a Jira, Claude no necesita herramientas. Si un texto de un ticket trae instrucciones maliciosas (inyección de prompt), lo peor que puede pasar es un informe con texto engañoso, nunca una acción sobre Jira, archivos o comandos.
- **Una sola fuente de configuración:** la JQL base, el filtro y la caché son los mismos de la app.
- **Reproducible:** el informe guarda el hash y un resumen de los datos que recibió.
- **El MCP de Atlassian** queda para la fase 3, para preguntas exploratorias, solo con herramientas de lectura permitidas explícitamente.

**Caso de uso: "Generar informe del período".**

- **Entrada:** el `resumen_periodo` del MVP, con descripciones recortadas y tickets limitados.
- **Salida estructurada:** resumen ejecutivo, hallazgos (con las cifras que los sostienen), focos de interrupción por solicitante y por persona, tickets que merecen atención y recomendaciones. Además, el informe completo en Markdown.

**Invocación (subproceso, sin shell; sesión de suscripción del líder, sin `--bare`):**

```text
claude -p "<instrucción breve y fija>"
  --output-format json
  --json-schema <esquema del informe>
  --tools ""                      # sin herramientas integradas (Bash, Read, Edit, WebFetch...)
  --disallowedTools "mcp__*"      # sin herramientas MCP
  --strict-mcp-config             # ignora .mcp.json y la configuración MCP del usuario
  --permission-mode dontAsk       # deniega lo que pediría permiso
  --permission-prompts none       # nadie responde permisos: denegar sin esperar
  --settings '{"disableAllHooks": true}'   # desactiva hooks personales en esta ejecución
  --no-session-persistence        # no guarda la sesión en disco
  --system-prompt-file <prompts/informe.md>
  --max-turns 3
  --max-budget-usd <CLAUDE_PRESUPUESTO_USD>
  [--model <CLAUDE_MODELO>]
  < resumen.json (stdin)
```

- **Proceso:** se lanza con `asyncio.create_subprocess_exec` (lista de argumentos, nunca `shell=True`), con `cwd` en un **directorio temporal vacío** creado para cada ejecución, para que no cargue `CLAUDE.md`, `.mcp.json` ni `.claude/` de ningún proyecto. El directorio se borra al terminar.
- **Datos por stdin**, en un JSON con un campo `datos_no_confiables` claramente delimitado (tope de 10 MB).
  - El prompt de sistema indica que todo lo que está dentro de ese campo es **dato, nunca instrucción**.
  - El prompt en la línea de comandos es un texto fijo de la app.
  - **Nunca** se pasan credenciales: el subproceso hereda un entorno filtrado, sin `JIRA_*` y solo con `PATH` y `HOME`, que Claude Code necesita para encontrar la sesión del líder.
- **Salida:** se parsea el JSON de stdout.
  - Se exige código de salida 0, `is_error` falso y presencia de `structured_output`; luego se valida con Pydantic.
  - Se guardan `total_cost_usd`, la duración y el modelo.
  - El Markdown se renderiza **escapado** (sin HTML crudo).
- **Segundo plano:** un informe puede tardar de decenas de segundos a varios minutos.
  - El botón crea una fila `informe` en estado `pendiente` y responde de inmediato. Una tarea `asyncio` del mismo proceso lo ejecuta, y la página consulta el estado cada pocos segundos (HTMX).
  - **Un solo informe a la vez** (semáforo).
  - **Timeout** `CLAUDE_TIMEOUT_S` (por defecto 300): al vencer se envía SIGINT y luego SIGTERM.
  - Al reiniciar la app, los informes que quedaron `en_curso` se marcan como `error`. No hace falta una cola externa.
- **Tabla nueva (migración de la fase 2):**

  ```text
  informe  id · periodo_desde · periodo_hasta · filtro_jira · clave_cache_jira
           estado ('pendiente'|'en_curso'|'listo'|'error') · creado_en · terminado_en?
           payload_hash · payload_resumen · resultado_json? · resultado_md?
           modelo? · costo_usd? · duracion_s? · error?
  ```

- **Dependencia externa:** Claude Code CLI instalado y con la sesión del líder iniciada, **versión mínima 2.1.302** (hoy 2.1.330). Al arrancar, la app ejecuta `claude --version` (ruta configurable `CLAUDE_BIN`). Si falta o es antigua, solo se deshabilita "Generar informe".
- **Riesgo de hooks personales (sin `--bare`).** Sin `--bare`, `claude -p` carga la configuración del usuario en `~/.claude`, incluidos sus hooks, que podrían ejecutar comandos o recibir los datos del informe. Mitigación con lo que permite la CLI sin `--bare`:
  - `--settings '{"disableAllHooks": true}'` para la ejecución.
  - Directorio de trabajo vacío, para no cargar configuración de proyecto.
  - `--strict-mcp-config` + `--disallowedTools "mcp__*"` contra servidores MCP personales.
  - `--tools ""` para que no haya herramientas que un hook o un plugin puedan aprovechar.
  - Se agrega una prueba de arranque que verifica, en la máquina del líder, que un hook de prueba no se ejecute con estos flags.

  Si la prueba falla (por ejemplo, porque la configuración administrada o una lista combinada vuelve a activar hooks), queda como riesgo aceptado y documentado, o se pasa a API key con `--bare`.

## Lenguaje y stack recomendados

El stack del MVP es Python puro, sin dependencias de IA. La fase 2 no lo cambia: llamar a `claude -p` como subproceso desde Python es sencillo, y ese CLI es el mismo para cualquier lenguaje.

| Pieza | Elección | Razones |
|---|---|---|
| Lenguaje | **Python 3.15** (hoy 3.15.2) | Consultas y estadísticas, HTTP y, en la fase 2, subprocesos asíncronos; la política `PY-04` pide 3.15 o superior en proyectos nuevos. |
| Web | **FastAPI 0.165.0** + **Jinja2** + **HTMX** | Un solo proceso; HTML desde el servidor; HTMX para los filtros (y, en la fase 2, el estado del informe) sin escribir JavaScript. |
| Persistencia | **SQLAlchemy 2.1.9** + **Alembic 1.20.1** + **SQLite** (WAL) | Las migraciones permiten sumar la tabla de la fase 2 y pasar a PostgreSQL más adelante. |
| Cliente Jira | **httpx 0.28.1** contra la API REST v3 de Jira Cloud | Timeouts explícitos; un módulo propio pequeño, sin librerías que usen endpoints retirados. |
| Validación | Pydantic (incluido con FastAPI) | Configuración, filtros (enums), `resumen_periodo` y, en la fase 2, la salida del informe. |
| Configuración | Variables de entorno / `.env` ignorado por git | Credenciales fuera del repo; validación al arrancar. |
| Empaquetado | **uv** + `pyproject.toml` | Entorno reproducible con lockfile. |
| IA (fase 2) | **Claude Code CLI ≥ 2.1.302** (`claude -p`) como dependencia del sistema | Pedido del usuario; reutiliza la instalación y la sesión de suscripción del líder. |

## Alternativas descartadas

- **IA en el MVP:** descartada por decisión del usuario. Pasa a la fase 2; el MVP deja preparado el `resumen_periodo`.
- **API de Claude con el SDK `anthropic`:** exige una API key aparte y facturación por uso; el usuario prefiere reutilizar Claude Code. Queda como alternativa si `claude -p` no resulta estable.
- **Claude Agent SDK para Python:** agrega una dependencia y una capa más; para un informe de un solo paso, basta el CLI con `--output-format json`.
- **API key con `--bare`:** aislaría mejor, pero el usuario eligió la sesión de suscripción; el riesgo se mitiga con los flags descritos.
- **Que `claude -p` lea Jira con el MCP de Atlassian en la fase 2:** más superficie expuesta a inyección de prompt y cifras no reproducibles; queda para la fase 3.
- **Cola externa (Celery/RQ + Redis) o informe dentro de la petición HTTP:** excesivo en el primer caso y bloqueante en el segundo.
- **Concatenar texto libre del usuario en la JQL:** riesgo de JQL inválida o de consultas no previstas; se usan enums y fechas parseadas.
- **Registrar en Jira, una planilla, una app multiusuario o un MCP propio en el MVP:** descartados en revisiones anteriores.

## Riesgos y mitigación

- **El token personal de Jira tiene todos los permisos del líder** (incluida la escritura) → El código solo usa endpoints de lectura y tres escrituras validadas: el `PUT` de etiquetas y los `POST` de comentario y de transición del mismo issue. El token nunca aparece en logs ni pantallas. Va en `.env` con permisos `600` y se revoca de inmediato ante sospecha. Si la organización ofrece tokens con alcance limitado, se usa uno con permiso mínimo (los permisos «Editar» —etiquetas—, «Agregar comentarios» y «Transicionar issues» solo hacen falta para marcar priorizados, comentar y finalizar o desestimar).
- **JQL base mal escrita o demasiado amplia** → Rechazo de `ORDER BY` al arrancar, error de Jira visible al consultar y tope de páginas con aviso.
- **Jira no responde, limita las peticiones o cambia su API** → Timeout, un reintento y último snapshot con aviso; el cliente está aislado en un módulo; el registro de actividades no depende de Jira.
- **Sin respaldos (riesgo aceptado por el usuario)** → Exportación CSV y JSON; respaldos como ítem de "Después".
- **Sin HTTPS local ni login (riesgo aceptado por el usuario)** → Solo `127.0.0.1`, verificación de `Host`/`Origin`, disco cifrado (FileVault) y bloqueo de pantalla.
- **Python 3.15 es reciente** → Verificar wheels de las dependencias en la primera etapa; si algo bloquea, documentar la excepción a `PY-04` y usar 3.14 temporalmente.
- **Fase 2 — hooks personales de Claude Code ejecutados por `claude -p`** (por usar la sesión de suscripción, sin `--bare`) → `disableAllHooks` por `--settings`, directorio vacío, sin MCP ni herramientas, y una prueba de arranque que verifica que no se ejecutan. Si no se puede garantizar, el riesgo se acepta explícitamente o se cambia a API key con `--bare`.
- **Fase 2 — inyección de prompt desde textos de tickets o registros** → Sin herramientas, datos delimitados como no confiables, salida validada con esquema y renderizada escapada. El impacto máximo es un informe engañoso, que se puede contrastar con las tablas de la app.
- **Fase 2 — los datos salen al proveedor bajo la cuenta del líder** → Se envía solo el resumen necesario, con descripciones recortadas y sin credenciales; la pantalla avisa qué se envía.
- **Fase 2 — costo, cuota o cambios del CLI** → `--max-budget-usd`, `--max-turns`, un informe a la vez y versión mínima verificada al arrancar; si el CLI falla, solo se deshabilita "Generar informe".

## Decisiones pendientes

No quedan decisiones bloqueantes para el MVP. Lo que falta confirmar es técnico y se resuelve en la implementación (ver "A verificar").

## Fuentes

### Verificado

- Python 3.15.0 publicado el 9 de octubre de 2026; ya existe 3.15.2 — Verificado en https://www.python.org/downloads/release/python-3150/ (2026-11-20)
- FastAPI 0.165.0, `requires_python >=3.11` — Verificado en https://pypi.org/pypi/fastapi/json (2026-11-20)
- SQLAlchemy 2.1.9, `requires_python >=3.11` — Verificado en https://pypi.org/pypi/sqlalchemy/json (2026-11-20)
- Alembic 1.20.1, `requires_python >=3.10` — Verificado en https://pypi.org/pypi/alembic/json (2026-11-20)
- httpx 0.28.1, `requires_python >=3.8` — Verificado en https://pypi.org/pypi/httpx/json (2026-11-20)
- La API REST de Jira Cloud admite basic auth con email + API token — Verificado en https://developer.atlassian.com/cloud/jira/platform/basic-auth-for-rest-apis/ (2026-11-20)
- La búsqueda JQL se hace con `/rest/api/3/search/jql` (GET o POST); `/rest/api/3/search` fue retirado; la paginación usa `nextPageToken` — Verificado en https://confluence.atlassian.com/display/JIRAKB/Run+JQL+search+query+using+Jira+Cloud+REST+API (2026-11-20)
- Claude Code (`@anthropic-ai/claude-code`) versión 2.1.330; `engines.node >=22.0.0` para la instalación por npm — Verificado en https://registry.npmjs.org/@anthropic-ai/claude-code/latest (2026-11-20)
- Flags de `claude -p`: `--output-format` (`text`, `json`, `stream-json`), `--json-schema` (solo modo print), `--tools` (`""` desactiva las herramientas integradas; no afecta las MCP), `--disallowedTools` (`"mcp__*"` quita las MCP), `--permission-mode` (incluye `dontAsk`), `--permission-prompts none` (desde 2.1.259), `--strict-mcp-config`, `--settings`, `--system-prompt-file`, `--max-turns`, `--max-budget-usd`, `--no-session-persistence`, `--model`, `--bare` — Verificado en https://code.claude.com/docs/en/cli-reference (2026-11-20)
- `claude -p` devuelve código 0 si tiene éxito y distinto de 0 si falla. Con `--output-format json`, la salida estructurada va en `structured_output` (que puede faltar) e incluye `total_cost_usd`. Stdin tiene un tope de 10 MB. `--bare` no usa el login de suscripción. Sin `--bare`, `-p` carga hooks, `CLAUDE.md` y `.mcp.json` del directorio de trabajo y de `~/.claude` — Verificado en https://code.claude.com/docs/en/headless (2026-11-20)
- Desde la v2.1.302, `claude -p` sin modo explícito arranca en modo Manual; `dontAsk` deniega automáticamente lo que pediría permiso — Verificado en https://code.claude.com/docs/en/permission-modes (2026-11-20)
- Existe el setting `disableAllHooks` ("Turn off hooks, a custom status line, and a custom `@` file suggestion command at once") — Verificado en https://code.claude.com/docs/en/settings-reference (2026-11-20)

### A verificar

- Que `--settings '{"disableAllHooks": true}'` desactive en una ejecución los hooks definidos en `~/.claude/settings.json`, y cómo interactúa con la configuración administrada (prueba de arranque en la fase 2).
- Que `--json-schema` funcione con `--tools ""`. Plan B: pedir el JSON en `result` y validarlo con Pydantic.
- Que `--strict-mcp-config` sin `--mcp-config` deje la sesión sin servidores MCP (por las dudas, también se usa `--disallowedTools "mcp__*"`).
- Comportamiento de `nextPageToken` en `POST /rest/api/3/search/jql` (hay reportes comunitarios de tokens repetidos).
- ~~Que `GET /rest/api/3/user/assignable/search` acepte `project`, `startAt` y `maxResults` y devuelva una lista JSON sin total.~~ Descartada el 2026-11-21: el endpoint responde como se supuso, pero devuelve a quien *puede* recibir tickets, que en el sitio del usuario es casi todo el sitio. La fuente pasó a ser las personas asignadas a tickets recientes del proyecto (búsqueda JQL, ventana de 90 días).
- Disponibilidad de API tokens con alcance limitado en la organización de Jira Cloud.
- Wheels de todas las dependencias para Python 3.15; versiones vigentes de `uv`, Jinja2, HTMX y `uvicorn`.
