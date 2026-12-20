"""Jira incidents screen: tickets per team member, unassigned and outside the catalog."""

import datetime as dt
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse

from radar_equipo.config import ISSUE_KEY_PATTERN, Settings
from radar_equipo.domain.records import Clock, santiago_today
from radar_equipo.jira.client import JiraComment
from radar_equipo.jira.comment_text import (
    MAX_COMMENT_LENGTH,
    CommentProblem,
    InvalidCommentError,
    clean_comment_text,
)
from radar_equipo.jira.connection import (
    action_error_text,
    comment_error_text,
    error_text,
    priority_error_text,
)
from radar_equipo.jira.incidents import (
    IncidentErrorKind,
    IncidentLink,
    IncidentService,
    IncidentsStatus,
    IncidentsView,
    IncidentTab,
    IncidentTabKind,
    IncidentTicket,
    LinkState,
    PriorityErrorKind,
    TicketActionErrorKind,
    TicketActionOutcome,
    browse_url,
    find_in_view,
    incident_tabs,
    local_time_text,
    ticket_accepts,
)
from radar_equipo.jira.jql import IssueFilters
from radar_equipo.jira.ticket_actions import TicketAction, require_observation
from radar_equipo.jira.ticket_comments import (
    REPORTER_MENTION_VALUE,
    CommentErrorKind,
    CommentOutcome,
    CommentsErrorKind,
    InvalidMentionError,
    TicketComments,
)
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import (
    HTMX_REQUEST_HEADER,
    ClockDep,
    get_incident_service,
    get_settings,
)
from radar_equipo.web.incident_sort import SORT_FIELD, IncidentSort, SortColumn
from radar_equipo.web.issue_filters import (
    JiraRequestError,
    RawFilters,
    error_status_code,
    filter_context,
    parse_issue_filters,
    query_params,
    raw_form_filters,
    raw_query_filters,
)
from radar_equipo.web.names import short_person_labels, short_person_name
from radar_equipo.web.routes_settings import templates

INCIDENTS_PATH = "/incidents"
PRIORITY_PATH = "/incidents/{issue_key}/priority"
FINISH_PATH = "/incidents/{issue_key}/finish"
DISMISS_PATH = "/incidents/{issue_key}/dismiss"
COMMENTS_PATH = "/incidents/{issue_key}/comments"
ACTION_PATHS = {TicketAction.FINISH: FINISH_PATH, TicketAction.DISMISS: DISMISS_PATH}
INCIDENTS_TEMPLATE = "incidents.html"
MISSING_VALUE = ""
TABS_NAME = "incidents-tab"
INCIDENTS_REFRESH_SECONDS = 60
FIXED_TAB_NAMES = {
    IncidentTabKind.UNASSIGNED: ui_messages.UNASSIGNED_HEADING,
    IncidentTabKind.OUTSIDE: ui_messages.OTHERS_TAB_LABEL,
}
NOT_FOUND_PRIORITY_KINDS = (PriorityErrorKind.NOT_CONFIGURED, PriorityErrorKind.NOT_IN_VIEW)
CONFLICT_ACTION_KINDS = {
    TicketActionErrorKind.NOT_IN_VIEW: status.HTTP_404_NOT_FOUND,
    TicketActionErrorKind.NOT_ALLOWED: status.HTTP_409_CONFLICT,
}
OBSERVATION_PROBLEM_TEXTS = {
    CommentProblem.EMPTY: ui_messages.INVALID_OBSERVATION_EMPTY_TEXT,
    CommentProblem.TOO_LONG: ui_messages.INVALID_OBSERVATION_TOO_LONG_TEXT,
    CommentProblem.CONTROL_CHARACTER: ui_messages.INVALID_OBSERVATION_CONTROL_TEXT,
}
COMMENT_PROBLEM_TEXTS = {
    CommentProblem.EMPTY: ui_messages.COMMENT_EMPTY_TEXT,
    CommentProblem.TOO_LONG: ui_messages.COMMENT_TOO_LONG_TEXT,
    CommentProblem.CONTROL_CHARACTER: ui_messages.COMMENT_CONTROL_TEXT,
}
ACTION_DONE_TEXTS = {
    TicketAction.FINISH: ui_messages.TICKET_FINISHED_TEXT,
    TicketAction.DISMISS: ui_messages.TICKET_DISMISSED_TEXT,
}
DIALOG_HEADING_ID = "incident-dialog-heading"
CANCEL_FORM_ID = "incident-dialog-cancel"


@dataclass(frozen=True)
class DialogSpec:
    """Texts and button variant of the confirmation dialog of one action."""

    title: str
    confirm_text: str
    confirm_variant: str
    observation_label: str
    observation_required: bool


