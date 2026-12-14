"""Texts shown on screen, in formal Spanish (R-02, R-07)."""

from radar_equipo.domain.periods import MAX_RANGE_DAYS, RecordPeriod
from radar_equipo.domain.records import (
    DESCRIPTION_MAX_LENGTH,
    IMPACT_MAX_LENGTH,
    RecordKind,
)
from radar_equipo.jira.comment_text import MAX_COMMENT_LENGTH
from radar_equipo.models import MAX_DURATION_MIN, MIN_DURATION_MIN, REQUESTER_MAX_LENGTH
from radar_equipo.web.routes_theme import ThemeChoice

APP_TITLE = "Radar Equipo"
MENU_SETTINGS = "Configuración"
MENU_RECORD_FORM = "Registrar"
MENU_RECORDS = "Registros"
THEME_TOGGLE_LABELS = {
    ThemeChoice.SYSTEM: "Tema: sistema. Cambiar a claro.",
    ThemeChoice.LIGHT: "Tema: claro. Cambiar a oscuro.",
    ThemeChoice.DARK: "Tema: oscuro. Cambiar a sistema.",
}
SETTINGS_TITLE = "Configuración"
PEOPLE_HEADING = "Personas"
DEACTIVATE_BUTTON = "Desactivar"
ACTIVATE_BUTTON = "Activar"
ACTIVE_STATUS = "Activa"
INACTIVE_STATUS = "Inactiva"
NO_PEOPLE_TEXT = "Aún no hay personas registradas."
NO_PEOPLE_MATCH_TEXT = "No hay personas con el estado elegido."
NAME_COLUMN = "Nombre"
JIRA_ACCOUNT_COLUMN = "Cuenta Jira"
STATUS_COLUMN = "Estado"
ACTION_COLUMN = "Acción"
NO_JIRA_ACCOUNT_TEXT = "Sin cuenta de Jira"
STATUS_FILTER_LABEL = "Estado"
ALL_PEOPLE_OPTION = "Todas"
ACTIVE_PEOPLE_OPTION = "Solo activas"
INACTIVE_PEOPLE_OPTION = "Solo inactivas"
SORT_ASCENDING_LABEL = "Ordenar por {column} de menor a mayor"
SORT_DESCENDING_LABEL = "Ordenar por {column} de mayor a menor"


RECORD_FORM_TITLE = "Registrar actividad"
KIND_LEGEND = "Tipo"
KIND_LABELS = {
    RecordKind.MEETING.value: "Reunión",
    RecordKind.EMERGENCY.value: "Emergencia",
    RecordKind.UNOFFICIAL.value: "Tarea no oficial",
}
DATE_LABEL = "Fecha"
DURATION_LABEL = "Duración (minutos)"
DURATION_SHORTCUTS = ((15, "15 min"), (30, "30 min"), (60, "1 h"), (120, "2 h"))
DURATION_SHORTCUTS_LABEL = "Duraciones frecuentes"
PEOPLE_LEGEND = "Personas"
NO_ACTIVE_PEOPLE_TEXT = "No hay personas activas: agréguelas en Configuración."
REQUESTER_LABEL = "Solicitante"
IMPACT_LABEL = "Impacto"
OPTIONAL_PLACEHOLDER = "Opcional"
DESCRIPTION_LABEL = "Descripción"
SAVE_RECORD_BUTTON = "Guardar registro"

RECORD_SAVED_NOTICE = "El registro se guardó correctamente."
RECORD_NOT_FOUND_NOTICE = "No se encontró el registro."
INVALID_KIND_ERROR = "Seleccione el tipo de actividad."
INVALID_DATE_ERROR = "La fecha no es válida."
INVALID_DURATION_ERROR = (
    f"La duración debe estar entre {MIN_DURATION_MIN} y {MAX_DURATION_MIN} minutos."
)
NO_PERSON_ERROR = "Seleccione al menos una persona."
INACTIVE_PERSON_ERROR = "Seleccione solo personas activas."
INVALID_REQUESTER_ERROR = f"El solicitante puede tener hasta {REQUESTER_MAX_LENGTH} caracteres."
INVALID_IMPACT_ERROR = f"El impacto puede tener hasta {IMPACT_MAX_LENGTH} caracteres."
INVALID_DESCRIPTION_ERROR = (
    f"La descripción es obligatoria y puede tener hasta {DESCRIPTION_MAX_LENGTH} caracteres."
)
INVALID_FORM_ERROR = "Revise los datos ingresados."

