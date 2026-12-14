# Radar Equipo

Aplicación local para que un líder de equipo registre actividades (reuniones, emergencias y
trabajo no oficial), consulte incidencias de Jira y revise estadísticas del período.
Por defecto corre solo en su equipo, en `127.0.0.1`; con Docker (ver «Docker en la red local») queda
disponible para su red.

## Requisitos

- [uv](https://docs.astral.sh/uv/)
- Python 3.15
- HTMX 2.0.11 incluido en `web/static/`; no se descarga nada de internet.
- Tailwind CSS v4 vía `pytailwindcss`, solo para desarrollo: la aplicación arranca sin compilar
  porque el CSS compilado va en el repositorio.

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
| `RADAR_HOST` | Dirección IP en la que escucha (`0.0.0.0` dentro de Docker) | `127.0.0.1` |
| `RADAR_ALLOWED_HOSTS` | Nombres o IPv4 extra, separados por comas y sin puerto, con los que se puede abrir la app (por ejemplo la IP del equipo en la red) | sin definir |
| `JIRA_BASE_URL` | Sitio de Jira (debe empezar con `https://`) | sin definir |
| `JIRA_EMAIL` | Correo de la cuenta de Jira | sin definir |
| `JIRA_API_TOKEN` | API token personal (nunca se muestra ni se registra) | sin definir |
| `JIRA_JQL` | JQL base de las incidencias y de los tickets del resumen de Estadísticas, sin `ORDER BY` | sin definir |
| `JIRA_JQL_HISTORY` | JQL base de las historias (las usa la pantalla **Historias** y el resumen de Estadísticas), sin `ORDER BY`; opcional, fuera del grupo de cuatro | sin definir |
| `JIRA_PROJECT` | Clave del proyecto de Jira cuyas personas asignadas a tickets recientes se sincronizan; mayúsculas, hasta 10 caracteres | sin definir |
| `JIRA_PRIORITY_LABEL` | Etiqueta de Jira que marca los tickets priorizados, tal como está en Jira (sin espacios, hasta 255 caracteres); opcional, fuera del grupo de cuatro. Si no está, la tarjeta de tickets priorizados no aparece ni la columna **Prioridad** de Incidencias Jira | sin definir |
| `JIRA_AGENT_LABEL` | Etiqueta de Jira que marca los tickets resueltos por agentes, tal como está en Jira (sin espacios, hasta 255 caracteres); opcional, fuera del grupo de cuatro. Si no está, la tarjeta de tickets resueltos por agentes y la tabla de tiempos de resolución del Dashboard no aparecen | sin definir |
| `JIRA_CAMPO_FECHA` | Campo de fecha del período: `created`, `updated` o `resolutiondate` | `created` |
| `JIRA_CACHE_TTL_MIN` | Minutos de vigencia del caché de Jira (mayor que 0) | `5` |
| `JIRA_TIMEOUT_S` | Timeout por petición a Jira, en segundos (mayor que 0) | `10` |

Jira es opcional: sin ninguna de esas variables la aplicación arranca sin esa función, pero si
define alguna de `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` o `JIRA_JQL`, deben estar las
cuatro. `JIRA_JQL_HISTORY` es opcional, no forma parte de ese grupo de cuatro, se valida igual que
`JIRA_JQL` (ni en blanco ni con `ORDER BY`) y solo se usa si Jira está configurado.
`JIRA_PROJECT` es opcional, no forma parte de ese grupo de cuatro y una clave inválida (por
ejemplo en minúsculas) impide el arranque.
`JIRA_PRIORITY_LABEL` y `JIRA_AGENT_LABEL` son opcionales, no forman parte de ese grupo de cuatro, se validan tal como están escritas
(sin espacios ni saltos de línea, de 1 a 255 caracteres; un valor inválido impide el arranque) y solo se
usan si Jira está configurado.

## Uso

```bash
uv run radar-equipo
```

Abra `http://127.0.0.1:8000` (o el puerto configurado). Sin Docker, la aplicación escucha en
`127.0.0.1` (`RADAR_HOST`).

### Dashboard

`/dashboard` (menú «Dashboard», después de Estadísticas) muestra una tabla por persona con
Tickets abiertos, Tickets resueltos, Historias abiertas e Historias resueltas. Los filtros son
Desde y Hasta (por defecto la semana en curso, como Estadísticas) y se aplican al cambiar un campo.
Los abiertos son los de hoy; los resueltos, los del rango; los desestimados no cuentan. Solo
salen las personas activas de Configuración con cuenta de Jira (las de fuera del catálogo y las
inactivas no tienen fila); se ordenan por su actividad total, «Sin asignar» va después y la última
fila es el Total de las filas visibles, que coincide con las tarjetas de Estadísticas cuando no hay
tickets de otras personas. Con `JIRA_AGENT_LABEL` (por ejemplo `llt_ai_resolved`), bajo «Por persona» va
**Tiempos de resolución**: por tipo de ticket (según su etiqueta: «Bloqueo de documentos» con `LLT_Bloqueo_Documentos`, «Bloqueo de mail» con `LLT_Bloqueo_Mail` y «Otros» el resto; si trae las dos, cuenta como documentos) y, en cada tipo, una fila de agentes y otra de personas (6 filas, columnas Tipo · Grupo): Tickets, Mediana y Promedio del tiempo entre la creación y el primer paso a «En Deploy» de los
tickets resueltos por agentes (con esa etiqueta) frente a los resueltos por personas, con la misma base que
«Tickets resueltos» (sin desestimados); un grupo sin tickets muestra 0 y «—». Todos los tickets de la base cuentan en Tickets; los que no tienen fecha de paso a «En Deploy» (o la tienen antes de la creación) no entran en la mediana ni el promedio, y si faltan fechas de deploy un aviso dice cuántos son. Usa la misma caché de Jira que Estadísticas. Sin
`JIRA_JQL_HISTORY` las columnas de historias muestran «—»; si una búsqueda falla, solo sus columnas
muestran «—» con el aviso; sin Jira se indica que no está configurado.

### Docker en la red local

1. En su `.env`, defina `RADAR_ALLOWED_HOSTS` con la IP del equipo que corre Docker (por ejemplo
   `RADAR_ALLOWED_HOSTS=192.168.1.50`). Cualquier otra dirección en la barra del navegador recibe
   `400`.
2. `docker compose up -d --build`. El contenedor escucha en `0.0.0.0`, publica `RADAR_PORT` (el mismo
   puerto dentro y fuera, la opción por defecto y no un requisito: la app valida el nombre del `Host`, IP o nombre de `RADAR_ALLOWED_HOSTS`, con cualquier puerto) y guarda la base en `./data` (la misma `data/radar.db` de siempre). No corra
   a la vez `uv run radar-equipo` sobre la misma base.
3. Desde otro equipo de la red: `http://192.168.1.50:8000`. Si no responde, permita ese puerto en el
   firewall del equipo (en Windows, una regla de entrada TCP para el puerto).

**Importante:** la aplicación no tiene inicio de sesión. Cualquier persona de la red puede ver,
registrar, editar y borrar, cambiar personas y sincronizar, y ve los datos de Jira que se consultan
con **su** token. También puede marcar y quitar la prioridad de los tickets de Incidencias (cambia la etiqueta en Jira a nombre de ese token) y **finalizar o desestimar tickets**, lo que escribe un comentario y cambia el estado en Jira a nombre de ese token. El tráfico va por `http`, sin cifrar.

Ver logs: `docker compose logs -f`. Detener: `docker compose down`.

Primer paso: defina `JIRA_PROJECT`, abra **Configuración** (`/settings`) y pulse **Sincronizar
personas desde Jira**. Las personas nuevas llegan inactivas: active las que forman parte del
equipo. Las personas no se borran nunca: se desactivan, y los registros anteriores conservan su
referencia.

La grilla de personas de **Configuración** se ordena haciendo clic en los encabezados Nombre,
Cuenta Jira y Estado (un segundo clic invierte el orden), se filtra por estado (todas, solo activas
o solo inactivas) y permite **Activar** o **Desactivar** a cada persona, todo sin recargar la
página y conservando el filtro y el orden elegidos.

Para registrar una actividad (reunión, emergencia o tarea no oficial), abra **Registrar**
(`/records/new`). La fecha viene en hoy (hora de Santiago). Elija el tipo en la fila de botones, la
duración (atajos de 15 min, 30 min, 1 h y 2 h, o escríbala en minutos), las personas activas
(se muestran como fichas), el solicitante, el impacto (se escribe en una sola línea; si el valor
ya tiene saltos de línea, se muestra en un cuadro de texto) y la descripción. Al guardar, el
formulario queda vacío con el aviso de éxito; si hay errores, se conservan los valores ingresados.
Para **duplicar un registro**, `/records/new?from_record=<id>` (copia tipo, personas y descripción,
con la fecha de hoy).

El botón con ícono del extremo derecho del menú cambia el tema en ciclo sistema, claro y oscuro:
el ícono (monitor, sol o luna) muestra el tema actual y, con «sistema», la aplicación sigue el
tema del equipo. La preferencia se guarda en el navegador (cookie `theme`, un año) y el botón
vuelve a la misma página.

Para revisar lo registrado, abra **Registros** (`/records`): la tabla se filtra sin recargar la
página por período (Semana actual, Mes actual, Año actual o Todos, por defecto Todos), tipo y
persona, y se pagina de a 50. Cada fila tiene
**Editar** (el mismo formulario, con los datos del registro) y **Eliminar** (pide confirmación; el
registro deja de mostrarse pero se conserva en la base). **Exportar CSV**
(`/records/export.csv`, con los mismos filtros y todas las páginas) descarga
`registros_<desde>_<hasta>.csv` con las fechas del período (`registros_inicio_fin.csv` con
"Todos") en UTF-8 con BOM y separador `;`, el formato que Excel abre sin
pasos extra con configuración regional de Chile. Las celdas que empiezan con `=`, `+`, `-` o `@`
se prefijan con `'` para que no se ejecuten como fórmulas. El formato se cambia en las constantes
de `src/radar_equipo/web/csv_export.py`.

Para ver las cifras del equipo, abra **Estadísticas** (`/stats`). El rango se elige con
**Desde** y **Hasta** (fechas `AAAA-MM-DD`, ambas incluidas; por defecto, la semana en curso de lunes a domingo según el día de Santiago;
un extremo en blanco toma el de esa semana). El rango puede durar hasta 731 días. `period`, `from`, `to` y `person_id` en la URL se ignoran: solo se filtra por **Desde** y **Hasta** (`date_from` y `date_to`),
que se aplican al cambiarlos, sin recargar la página (sin JavaScript aparece el botón Filtrar).
La pantalla abre con las tarjetas del Resumen de Jira (abajo) y termina con las tarjetas de registros
**Reunión** y **Tarea no oficial**. Una fecha que no es `AAAA-MM-DD`, un rango invertido o de más de 731 días responde `400` con un mensaje claro (con HTMX, `200` con el aviso rojo dentro de los resultados y sin consultar Jira). La exportación `/stats/export.csv` ya no existe (responde `404`); los datos siguen disponibles como JSON y, para Registros, como CSV.

Las tarjetas de los dos resúmenes muestran la cifra grande arriba, centrada, y su rótulo debajo, con el color del correo (azul, verde, gris, ámbar, violeta, o amarillo, verde y rojo para En Desarrollo, En QA y Bloqueados), y los títulos de sección van en azul con una línea fina debajo, como en el correo; con el tema oscuro usan colores propios.

Al abrir, **Resumen de Jira** muestra cuatro tarjetas del período elegido (una más por cada etiqueta configurada, `JIRA_PRIORITY_LABEL` y `JIRA_AGENT_LABEL`):
**Tickets resueltos**, **Historias finalizadas**, **Tickets desestimados** y **Tickets pendientes** (con su
desglose en deploy, en curso, por hacer, bloqueados y **otros**, que es lo que ninguna regla
reconoce). Los tickets salen de `JIRA_JQL` y las historias de `JIRA_JQL_HISTORY`; sin esta última, la
tarjeta de historias lo dice y no se consulta Jira por ellas. Un ticket resuelto en el período con
estado "Desestimado" o "Rechazado" no cuenta como resuelto: se cuenta en la tarjeta **Tickets desestimados**. Los pendientes son una foto del momento de la consulta, no del período, y no incluyen los tickets desestimados.
Con `JIRA_PRIORITY_LABEL` definida se suma una quinta tarjeta, **Tickets priorizados**, al final: cuenta los tickets con esa etiqueta (sin distinguir mayúsculas) que están pendientes ahora más los resueltos en el período, sin los desestimados ni los rechazados, y cada ticket una sola vez. No lleva desglose y muestra "—" si falla la búsqueda de pendientes o la de resueltos; sin la variable no aparece, y sin Jira el bloque solo dice que no está configurado. La tarjeta viaja también en el correo de **Exportar resumen para correo**, pero no en `/stats/summary.json`.
Con `JIRA_AGENT_LABEL` definida se suma una tarjeta, **Tickets resueltos por agentes**, al final (después de **Tickets priorizados** si existe): cuenta los tickets resueltos en el período con esa etiqueta (sin distinguir mayúsculas), sin los desestimados ni los rechazados, y cada ticket una sola vez. Muestra "—" si falla la búsqueda de resueltos; sin la variable no aparece, y sin Jira el bloque solo dice que no está configurado. También viaja en el correo, pero no en `/stats/summary.json`.
Debajo van **Tickets resueltos por día** (rango de hasta 7 días: de lunes a viernes, más sábado y domingo si tienen
resueltos; hasta 31 días: días hábiles hasta hoy; más largo: una barra por semana ISO) y **Tickets resueltos por persona**,
ambos como barras horizontales azules con el rótulo a la izquierda y la cifra al lado (sin fila de encabezado). Con `JIRA_AGENT_LABEL`, cada persona de **por persona** muestra solo lo que resolvió sin el agente (los tickets con esa etiqueta se descuentan) y el agente aparece como una fila más, «Agente», con su barra y su cifra verdes y la suma de esos tickets; las personas se ordenan por cantidad y «Agente» va siempre al final, y la suma de todas sigue siendo «Tickets resueltos». Sin la variable, o sin tickets del agente, no hay fila «Agente» y las barras no cambian.
Con `JIRA_AGENT_LABEL`, justo debajo de **por persona** va **Tickets resueltos por agente**: una tabla sin encabezado con la clave de cada ticket que cuenta la tarjeta **Tickets resueltos por agentes** (por día de resolución y luego por clave), cinco por fila, cada una como enlace que abre el ticket en Jira en otra pestaña; las casillas que sobran en la última fila quedan en blanco y, sin tickets con esa etiqueta, dice «Sin datos en el período.». Sin la variable, sin Jira o si falla la búsqueda de resueltos no aparece.
Y, justo debajo, el bloque **Resumen de Historias** con una fila de cinco tarjetas: **Finalizados** (las del período),
**En QA**, **En Desarrollo** (estados "En desarrollo" y "En curso"; cuentan también las historias sin asignar, por lo que pueden superar la fila Total de **Historias en curso**), **Pendientes** (historias
en estado "Por hacer" y sin persona asignada; es una foto del momento de la consulta) y **Bloqueados** (historias en estado
"Bloqueado" o "Bloqueada", de cualquier categoría). Sin `JIRA_JQL_HISTORY` las
cinco lo dicen y no llevan cifra, con una sección caída solo las tarjetas que dependen de ella muestran "—", y sin Jira la
fila no aparece. Siguen **Historias finalizadas** (clave con enlace, resumen, épica,
asignado y fecha) e **Historias en curso** (el desglose por
asignado con esas tres columnas, su total y las finalizadas del período, en una fila **Total**; la columna Total va en azul, Finalizadas en verde y la fila Total en negrita; las de otros estados y las sin persona asignada no se muestran ni suman en la tabla). Después va el título **Incidencias no planeadas** y, debajo, la tarjeta **Warroom**: las emergencias registradas en el período (cifra y, por emergencia, nombre de las personas que participaron, fecha, duración y descripción; hasta 50
y "y N más"), que no dependen de Jira y se ven también sin él. Después de «Incidencias no planeadas» vienen las tarjetas **Reunión** y **Tarea no oficial**, con la misma forma que Warroom (cifra, tabla de registros del tipo y "y N más"), también sin Jira. Las tres tarjetas se ven como los avisos del correo: fondo claro, borde izquierdo de color (Warroom rojo, Reunión violeta y Tarea no oficial ámbar) y el título y la cifra de ese color. Sin Jira
configurado el bloque lo dice, con Jira caído muestra el error y con datos viejos o cortados, un aviso.

Estadísticas no tiene filtro de Jira (un `jira_filter` en la URL se ignora) ni consulta el rango de Jira: solo lo hace `/stats/summary.json`.

**Resumen JSON** (`/stats/summary.json?date_from=&date_to=`) ya no tiene botón en la pantalla (queda para la fase 2): se
descarga abriendo esa URL y trae `resumen_<desde>_<hasta>.json`, un objeto con cuatro partes:

- `stats`: las cifras de registros del período (equipo por tipo, personas, solicitantes y serie
  semanal); no todas se muestran en pantalla. Una **hora-persona** es la duración de un registro
  multiplicada por el número de personas que participaron: una reunión de 60 min con 3 personas son
  180 minutos-persona (3 horas-persona); los registros eliminados no cuentan.
- `records`: cada registro del período (tipo, fecha, duración, personas, impacto,
  descripción y solicitante); los eliminados no aparecen.
- `jira`: los tickets del snapshot (clave, resumen, estado, prioridad, asignado y fechas), o
  `null` si Jira no está configurado o falló sin datos previos.
- `meta`: período, filtro, `jira_status` (`ok`, `not_configured` o `error`),
  `snapshot_fetched_at`, `stale`, conteos y `generated_at`.

El archivo nunca incluye el token ni el correo de Jira. Un `jira_filter` en la URL se ignora:
Jira siempre se consulta por el período (`meta.jira_filter` vale `range`).

El botón **Exportar resumen para correo** de Estadísticas (`/stats/summary.html?date_from=&date_to=`, sigue el rango elegido) descarga `resumen_<desde>_<hasta>.html`:
ábralo en el navegador, seleccione todo (Ctrl+A o Cmd+A), copie y pegue en el correo. Usa las
mismas reglas de fechas que Estadísticas y trae, en el orden de la pantalla, el Resumen de Jira,
los tickets resueltos por día y por persona (barras horizontales con la cifra al lado; con `JIRA_AGENT_LABEL`, las barras por persona descuentan los tickets del agente y suman la fila «Agente» con su barra y su cifra en verde), con `JIRA_AGENT_LABEL` y la búsqueda de resueltos disponible, la grilla «Tickets resueltos por agente» (las claves de esos tickets, 5 por fila y enlazadas a Jira, o «Sin datos» si no hay ninguno), el Resumen de Historias, Historias en curso, Historias finalizadas (clave enlazada a Jira, resumen y asignado),
Incidencias no planeadas con Warroom, Reunión y Tarea no oficial (cifra y tabla de registros, cada una como un aviso con borde de color: rojo, violeta y ámbar). El archivo es una tarjeta de 640 px de ancho que
abre con una franja azul con la marca «LEGACY LEGEND TEAM · LLT», el título y el
rango de fechas (por ejemplo, «Lun 9 al dom 15 de noviembre de 2026»).

## Estilos

El CSS de Tailwind se compila a `src/radar_equipo/web/static/app.css` desde
`src/radar_equipo/web/styles/app.css`. Tras tocar una plantilla o esa fuente, recompile con
`uv run python tools/build_css.py` (la primera vez descarga el ejecutable de Tailwind, por lo que
necesita internet). Todas las pantallas usan ese archivo.

## Jira

Jira es opcional. Para activarlo:

1. En Jira Cloud, cree un **API token** personal (Cuenta de Atlassian → Seguridad → *Create API
   token*; si su organización lo permite, use uno de alcance limitado). La aplicación lee tickets y
   solo escribe en Jira cuando usted lo pide desde Incidencias: el token necesita permiso para editar
   etiquetas («Editar issues»), agregar comentarios, cambiar el estado (transicionar) y asignar («Asignar issues») de esos tickets; para
   que Desestimar pueda asignarse un ticket, la cuenta del token debe además ser «Usuario asignable» en el proyecto;
   sin ellos esas acciones fallan con un aviso y la lectura sigue funcionando.
2. Copie el archivo de ejemplo (`.env.example`) a su archivo de configuración privado (con
   `chmod 600`, como se explica en Configuración) y defina `JIRA_BASE_URL`, `JIRA_EMAIL`,
   `JIRA_API_TOKEN` y `JIRA_JQL`. El token nunca se muestra en pantalla ni se registra.
3. `JIRA_JQL` es la JQL base del equipo, **sin `ORDER BY`** (la aplicación agrega
   `ORDER BY priority DESC, <campo de fecha> DESC`). Por ejemplo:
   `project = OPS AND issuetype = Incident`. La aplicación la usa siempre entre paréntesis y le suma
   el filtro elegido; ningún texto del navegador entra en la JQL. Con `JIRA_JQL_HISTORY` hace
   lo mismo: la usa siempre entre paréntesis y le suma su cláusula de fechas.

La aplicación no consulta Jira al arrancar. Si la JQL base tiene un error, **Incidencias Jira** y
**Estadísticas** muestran el detalle de Jira; el resto sigue funcionando. Si faltan las
variables de Jira, la sección **Jira** de **Configuración** lo indica.

**Incidencias Jira** (`/incidents`) muestra los tickets en pestañas con la cantidad de tickets de
cada una: una por persona **activa** del catálogo con `accountId` (aunque tenga 0 tickets; en el orden
de **Configuración**), **Sin asignar** y **Otros** (solo si hay tickets de personas fuera del
catálogo o de personas inactivas, agrupados por responsable y ordenados por nombre; las personas
inactivas nunca tienen pestaña propia). No se muestran los tickets en estado «Desestimado» o
«Rechazado» (ni se cuentan en las pestañas); Estadísticas sí los cuenta en «Tickets desestimados». Las pestañas de
personas muestran nombre y apellido (con 3 o más palabras, la primera y la penúltima: «Fernando
Andrés Valenzuela Soto» se ve «Fernando Valenzuela»). Al filtrar se conserva la pestaña elegida: la URL
lleva `incidents-tab` y, al recargar el navegador, se vuelve a esa pestaña; si ya no existe, se muestra la primera.
Hacer clic en otra pestaña no cambia la URL. La pantalla se recarga sola cada minuto mientras la pestaña del navegador está visible, conservando las fechas, la casilla y la pestaña elegidas; no cambia la caché (los datos de Jira cambian al vencer `JIRA_CACHE_TTL_MIN`) y, si la recarga falla, se queda lo que se veía. El filtro se aplica al cambiar un campo, sin botón (sin JavaScript, el botón **Filtrar** aparece). Cada fila trae la clave del ticket con su enlace a Jira (se abre en otra pestaña), resumen,
estado, **Prioridad** (solo con `JIRA_PRIORITY_LABEL` definida: un botón con un check, naranjo en los tickets que tienen esa etiqueta; ver «Priorizar un ticket»), creación (hora de Santiago), **Origen**, **Estado origen**, **Enlazados**, **Comentario** y **Acciones** (solo con Jira configurado; ver «Finalizar o desestimar un ticket»).
**Comentario** muestra quién escribió el último comentario y **Último** cuando fue otra
persona distinta de la cuenta configurada en `JIRA_EMAIL`; los comentarios automáticos se ignoran. No se guarda el texto de los comentarios ni qué se leyó: la marca desaparece cuando usted responde en Jira. «Sin datos» indica que Jira no
entregó todos los comentarios y «—», que no hay. **Origen** es la solicitud de la que nace la
incidencia: el ticket enlazado con el tipo de enlace `Blocks` en el que este ticket «bloquea» al otro
(se reconoce por el tipo, no por el texto que se muestre). **Origen** muestra su clave (abre Jira en otra
pestaña) y **Estado origen**, su estado, uno por línea si hay varios, o «—». **Enlazados** muestra la clave de cada ticket enlazado (sin los orígenes) en una línea, como insignia que abre
Jira en otra pestaña: verde si está finalizado, roja si está rechazado y azul en cualquier otro estado; al pasar
el mouse se ve el estado. Si no hay, muestra «—». Si la tabla no cabe, se desplaza hacia el lado dentro de su recuadro (el resumen
conserva un ancho mínimo) y la página no.

**Priorizar un ticket.** Con `JIRA_PRIORITY_LABEL` definida, la columna **Prioridad** trae en cada fila un botón con
un check: naranjo, con borde y fondo naranjos, si el ticket ya tiene la etiqueta («Quitar prioridad») y gris si no («Priorizar»);
un clic lo cambia. La app agrega o quita esa etiqueta en Jira y no guarda nada propia: el cambio queda **a nombre
de la cuenta del token** (`JIRA_EMAIL`), Jira puede notificar a los observadores del ticket y el token necesita el permiso
«Editar issues» sobre el ticket (sin él aparece «El usuario de Jira no tiene permiso para editar este ticket.»).
Solo se pueden cambiar los tickets que usted ve en esa pantalla con el filtro elegido (fechas y «Incluir cerrados»). Al quitar la prioridad se quita
también cualquier variante de mayúsculas de la etiqueta que tenga el ticket. La tabla se actualiza en su lugar, con un aviso de éxito y
conservando el filtro y la pestaña; sin JavaScript se vuelve a la pantalla con el filtro (`date_from`, `date_to` e `include_closed`) y la pestaña, si se envió. Si Jira falla, un aviso rojo en
español dice el motivo (permiso, ticket que no existe o no es visible, cambio rechazado con el detalle de Jira, credenciales o Jira
sin respuesta) y la marca no cambia. Si Jira aceptó pero la base local falló, un aviso amarillo indica que la tabla lo mostrará al
vencer la caché. Estadísticas (**Tickets priorizados**) refleja el cambio de inmediato si el ticket está en sus datos guardados, y si no,
cuando venza `JIRA_CACHE_TTL_MIN`. Sin la variable, la columna y el botón no aparecen. Con la app abierta a la red (Docker) no hay inicio de sesión:
cualquiera que alcance la app puede marcar y quitar prioridades.

**Finalizar o desestimar un ticket.** La columna **Acciones** (la última) ofrece **Finalizar** (ícono de check en círculo, verde) solo en los tickets en estado
«En Deploy» y **Desestimar** (ícono de equis en círculo, rojo) en cualquier ticket que no esté finalizado; y **Comentarios** (globo, azul) en todas las filas. Los botones son solo ícono (el nombre aparece al pasar el cursor) y cada uno tiene su lugar fijo (Comentarios siempre en el tercero), así que las filas quedan alineadas aunque falte uno. Al pulsar Finalizar o Desestimar se abre un
cuadro de confirmación sobre la tabla (no oculta la página ni se cierra con la recarga automática, así que puede escribir con calma)
con la clave, el resumen y un campo **Observación**: opcional al finalizar y obligatoria al desestimar (hasta 2000 caracteres).
**Cancelar** lo cierra sin tocar Jira. Al confirmar, la app cambia el estado a «Finalizado» o «Desestimado» y envía la observación como **comentario en Jira, a nombre de la
cuenta del token**, como texto literal (sin formato), en un solo paso (la transición «Desestimado» exige el comentario en la misma petición); o quedan el comentario y el estado, o no queda nada. Jira puede notificar a los
observadores del ticket. Sin observación (solo al finalizar) no se escribe ningún comentario. El token necesita permiso para
comentar y para cambiar el estado. **Al desestimar un ticket que no tiene a nadie asignado, la app lo asigna a la cuenta del token** (la suya) antes de cambiarle el estado, para que quede con un responsable;
un ticket que ya tiene asignado conserva a esa persona y finalizar nunca asigna. Para eso el token necesita el permiso «Asignar issues» y ser «Usuario asignable» en el proyecto: si Jira no lo permite, un aviso rojo lo dice
(«El usuario de Jira no tiene permiso para asignarse este ticket.») y no se cambia nada; si la asignación se hizo y el cambio de estado falla, el aviso lo dice («El ticket quedó asignado a la cuenta del token.»). Si el flujo de Jira pide campos obligatorios en esa transición que el ticket tiene vacíos (por ejemplo «Resolución»), la app
no puede enviarlos: avisa cuáles son y no cambia nada. Los campos que el ticket ya tiene completos (como el resumen) no bloquean. Si Jira rechaza el cambio, un aviso rojo lo dice (con los detalles de Jira) y no se hizo ningún cambio; si Jira no respondió, hay que revisar el ticket antes de reintentar, y no se reintenta nada solo. Si el ticket cambió
mientras el cuadro estaba abierto (ya no está en la vista o ya no admite la acción), el cuadro muestra un aviso en lugar del
formulario. El ticket sale de la tabla de inmediato (de la vista de abiertos; con «Incluir cerrados» los finalizados se quedan con su estado nuevo y un desestimado desaparece de todas las vistas) y
**Tickets pendientes** de Estadísticas baja al instante; **Tickets resueltos** y **Tickets desestimados** suben cuando vence
`JIRA_CACHE_TTL_MIN`. Con la app abierta a la red (Docker) no hay inicio de sesión: cualquiera que la alcance puede finalizar o
desestimar tickets y comentar a nombre del token.

**Ver y escribir comentarios.** El botón **Comentarios** abre un cuadro con los últimos 10 comentarios del ticket, leídos de Jira al abrirlo, del más nuevo al más antiguo, con autor y fecha y hora de Santiago;
si hay más, un enlace «Ver todos en Jira» abre el ticket en otra pestaña. Debajo puede escribir un comentario (hasta 2000 caracteres, texto literal, sin formato) y marcar a personas del catálogo
que estén activas y tengan cuenta de Jira para **mencionarlas**: Jira les envía la notificación (si la persona no ve el proyecto, Jira acepta la mención pero no notifica). También puede mencionar al **creador del ticket** (casilla «Nombre (creador)», al final de la lista) aunque no esté en el catálogo; no aparece si ya es una persona del catálogo o si es una cuenta automática. El comentario se escribe a nombre de la cuenta del token, que necesita permiso
para comentar; al guardar, el cuadro sigue abierto con la lista actualizada y el formulario vacío, y si Jira lo rechaza un aviso rojo lo dice y el texto queda en el formulario.

Filtros (`/incidents?date_from=&date_to=&include_closed=on`): **Desde** y **Hasta** (por defecto, la semana en curso de lunes a domingo) y la casilla
**Incluir cerrados**. Sin marcar la casilla se ven los tickets **abiertos** (que no están en estado final), sin importar las fechas (bajo los campos se lee «Las fechas se aplican a los tickets cerrados.»);
marcada, los abiertos más los **resueltos** con fecha de resolución (`resolutiondate`, no `JIRA_CAMPO_FECHA`) entre Desde y Hasta, ambos incluidos. `JIRA_CAMPO_FECHA` solo ordena. Las acciones sobre un ticket
(prioridad, finalizar, desestimar, comentarios) y el refresco conservan el filtro. Una fecha que no es `AAAA-MM-DD`, un rango invertido o de más de 731 días, o un valor de la casilla distinto de `on`, responde `400` sin consultar Jira
(con HTMX, `200` con un aviso rojo en los resultados); un `filter=` antiguo en la URL se ignora.

Jira lee las fechas de resolución con la zona horaria de la cuenta configurada, por lo que el
corte puede diferir unas horas de la hora de Santiago. Los
resultados se guardan en caché `JIRA_CACHE_TTL_MIN` minutos por filtro; pasado ese tiempo, la siguiente consulta vuelve a Jira. Si Jira falla, se muestran los últimos datos obtenidos con el aviso
«Datos del <fecha>; Jira no respondió.»; si nunca hubo datos, se muestra el motivo (credenciales,
JQL o Jira sin respuesta). Con más de 2000 tickets se avisa que se alcanzó el tope. El registro de
actividades y las estadísticas funcionan igual con Jira caído o sin configurar.

**Historias** (`/history`, en el menú después de Incidencias Jira) funciona como Incidencias pero con las historias de `JIRA_JQL_HISTORY`:
pestañas por ingeniero activo, «Sin asignar» y «Otros», con las columnas Clave, Resumen, Épica
(enlace a la épica, solo con su clave), Estado y Creación.
No muestra las historias en estado «Desestimado» o «Rechazado». Ofrece los mismos filtros que Incidencias (Desde, Hasta e «Incluir cerrados»; un valor inválido responde `400`) y, sin la casilla, comparte la
caché con «Historias en curso» de Estadísticas. Sin Jira muestra «Jira no está configurado.» y sin
`JIRA_JQL_HISTORY`, «Defina JIRA_JQL_HISTORY para ver las historias.»; en ambos casos no consulta Jira.

**Sincronizar personas:** en **Configuración**, sección Jira, el botón **Sincronizar personas
desde Jira** (`POST /settings/jira/sync`) lee las personas asignadas a tickets del proyecto
`JIRA_PROJECT` actualizados en los últimos 90 días (solo lectura: `POST /rest/api/3/search/jql`) y
muestra cuántas personas se crearon (inactivas), actualizaron, quedaron sin cambios u omitidas.
Quien no tuvo tickets en esa ventana no llega, y las personas ya existentes nunca se borran. Sin
Jira o sin `JIRA_PROJECT` avisa y no llama a Jira; si se alcanza el tope de páginas, lo indica.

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
