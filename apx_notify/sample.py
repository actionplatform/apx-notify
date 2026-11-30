"""A made-up event of each kind, for `action-platform notify test`."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from apx_notify.spec import KINDS

STATUS = {
    "approval.requested": "pending",
    "approval.decided": "approved",
    "approval.expiring": "pending",
    "approval.cancelled": "cancelled",
}


def sample(kind: str) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"{kind}: one of {', '.join(KINDS)}")

    moment = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    decided = kind == "approval.decided"

    return {
        "id": str(uuid.uuid4()),
        "kind": kind,
        "at": moment.isoformat() + "Z",
        "organization": {"id": "sample-org-id", "slug": "sample-org"},
        "project": {"id": "sample-project-id", "name": "Shop", "slug": "shop"},
        "app": {"id": "sample-app-id", "name": "api"},
        "request": {
            "id": "sample-request-id",
            "kind": "deploy",
            "action": "deploy_critical",
            "title": "Deploy api 1.4.0 to prod",
            "status": STATUS[kind],
            "scope": "prod",
            "criticality": "critical",
            "version": "1.4.0",
            "required": 1,
            "approvals": 1 if decided else 0,
            "expires_at": (moment + timedelta(hours=2)).isoformat() + "Z",
            "reason": "a newer release was cut"
            if kind == "approval.cancelled"
            else None,
            "url": "https://platform.example.com/approvals/sample-request-id",
        },
        "requested_by": {
            "user_id": "sample-user",
            "name": "apx-notify test",
            "agent": False,
            "via": "web",
        },
        "approvers": [{"user_id": "sample-approver", "name": "Ana"}],
        "decisions": [
            {
                "user_id": "sample-approver",
                "name": "Ana",
                "decision": "approved",
                "note": "a sample note",
            }
        ]
        if decided
        else [],
    }