DIALOG_SPECS = {
    TicketAction.FINISH: DialogSpec(
        ui_messages.FINISH_DIALOG_TITLE,
        ui_messages.CONFIRM_FINISH_BUTTON,
        "primary",
        ui_messages.OBSERVATION_OPTIONAL_LABEL,
        False,
    ),
    TicketAction.DISMISS: DialogSpec(
        ui_messages.DISMISS_DIALOG_TITLE,
        ui_messages.CONFIRM_DISMISS_BUTTON,
        "danger",
        ui_messages.OBSERVATION_REQUIRED_LABEL,
        True,
    ),
}
LINK_BADGE_CLASSES = {
    LinkState.DONE: "c-badge--success",
    LinkState.REJECTED: "c-badge--danger",
    LinkState.OTHER: "c-badge--info",
}
LINK_STATE_TEXTS = {
    LinkState.DONE: ui_messages.LINK_DONE_TEXT,
    LinkState.REJECTED: ui_messages.LINK_REJECTED_TEXT,
    LinkState.OTHER: ui_messages.LINK_OTHER_TEXT,
}

router = APIRouter()
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
QueryFilters = Annotated[RawFilters, Depends(raw_query_filters)]
FormFilters = Annotated[RawFilters, Depends(raw_form_filters)]


class PriorityState(StrEnum):
    """Desired state of the priority label sent by the grid: explicit, never a toggle."""

    ON = "on"
    OFF = "off"


@dataclass(frozen=True)
class ActionDialog:
    """What the page draws inside ``div#incident-dialog``.

    With a ``ticket`` it is the confirmation form of ``action``; with an ``error`` (a Spanish
    text) it is only that danger alert and a button to close the dialog.
    """

    action: TicketAction
    ticket: IncidentTicket | None = None
    error: str | None = None


@dataclass(frozen=True)
class CommentView:
    """One comment of the dialog, ready to draw: author, Santiago time and plain text."""

    author: str
    when: str
    text: str


@dataclass(frozen=True)
class CommentForm:
    """The comment form of the dialog: who can be mentioned and what it already holds.

    ``mention_choices`` are ``(value, short label)`` pairs: a person id, or the closed ``reporter``
    marker for the reporter of the ticket; the browser never sees an account id.
    ``text`` and ``selected`` keep what the user wrote when a save failed.
    """

    issue_key: str
    mention_choices: tuple[tuple[int | str, str], ...]
    text: str = ""
    selected: tuple[str, ...] = ()


@dataclass(frozen=True)
class CommentsDialog:
    """What the page draws inside ``div#incident-dialog`` for the comments of a ticket.

    ``comments`` are the newest ones and ``total`` how many the ticket has; ``has_more`` says
    the list is partial (``more_text`` says how many are shown) and ``jira_url`` is the ticket
    on the Jira site. With an ``error`` (a Spanish text) the dialog shows that danger alert and
    no list, after the ticket when it is known. ``notice`` and ``caution`` are a success and a
    warning text drawn above the list. Without a ``form`` the dialog only has the way to close it.
    """

    ticket: IncidentTicket | None = None
    comments: tuple[CommentView, ...] = ()
    has_more: bool = False
    more_text: str = ""
    jira_url: str = ""
    error: str | None = None
    form: CommentForm | None = None
    notice: str | None = None
    caution: str | None = None


def format_ticket_date(raw: str | None) -> str:
    """Write a Jira timestamp in Santiago time, or the raw text if it has another format."""
    if raw is None:
        return MISSING_VALUE
    try:
        moment = dt.datetime.strptime(raw, ui_messages.JIRA_DATE_FORMAT)
    except ValueError:
        return raw
    utc_moment = moment.astimezone(dt.UTC).replace(tzinfo=None)
    return local_time_text(utc_moment, ui_messages.TICKET_DATE_FORMAT)


def tab_label(tab: IncidentTab) -> str:
    """Write the label of a tab: its name and its ticket count, in Spanish.

    Persons use their short name; the unassigned and outside tabs use fixed texts.
    """
    name = FIXED_TAB_NAMES.get(tab.kind) or short_person_name(tab.name)
    return ui_messages.TAB_LABEL_TEXT.format(name=name, count=tab.count)


def selected_tab_key(items: Sequence[tuple[str, str, Any]], raw_tab: str) -> str | None:
    """Pick the tab to mark among the ones of a response.

    The raw value is only compared with keys the server generated, so it never reaches the page.

    Args:
        items: Tab triples ``(key, label, payload)`` of the response.
        raw_tab: Value of the tab parameter; may be anything.

    Returns:
        ``raw_tab`` if it is one of the keys, otherwise the first key, or ``None`` without tabs.
    """
    keys = [key for key, _label, _payload in items]
    if raw_tab in keys:
        return raw_tab
    return keys[0] if keys else None


def link_badge_class(link: IncidentLink) -> str:
    """Return the badge color class of a linked issue: green done, red rejected, blue otherwise."""
    return LINK_BADGE_CLASSES[link.state]


def link_status_text(link: IncidentLink) -> str:
    """Write the status of a linked issue: its Jira name, or the text of its state if blank."""
    if link.status.strip():
        return link.status
    return LINK_STATE_TEXTS[link.state]


