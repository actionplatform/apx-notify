import hmac
import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from action_platform.core.exception import ActionPlatformError
from action_platform.plugins import Loaded, Plugins, PluginState

from apx_notify import NotifyPlugin
from apx_notify.sample import sample
from apx_notify.transport import Refused, Unavailable
from tests.fake import FakeTransport

URL = "https://ap.test/approvals/r1"


class Values:
    def __init__(self, values):
        self.values = values

    def get(self, key, default=None):
        return self.values.get(key, default)


def event(kind="approval.requested", project="shop"):
    found = sample(kind)
    found["id"] = "e1"
    found["project"] = {**found["project"], "slug": project}
    found["request"] = {**found["request"], "url": URL}

    return found


ALL = {
    "slack_url": "https://hooks.slack.com/services/T/B/x",
    "discord_url": "https://discord.com/api/webhooks/1/x",
    "teams_url": "https://example.webhook.office.com/x",
    "webhook_url": "https://hooks.acme.test/ap",
    "webhook_secret": "s3cret",
}


class RoutesTest(unittest.TestCase):
    def setUp(self):
        self.plugin = NotifyPlugin(FakeTransport())

    def test_every_configured_channel_is_a_route(self):
        self.assertEqual(
            self.plugin.routes(event(), Values(ALL)),
            ["slack", "discord", "teams", "webhook"],
        )
        self.assertEqual(
            self.plugin.routes(event(), Values({"discord_url": ALL["discord_url"]})),
            ["discord"],
        )
        self.assertEqual(self.plugin.routes(event(), Values({})), [])

    def test_every_approval_kind_is_sent_by_default_and_events_narrow_it(self):
        slack = {"slack_url": ALL["slack_url"]}

        for kind in (
            "approval.requested",
            "approval.decided",
            "approval.expiring",
            "approval.cancelled",
        ):
            self.assertEqual(self.plugin.routes(event(kind), Values(slack)), ["slack"])

        chosen = {**slack, "events": "approval.requested, approval.expiring"}

        self.assertEqual(self.plugin.routes(event(), Values(chosen)), ["slack"])
        self.assertEqual(
            self.plugin.routes(event("approval.decided"), Values(chosen)), []
        )

    def test_an_unknown_kind_goes_nowhere(self):
        found = {**event(), "kind": "deployment.succeeded"}

        self.assertEqual(self.plugin.routes(found, Values(ALL)), [])

    def test_projects_filter_by_slug(self):
        only = {"slack_url": ALL["slack_url"], "projects": "shop,blog"}

        self.assertEqual(
            self.plugin.routes(event(project="blog"), Values(only)), ["slack"]
        )
        self.assertEqual(self.plugin.routes(event(project="crm"), Values(only)), [])