RECORDS_TITLE = "Registros"
FILTERS_HEADING = "Filtros"
RECORD_EDIT_TITLE = "Editar registro"
PERIOD_FILTER_LABEL = "Período"
RECORD_PERIOD_LABELS = {
    RecordPeriod.CURRENT_WEEK: "Semana actual",
    RecordPeriod.CURRENT_MONTH: "Mes actual",
    RecordPeriod.CURRENT_YEAR: "Año actual",
    RecordPeriod.ALL: "Todos",
}
PERSON_FILTER_LABEL = "Persona"
ALL_OPTION = "Todos"
FILTER_BUTTON = "Filtrar"
MINUTES_HEADING = "Minutos"
ACTIONS_HEADING = "Acciones"
EDIT_LINK = "Editar"
DELETE_BUTTON = "Eliminar"
DELETE_CONFIRMATION = "¿Eliminar este registro?"
EXPORT_CSV_LINK = "Exportar CSV"
NO_RECORDS_TEXT = "No hay registros para los filtros elegidos."
PREVIOUS_PAGE_LINK = "Anterior"
NEXT_PAGE_LINK = "Siguiente"
RECORD_UPDATED_NOTICE = "El registro se actualizó correctamente."
RECORD_DELETED_NOTICE = "El registro se eliminó correctamente."
CSV_HEADERS = (
    "Fecha",
    "Tipo",
    "Duración (min)",
    "Personas",
    "Solicitante",
    "Impacto",
    "Descripción",
)
CSV_FILENAME = "registros_{date_from}_{date_to}.csv"
CSV_OPEN_START = "inicio"
CSV_OPEN_END = "fin"

STATS_TITLE = "Estadísticas"
MENU_STATS = "Estadísticas"
DASHBOARD_TITLE = "Dashboard"
MENU_DASHBOARD = "Dashboard"
DASHBOARD_PEOPLE_HEADING = "Por persona"
PERSON_COLUMN = "Persona"
DASHBOARD_RESOLUTION_HEADING = "Tiempos de resolución"
DASHBOARD_RESOLUTION_HINT = (
    "Tiempo desde la creación del ticket hasta su primer paso a «En Deploy»."
)
DASHBOARD_RESOLUTION_MISSING_DEPLOY_TEXT = (
    "{count} tickets no tienen fecha de paso a «En Deploy»: "
    "se cuentan en Tickets, pero no en la mediana ni el promedio."
)
DASHBOARD_RESOLUTION_MISSING_DEPLOY_SINGULAR_TEXT = (
    "{count} ticket no tiene fecha de paso a «En Deploy»: "
    "se cuenta en Tickets, pero no en la mediana ni el promedio."
)
AGENT_RESOLVED_GROUP_LABEL = "Resueltos por agentes"
PEOPLE_RESOLVED_GROUP_LABEL = "Resueltos por personas"
DOCUMENTS_BLOCK_KIND_LABEL = "Bloqueo de documentos"
MAIL_BLOCK_KIND_LABEL = "Bloqueo de mail"
OTHER_KIND_LABEL = "Otros"
KIND_COLUMN = "Tipo"
GROUP_COLUMN = "Grupo"
TICKETS_COLUMN = "Tickets"
MEDIAN_COLUMN = "Mediana"
MEAN_COLUMN = "Promedio"
DURATION_DAYS_UNIT = "d"
DURATION_HOURS_UNIT = "h"
DURATION_MINUTES_UNIT = "min"
TICKETS_OPEN_COLUMN = "Tickets abiertos"
TICKETS_RESOLVED_COLUMN = "Tickets resueltos"
STORIES_OPEN_COLUMN = "Historias abiertas"
STORIES_RESOLVED_COLUMN = "Historias resueltas"
MENU_INCIDENTS = "Incidencias Jira"
MENU_HISTORY = "Historias"
INVALID_DATE_RANGE_ERROR = (
    "Las fechas deben tener el formato AAAA-MM-DD, Desde no puede ser posterior a Hasta "
    f"y el rango no puede superar los {MAX_RANGE_DAYS} días."
)
INVALID_INCLUDE_CLOSED_ERROR = "La opción «Incluir cerrados» no es válida."
DATE_FROM_LABEL = "Desde"
DATE_TO_LABEL = "Hasta"
INCLUDE_CLOSED_LABEL = "Incluir cerrados"
DATES_APPLY_TO_CLOSED_HINT = "Las fechas se aplican a los tickets cerrados."
JIRA_TICKETS_CARD_TITLE = "Tickets de Jira"
STORIES_CARD_TITLE = "Historias de Jira"
STATE_HEADING = "Estado"
TOTAL_HEADING = "Total"
NO_DATA_TEXT = "Sin datos en el período."