def link_aria_label(link: IncidentLink) -> str:
    """Write the accessible name of a linked issue badge: its key and its status."""
    return ui_messages.LINKED_ISSUE_LABEL.format(key=link.issue_key, status=link_status_text(link))


def issues_page_context(
    view: IncidentsView | None,
    filters: IssueFilters | RawFilters,
    error: str | None = None,
) -> dict[str, Any]:
    """Build the template context shared by the Jira issue screens.

    Args:
        view: The view to draw, or ``None`` when the request was not valid.
        filters: The valid filter, or the raw fields as received when they did not validate.
        error: Error text to show when there is no view.

    Returns:
        The common context keys; each screen adds its own.
    """
    problem = error
    if view is not None and view.status is IncidentsStatus.ERROR:
        problem = error_text(view.error_kind, view.error_message) if view.error_kind else None
    tabs = incident_tabs(view) if view is not None else []
    return {
        "view": view,
        "error": problem,
        **filter_context(filters),
        "has_data": view is not None and view.status is IncidentsStatus.OK,
        "tab_items": [(tab.key, tab_label(tab), tab) for tab in tabs],
        "outside_kind": IncidentTabKind.OUTSIDE,
        "format_date": format_ticket_date,
        "not_configured": view is not None and view.status is IncidentsStatus.NOT_CONFIGURED,
        "not_configured_text": ui_messages.JIRA_NOT_CONFIGURED_TEXT,
        "ui": ui_messages,
    }


def issues_status_code(view: IncidentsView | None) -> int:
    """Return the HTTP status of a Jira issue screen: 400 without a view, otherwise 200."""
    return status.HTTP_400_BAD_REQUEST if view is None else status.HTTP_200_OK


def priority_path(issue_key: str) -> str:
    """Return the path of the route that marks or unmarks a ticket."""
    return PRIORITY_PATH.format(issue_key=issue_key)


def _priority_enabled(settings: Settings) -> bool:
    """Whether the grid can mark tickets: Jira and the priority label are configured."""
    return settings.jira_configured and settings.jira_priority_label is not None


def _sort_header(
    filters: IssueFilters,
    sort: IncidentSort,
    tab: str,
    title: str,
    column: SortColumn,
    th_class: str | None = None,
) -> tuple[str, dict[str, str | None]]:
    """Build a header link that keeps the current filters and selects its own tab."""
    next_value = sort.next_value(column)
    params = {**query_params(filters), TABS_NAME: tab, SORT_FIELD: next_value}
    url = f"{INCIDENTS_PATH}?{urlencode(params)}"
    label = (
        ui_messages.SORT_DESCENDING_LABEL
        if next_value.startswith("-")
        else ui_messages.SORT_ASCENDING_LABEL
    )
    return title, {
        "href": url,
        "hx-get": url,
        "hx-target": "#incident-results",
        "hx-select": "#incident-results",
        "hx-swap": "outerHTML",
        "hx-push-url": "true",
        "hx-sync": "closest .c-card-stack:replace",
        "aria-label": label.format(column=title),
        "aria-sort": sort.aria_sort(column),
        "th-class": th_class,
    }


def _render(
    request: Request,
    *,
    view: IncidentsView | None,
    filters: IssueFilters | RawFilters,
    raw_tab: str,
    priority_enabled: bool,
    error: str | None = None,
    notice: str | None = None,
    caution: str | None = None,
    dialog: ActionDialog | None = None,
    comments: CommentsDialog | None = None,
    status_code: int | None = None,
) -> HTMLResponse:
    """Render the screen with a view or with an error message.

    ``notice`` and ``caution`` are a success and a warning text drawn above the results;
    ``dialog`` is the open confirmation dialog and ``comments`` the open comments dialog, if
    any; ``status_code`` replaces the default one (400 without a view, otherwise 200).
    """
    page_context = issues_page_context(view, filters, error)
    sort = IncidentSort.parse(
        request.query_params.get(SORT_FIELD, ""), priority_enabled=priority_enabled
    )
    context = {
        "sort": sort,
        "sort_field": SORT_FIELD,
        "sort_column": SortColumn,
        "sort_header": partial(_sort_header, filters, sort)
        if isinstance(filters, IssueFilters)
        else None,
        **page_context,
        "selected_tab": selected_tab_key(page_context["tab_items"], raw_tab),
        "tabs_name": TABS_NAME,
        "priority_enabled": priority_enabled,
        "priority_path": priority_path,
        "notice": notice,
        "caution": caution,
        "dialog": dialog,
        "comments": comments,
        "comments_href": comments_href,
        "comments_path": comments_path,
        "dialog_specs": DIALOG_SPECS,
        "dialog_heading_id": DIALOG_HEADING_ID,
        "cancel_form_id": CANCEL_FORM_ID,
        "max_comment_length": MAX_COMMENT_LENGTH,
        "actions_enabled": page_context["has_data"],
        "action_href": action_href,
        "finish_action": TicketAction.FINISH,
        "dismiss_action": TicketAction.DISMISS,
        "action_path": action_path,
        "refresh_seconds": INCIDENTS_REFRESH_SECONDS,
        "incidents_path": INCIDENTS_PATH,
        "link_badge_class": link_badge_class,
        "link_status_text": link_status_text,
        "link_aria_label": link_aria_label,
    }
    code = issues_status_code(view) if status_code is None else status_code
    return templates.TemplateResponse(request, INCIDENTS_TEMPLATE, context, status_code=code)


