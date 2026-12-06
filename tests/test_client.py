import base64
import json
import unittest

from aegis_bot import AegisBot, Message
from aegis_bot.crypto import (
    NET,
    Account,
    digest,
    dumps,
    encode_token,
    inbox,
    verify_event,
)


class FakeNode:
    def __init__(self):
        self.blocks: list[list] = []
        self.submitted: list[list] = []

    def mine(self, tx: list) -> None:
        height = len(self.blocks) + 1
        parent = "00" * 32
        header = [1, height, parent, digest(tx), tx[4], "00" * 32, 0]
        self.blocks.append([header, tx])


class BotClientTests(unittest.TestCase):
    def setUp(self):
        self.bot_secret = encode_token(bytes(range(32)))
        self.bot_account = Account.from_token(self.bot_secret)
        self.user = Account.from_token(encode_token(bytes(range(32, 64))))
        self.node = FakeNode()
        self.bot = AegisBot(self.bot_secret, "http://fake")
        self.bot._call = self.call  # type: ignore[method-assign]
        self.chat = "1" * 64
        self.gid = "2" * 64

    def call(self, path, payload=None):
        if path == "/info":
            return {"height": len(self.node.blocks)}
        if path.startswith("/block/"):
            return self.node.blocks[int(path.rsplit("/", 1)[1]) - 1]
        if path == "/submit":
            self.node.submitted.append(payload)
            return {"id": "ok"}
        raise AssertionError(path)

    def envelope_tx(self, event, sender: Account):
        signed = sender.sign_event(event)
        recipient = self.bot_account if sender is self.user else self.user
        wire = sender.envelope_for(recipient.archive_key, signed)
        return sender.put(inbox(recipient.address), dumps(wire))

    def add_group(self):
        event = {
            "type": "group",
            "bot": True,
            "direct": True,
            "name": "Echo",
            "owner": self.user.address,
            "gid": self.gid,
            "chat": self.chat,
            "members": [
                {
                    "account": self.bot_account.address,
                    "archive": self.bot_account.archive_key,
                    "device": self.bot_account.address,
                },
                {
                    "account": self.user.address,
                    "archive": self.user.archive_key,
                    "device": self.user.address,
                },
            ],
            "issuer": self.user.address,
        }
        self.node.mine(self.envelope_tx(event, self.user))

    def test_discovers_group_receives_message_and_replies(self):
        self.add_group()
        self.assertEqual(list(self.bot.updates(once=True)), [])
        self.assertIn(self.chat, self.bot.groups)

        text = {
            "type": "botText",
            "bot": True,
            "chat": self.chat,
            "gid": self.gid,
            "body": "ping",
            "event": "e" * 32,
            "device": self.user.address,
            "issuer": self.user.address,
            "sentAt": 2,
        }
        self.node.mine(self.envelope_tx(text, self.user))
        messages = list(self.bot.updates(once=True))
        self.assertEqual(len(messages), 1)
        self.assertIsInstance(messages[0], Message)
        self.assertEqual(messages[0].text, "ping")
        self.assertEqual(messages[0].sender, self.user.address)

        self.bot.reply(messages[0], "pong")
        self.assertEqual(len(self.node.submitted), 2)
        reply = next(
            json.loads(base64.b64decode(tx[5]))
            for tx in self.node.submitted
            if tx[4] == inbox(self.user.address)
        )
        event = self.user.open_envelope(reply)
        self.assertEqual(event["body"], "pong")
        self.assertEqual(event["target"], "e" * 32)
        self.assertEqual(event["issuer"], self.bot_account.address)
        self.assertTrue(verify_event({**event, "from": self.bot_account.address}))
        for tx in self.node.submitted:
            self.assertEqual(tx[:3], [NET, "put", self.bot_account.address])

    def test_send_requires_known_group(self):
        with self.assertRaises(Exception):
            self.bot.send("f" * 64, "hello")


if __name__ == "__main__":
    unittest.main()
