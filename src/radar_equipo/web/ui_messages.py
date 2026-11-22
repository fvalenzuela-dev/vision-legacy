"""Texts shown on screen, in formal Spanish (R-02, R-07)."""

from radar_equipo.domain.periods import RecordPeriod
from radar_equipo.domain.records import (
    DESCRIPTION_MAX_LENGTH,
    IMPACT_MAX_LENGTH,
    RecordKind,
)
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
MENU_INCIDENTS = "Incidencias Jira"
MENU_HISTORY = "Historias"
INVALID_STATS_PERIOD_ERROR = "El período elegido no es válido."
INVALID_STATS_PERSON_ERROR = "La persona elegida no es válida."
INVALID_SECTION_ERROR = "La sección elegida no existe."
TEAM_HEADING = "Equipo por tipo"
MEMBERS_HEADING = "Por persona"
REQUESTERS_HEADING = "Solicitantes principales"
WEEKLY_HEADING = "Serie semanal (minutos-persona)"
RECORDS_HEADING = "Registros"
PERSON_MINUTES_HEADING = "Minutos-persona"
PERSON_HOURS_HEADING = "Horas-persona"
PERSON_MINUTES_CARD_FOOTER = "{person_minutes} minutos-persona"
CLOCK_MINUTES_CARD_FOOTER = "{minutes} minutos de reloj"
PEOPLE_WITH_RECORDS_HEADING = "Personas con registros"
JIRA_TICKETS_CARD_TITLE = "Tickets de Jira"
STORIES_CARD_TITLE = "Historias de Jira"
TICKETS_TRUNCATED_NOTICE = "Puede haber más tickets"
PERCENT_HEADING = "Porcentaje (%)"
STATE_HEADING = "Estado"
WEEK_HEADING = "Semana (lunes)"
TOTAL_HEADING = "Total"
NO_DATA_TEXT = "Sin datos en el período."
DECIMAL_SEPARATOR = ","
PERCENT_FORMAT = "{value} %"
SHARE_FORMAT = "{minutes} min ({percent} %)"
KIND_MINUTES_HEADING = "{label} (min)"
STATS_CSV_FILENAME = "estadisticas_{section}_{date_from}_{date_to}.csv"

FILTER_LABEL_OPEN = "Incidencias abiertas"
FILTER_LABEL_WEEK = "Últimos 7 días"
FILTER_LABEL_MONTH = "Últimos 30 días"
FILTER_LABEL_YEAR = "Últimos 365 días"
FILTER_LABEL_CURRENT_MONTH = "Mes en curso"
FILTER_LABEL_CURRENT_YEAR = "Año en curso"
FILTER_LABEL_RANGE = "Del {date_from} al {date_to}"

STALE_WARNING = "Datos del {fetched_at}; Jira no respondió."
TRUNCATED_WARNING = "Se alcanzó el tope de {max_tickets} tickets; es posible que falten resultados."

INCIDENTS_TITLE = "Incidencias Jira"
HISTORY_TITLE = "Historias"
JIRA_NOT_CONFIGURED_TEXT = "Jira no está configurado."
JIRA_AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."
TICKET_DATE_FORMAT = "%d-%m-%Y %H:%M"
JIRA_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S.%f%z"
FILTER_FIELD_LABEL = "Filtro"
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
INVALID_INCIDENTS_FILTER_ERROR = "El filtro elegido no existe."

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

JIRA_TICKETS_HEADING = "Tickets de Jira por persona"
TICKETS_COUNT_HEADING = "Tickets"
OUTSIDE_COUNT_LABEL = "Fuera del catálogo"
EXPORT_SUMMARY_LINK = "Exportar resumen (JSON)"
SUMMARY_FILENAME = "resumen_{date_from}_{date_to}.json"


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
STORIES_FINISHED_CARD_TITLE = "Historias finalizadas"
TICKETS_DISMISSED_CARD_TITLE = "Tickets desestimados"
TICKETS_PENDING_CARD_TITLE = "Tickets pendientes"
PENDING_NOTE = (
    "{deploy} en deploy · {in_progress} en curso · {todo} por hacer · "
    "{blocked} bloqueados · {other} otros"
)
PENDING_SNAPSHOT_NOTE = "Pendientes: foto del momento de la consulta."
STORIES_NOT_CONFIGURED_TEXT = "Defina JIRA_JQL_HISTORY para ver las historias."
STORIES_IN_PROGRESS_HEADING = "Historias en curso"
STORIES_PROGRESS_NOTE = "{development} En desarrollo · {qa} En QA · {other} otros"
EPIC_HEADING = "Épica"
ASSIGNEE_HEADING = "Asignado"
FINISHED_DATE_HEADING = "Finalizada"
DEVELOPMENT_HEADING = "En desarrollo"
QA_HEADING = "En QA"
STORY_CARD_FINISHED_TITLE = "Finalizados"
STORY_CARD_DEVELOPMENT_TITLE = "En Desarrollo"
STORY_CARD_PENDING_TITLE = "Pendientes"
STORY_CARD_PENDING_NOTE = "Por hacer y sin persona asignada."
IN_PROGRESS_TOTAL_HEADING = "Total en curso"
FINISHED_IN_PERIOD_HEADING = "Finalizadas (período)"
RESOLVED_BY_DAY_HEADING = "Tickets resueltos por día"
RESOLVED_BY_PERSON_HEADING = "Tickets resueltos por persona"
DAY_HEADING = "Día"
WEEK_COLUMN_HEADING = "Semana"
RESOLVED_COUNT_HEADING = "Tickets resueltos"
WEEKDAY_ABBREVIATIONS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
DAY_ROW_FORMAT = "{weekday} {day:%d/%m}"
WEEK_ROW_FORMAT = "Semana del {day:%d/%m}"
SHORT_DATE_FORMAT = "%d/%m"
LONG_DATE_FORMAT = "%d/%m/%Y"
SOURCE_TEXT = (
    "Fuente: Jira · tickets e historias con fecha de resolución entre el {date_from} y el {date_to}"
)
DISMISSED_LABEL = "Desestimados:"
WARROOM_HEADING = "Warroom"
DURATION_HEADING = "Duración"
DURATION_FORMAT = "{minutes} min"
WARROOM_MORE_TEXT = "y {count} más"