@router.get(INCIDENTS_PATH, response_class=HTMLResponse)
def show_incidents(
    request: Request,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: QueryFilters,
    tab: Annotated[str, Query(alias=TABS_NAME)] = "",
) -> HTMLResponse:
    """Show the open Jira incidents, plus the ones resolved in the dates if closed are included.

    Blank dates mean the current week. Dates that are not valid give status 400 (or 200 with the
    danger alert for HTMX, which does not swap 4xx) and Jira is not asked. The tab parameter only
    marks a tab of the response; an unknown one marks the first.
    """
    priority_enabled = _priority_enabled(settings)
    try:
        filters = parse_issue_filters(
            raw.date_from, raw.date_to, raw.include_closed, santiago_today(clock)
        )
    except JiraRequestError as error:
        return _render(
            request,
            view=None,
            filters=raw,
            raw_tab=tab,
            priority_enabled=priority_enabled,
            error=str(error),
            status_code=error_status_code(request),
        )
    view = _filtered_view(service, filters)
    return _render(
        request, view=view, filters=filters, raw_tab=tab, priority_enabled=priority_enabled
    )


def _filtered_view(service: IncidentService, filters: IssueFilters) -> IncidentsView:
    """Return the incidents view of a filter with the dismissed tickets left out."""
    return service.get_incidents(
        filters.jira_filter, filters.date_from, filters.date_to, hide_dismissed=True
    )


def _validated_key(issue_key: str) -> str:
    """Return the ticket key if it matches ``ISSUE_KEY_PATTERN``.

    Raises:
        HTTPException: With status 400 and a Spanish text if it does not.
    """
    if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=ui_messages.INVALID_ISSUE_KEY_TEXT)
    return issue_key


def _validated_filters(raw: RawFilters, clock: Clock) -> IssueFilters:
    """Read the filter of a change.

    Raises:
        HTTPException: With status 400 and a Spanish text if it is not valid.
    """
    try:
        return parse_issue_filters(
            raw.date_from, raw.date_to, raw.include_closed, santiago_today(clock)
        )
    except JiraRequestError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


def _validated_priority_request(
    issue_key: str, prioritized: str, raw: RawFilters, clock: Clock
) -> tuple[PriorityState, IssueFilters]:
    """Validate the key, the desired state and the filters of a priority change.

    Raises:
        HTTPException: With status 400 and a Spanish text if any value is not allowed.
    """
    _validated_key(issue_key)
    try:
        state = PriorityState(prioritized)
    except ValueError as error:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=ui_messages.INVALID_PRIORITY_STATE_TEXT
        ) from error
    return state, _validated_filters(raw, clock)


def _cleaned_text(
    clean: Callable[[str], str], raw: str, texts: Mapping[CommentProblem, str]
) -> str:
    """Clean a text typed in a dialog with ``clean``, turning its failure into a 400.

    Raises:
        HTTPException: With status 400 and the Spanish text of the problem found in ``texts``.
    """
    try:
        return clean(raw)
    except InvalidCommentError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=texts[error.reason]) from error


def _validated_observation(action: TicketAction, raw_observation: str) -> str:
    """Clean the observation of an action and check that the action accepts it.

    Raises:
        HTTPException: With status 400 and a Spanish text if it is empty (dismiss only), too
            long or has control characters.
    """
    return _cleaned_text(
        lambda raw: require_observation(action, clean_comment_text(raw)),
        raw_observation,
        OBSERVATION_PROBLEM_TEXTS,
    )


def _required_comment_text(raw: str) -> str:
    """Clean a comment and require some text in it.

    Raises:
        InvalidCommentError: If it is empty, too long or has control characters.
    """
    cleaned = clean_comment_text(raw)
    if not cleaned:
        raise InvalidCommentError(CommentProblem.EMPTY)
    return cleaned


def _redirect_to_screen(
    request: Request,
    view: IncidentsView,
    filters: IssueFilters,
    raw_tab: str,
    path: str = INCIDENTS_PATH,
) -> RedirectResponse:
    """Redirect to ``path`` with the filters, sort and tab (if it exists in the view)."""
    params = query_params(filters)
    if raw_tab in [item.key for item in incident_tabs(view)]:
        params[TABS_NAME] = raw_tab
    sort = IncidentSort.parse(request.query_params.get(SORT_FIELD, ""))
    url = sort.with_sort(f"{path}?{urlencode(params)}")
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


