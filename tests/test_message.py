import unittest

from apx_notify.message import LINK_ONLY, compose
from apx_notify.sample import sample
from apx_notify.spec import KINDS

URL = "https://ap.test/approvals/r1"


def event(kind="approval.requested", **request):
    found = sample(kind)
    found["request"] = {**found["request"], "url": URL, **request}

    return found


class ComposeTest(unittest.TestCase):
    def test_every_kind_has_a_title_and_links_only_to_the_request(self):
        for kind in KINDS:
            message = compose(event(kind))

            self.assertTrue(message.title, kind)
            self.assertNotIn(kind, message.title, kind)
            self.assertEqual(message.link, URL, kind)
            self.assertEqual(message.links, [], kind)

    def test_a_request_says_what_where_who_and_until_when(self):
        message = compose(event(expires_at="2026-11-30T14:05:09.123456Z"))

        self.assertEqual(message.title, "Approval needed: Deploy api 1.4.0 to prod")
        self.assertEqual(message.tone, "info")
        self.assertEqual(
            message.lines,
            [
                "Shop/api · prod (critical)",
                "Version 1.4.0",
                "Requested by apx-notify test",
                "Approvals 0 of 1 · approvers: Ana",
                "Expires 2026-11-30 14:05 UTC",
                LINK_ONLY,
            ],
        )

    def test_an_offset_expiry_is_shown_in_utc(self):
        message = compose(event(expires_at="2026-11-30T16:05:00+02:00"))

        self.assertIn("Expires 2026-11-30 14:05 UTC", message.lines)

    def test_an_agent_session_is_named_as_such(self):
        found = event()
        found["requested_by"] = {"name": "Caio", "agent": True, "via": "mcp"}

        self.assertIn(
            "Requested by an agent session via mcp of Caio", compose(found).lines
        )

    def test_the_reminder_repeats_the_expiry(self):
        message = compose(event("approval.expiring"))

        self.assertEqual(
            message.title, "Approval expiring soon: Deploy api 1.4.0 to prod"
        )
        self.assertTrue(any(line.startswith("Expires ") for line in message.lines))
        self.assertEqual(message.lines[-1], LINK_ONLY)

    def test_a_decision_carries_who_and_the_note(self):
        approved = compose(event("approval.decided"))

        self.assertEqual(approved.title, "Approved: Deploy api 1.4.0 to prod")
        self.assertEqual(approved.tone, "good")
        self.assertEqual(approved.lines[0], "Ana approved it: a sample note")

        found = event("approval.decided", status="rejected")
        found["decisions"] = [{"name": "Bia", "decision": "rejected", "note": None}]
        rejected = compose(found)

        self.assertEqual(rejected.title, "Rejected: Deploy api 1.4.0 to prod")
        self.assertEqual(rejected.tone, "bad")
        self.assertEqual(rejected.lines[0], "Bia rejected it")

    def test_cancelled_and_expired_say_why_nothing_runs(self):
        cancelled = compose(event("approval.cancelled"))

        self.assertEqual(cancelled.title, "Cancelled: Deploy api 1.4.0 to prod")
        self.assertEqual(cancelled.lines[0], "Nothing runs: a newer release was cut.")

        expired = compose(event("approval.cancelled", status="expired"))

        self.assertEqual(expired.title, "Expired: Deploy api 1.4.0 to prod")
        self.assertEqual(
            expired.lines[0], "Nobody decided before it expired; nothing runs."
        )

    def test_missing_parts_still_say_something(self):
        message = compose({"kind": "approval.requested", "request": {}})

        self.assertEqual(message.title, "Approval needed: an approval request")
        self.assertIsNone(message.link)
        self.assertEqual(
            compose({"kind": "approval.renamed"}).title,
            "approval.renamed: an approval request",
        )