FILTER_LABEL_OPEN = "Incidencias abiertas"
FILTER_LABEL_WEEK = "Últimos 7 días"
FILTER_LABEL_MONTH = "Últimos 30 días"
FILTER_LABEL_YEAR = "Últimos 365 días"
FILTER_LABEL_CURRENT_MONTH = "Mes en curso"
FILTER_LABEL_CURRENT_YEAR = "Año en curso"
FILTER_LABEL_RANGE = "Del {date_from} al {date_to}"
FILTER_LABEL_OPEN_OR_RESOLVED = "Abiertas y resueltas del {date_from} al {date_to}"

STALE_WARNING = "Datos del {fetched_at}; Jira no respondió."
TRUNCATED_WARNING = "Se alcanzó el tope de {max_tickets} tickets; es posible que falten resultados."

INCIDENTS_TITLE = "Incidencias Jira"
HISTORY_TITLE = "Historias"
JIRA_NOT_CONFIGURED_TEXT = "Jira no está configurado."
JIRA_AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."
TICKET_DATE_FORMAT = "%d-%m-%Y %H:%M"
JIRA_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S.%f%z"
UNASSIGNED_HEADING = "Sin asignar"
OTHERS_TAB_LABEL = "Otros"
TAB_LABEL_TEXT = "{name} ({count})"
INCIDENT_TABS_LEGEND = "Responsable"
KEY_HEADING = "Clave"
SUMMARY_HEADING = "Resumen"
CREATED_HEADING = "Creación"
COMMENT_HEADING = "Comentario"
LAST_COMMENT_BADGE = "Último"
COMMENT_UNKNOWN_AUTHOR_TEXT = "Autor desconocido"
COMMENT_UNKNOWN_TEXT = "Sin datos"
PRIORITY_HEADING = "Prioridad"
PRIORITIZE_BUTTON_LABEL = "Priorizar"
UNPRIORITIZE_BUTTON_LABEL = "Quitar prioridad"
PRIORITY_SAVED_TEXT = "El cambio de prioridad se guardó en Jira."
PRIORITY_FORBIDDEN_TEXT = "El usuario de Jira no tiene permiso para editar este ticket."
PRIORITY_NOT_FOUND_TEXT = "El ticket no existe o el usuario de Jira no puede verlo."
PRIORITY_REJECTED_TEXT = "Jira rechazó el cambio: {details}"
PRIORITY_REJECTED_UNKNOWN_TEXT = "Jira rechazó el cambio sin dar detalles."
PRIORITY_UNAVAILABLE_TEXT = "Jira no está disponible; el cambio no se guardó."
JIRA_CACHE_STALE_TEXT = "Jira guardó el cambio, pero esta tabla lo mostrará cuando venza la caché."
PRIORITY_NOT_AVAILABLE_TEXT = (
    "Marcar tickets priorizados no está disponible con esta configuración."
)
PRIORITY_TICKET_NOT_IN_VIEW_TEXT = "El ticket no está en esta vista."
INVALID_ISSUE_KEY_TEXT = "La clave del ticket no es válida."
INVALID_PRIORITY_STATE_TEXT = "El estado de prioridad elegido no existe."
TICKET_FINISHED_TEXT = "El ticket {key} se finalizó en Jira."
TICKET_DISMISSED_TEXT = "El ticket {key} se desestimó en Jira."
ACTION_NOT_AVAILABLE_TEXT = (
    "Finalizar y desestimar tickets no está disponible con esta configuración."
)
COMMENTS_NOT_AVAILABLE_TEXT = (
    "Los comentarios de tickets no están disponibles con esta configuración."
)
ACTION_TICKET_NOT_IN_VIEW_TEXT = "El ticket ya no está disponible en esta vista."
ACTION_FINISH_NOT_ALLOWED_TEXT = "El ticket ya no está en «En Deploy»; no se puede finalizar."
ACTION_DISMISS_NOT_ALLOWED_TEXT = "El ticket ya está cerrado; no se puede desestimar."
ACTION_TRANSITION_UNAVAILABLE_TEXT = "Jira no ofrece pasar este ticket a «{status}»."
ACTION_NEEDS_FIELDS_TEXT = (
    "Jira pide completar campos para pasar este ticket a «{status}» ({fields}), "
    "y la aplicación no puede enviarlos."
)
ACTION_FIELDS_SEPARATOR = ", "
ACTION_TRANSITION_FORBIDDEN_TEXT = (
    "El usuario de Jira no tiene permiso para cambiar el estado de este ticket."
)
ACTION_NOT_FOUND_TEXT = PRIORITY_NOT_FOUND_TEXT
ACTION_REJECTED_TEXT = PRIORITY_REJECTED_TEXT
ACTION_REJECTED_UNKNOWN_TEXT = PRIORITY_REJECTED_UNKNOWN_TEXT
ACTION_UNAVAILABLE_TEXT = "Jira no está disponible."
ACTION_TRANSITION_UNKNOWN_TEXT = (
    "Jira no respondió al cambiar el estado; revise el ticket antes de reintentar."
)
ACTION_ASSIGN_FORBIDDEN_TEXT = "El usuario de Jira no tiene permiso para asignarse este ticket."
ACTION_ASSIGN_UNKNOWN_TEXT = (
    "Jira no respondió al asignar el ticket; su estado no cambió. "
    "Revise el ticket antes de reintentar."
)
ACTION_ASSIGNED_SUFFIX = " El ticket quedó asignado a la cuenta del token."
ACTION_NOTHING_WRITTEN_SUFFIX = " No se hizo ningún cambio en Jira."
FINISH_BUTTON = "Finalizar"
DISMISS_BUTTON = "Desestimar"
FINISH_BUTTON_LABEL = "Finalizar {key}"
DISMISS_BUTTON_LABEL = "Desestimar {key}"
COMMENTS_BUTTON_LABEL = "Comentarios de {key}"
FINISH_DIALOG_TITLE = "Finalizar ticket"
DISMISS_DIALOG_TITLE = "Desestimar ticket"
OBSERVATION_OPTIONAL_LABEL = "Observación (opcional)"
OBSERVATION_REQUIRED_LABEL = "Observación (obligatoria)"
OBSERVATION_HINT = (
    "La observación se agregará como comentario en Jira a nombre de la cuenta configurada."
)
CONFIRM_FINISH_BUTTON = "Confirmar finalización"
CONFIRM_DISMISS_BUTTON = "Confirmar desestimación"
CANCEL_BUTTON = "Cancelar"
CLOSE_BUTTON = "Cerrar"
COMMENTS_DIALOG_TITLE = "Comentarios del ticket"
NO_COMMENTS_TEXT = "Este ticket aún no tiene comentarios."
COMMENTS_MORE_TEXT = "Se muestran los últimos {shown} de {total} comentarios."
COMMENTS_VIEW_ALL_LINK = "Ver todos en Jira"
COMMENT_FIELD_LABEL = "Escriba un comentario"
COMMENT_HINT = (
    "El comentario se publicará en Jira como texto plano, a nombre de la cuenta configurada; "
    "Jira avisará a las personas mencionadas."
)
MENTION_LEGEND = "Mencionar a"
REPORTER_MENTION_LABEL = "{name} (creador)"
NO_MENTIONABLE_PEOPLE_TEXT = "No hay personas activas con cuenta de Jira para mencionar."
CONFIRM_COMMENT_BUTTON = "Comentar"
COMMENT_ADDED_TEXT = "Se agregó el comentario a {key}."
COMMENT_EMPTY_TEXT = "El comentario no puede estar vacío."
COMMENT_TOO_LONG_TEXT = f"El comentario puede tener hasta {MAX_COMMENT_LENGTH} caracteres."
COMMENT_CONTROL_TEXT = "El comentario contiene caracteres no permitidos."
INVALID_MENTION_TEXT = "La persona elegida para mencionar no es válida."
COMMENT_FORBIDDEN_TEXT = "El usuario de Jira no tiene permiso para comentar este ticket."
COMMENT_NOT_SAVED_SUFFIX = " No se guardó el comentario."
COMMENT_SAVE_UNKNOWN_TEXT = (
    "Jira no respondió al guardar el comentario; puede haberse guardado. "
    "Revise el ticket antes de reintentar."
)
INVALID_OBSERVATION_EMPTY_TEXT = "La observación es obligatoria para desestimar."
INVALID_OBSERVATION_TOO_LONG_TEXT = (
    f"La observación puede tener hasta {MAX_COMMENT_LENGTH} caracteres."
)
INVALID_OBSERVATION_CONTROL_TEXT = "La observación contiene caracteres no permitidos."
ORIGIN_HEADING = "Origen"
ORIGIN_STATUS_HEADING = "Estado origen"
LINKED_HEADING = "Enlazados"
LINK_DONE_TEXT = "Finalizado"
LINK_REJECTED_TEXT = "Rechazado"
LINK_OTHER_TEXT = "Otro estado"
LINKED_ISSUE_LABEL = "{key}, estado {status}"
EMPTY_CELL_TEXT = "—"
NO_TICKETS_TEXT = "Sin tickets."
NO_STORIES_TEXT = "Sin historias."