def _success_response(
    request: Request,
    view: IncidentsView,
    *,
    filters: IssueFilters,
    notice: str,
    cache_updated: bool,
    raw_tab: str,
    priority_enabled: bool,
) -> Response:
    """Answer a change Jira accepted: a 303 to the screen, or the page with the success alert.

    HTMX always gets the page. Without HTMX the redirect is used unless the local cache could not
    be updated, in which case the page is drawn with a warning next to the success.
    """
    if cache_updated and HTMX_REQUEST_HEADER not in request.headers:
        return _redirect_to_screen(request, view, filters, raw_tab)
    caution = None if cache_updated else ui_messages.JIRA_CACHE_STALE_TEXT
    return _render(
        request,
        view=view,
        filters=filters,
        raw_tab=raw_tab,
        priority_enabled=priority_enabled,
        notice=notice,
        caution=caution,
    )


@router.post(PRIORITY_PATH, response_class=HTMLResponse)
def set_ticket_priority(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: FormFilters,
    prioritized: Annotated[str, Form()] = "",
    tab: Annotated[str, Form(alias=TABS_NAME)] = "",
) -> Response:
    """Mark or unmark a ticket of the incidents view as prioritized in Jira.

    The route does not exist without Jira and ``JIRA_PRIORITY_LABEL`` (404). The key, the desired
    state and the filter are validated first (400), and the ticket must be in the view of the
    filter (404). A Jira failure gives the page with a danger alert. A success answers the page
    with a success alert for HTMX and a 303 to the screen otherwise; if the local cache could not
    be updated the page is always drawn, with a warning next to the success.
    """
    if not _priority_enabled(settings):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=ui_messages.PRIORITY_NOT_AVAILABLE_TEXT
        )
    state, filters = _validated_priority_request(issue_key, prioritized, raw, clock)
    outcome = service.set_priority(issue_key, state is PriorityState.ON, filters)
    if outcome.error_kind in NOT_FOUND_PRIORITY_KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=priority_error_text(outcome))
    page: dict[str, Any] = {"filters": filters, "raw_tab": tab, "priority_enabled": True}
    if outcome.error_kind is PriorityErrorKind.VIEW_ERROR:
        return _render(
            request,
            view=None,
            error=priority_error_text(outcome),
            status_code=status.HTTP_200_OK,
            **page,
        )
    view = _filtered_view(service, filters)
    if not outcome.ok:
        return _render(request, view=view, error=priority_error_text(outcome), **page)
    return _success_response(
        request,
        view,
        notice=ui_messages.PRIORITY_SAVED_TEXT,
        cache_updated=outcome.cache_updated,
        **page,
    )


def action_path(issue_key: str, action: TicketAction) -> str:
    """Return the path of the route that finishes or dismisses a ticket."""
    return ACTION_PATHS[action].format(issue_key=issue_key)


def action_href(issue_key: str, action: TicketAction, filters: IssueFilters) -> str:
    """Return the URL that opens the confirmation dialog of an action, keeping the filters."""
    return f"{action_path(issue_key, action)}?{urlencode(query_params(filters))}"


def comments_path(issue_key: str) -> str:
    """Return the path of the route that shows and adds the comments of a ticket."""
    return COMMENTS_PATH.format(issue_key=issue_key)


def comments_href(issue_key: str, filters: IssueFilters) -> str:
    """Return the URL that opens the comments dialog of a ticket, keeping the filters."""
    return f"{comments_path(issue_key)}?{urlencode(query_params(filters))}"


def _actions_enabled(settings: Settings) -> bool:
    """Whether the grid can finish and dismiss tickets: Jira is configured."""
    return settings.jira_configured


def _checked_dialog_request(
    settings: Settings,
    issue_key: str,
    *,
    raw: RawFilters,
    clock: Clock,
    raw_tab: str,
    unavailable_text: str = ui_messages.ACTION_NOT_AVAILABLE_TEXT,
) -> tuple[IssueFilters, dict[str, Any]]:
    """Apply the checks every dialog route (``GET`` and ``POST``) shares.

    Also builds the page arguments of ``_render``.

    Args:
        settings: Application settings.
        issue_key: Key of the ticket as received.
        raw: Filter fields as received.
        clock: Clock that tells the Santiago day for blank dates.
        raw_tab: Tab parameter as received.
        unavailable_text: Text of the 404 given when Jira is not configured.

    Raises:
        HTTPException: 404 without Jira, 400 for an invalid key or invalid filters.
    """
    if not _actions_enabled(settings):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=unavailable_text)
    _validated_key(issue_key)
    filters = _validated_filters(raw, clock)
    page: dict[str, Any] = {
        "filters": filters,
        "raw_tab": raw_tab,
        "priority_enabled": _priority_enabled(settings),
    }
    return filters, page


