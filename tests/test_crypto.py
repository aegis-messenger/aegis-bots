import base64
import json
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from aegis_bot.crypto import (
    NET,
    Account,
    decode_token,
    dumps,
    encode_token,
    inbox,
    verify_event,
)


class CryptoTests(unittest.TestCase):
    def test_zero_entropy_token_and_identity_vector(self):
        token = encode_token(bytes(32))
        self.assertEqual(
            token,
            "aegis_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        )
        self.assertEqual(decode_token(token), bytes(32))
        account = Account.from_token(token)
        self.assertEqual(
            account.address,
            "371b636b3ac31af5c666163e945fb864dbd5007cdedd6b2800ef92bf9f3eefc6",
        )
        self.assertEqual(
            account.archive_key,
            "40abcb8043c05fbd9a91841dae0525d20983743331367ec634071afd11df2b05",
        )

    def test_token_rejects_wrong_length(self):
        with self.assertRaises(Exception):
            decode_token("aegis_AAAA")

    def test_event_signature_and_tampering(self):
        account = Account.from_token(encode_token(bytes(range(32))))
        event = {
            "chat": "a" * 64,
            "gid": "b" * 64,
            "type": "botText",
            "bot": True,
            "body": "Привет",
            "event": "c" * 32,
            "device": account.address,
            "issuer": account.address,
            "sentAt": 1,
        }
        signed = account.sign_event(event)
        self.assertTrue(verify_event({**signed, "from": account.address}))
        tampered = dict(signed, body="changed")
        self.assertFalse(verify_event({**tampered, "from": account.address}))

    def test_archive_envelope_only_opens_with_recipient_key(self):
        alice = Account.from_token(encode_token(bytes(range(32))))
        bob = Account.from_token(encode_token(bytes(range(32, 64))))
        event = {"type": "botText", "body": "hello", "issuer": alice.address}
        envelope = alice.envelope_for(bob.archive_key, event)
        self.assertEqual(bob.open_envelope(envelope), event)
        with self.assertRaises(Exception):
            alice.open_envelope(envelope)

    def test_transaction_signature(self):
        account = Account.from_token(encode_token(bytes(range(32))))
        topic = inbox(account.address)
        tx = account.put(topic, b"payload")
        self.assertEqual(tx[:6], [NET, "put", account.address, tx[3], topic, "cGF5bG9hZA=="])
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(account.address)).verify(
            bytes.fromhex(tx[6]), dumps(tx[:6])
        )

    def test_bot_event_json_matches_compact_dart_shape(self):
        self.assertEqual(dumps({"body": "Привет", "n": 1}), b'{"body":"\xd0\x9f\xd1\x80\xd0\xb8\xd0\xb2\xd0\xb5\xd1\x82","n":1}')


if __name__ == "__main__":
    unittest.main()