JIRA_HEADING = "Jira"
JIRA_STATE_INVALID_JQL = "La JQL no es válida: {details}"
SYNC_BUTTON = "Sincronizar personas desde Jira"
SYNC_RESULT_TEXT = (
    "Sincronización terminada: {created} {created_label}, {updated} {updated_label}, "
    "{unchanged} sin cambios, {skipped} {skipped_label}."
)
SYNC_CREATED_LABELS = ("nueva", "nuevas")
SYNC_UPDATED_LABELS = ("actualizada", "actualizadas")
SYNC_SKIPPED_LABELS = ("omitida", "omitidas")
SINGULAR_COUNT = 1
SYNC_TRUNCATED_TEXT = "Se alcanzó el tope de páginas; es posible que falten personas."
SYNC_NO_PROJECT_TEXT = "Defina `JIRA_PROJECT` para sincronizar las personas."
JIRA_QUERY_UNKNOWN_TEXT = "Jira rechazó la consulta sin dar detalles."

EXPORT_SUMMARY_EMAIL_LINK = "Exportar resumen para correo"
SUMMARY_FILENAME_STEM = "resumen_{date_from}_{date_to}"
SUMMARY_FILENAME = f"{SUMMARY_FILENAME_STEM}.json"
SUMMARY_HTML_FILENAME = f"{SUMMARY_FILENAME_STEM}.html"
EMAIL_SUMMARY_TITLE = "Resumen del equipo"
EMAIL_BRAND_TEXT = "LEGACY LEGEND TEAM · LLT"