def _close_ticket_response(
    request: Request,
    issue_key: str,
    action: TicketAction,
    service: IncidentService,
    settings: Settings,
    *,
    observation: str,
    raw: RawFilters,
    clock: Clock,
    raw_tab: str,
) -> Response:
    """Finish or dismiss a ticket and answer with the page, a redirect or an HTTP error.

    The route does not exist without Jira (404). The key, the filter and the observation are
    validated first (400). A ticket that left the view (404) or no longer accepts the action
    (409) gives those codes without HTMX and, with HTMX, the page with a danger alert, because
    htmx does not swap 4xx answers. Any other failure gives the page with a danger alert that
    says which step failed and whether Jira was written. A success answers the page with a
    success alert for HTMX and a 303 otherwise; if the local cache could not be updated the page
    is always drawn, with a warning.
    """
    filters, page = _checked_dialog_request(
        settings, issue_key, raw=raw, clock=clock, raw_tab=raw_tab
    )
    cleaned = _validated_observation(action, observation)
    outcome = service.close_ticket(issue_key, action, cleaned, filters)
    is_htmx = HTMX_REQUEST_HEADER in request.headers
    kind = outcome.error_kind
    if kind is TicketActionErrorKind.NOT_CONFIGURED or (
        kind in CONFLICT_ACTION_KINDS and not is_htmx
    ):
        code = CONFLICT_ACTION_KINDS.get(kind, status.HTTP_404_NOT_FOUND)
        raise HTTPException(code, detail=action_error_text(outcome, action))
    if kind is TicketActionErrorKind.VIEW_ERROR:
        return _render(
            request,
            view=None,
            error=action_error_text(outcome, action),
            status_code=status.HTTP_200_OK,
            **page,
        )
    view = _filtered_view(service, filters)
    if not outcome.ok:
        return _render(request, view=view, error=action_error_text(outcome, action), **page)
    return _success_response(
        request,
        view,
        notice=ACTION_DONE_TEXTS[action].format(key=issue_key),
        cache_updated=outcome.cache_updated,
        **page,
    )


def _dialog_response(
    request: Request,
    issue_key: str,
    action: TicketAction,
    service: IncidentService,
    settings: Settings,
    *,
    raw: RawFilters,
    clock: Clock,
    raw_tab: str,
) -> Response:
    """Answer the page with the confirmation dialog of an action open, without writing to Jira.

    It applies the checks of the ``POST``: no Jira is a 404, an invalid key or filter a 400, a
    view that cannot be loaded the page with its error and no dialog. A ticket that left the view
    (404) or no longer accepts the action (409) gives those codes without HTMX and, with HTMX,
    the page with a danger alert inside the dialog, because htmx does not swap 4xx answers.
    """
    filters, page = _checked_dialog_request(
        settings, issue_key, raw=raw, clock=clock, raw_tab=raw_tab
    )
    view = _filtered_view(service, filters)
    if view.status is IncidentsStatus.ERROR:
        return _render(request, view=view, **page)
    ticket = find_in_view(view, issue_key)
    kind = None
    if ticket is None:
        kind = TicketActionErrorKind.NOT_IN_VIEW
    elif not ticket_accepts(ticket, action):
        kind = TicketActionErrorKind.NOT_ALLOWED
    if kind is None:
        return _render(request, view=view, dialog=ActionDialog(action, ticket), **page)
    text = action_error_text(TicketActionOutcome(error_kind=kind), action)
    if HTMX_REQUEST_HEADER not in request.headers:
        raise HTTPException(CONFLICT_ACTION_KINDS[kind], detail=text)
    return _render(request, view=view, dialog=ActionDialog(action, error=text), **page)


@router.get(FINISH_PATH, response_class=HTMLResponse)
def open_finish_dialog(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: QueryFilters,
    tab: Annotated[str, Query(alias=TABS_NAME)] = "",
) -> Response:
    """Show the incidents page with the dialog that confirms finishing a ticket."""
    return _dialog_response(
        request,
        issue_key,
        TicketAction.FINISH,
        service,
        settings,
        raw=raw,
        clock=clock,
        raw_tab=tab,
    )


@router.get(DISMISS_PATH, response_class=HTMLResponse)
def open_dismiss_dialog(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: QueryFilters,
    tab: Annotated[str, Query(alias=TABS_NAME)] = "",
) -> Response:
    """Show the incidents page with the dialog that confirms dismissing a ticket."""
    return _dialog_response(
        request,
        issue_key,
        TicketAction.DISMISS,
        service,
        settings,
        raw=raw,
        clock=clock,
        raw_tab=tab,
    )


def _comment_view(comment: JiraComment) -> CommentView:
    """Prepare a Jira comment for the dialog."""
    return CommentView(
        author=comment.author_name or ui_messages.COMMENT_UNKNOWN_AUTHOR_TEXT,
        when=format_ticket_date(comment.created),
        text=comment.text,
    )


def _mention_choices(
    service: IncidentService, ticket: IncidentTicket | None
) -> tuple[tuple[int | str, str], ...]:
    """Return what the form offers to mention as ``(value, short label)`` pairs.

    The people come first (value: person id); the reporter of ``ticket``, when it is offered, comes
    last with the closed ``reporter`` marker as value and never its account id.
    """
    choices = service.comment_mention_options(ticket)
    labels = short_person_labels([option.name for option in choices.people])
    pairs: list[tuple[int | str, str]] = [
        (option.person_id, label) for option, label in zip(choices.people, labels, strict=True)
    ]
    if choices.reporter is not None:
        label = ui_messages.REPORTER_MENTION_LABEL.format(
            name=short_person_name(choices.reporter.name)
        )
        pairs.append((REPORTER_MENTION_VALUE, label))
    return tuple(pairs)


