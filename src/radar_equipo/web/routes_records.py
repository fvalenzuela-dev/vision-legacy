"""Record screen: quick form to log meetings, emergencies and unofficial tasks."""

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, records
from radar_equipo.domain.records import Clock
from radar_equipo.messages import INVALID_FILTER_MESSAGE
from radar_equipo.models import Area, Person, Record, RecordIssue, RecordPerson
from radar_equipo.web import csv_export, ui_messages
from radar_equipo.web.deps import get_clock, get_session
from radar_equipo.web.routes_settings import TEMPLATES_DIR

NEW_RECORD_PATH = "/records/new"
RECORDS_PATH = "/records"
RECORD_FORM_TEMPLATE = "record_form.html"
RECORDS_LIST_TEMPLATE = "records_list.html"
RECORDS_TABLE_TEMPLATE = "records_table.html"
EXPORT_PATH = f"{RECORDS_PATH}/export.csv"
HTMX_REQUEST_HEADER = "HX-Request"
UPDATED_DONE = "updated"
DELETED_DONE = "deleted"
DONE_NOTICES = {
    UPDATED_DONE: ui_messages.RECORD_UPDATED_NOTICE,
    DELETED_DONE: ui_messages.RECORD_DELETED_NOTICE,
}
LIST_ITEM_SEPARATOR = ", "
CSV_MEDIA_TYPE = "text/csv"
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
FilterQuery = Annotated[str, Query()]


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
    record_id: int | None = None,
) -> HTMLResponse:
    """Render the form with ``form`` values, optionally with errors or a notice.

    Args:
        request: Current request.
        session: Database session.
        form: Values to show in the fields.
        errors: Error texts; the response then has status 422.
        notice: Informative text (success or warning) that is not an error.
        record_id: Id of the record being edited, ``None`` for a new record. When editing,
            people that were deactivated since but are still in the record stay selectable.

    Returns:
        The rendered screen.
    """
    pairs = list(zip(form.issue_key, form.issue_relation, strict=False))
    blank_rows = [("", records.IssueRelation.RELATED.value)] * (records.MAX_ISSUES - len(pairs))
    editing = record_id is not None
    context = {
        "form": form,
        "form_title": ui_messages.RECORD_EDIT_TITLE if editing else ui_messages.RECORD_FORM_TITLE,
        "form_action": f"{RECORDS_PATH}/{record_id}" if editing else RECORDS_PATH,
        "people": [
            person
            for person in catalog.list_people(session)
            if person.active or (editing and str(person.id) in form.person_ids)
        ],
        "areas": catalog.list_areas(session, active_only=True),
        "issue_rows": (pairs + blank_rows)[: records.MAX_ISSUES],
        "errors": errors or [],
        "notice": notice,
        "ui": ui_messages,
    }
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK
    return templates.TemplateResponse(request, RECORD_FORM_TEMPLATE, context, status_code=code)


