"""Token, signing and archive-envelope primitives shared with Aegis clients."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .errors import ProtocolError

NET = "aegis-lab-1"
TOKEN_PREFIX = "aegis_"
HEX64 = 64


def dumps(value: object) -> bytes:
    """Match the compact UTF-8 JSON used by the Flutter client."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: object) -> str:
    return hashlib.sha256(dumps(value)).hexdigest()


def inbox(account: str) -> str:
    return digest(["inbox", NET, account])


def profile_topic() -> str:
    return digest(["profiles", NET])


def encode_token(entropy: bytes) -> str:
    if len(entropy) != 32:
        raise ProtocolError("Aegis tokens contain 32 bytes")
    return TOKEN_PREFIX + base64.urlsafe_b64encode(entropy).decode("ascii").rstrip("=")


def decode_token(token: str) -> bytes:
    value = token.strip()
    if value.startswith(TOKEN_PREFIX):
        value = value[len(TOKEN_PREFIX) :]
    try:
        entropy = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except Exception as exc:  # noqa: BLE001 - the message is part of the public API
        raise ProtocolError("Invalid bot token") from exc
    if len(entropy) != 32:
        raise ProtocolError("Invalid bot token")
    return entropy


def _hkdf(seed: bytes, label: str) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=f"{NET}/{label}".encode("utf-8"),
    ).derive(seed)


def _seal(key: bytes, plaintext: bytes, context: str) -> str:
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, context.encode("utf-8"))
    return base64.b64encode(nonce + ciphertext).decode("ascii")


def _open(key: bytes, wire: str, context: str) -> bytes:
    try:
        raw = base64.b64decode(wire, validate=True)
        if len(raw) < 12 + 16:
            raise ValueError("short envelope")
        return AESGCM(key).decrypt(raw[:12], raw[12:], context.encode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ProtocolError("Archive envelope could not be opened") from exc


@dataclass(frozen=True)
class Account:
    """The bot's wallet and archive identity derived from a profile token."""

    wallet: Ed25519PrivateKey
    recovery: X25519PrivateKey
    address: str
    archive_key: str

    @classmethod
    def from_token(cls, token: str) -> "Account":
        entropy = decode_token(token)
        wallet = Ed25519PrivateKey.from_private_bytes(_hkdf(entropy, "payments"))
        recovery = X25519PrivateKey.from_private_bytes(_hkdf(entropy, "history"))
        return cls(
            wallet=wallet,
            recovery=recovery,
            address=wallet.public_key().public_bytes_raw().hex(),
            archive_key=recovery.public_key().public_bytes_raw().hex(),
        )

    @property
    def token(self) -> str:
        # The token is not stored, only used to derive keys.
        raise ProtocolError("Keep the token you received when creating the bot")

    def sign_transaction(self, kind: str, topic: str, data: str) -> list[str]:
        core = [NET, kind, self.address, secrets.token_hex(16), topic, data]
        return core + [self.wallet.sign(dumps(core)).hex()]

    def put(self, topic: str, payload: bytes) -> list[str]:
        return self.sign_transaction(
            "put", topic, base64.b64encode(payload).decode("ascii")
        )

    def sign_event(self, event: dict) -> dict:
        """Add an archive-event proof without mutating the caller's dict."""
        content = dict(event)
        content.pop("proof", None)
        content.pop("from", None)
        proof = self.wallet.sign(
            dumps([NET, "archive-event", self.address, content])
        ).hex()
        return {**content, "proof": proof}

    def envelope_for(self, recipient_key: str, event: dict) -> list[str]:
        if len(recipient_key) != HEX64:
            raise ProtocolError("Invalid recipient archive key")
        ephemeral = X25519PrivateKey.generate()
        public = ephemeral.public_key().public_bytes_raw().hex()
        context = f"{NET}/archive/{public}/{recipient_key}"
        shared = ephemeral.exchange(
            X25519PublicKey.from_public_bytes(bytes.fromhex(recipient_key))
        )
        key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=context.encode("utf-8"),
        ).derive(shared)
        return [public, _seal(key, dumps(event), context)]

    def open_envelope(self, envelope: list) -> dict:
        if (
            not isinstance(envelope, list)
            or len(envelope) != 2
            or not isinstance(envelope[0], str)
            or not isinstance(envelope[1], str)
        ):
            raise ProtocolError("Invalid archive envelope")
        public, wire = envelope
        context = f"{NET}/archive/{public}/{self.archive_key}"
        shared = self.recovery.exchange(
            X25519PublicKey.from_public_bytes(bytes.fromhex(public))
        )
        key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=context.encode("utf-8"),
        ).derive(shared)
        try:
            return json.loads(_open(key, wire, context))
        except json.JSONDecodeError as exc:
            raise ProtocolError("Archive payload is not JSON") from exc


def verify_event(event: dict) -> bool:
    """Check an archive event exactly as Aegis clients do."""
    if not isinstance(event, dict):
        return False
    content = dict(event)
    proof = content.pop("proof", None)
    author = content.pop("from", None)
    issuer = content.get("issuer")
    if not isinstance(proof, str) or not isinstance(author, str):
        return False
    if not isinstance(issuer, str) or len(issuer) != HEX64:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(issuer)).verify(
            bytes.fromhex(proof),
            dumps([NET, "archive-event", author, content]),
        )
        return True
    except Exception:  # noqa: BLE001
        return False