def _comments_dialog(
    result: TicketComments,
    settings: Settings,
    form: CommentForm | None,
    *,
    notice: str | None = None,
    caution: str | None = None,
) -> CommentsDialog:
    """Build what the dialog draws for a read that found the ticket: its comments or its error."""
    ticket = result.ticket
    extras: dict[str, Any] = {"form": form, "notice": notice, "caution": caution}
    if result.error_kind is CommentsErrorKind.READ_ERROR:
        kind = result.read_error_kind or IncidentErrorKind.UNAVAILABLE
        return CommentsDialog(ticket=ticket, error=error_text(kind, result.error_message), **extras)
    return CommentsDialog(
        ticket=ticket,
        comments=tuple(_comment_view(comment) for comment in result.comments),
        has_more=result.has_more,
        more_text=ui_messages.COMMENTS_MORE_TEXT.format(
            shown=len(result.comments), total=result.total
        ),
        jira_url=browse_url(settings.jira_base_url or "", ticket.issue_key) if ticket else "",
        **extras,
    )


def _comment_not_in_view_response(
    request: Request, service: IncidentService, filters: IssueFilters, page: dict[str, Any]
) -> Response:
    """Answer a comments request for a ticket that is not in the view.

    Without HTMX it is a 404; with HTMX (which does not swap 4xx answers) the page with a danger
    alert inside a dialog that has no form.
    """
    text = ui_messages.ACTION_TICKET_NOT_IN_VIEW_TEXT
    if HTMX_REQUEST_HEADER not in request.headers:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=text)
    view = _filtered_view(service, filters)
    return _render(request, view=view, comments=CommentsDialog(error=text), **page)


def _comments_response(
    request: Request,
    service: IncidentService,
    settings: Settings,
    result: TicketComments,
    filters: IssueFilters,
    page: dict[str, Any],
    *,
    notice: str | None = None,
    caution: str | None = None,
) -> Response:
    """Answer the page with the comments dialog of a ticket open, from the result of a read.

    No Jira is a 404, a view that cannot be loaded the page with its error and no dialog, a ticket
    that left the view the answer of ``_comment_not_in_view_response``. A failed read of the
    comments gives the dialog with a danger alert and no list.
    """
    kind = result.error_kind
    if kind is CommentsErrorKind.NOT_CONFIGURED:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=ui_messages.COMMENTS_NOT_AVAILABLE_TEXT
        )
    if kind is CommentsErrorKind.VIEW_ERROR:
        view_kind = result.view_error_kind or IncidentErrorKind.UNAVAILABLE
        text = error_text(view_kind, result.view_error_message)
        return _render(request, view=None, error=text, status_code=status.HTTP_200_OK, **page)
    if kind is CommentsErrorKind.NOT_IN_VIEW or result.ticket is None:
        return _comment_not_in_view_response(request, service, filters, page)
    view = _filtered_view(service, filters)
    form = CommentForm(result.ticket.issue_key, _mention_choices(service, result.ticket))
    dialog = _comments_dialog(result, settings, form, notice=notice, caution=caution)
    return _render(request, view=view, comments=dialog, **page)


def _comments_dialog_response(
    request: Request,
    issue_key: str,
    service: IncidentService,
    settings: Settings,
    *,
    raw: RawFilters,
    clock: Clock,
    raw_tab: str,
) -> Response:
    """Answer the page with the comments dialog of a ticket open, reading Jira once.

    It applies the checks of the other dialogs: no Jira is a 404, an invalid key or filter a 400.
    The rest is the answer of ``_comments_response``.
    """
    filters, page = _checked_dialog_request(
        settings,
        issue_key,
        raw=raw,
        clock=clock,
        raw_tab=raw_tab,
        unavailable_text=ui_messages.COMMENTS_NOT_AVAILABLE_TEXT,
    )
    result = service.get_ticket_comments(issue_key, filters)
    return _comments_response(request, service, settings, result, filters, page)


@router.get(COMMENTS_PATH, response_class=HTMLResponse)
def open_comments_dialog(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: QueryFilters,
    tab: Annotated[str, Query(alias=TABS_NAME)] = "",
) -> Response:
    """Show the incidents page with the dialog of the latest comments of a ticket."""
    return _comments_dialog_response(
        request, issue_key, service, settings, raw=raw, clock=clock, raw_tab=tab
    )


