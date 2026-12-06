"""Minimal HTTP client for the public Aegis node API."""

from __future__ import annotations

import base64
import json
import secrets
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Iterator

from .crypto import Account, HEX64, dumps, inbox, verify_event
from .errors import NodeError, ProtocolError

MAX_TEXT = 4096


@dataclass(frozen=True)
class Message:
    """A text message addressed to the bot."""

    chat: str
    gid: str
    sender: str
    text: str
    event: str
    sent_at: int
    target: str | None
    members: tuple[dict, ...]

    def reply(self, bot: "AegisBot", text: str) -> str:
        return bot.send(self.chat, text, target=self.event)


class AegisBot:
    """Run one Aegis bot with the token issued by its profile."""

    def __init__(
        self,
        token: str,
        node: str,
        *,
        timeout: float = 20.0,
        lookback: int = 2000,
    ):
        self.account = Account.from_token(token)
        self.node = node.rstrip("/")
        self.timeout = timeout
        self.lookback = max(1, lookback)
        self.groups: dict[str, dict] = {}
        self._seen: set[str] = set()

    @property
    def address(self) -> str:
        return self.account.address

    # -- node transport -------------------------------------------------

    def _call(self, path: str, payload: object | None = None) -> object:
        body = None if payload is None else dumps(payload)
        request = urllib.request.Request(
            self.node + path,
            data=body,
            method="GET" if body is None else "POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(2 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as exc:
            try:
                error = json.loads(exc.read().decode("utf-8"))["error"]
            except Exception:  # noqa: BLE001
                error = f"node returned HTTP {exc.code}"
            raise NodeError(str(error)) from exc
        except urllib.error.URLError as exc:
            raise NodeError(f"node unavailable: {exc.reason}") from exc
        if len(raw) > 2 * 1024 * 1024:
            raise NodeError("node response is too large")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise NodeError("node returned invalid JSON") from exc

    def info(self) -> dict:
        result = self._call("/info")
        if not isinstance(result, dict):
            raise NodeError("invalid /info response")
        return result

    def headers(self, start: int) -> list[list]:
        result = self._call(f"/headers/{start}")
        if not isinstance(result, list):
            raise NodeError("invalid /headers response")
        return result

    def block(self, height: int) -> list:
        result = self._call(f"/block/{height}")
        if not isinstance(result, list) or len(result) != 2:
            raise NodeError("invalid /block response")
        return result

    def submit(self, tx: list[str]) -> None:
        self._call("/submit", tx)

    # -- inbox and groups ----------------------------------------------

    def _read_block(self, height: int) -> list[dict]:
        header, tx = self.block(height)
        txid = header[3]
        if txid in self._seen:
            return []
        self._seen.add(txid)
        if (
            not isinstance(tx, list)
            or len(tx) != 7
            or tx[1] != "put"
            or tx[4] != inbox(self.address)
        ):
            return []
        try:
            envelope = json.loads(base64.b64decode(tx[5], validate=True))
            event = self.account.open_envelope(envelope)
        except (ValueError, ProtocolError):
            return []
        if not isinstance(event, dict):
            return []
        event["from"] = tx[2]
        if not verify_event(event):
            return []
        if event.get("type") == "group":
            self._remember_group(event)
            return []
        if event.get("type") == "botText":
            group = self.groups.get(event.get("chat"))
            if (
                event.get("bot") is True
                and event.get("device") == event.get("issuer")
                and isinstance(event.get("body"), str)
                and len(event["body"]) <= 4096
                and isinstance(event.get("event"), str)
                and len(event["event"]) <= 128
                and isinstance(group, dict)
                and event.get("from") in {
                    m.get("account") for m in group["members"]
                }
                and event.get("from") != self.address
            ):
                return [event]
        return []

    def _remember_group(self, event: dict) -> None:
        members = event.get("members")
        if (
            event.get("bot") is not True
            or not isinstance(members, list)
            or not any(
                isinstance(m, dict) and m.get("account") == self.address
                for m in members
            )
        ):
            return
        chat, gid = event.get("chat"), event.get("gid")
        if isinstance(chat, str) and isinstance(gid, str):
            self.groups[chat] = {
                "chat": chat,
                "gid": gid,
                "members": [m for m in members if isinstance(m, dict)],
                "name": event.get("name") or "Bot chat",
            }

    def refresh_groups(self) -> None:
        height = int(self.info().get("height", 0))
        start = max(1, height - self.lookback + 1)
        for h in range(start, height + 1):
            self._read_block(h)

    # -- public bot API -------------------------------------------------

    def updates(
        self,
        *,
        since: int | None = None,
        poll: float = 1.0,
        once: bool = False,
    ) -> Iterator[Message]:
        """Yield new text messages. Runs until interrupted unless once=True."""
        height = int(self.info().get("height", 0))
        cursor = max(1, height - self.lookback + 1) if since is None else max(1, since)
        while True:
            tip = int(self.info().get("height", 0))
            for h in range(cursor, tip + 1):
                for event in self._read_block(h):
                    group = self.groups.get(event["chat"], {})
                    yield Message(
                        chat=event["chat"],
                        gid=event.get("gid", ""),
                        sender=event["from"],
                        text=event.get("body", ""),
                        event=event.get("event", ""),
                        sent_at=int(event.get("sentAt") or 0),
                        target=event.get("target"),
                        members=tuple(group.get("members", ())),
                    )
                cursor = h + 1
            if once and cursor > tip:
                return
            time.sleep(max(0.0, poll))

    def group(self, chat: str) -> dict:
        if chat not in self.groups:
            self.refresh_groups()
        group = self.groups.get(chat)
        if group is None:
            raise ProtocolError("The bot has not received this chat yet")
        return group

    def send(self, chat: str, text: str, *, target: str | None = None) -> str:
        if not isinstance(text, str) or not text.strip():
            raise ProtocolError("Text must not be empty")
        if len(text.encode("utf-8")) > MAX_TEXT:
            raise ProtocolError("Text is limited to 4096 bytes")
        group = self.group(chat)
        event = {
            "chat": chat,
            "gid": group["gid"],
            "type": "botText",
            "bot": True,
            "body": text,
            "event": secrets.token_hex(16),
            "device": self.address,
            "issuer": self.address,
            "sentAt": int(time.time() * 1000),
        }
        if target is not None:
            event["target"] = target
        signed = self.account.sign_event(event)
        seen: set[str] = set()
        for member in group["members"]:
            account = member.get("account")
            archive = member.get("archive")
            if not isinstance(account, str) or not isinstance(archive, str):
                continue
            if account in seen or len(account) != HEX64 or len(archive) != HEX64:
                continue
            seen.add(account)
            envelope = self.account.envelope_for(archive, signed)
            self.submit(
                self.account.put(inbox(account), dumps(envelope))
            )
        return event["event"]

    def reply(self, message: Message, text: str) -> str:
        return self.send(message.chat, text, target=message.event)