def pluralize(count: int, labels: tuple[str, str]) -> str:
    """Pick the singular (only for a count of 1) or plural form of a label."""
    singular, plural = labels
    return singular if count == SINGULAR_COUNT else plural


def sync_result_text(created: int, updated: int, unchanged: int, skipped: int) -> str:
    """Return the sentence that reports the counts of a people synchronization."""
    return SYNC_RESULT_TEXT.format(
        created=created,
        created_label=pluralize(created, SYNC_CREATED_LABELS),
        updated=updated,
        updated_label=pluralize(updated, SYNC_UPDATED_LABELS),
        unchanged=unchanged,
        skipped=skipped,
        skipped_label=pluralize(skipped, SYNC_SKIPPED_LABELS),
    )


JIRA_SUMMARY_HEADING = "Resumen de Jira"
TICKETS_RESOLVED_CARD_TITLE = "Tickets resueltos"
STORIES_SUMMARY_HEADING = "Resumen de Historias"
STORIES_FINISHED_CARD_TITLE = "Historias finalizadas"
TICKETS_DISMISSED_CARD_TITLE = "Tickets desestimados"
TICKETS_PENDING_CARD_TITLE = "Tickets pendientes"
TICKETS_PRIORITIZED_CARD_TITLE = "Tickets priorizados"
TICKETS_AGENT_RESOLVED_CARD_TITLE = "Tickets resueltos por agentes"
PENDING_NOTE = (
    "{deploy} en deploy · {in_progress} en curso · {todo} por hacer · "
    "{blocked} bloqueados · {other} otros"
)
PENDING_SNAPSHOT_NOTE = "Pendientes: foto del momento de la consulta."
STORIES_NOT_CONFIGURED_TEXT = "Defina JIRA_JQL_HISTORY para ver las historias."
STORIES_IN_PROGRESS_HEADING = "Historias en curso"
EPIC_HEADING = "Épica"
ASSIGNEE_HEADING = "Asignado"
FINISHED_DATE_HEADING = "Finalizada"
DEVELOPMENT_HEADING = "En desarrollo"
QA_HEADING = "En QA"
STORY_CARD_FINISHED_TITLE = "Finalizados"
STORY_CARD_DEVELOPMENT_TITLE = "En Desarrollo"
STORY_CARD_PENDING_TITLE = "Pendientes"
STORY_CARD_BLOCKED_TITLE = "Bloqueados"
STORY_CARD_PENDING_NOTE = "Por hacer y sin persona asignada."
BLOCKED_STORIES_HEADING = "Bloqueadas"
FINISHED_IN_PERIOD_HEADING = "Finalizadas (período)"
RESOLVED_BY_DAY_HEADING = "Tickets resueltos por día"
RESOLVED_BY_PERSON_HEADING = "Tickets resueltos por persona"
AGENT_RESOLVED_KEYS_HEADING = "Tickets resueltos por agente"
AGENT_ROW_LABEL = "Agente"
WEEKDAY_ABBREVIATIONS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
DAY_ROW_FORMAT = "{weekday} {day:%d/%m}"
WEEK_ROW_FORMAT = "Semana del {day:%d/%m}"
SHORT_DATE_FORMAT = "%d/%m"
MONTH_NAMES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
DATE_RANGE_SAME_DAY = "{start_weekday} {start_day} de {start_month} de {start_year}"
DATE_RANGE_SAME_MONTH = (
    "{start_weekday} {start_day} al {end_weekday} {end_day} de {end_month} de {end_year}"
)
DATE_RANGE_SAME_YEAR = (
    "{start_weekday} {start_day} de {start_month} al {end_weekday} {end_day} "
    "de {end_month} de {end_year}"
)
DATE_RANGE_DIFFERENT_YEAR = (
    "{start_weekday} {start_day} de {start_month} de {start_year} al "
    "{end_weekday} {end_day} de {end_month} de {end_year}"
)
LONG_DATE_FORMAT = "%d/%m/%Y"
UNPLANNED_HEADING = "Incidencias no planeadas"
WARROOM_HEADING = "Warroom"
DURATION_HEADING = "Duración"
DURATION_FORMAT = "{minutes} min"
KIND_RECORDS_MORE_TEXT = "y {count} más"