def _comment_saved_response(
    request: Request,
    service: IncidentService,
    settings: Settings,
    outcome: CommentOutcome,
    issue_key: str,
    filters: IssueFilters,
    page: dict[str, Any],
) -> Response:
    """Answer a comment Jira saved: a 303 to the dialog, or the page with it open and re-read.

    Without HTMX the redirect is used unless the local cache could not be patched, in which case
    (and always with HTMX) the dialog is drawn with a success alert, a fresh list and an empty
    form, plus a warning when the cache was not patched.
    """
    if outcome.cache_updated and HTMX_REQUEST_HEADER not in request.headers:
        view = _filtered_view(service, filters)
        return _redirect_to_screen(
            request, view, filters, page["raw_tab"], comments_path(issue_key)
        )
    result = service.get_ticket_comments(issue_key, filters)
    return _comments_response(
        request,
        service,
        settings,
        result,
        filters,
        page,
        notice=ui_messages.COMMENT_ADDED_TEXT.format(key=issue_key),
        caution=None if outcome.cache_updated else ui_messages.JIRA_CACHE_STALE_TEXT,
    )


def _comment_failed_response(
    request: Request,
    service: IncidentService,
    outcome: CommentOutcome,
    filters: IssueFilters,
    issue_key: str,
    typed: tuple[str, tuple[str, ...]],
    page: dict[str, Any],
) -> Response:
    """Answer a comment that was not saved: the dialog open with the alert and the form as typed.

    ``typed`` is the text and the mention values the user sent. The answer is always a 200 (htmx
    does not swap 4xx) and the list is not read again. The reporter is only offered again when the
    view still has the ticket.
    """
    text = comment_error_text(outcome)
    comment, selected = typed
    if outcome.error_kind is CommentErrorKind.VIEW_ERROR:
        form = CommentForm(issue_key, _mention_choices(service, None), comment, selected)
        return _render(
            request,
            view=None,
            error=text,
            comments=CommentsDialog(error=text, form=form),
            status_code=status.HTTP_200_OK,
            **page,
        )
    view = _filtered_view(service, filters)
    ticket = find_in_view(view, issue_key)
    form = CommentForm(issue_key, _mention_choices(service, ticket), comment, selected)
    dialog = CommentsDialog(ticket=ticket, error=text, form=form)
    return _render(request, view=view, comments=dialog, **page)


@router.post(COMMENTS_PATH, response_class=HTMLResponse)
def add_comment_to_ticket(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: FormFilters,
    comment: Annotated[str, Form()] = "",
    mention: Annotated[list[str] | None, Form()] = None,
    tab: Annotated[str, Form(alias=TABS_NAME)] = "",
) -> Response:
    """Add a comment, with mentions, to a ticket of the incidents view in Jira.

    The route does not exist without Jira (404). The key, the filter, the comment and the mentions
    are validated first (400, without any request to Jira) and the ticket must be in the view of
    the filter (404 without HTMX). Any later failure, and every success, answers a page with the
    comments dialog open (see ``_comment_failed_response`` and ``_comment_saved_response``).
    """
    filters, page = _checked_dialog_request(
        settings,
        issue_key,
        raw=raw,
        clock=clock,
        raw_tab=tab,
        unavailable_text=ui_messages.COMMENTS_NOT_AVAILABLE_TEXT,
    )
    text = _cleaned_text(_required_comment_text, comment, COMMENT_PROBLEM_TEXTS)
    chosen = tuple(mention or ())
    try:
        outcome = service.add_ticket_comment(issue_key, text, chosen, filters)
    except InvalidMentionError as error:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=ui_messages.INVALID_MENTION_TEXT
        ) from error
    kind = outcome.error_kind
    if kind is CommentErrorKind.NOT_CONFIGURED:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=ui_messages.COMMENTS_NOT_AVAILABLE_TEXT
        )
    if kind is CommentErrorKind.NOT_IN_VIEW:
        return _comment_not_in_view_response(request, service, filters, page)
    if outcome.ok:
        return _comment_saved_response(
            request, service, settings, outcome, issue_key, filters, page
        )
    return _comment_failed_response(
        request, service, outcome, filters, issue_key, (comment, chosen), page
    )


@router.post(FINISH_PATH, response_class=HTMLResponse)
def finish_ticket(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: FormFilters,
    observation: Annotated[str, Form()] = "",
    tab: Annotated[str, Form(alias=TABS_NAME)] = "",
) -> Response:
    """Move a ticket of the incidents view to Finalizado, with an optional observation comment."""
    return _close_ticket_response(
        request,
        issue_key,
        TicketAction.FINISH,
        service,
        settings,
        observation=observation,
        raw=raw,
        clock=clock,
        raw_tab=tab,
    )


@router.post(DISMISS_PATH, response_class=HTMLResponse)
def dismiss_ticket(
    request: Request,
    issue_key: str,
    service: ServiceDep,
    settings: SettingsDep,
    clock: ClockDep,
    raw: FormFilters,
    observation: Annotated[str, Form()] = "",
    tab: Annotated[str, Form(alias=TABS_NAME)] = "",
) -> Response:
    """Move a ticket of the incidents view to Desestimado; the observation comment is required."""
    return _close_ticket_response(
        request,
        issue_key,
        TicketAction.DISMISS,
        service,
        settings,
        observation=observation,
        raw=raw,
        clock=clock,
        raw_tab=tab,
    )
