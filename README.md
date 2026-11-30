# apx-notify

An [Action Platform](https://github.com/actionplatform/action-platform) plugin that tells a team about approvals without anyone watching the web app. When a deploy or a rollback waits for an approval, when it is approved or rejected, two hours before it expires, and when it is cancelled or expires, the platform posts it to the organization's **Slack**, **Discord** or **Microsoft Teams** channel, or to its own **webhook**, signed. Each message links to the request on the platform; **nothing is approved from the notification**, the decision happens there after sign-in.

It runs where the platform's events are raised: in the worker of a platform whose API image carries it (a self-hosted platform adds it to its `api` image, see [plugins on the hosted platform](https://github.com/actionplatform/action-platform/blob/master/docs/use_plugins.md#on-the-hosted-platform)). Each organization then configures it under **Connect → Notifications → Configure**. The CLI raises no events, so installing it next to the CLI adds only `action-platform notify test`.

## What gets sent

| Event | When | Says |
|---|---|---|
| `approval.requested` | a request opens and waits for its approvers | title, project/app, scope and criticality, version, requester (and whether an agent session asked), approvals so far and needed, approvers, expiry |
| `approval.decided` | the request is approved (the last approval it needed) or rejected | who decided and their note, project/app, scope, version, requester |
| `approval.expiring` | once, two hours before an undecided request expires | the same as `approval.requested` |
| `approval.cancelled` | the request is cancelled (a newer release, a changed readiness) or expires | why nothing runs, project/app, scope, version, requester |

All four are sent unless **Events** narrows them.

## Configure

Every URL and the signing secret are `secret` options: the platform seals them at rest and never returns them, `GET /api/v1/plugins/notify/options` included. Leave a channel empty to skip it.

| Option | |
|---|---|
| Slack webhook URL | an [incoming webhook](https://api.slack.com/messaging/webhooks) of the channel |
| Discord webhook URL | channel settings → Integrations → Webhooks → Copy Webhook URL |
| Microsoft Teams webhook URL | a Teams workflow *Post to a channel when a webhook request is received*; the message is an Adaptive Card |
| Webhook URL | your HTTPS endpoint; it receives the event envelope as JSON |
| Webhook signing secret | the key of the body's HMAC-SHA256; required with a webhook URL |
| Events | comma-separated event kinds; empty sends all four |
| Projects | comma-separated project slugs; empty sends every project |

Before saving a URL, check it from your machine (the URL is asked for, or read from `APX_NOTIFY_URL`, so it stays out of the shell history):

```bash
pip install apx-notify
action-platform notify test slack
APX_NOTIFY_SECRET=… action-platform notify test webhook --kind approval.decided
```

## Deliveries

Each event goes to each configured channel as its own job on the platform's queue, a few seconds after it happened. A channel that answers 408, 425, 429 or 5xx, or does not answer, is tried again with backoff (30 s, then 60 s, three attempts in all); any other answer fails the delivery at once.

## The webhook

```http
POST /your/endpoint
Content-Type: application/json
User-Agent: apx-notify
X-AP-Event: approval.requested
X-AP-Delivery: 5b0c…            (the event's id, the same on every retry)
X-AP-Signature-256: sha256=9f2a…

{"id": "5b0c…", "kind": "approval.requested", "at": "2026-11-30T12:00:00Z",
 "organization": {"id": "…", "slug": "acme"},
 "project": {"id": "…", "name": "Shop", "slug": "shop"},
 "app": {"id": "…", "name": "api"},
 "request": {"id": "…", "kind": "deploy", "action": "deploy_critical", "title": "…",
             "status": "pending", "scope": "prod", "criticality": "critical",
             "version": "1.4.0", "required": 1, "approvals": 0,
             "expires_at": "2026-11-30T14:00:00Z", "reason": null,
             "url": "https://platform.example.com/approvals/…"},
 "requested_by": {"user_id": "…", "name": "Ana", "agent": false, "via": "web"},
 "approvers": [{"user_id": "…", "name": "Bia"}],
 "decisions": [{"user_id": "…", "name": "Bia", "decision": "approved", "note": "…"}]}
```

Check the signature over the raw body before parsing it, and drop a repeated `X-AP-Delivery`:

```python
import hashlib, hmac


def valid(secret: bytes, body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)
```

The fields of the envelope: [approvals → events](https://github.com/actionplatform/action-platform/blob/master/docs/concept_approvals.md).

## Network

The platform's worker sends only over HTTPS and only to public addresses: a URL whose host resolves to a private, loopback or link-local address is refused, and redirects are not followed. A self-hosted platform that posts to an internal service sets `APX_NOTIFY_ALLOW_PRIVATE=1` on the worker; that also allows `http://`.

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
APX_NOTIFY_LIVE_SLACK_URL=https://hooks.slack.com/services/… pytest tests/live
```

`tests/fake.py` stands in for the services; `tests/live/` posts a sample to each `APX_NOTIFY_LIVE_<SLACK|DISCORD|TEAMS|WEBHOOK>_URL` that is set.

## License

Apache-2.0