class DeliverTest(unittest.TestCase):
    def setUp(self):
        self.transport = FakeTransport()
        self.plugin = NotifyPlugin(self.transport)

    def sent(self, route, e=None):
        self.plugin.deliver(e or event(), route, Values(ALL))
        channel, url, body, headers = self.transport.sent[-1]

        self.assertEqual((channel, url), (route, ALL[f"{route}_url"]))

        return body, headers

    def test_slack_gets_a_linked_title_and_the_lines(self):
        found = event()
        found["request"]["title"] = "Deploy <api> & co"
        body, _ = self.sent("slack", found)
        lines = body["text"].splitlines()

        self.assertEqual(
            lines[0], f"*<{URL}|Approval needed: Deploy &lt;api&gt; &amp; co>*"
        )
        self.assertIn("Nothing is approved from this message", lines[-1])
        self.assertFalse(body["unfurl_links"])

    def test_discord_gets_an_embed_and_never_pings(self):
        body, _ = self.sent("discord", event("approval.decided"))

        embed = body["embeds"][0]
        self.assertEqual(embed["title"], "Approved: Deploy api 1.4.0 to prod")
        self.assertEqual(embed["url"], URL)
        self.assertIn("Ana approved it: a sample note", embed["description"])
        self.assertEqual(body["allowed_mentions"], {"parse": []})

    def test_teams_gets_an_adaptive_card_with_a_link(self):
        body, _ = self.sent("teams", event("approval.expiring"))

        attachment = body["attachments"][0]
        self.assertEqual(
            attachment["contentType"], "application/vnd.microsoft.card.adaptive"
        )
        card = attachment["content"]
        self.assertEqual(
            card["body"][0]["text"], "Approval expiring soon: Deploy api 1.4.0 to prod"
        )
        self.assertEqual(
            card["actions"], [{"type": "Action.OpenUrl", "title": "Open", "url": URL}]
        )

    def test_the_webhook_gets_the_envelope_signed(self):
        self.plugin.deliver(event("approval.cancelled"), "webhook", Values(ALL))
        _, _, body, headers = self.transport.sent[-1]
        raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode()
        expected = "sha256=" + hmac.new(b"s3cret", raw, sha256).hexdigest()

        self.assertEqual(headers["X-AP-Signature-256"], expected)
        self.assertEqual(headers["X-AP-Event"], "approval.cancelled")
        self.assertEqual(headers["X-AP-Delivery"], "e1")
        self.assertEqual(body["kind"], "approval.cancelled")
        self.assertEqual(body["organization"]["slug"], "sample-org")
        self.assertEqual(body["request"]["url"], URL)

    def test_a_webhook_without_a_secret_is_refused(self):
        unsigned = {k: v for k, v in ALL.items() if k != "webhook_secret"}

        with self.assertRaises(ActionPlatformError):
            self.plugin.deliver(event(), "webhook", Values(unsigned))

        self.assertEqual(self.transport.sent, [])

    def test_a_route_whose_url_was_removed_is_refused(self):
        with self.assertRaises(Refused):
            self.plugin.deliver(event(), "slack", Values({}))

    def test_a_server_error_is_retried_and_a_client_error_is_not(self):
        self.transport.answers = {"slack": 503, "discord": 404}

        with self.assertRaises(Unavailable) as again:
            self.plugin.deliver(event(), "slack", Values(ALL))

        self.assertNotIsInstance(again.exception, ActionPlatformError)

        with self.assertRaises(ActionPlatformError) as refused:
            self.plugin.deliver(event(), "discord", Values(ALL))

        self.assertNotIn("discord.com", str(refused.exception))


class RegistryTest(unittest.TestCase):
    def test_every_url_and_the_secret_are_sealed_options(self):
        with TemporaryDirectory() as tmp:
            plugins = Plugins(
                [Loaded(NotifyPlugin(), "apx-notify", "0.1.0")],
                PluginState(file=Path(tmp) / "plugins.json"),
            )
            row = plugins.rows()[0]

        self.assertEqual(row["slug"], "notify")
        self.assertEqual(
            {o["key"] for o in row["options"] if o["kind"] == "secret"},
            {"slack_url", "discord_url", "teams_url", "webhook_url", "webhook_secret"},
        )


class MarkdownTest(unittest.TestCase):
    def setUp(self):
        self.transport = FakeTransport()
        self.plugin = NotifyPlugin(self.transport)

    def phished(self):
        found = event("approval.decided")
        found["decisions"] = [
            {
                "name": "Bia",
                "decision": "rejected",
                "note": "[re-approve](https://x.test)",
            }
        ]

        return found

    def test_discord_shows_a_note_as_text_not_a_link(self):
        self.plugin.deliver(self.phished(), "discord", Values(ALL))
        description = self.transport.sent[-1][2]["embeds"][0]["description"]

        self.assertIn(r"\[re\-approve\]\(https://x.test\)", description)
        self.assertNotIn("](https://x.test)", description)

    def test_teams_shows_a_note_as_text_not_a_link(self):
        self.plugin.deliver(self.phished(), "teams", Values(ALL))
        card = self.transport.sent[-1][2]["attachments"][0]["content"]
        texts = [block["text"] for block in card["body"]]

        self.assertTrue(any("[re-approve]" in text for text in texts))
        self.assertFalse(any("](https://x.test)" in text for text in texts))
        self.assertEqual([a["url"] for a in card["actions"]], [URL])
