"""What an approval event says to a person, before any channel shapes it: a title, a few lines, the link to the request, and whether it is good news. Nothing is decided from a message; it only links to the request."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from apx_notify.abc import Event

Tone = Literal["good", "bad", "info"]

LINE = 300
LINK_ONLY = "Nothing is approved from this message: open the request to decide."


@dataclass(frozen=True)
class Message:
    title: str
    tone: Tone
    lines: list[str] = field(default_factory=list)
    link: str | None = None
    links: list[tuple[str, str]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join([self.title, *self.lines])


def _clip(text: Any, limit: int = LINE) -> str:
    value = " ".join(str(text or "").split())

    return value if len(value) <= limit else value[: limit - 1] + "…"


def _part(event: Event, key: str) -> dict[str, Any]:
    value = event.get(key)

    return value if isinstance(value, dict) else {}


def _when(value: Any) -> str:
    try:
        moment = datetime.fromisoformat(str(value).removesuffix("Z"))
    except ValueError:
        return _clip(value)

    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)

    return f"{moment:%Y-%m-%d %H:%M} UTC"


def _title(event: Event) -> str:
    request = _part(event, "request")

    return _clip(request.get("title") or request.get("action") or "an approval request")


def _where(event: Event) -> str:
    request = _part(event, "request")
    project = _part(event, "project")
    app = _part(event, "app")
    names = (project.get("name") or project.get("slug"), app.get("name"))
    place = "/".join(_clip(p) for p in names if p)
    scope = request.get("scope")
    criticality = request.get("criticality")

    if scope:
        place += f" · {scope}" + (f" ({criticality})" if criticality else "")

    return place.strip(" ·")


def _version(event: Event) -> list[str]:
    version = _part(event, "request").get("version")

    return [f"Version {_clip(version)}"] if version else []


def _requester(event: Event) -> list[str]:
    who = _part(event, "requested_by")
    name = _clip(who.get("name")) or "the platform"

    if who.get("agent"):
        via = f" via {_clip(who['via'])}" if who.get("via") else ""
        name = f"an agent session{via} of {name}"

    return [f"Requested by {name}"]


def _progress(event: Event) -> list[str]:
    request = _part(event, "request")
    approvers = ", ".join(
        _clip(a.get("name"))
        for a in event.get("approvers") or []
        if isinstance(a, dict) and a.get("name")
    )
    done, needed = request.get("approvals") or 0, request.get("required") or 1
    line = f"Approvals {done} of {needed}"

    return [line + (f" · approvers: {approvers}" if approvers else "")]


def _expiry(event: Event) -> list[str]:
    expires = _part(event, "request").get("expires_at")

    return [f"Expires {_when(expires)}"] if expires else []


def _decision(event: Event) -> list[str]:
    decisions = [d for d in event.get("decisions") or [] if isinstance(d, dict)]

    if not decisions:
        return []

    last = decisions[-1]
    who = _clip(last.get("name")) or "An approver"
    line = f"{who} {last.get('decision') or 'decided'} it"

    return [line + (f": {_clip(last['note'])}" if last.get("note") else "")]


def _context(event: Event) -> list[str]:
    where = _where(event)

    return ([where] if where else []) + _version(event) + _requester(event)


def _requested(event: Event) -> Message:
    return Message(
        f"Approval needed: {_title(event)}",
        "info",
        _context(event) + _progress(event) + _expiry(event) + [LINK_ONLY],
    )


def _expiring(event: Event) -> Message:
    return Message(
        f"Approval expiring soon: {_title(event)}",
        "bad",
        _context(event) + _progress(event) + _expiry(event) + [LINK_ONLY],
    )


def _decided(event: Event) -> Message:
    approved = _part(event, "request").get("status") == "approved"

    return Message(
        f"{'Approved' if approved else 'Rejected'}: {_title(event)}",
        "good" if approved else "bad",
        _decision(event) + _context(event),
    )


def _cancelled(event: Event) -> Message:
    request = _part(event, "request")
    expired = request.get("status") == "expired"
    why = _clip(request.get("reason") or "it was cancelled")
    reason = (
        "Nobody decided before it expired; nothing runs."
        if expired
        else f"Nothing runs: {why}."
    )

    return Message(
        f"{'Expired' if expired else 'Cancelled'}: {_title(event)}",
        "bad",
        [reason, *_context(event)],
    )


COMPOSERS = {
    "approval.requested": _requested,
    "approval.expiring": _expiring,
    "approval.decided": _decided,
    "approval.cancelled": _cancelled,
}


def compose(event: Event) -> Message:
    kind = str(event.get("kind") or "")
    composer = COMPOSERS.get(kind)
    message = (
        composer(event)
        if composer
        else Message(f"{kind or 'An event'}: {_title(event)}", "info", _context(event))
    )
    url = _part(event, "request").get("url") or None

    return Message(message.title, message.tone, message.lines, url, message.links)