def _record_to_form(session: Session, record_id: int, form_date: str | None = None) -> RecordForm:
    """Build the form values of a record, to copy it or to edit it.

    Args:
        session: Database session.
        record_id: Id of the record.
        form_date: ISO date to show instead of the record date (a copy is dated today);
            ``None`` keeps the record date.

    Returns:
        The form values.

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
        date=form_date or record.date.isoformat(),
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


def _resolve_area_id(
    session: Session, area_name: str, keep_area_id: int | None = None
) -> int | None:
    """Return the id of the area called ``area_name``, ``None`` if it is blank.

    Args:
        session: Database session.
        area_name: Name typed by the user.
        keep_area_id: Area the edited record already has; it matches even if deactivated.

    Raises:
        InvalidAreaError: If the name does not match an active area (or the kept one).
    """
    wanted = area_name.strip().casefold()
    if not wanted:
        return None
    for area in catalog.list_areas(session):
        if (area.active or area.id == keep_area_id) and area.name.casefold() == wanted:
            return area.id
    raise records.InvalidAreaError(ui_messages.INVALID_AREA_ERROR)


def _build_record_input(
    session: Session, form: RecordForm, keep_area_id: int | None = None
) -> records.RecordInput:
    """Turn the raw form into validated domain input, delegating every rule to the domain.

    Args:
        session: Database session.
        form: Raw form values.
        keep_area_id: Area the edited record already has, accepted even if deactivated.

    Raises:
        InvalidAreaError: If the area name does not match an active area.
        ValidationError: If the domain rejects any value.
    """
    area_id = _resolve_area_id(session, form.area, keep_area_id)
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


def _save_or_render(
    request: Request,
    session: Session,
    form: RecordForm,
    save: Callable[[records.RecordInput], object],
    *,
    record_id: int | None = None,
    keep_area_id: int | None = None,
) -> HTMLResponse | None:
    """Validate the form and save it, or render the form again with the errors.

    Args:
        request: Current request.
        session: Database session.
        form: Raw form values.
        save: Persists the validated input (create or update).
        record_id: Id of the record being edited, ``None`` when creating.
        keep_area_id: Area the edited record already has, accepted even if deactivated.

    Returns:
        The form with errors (status 422), or ``None`` when the record was saved.
    """
    try:
        save(_build_record_input(session, form, keep_area_id))
    except ValidationError as error:
        errors = _validation_errors(error)
    except records.InvalidAreaError:
        errors = [ui_messages.INVALID_AREA_ERROR]
    except records.InvalidPersonError:
        errors = [ui_messages.INACTIVE_PERSON_ERROR]
    else:
        return None
    return _render_form(request, session, form, errors=errors, record_id=record_id)


@router.post(RECORDS_PATH)
def create_record(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    form: Annotated[RecordForm, Form()],
) -> Response:
    """Save a record and go back to the empty form, or show the errors keeping the values."""
    failure = _save_or_render(
        request, session, form, lambda data: records.create_record(session, data, clock)
    )
    return failure or RedirectResponse(SAVED_REDIRECT, status_code=status.HTTP_303_SEE_OTHER)


@contextmanager
def _not_found_as_404() -> Iterator[None]:
    """Turn the domain ``NotFoundError`` into an HTTP 404 response."""
    try:
        yield
    except catalog.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(error)) from error


def _back_to_list(done: str) -> RedirectResponse:
    """Redirect to the list with the flag that shows the "done" notice (POST/redirect/GET)."""
    return RedirectResponse(f"{RECORDS_PATH}?done={done}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/records/{record_id}/edit", response_class=HTMLResponse)
def show_edit_form(request: Request, session: SessionDep, record_id: int) -> HTMLResponse:
    """Show the form preloaded with the record to edit."""
    with _not_found_as_404():
        form = _record_to_form(session, record_id)
    return _render_form(request, session, form, record_id=record_id)


@router.post("/records/{record_id}")
def update_record(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    record_id: int,
    form: Annotated[RecordForm, Form()],
) -> Response:
    """Save the changes of a record, or show the errors keeping the values."""
    with _not_found_as_404():
        current_area_id = records.get_record(session, record_id).area_id
    failure = _save_or_render(
        request,
        session,
        form,
        lambda data: records.update_record(session, record_id, data, clock),
        record_id=record_id,
        keep_area_id=current_area_id,
    )
    return failure or _back_to_list(UPDATED_DONE)


@router.post("/records/{record_id}/delete")
def delete_record(session: SessionDep, clock: ClockDep, record_id: int) -> Response:
    """Soft-delete a record and go back to the list."""
    with _not_found_as_404():
        records.soft_delete_record(session, record_id, clock)
    return _back_to_list(DELETED_DONE)


@dataclass(frozen=True)
class RecordFilters:
    """Validated filters and page of the records list."""

    date_from: dt.date | None = None
    date_to: dt.date | None = None
    kind: records.RecordKind | None = None
    person_id: int | None = None
    area_id: int | None = None
    issue_key: str | None = None
    page: int = records.FIRST_PAGE

    def query_string(self, page: int | None = None) -> str:
        """Encode the active filters (and ``page`` if given) as a URL query string."""
        values = {
            "date_from": self.date_from,
            "date_to": self.date_to,
            "kind": self.kind,
            "person_id": self.person_id,
            "area_id": self.area_id,
            "issue_key": self.issue_key,
            "page": page,
        }
        return urlencode({key: str(value) for key, value in values.items() if value is not None})


def _optional_int(raw: str) -> int | None:
    """Return the number in ``raw``, ``None`` if blank.

    Raises:
        ValueError: If the text is not a plain non-negative number.
    """
    text = raw.strip()
    if not text:
        return None
    if not text.isdecimal():
        raise ValueError(INVALID_FILTER_MESSAGE)
    return int(text)


def _page_number(raw: str) -> int:
    """Return the page in ``raw`` (the first one if blank).

    Raises:
        ValueError: If the text is not a number or the page is lower than 1.
    """
    page = _optional_int(raw)
    if page is None:
        return records.FIRST_PAGE
    if page < records.FIRST_PAGE:
        raise ValueError(INVALID_FILTER_MESSAGE)
    return page


def _optional_date(raw: str) -> dt.date | None:
    """Return the ISO date in ``raw``, ``None`` if blank (``ValueError`` if invalid)."""
    text = raw.strip()
    return dt.date.fromisoformat(text) if text else None


def get_filters(
    date_from: FilterQuery = "",
    date_to: FilterQuery = "",
    kind: FilterQuery = "",
    person_id: FilterQuery = "",
    area_id: FilterQuery = "",
    issue_key: FilterQuery = "",
    page: FilterQuery = "",
) -> RecordFilters:
    """Parse the query of the list and the export; blank values mean "no filter".

    Raises:
        HTTPException: With status 400 if any value is invalid or the page is below 1.
    """
    try:
        return RecordFilters(
            date_from=_optional_date(date_from),
            date_to=_optional_date(date_to),
            kind=records.RecordKind(kind) if kind.strip() else None,
            person_id=_optional_int(person_id),
            area_id=_optional_int(area_id),
            issue_key=issue_key.strip() or None,
            page=_page_number(page),
        )
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=INVALID_FILTER_MESSAGE) from error


FiltersDep = Annotated[RecordFilters, Depends(get_filters)]


@dataclass(frozen=True)
class RecordRow:
    """A record ready to show in the table or to write in the CSV."""

    record_id: int
    date: dt.date
    kind: str
    duration_min: int
    people: list[str]
    area: str
    requester: str
    impact: str
    description: str
    issues: list[str]

    def csv_cells(self) -> list[csv_export.Cell]:
        """Return the cells of the CSV row, in the order of ``ui_messages.CSV_HEADERS``."""
        return [
            self.date.isoformat(),
            ui_messages.KIND_LABELS[self.kind],
            self.duration_min,
            LIST_ITEM_SEPARATOR.join(self.people),
            self.area,
            self.requester,
            self.impact,
            self.description,
            LIST_ITEM_SEPARATOR.join(self.issues),
        ]


def _build_rows(session: Session, items: Sequence[Record]) -> list[RecordRow]:
    """Add people, area and issue texts to the records, using one query per relation."""
    ids = [item.id for item in items]
    people: defaultdict[int, list[str]] = defaultdict(list)
    people_query = (
        select(RecordPerson.record_id, Person.name)
        .join(Person, Person.id == RecordPerson.person_id)
        .where(RecordPerson.record_id.in_(ids))
        .order_by(Person.name)
    )
    for record_id, name in session.execute(people_query):
        people[record_id].append(name)
    issues: defaultdict[int, list[str]] = defaultdict(list)
    issues_query = (
        select(RecordIssue.record_id, RecordIssue.issue_key)
        .where(RecordIssue.record_id.in_(ids))
        .order_by(RecordIssue.issue_key)
    )
    for record_id, issue_key in session.execute(issues_query):
        issues[record_id].append(issue_key)
    area_names = {area_id: name for area_id, name in session.execute(select(Area.id, Area.name))}
    return [
        RecordRow(
            record_id=item.id,
            date=item.date,
            kind=item.kind,
            duration_min=item.duration_min,
            people=people[item.id],
            area=area_names.get(item.area_id, "") if item.area_id is not None else "",
            requester=item.requester or "",
            impact=item.impact or "",
            description=item.description,
            issues=issues[item.id],
        )
        for item in items
    ]


def _list_page(session: Session, filters: RecordFilters, page: int) -> list[Record]:
    """Read one page of the records that match ``filters``."""
    return records.list_records(
        session,
        date_from=filters.date_from,
        date_to=filters.date_to,
        kind=filters.kind,
        person_id=filters.person_id,
        area_id=filters.area_id,
        issue_key=filters.issue_key,
        page=page,
    )


def _all_matching(session: Session, filters: RecordFilters) -> list[Record]:
    """Read every record that matches ``filters``, page after page."""
    found: list[Record] = []
    page = records.FIRST_PAGE
    while len(batch := _list_page(session, filters, page)) == records.PAGE_SIZE:
        found.extend(batch)
        page += 1
    return found + batch


@router.get(RECORDS_PATH, response_class=HTMLResponse)
def show_records(
    request: Request, session: SessionDep, filters: FiltersDep, done: str | None = None
) -> HTMLResponse:
    """Show the filtered, paginated list; HTMX requests get only the table."""
    items = _list_page(session, filters, filters.page)
    previous_page = filters.page - 1
    context = {
        "rows": _build_rows(session, items),
        "filters": filters,
        "people": catalog.list_people(session),
        "areas": catalog.list_areas(session),
        "kinds": ui_messages.KIND_LABELS,
        "notice": DONE_NOTICES.get(done or ""),
        "previous_query": filters.query_string(previous_page) if previous_page else None,
        "next_query": (
            filters.query_string(filters.page + 1) if len(items) == records.PAGE_SIZE else None
        ),
        "export_query": filters.query_string(),
        "records_path": RECORDS_PATH,
        "export_path": EXPORT_PATH,
        "ui": ui_messages,
    }
    is_htmx = HTMX_REQUEST_HEADER in request.headers
    template = RECORDS_TABLE_TEMPLATE if is_htmx else RECORDS_LIST_TEMPLATE
    return templates.TemplateResponse(request, template, context)


@router.get(EXPORT_PATH)
def export_records(session: SessionDep, filters: FiltersDep) -> Response:
    """Download every record that matches the filters as a CSV file."""
    rows = _build_rows(session, _all_matching(session, filters))
    content = csv_export.to_csv(ui_messages.CSV_HEADERS, [row.csv_cells() for row in rows])
    filename = ui_messages.CSV_FILENAME.format(
        date_from=filters.date_from or ui_messages.CSV_OPEN_START,
        date_to=filters.date_to or ui_messages.CSV_OPEN_END,
    )
    return Response(
        content,
        media_type=CSV_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
