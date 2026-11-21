"""Record screen: quick form to log meetings, emergencies and unofficial tasks."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, records
from radar_equipo.domain.records import Clock
from radar_equipo.models import Area, RecordIssue, RecordPerson
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import get_clock, get_session
from radar_equipo.web.routes_settings import TEMPLATES_DIR

NEW_RECORD_PATH = "/records/new"
RECORDS_PATH = "/records"
RECORD_FORM_TEMPLATE = "record_form.html"
SAVED_FLAG = "1"
SAVED_REDIRECT = f"{NEW_RECORD_PATH}?saved={SAVED_FLAG}"
ISSUES_FIELD = "issues"

FIELD_ERRORS = {
    "kind": ui_messages.INVALID_KIND_ERROR,
    "date": ui_messages.INVALID_DATE_ERROR,
    "duration_min": ui_messages.INVALID_DURATION_ERROR,
    "person_ids": ui_messages.NO_PERSON_ERROR,
    "requester": ui_messages.INVALID_REQUESTER_ERROR,
    "impact": ui_messages.INVALID_IMPACT_ERROR,
    "description": ui_messages.INVALID_DESCRIPTION_ERROR,
    ISSUES_FIELD: ui_messages.INVALID_ISSUES_ERROR,
}

templates = Jinja2Templates(directory=TEMPLATES_DIR)
router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
ClockDep = Annotated[Clock, Depends(get_clock)]


class RecordForm(BaseModel):
    """Raw values of the record form, kept as text so they can be shown again after an error."""

    kind: str = ""
    date: str = ""
    duration_min: str = ""
    person_ids: list[str] = Field(default_factory=list)
    area: str = ""
    requester: str = ""
    impact: str = ""
    description: str = ""
    issue_key: list[str] = Field(default_factory=list)
    issue_relation: list[str] = Field(default_factory=list)


def _render_form(
    request: Request,
    session: Session,
    form: RecordForm,
    *,
    errors: list[str] | None = None,
    notice: str | None = None,
) -> HTMLResponse:
    """Render the form with ``form`` values, optionally with errors or a notice.

    Args:
        request: Current request.
        session: Database session.
        form: Values to show in the fields.
        errors: Error texts; the response then has status 422.
        notice: Informative text (success or warning) that is not an error.

    Returns:
        The rendered screen.
    """
    pairs = list(zip(form.issue_key, form.issue_relation, strict=False))
    blank_rows = [("", records.IssueRelation.RELATED.value)] * (records.MAX_ISSUES - len(pairs))
    context = {
        "form": form,
        "people": catalog.list_people(session, active_only=True),
        "areas": catalog.list_areas(session, active_only=True),
        "issue_rows": (pairs + blank_rows)[: records.MAX_ISSUES],
        "errors": errors or [],
        "notice": notice,
        "ui": ui_messages,
    }
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK
    return templates.TemplateResponse(request, RECORD_FORM_TEMPLATE, context, status_code=code)


def _record_to_form(session: Session, record_id: int, today: str) -> RecordForm:
    """Build the form values of a copy of a record, dated today.

    Args:
        session: Database session.
        record_id: Id of the record to copy.
        today: Date of today, as ISO text, used instead of the record date.

    Returns:
        The form values of the copy.

    Raises:
        NotFoundError: If the record does not exist or was deleted.
    """
    record = records.get_record(session, record_id)
    area = session.get(Area, record.area_id) if record.area_id is not None else None
    person_ids = session.scalars(
        select(RecordPerson.person_id).where(RecordPerson.record_id == record.id)
    )
    links = session.scalars(select(RecordIssue).where(RecordIssue.record_id == record.id))
    ordered_links = sorted(links, key=lambda link: link.issue_key)
    return RecordForm(
        kind=record.kind,
        date=today,
        duration_min=str(record.duration_min),
        person_ids=[str(person_id) for person_id in person_ids],
        area=area.name if area else "",
        requester=record.requester or "",
        impact=record.impact or "",
        description=record.description,
        issue_key=[link.issue_key for link in ordered_links],
        issue_relation=[link.relation for link in ordered_links],
    )


def _parse_record_id(raw_id: str) -> int | None:
    """Return the id in ``raw_id`` or ``None`` if it is not a plain number."""
    return int(raw_id) if raw_id.isdecimal() else None


def _add_issue_key(form: RecordForm, raw_key: str) -> str | None:
    """Append a valid issue key to the form unless it is already there.

    Returns:
        A warning text if the key is not valid, otherwise ``None``.
    """
    try:
        link = records.IssueLink(issue_key=raw_key, relation=records.IssueRelation.RELATED)
    except ValidationError:
        return ui_messages.INVALID_ISSUE_KEY_NOTICE.format(issue_key=raw_key)
    if link.issue_key not in form.issue_key:
        form.issue_key.append(link.issue_key)
        form.issue_relation.append(link.relation.value)
    return None


@router.get(NEW_RECORD_PATH, response_class=HTMLResponse)
def show_record_form(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    issue_key: str | None = None,
    from_record: str | None = None,
    saved: str | None = None,
) -> HTMLResponse:
    """Show the empty form, or one preloaded from an issue or a copied record."""
    today = records.santiago_today(clock).isoformat()
    form = RecordForm(date=today)
    warnings: list[str] = []
    if from_record is not None:
        record_id = _parse_record_id(from_record)
        try:
            if record_id is None:
                raise catalog.NotFoundError(ui_messages.RECORD_NOT_FOUND_NOTICE)
            form = _record_to_form(session, record_id, today)
        except catalog.NotFoundError:
            warnings.append(ui_messages.RECORD_NOT_FOUND_NOTICE)
    if issue_key is not None and (warning := _add_issue_key(form, issue_key)):
        warnings.append(warning)
    if saved == SAVED_FLAG:
        warnings.append(ui_messages.RECORD_SAVED_NOTICE)
    return _render_form(request, session, form, notice=" ".join(warnings) or None)


def _resolve_area_id(session: Session, area_name: str) -> int | None:
    """Return the id of the active area called ``area_name``, ``None`` if it is blank.

    Raises:
        InvalidAreaError: If the name does not match any active area.
    """
    wanted = area_name.strip().casefold()
    if not wanted:
        return None
    for area in catalog.list_areas(session, active_only=True):
        if area.name.casefold() == wanted:
            return area.id
    raise records.InvalidAreaError(ui_messages.INVALID_AREA_ERROR)


def _build_record_input(session: Session, form: RecordForm) -> records.RecordInput:
    """Turn the raw form into validated domain input, delegating every rule to the domain.

    Raises:
        InvalidAreaError: If the area name does not match an active area.
        ValidationError: If the domain rejects any value.
    """
    area_id = _resolve_area_id(session, form.area)
    return records.RecordInput.model_validate(
        {
            "kind": form.kind,
            "date": form.date or None,
            "duration_min": form.duration_min,
            "person_ids": form.person_ids,
            "area_id": area_id,
            "requester": form.requester,
            "impact": form.impact,
            "description": form.description,
            "issues": [
                {"issue_key": key, "relation": relation}
                for key, relation in zip(form.issue_key, form.issue_relation, strict=False)
                if key.strip()
            ],
        }
    )


def _validation_errors(error: ValidationError) -> list[str]:
    """Translate pydantic errors into distinct Spanish texts, keeping their order."""
    texts = []
    for detail in error.errors():
        field = str(detail["loc"][0]) if detail["loc"] else ISSUES_FIELD
        texts.append(FIELD_ERRORS.get(field, ui_messages.INVALID_FORM_ERROR))
    return list(dict.fromkeys(texts))


@router.post(RECORDS_PATH)
def create_record(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    form: Annotated[RecordForm, Form()],
) -> Response:
    """Save a record and go back to the empty form, or show the errors keeping the values."""
    try:
        data = _build_record_input(session, form)
        records.create_record(session, data, clock)
    except ValidationError as error:
        return _render_form(request, session, form, errors=_validation_errors(error))
    except records.InvalidAreaError:
        return _render_form(request, session, form, errors=[ui_messages.INVALID_AREA_ERROR])
    except records.InvalidPersonError:
        return _render_form(request, session, form, errors=[ui_messages.INACTIVE_PERSON_ERROR])
    return RedirectResponse(SAVED_REDIRECT, status_code=status.HTTP_303_SEE_OTHER)
