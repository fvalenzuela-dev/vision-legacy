"""Texts shown on screen, in formal Spanish (R-02, R-07)."""

from radar_equipo.domain.records import (
    DESCRIPTION_MAX_LENGTH,
    IMPACT_MAX_LENGTH,
    MAX_ISSUES,
    IssueRelation,
    RecordKind,
)
from radar_equipo.models import MAX_DURATION_MIN, MIN_DURATION_MIN, REQUESTER_MAX_LENGTH

APP_TITLE = "Radar Equipo"
MENU_SETTINGS = "Configuración"
MENU_RECORD_FORM = "Registrar"
SETTINGS_TITLE = "Configuración"
PEOPLE_HEADING = "Personas"
AREAS_HEADING = "Áreas"
NAME_LABEL = "Nombre"
EMAIL_LABEL = "Correo"
JIRA_ACCOUNT_LABEL = "accountId de Jira"
ADD_PERSON_BUTTON = "Agregar persona"
ADD_AREA_BUTTON = "Agregar área"
SAVE_BUTTON = "Guardar"
DEACTIVATE_BUTTON = "Desactivar"
ACTIVATE_BUTTON = "Activar"
ACTIVE_STATUS = "Activa"
INACTIVE_STATUS = "Inactiva"
NO_PEOPLE_TEXT = "Aún no hay personas registradas."
NO_AREAS_TEXT = "Aún no hay áreas registradas."

PERSON_DUPLICATE_NAME_ERROR = "Ya existe una persona con ese nombre."
AREA_DUPLICATE_NAME_ERROR = "Ya existe un área con ese nombre."
INVALID_NAME_ERROR = "El nombre debe tener entre 1 y 100 caracteres."
DUPLICATE_JIRA_ACCOUNT_ERROR = "Esa cuenta de Jira ya está asignada a otra persona."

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
PEOPLE_LEGEND = "Personas"
NO_ACTIVE_PEOPLE_TEXT = "No hay personas activas: agréguelas en Configuración."
AREA_LABEL = "Área"
REQUESTER_LABEL = "Solicitante"
IMPACT_LABEL = "Impacto"
DESCRIPTION_LABEL = "Descripción"
ISSUES_LEGEND = "Issues de Jira"
ISSUE_KEY_LABEL = "Issue (por ejemplo PROJ-123)"
ISSUE_RELATION_LABEL = "Relación"
RELATION_LABELS = {
    IssueRelation.RELATED.value: "Relacionado",
    IssueRelation.BLOCKED.value: "Bloqueado",
}
SAVE_RECORD_BUTTON = "Guardar registro"

RECORD_SAVED_NOTICE = "El registro se guardó correctamente."
RECORD_NOT_FOUND_NOTICE = "No se encontró el registro."
INVALID_ISSUE_KEY_NOTICE = "El issue «{issue_key}» no es válido y se ignoró."
INVALID_KIND_ERROR = "Seleccione el tipo de actividad."
INVALID_DATE_ERROR = "La fecha no es válida."
INVALID_DURATION_ERROR = (
    f"La duración debe estar entre {MIN_DURATION_MIN} y {MAX_DURATION_MIN} minutos."
)
NO_PERSON_ERROR = "Seleccione al menos una persona."
INACTIVE_PERSON_ERROR = "Seleccione solo personas activas."
INVALID_AREA_ERROR = "El área no existe o está inactiva. Elija una de la lista."
INVALID_REQUESTER_ERROR = f"El solicitante puede tener hasta {REQUESTER_MAX_LENGTH} caracteres."
INVALID_IMPACT_ERROR = f"El impacto puede tener hasta {IMPACT_MAX_LENGTH} caracteres."
INVALID_DESCRIPTION_ERROR = (
    f"La descripción es obligatoria y puede tener hasta {DESCRIPTION_MAX_LENGTH} caracteres."
)
INVALID_ISSUES_ERROR = (
    f"Revise los issues: use el formato PROJ-123, sin repetir y hasta {MAX_ISSUES}."
)
INVALID_FORM_ERROR = "Revise los datos ingresados."
