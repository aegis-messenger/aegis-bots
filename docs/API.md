# Aegis Bot API

The library is intentionally small. It wraps the public Aegis node HTTP API and
the archive envelope format; you only deal with tokens, chats and text.

## Install

```bash
pip install "aegis-bot @ git+https://github.com/aegis-messenger/aegis-bots.git"
```

Python 3.10+ and `cryptography` are required.

## `AegisBot`

```python
from aegis_bot import AegisBot

bot = AegisBot(token, node, *, timeout=20.0, lookback=2000)
```

| Argument | Meaning |
| --- | --- |
| `token` | Token from **Profile → Bots → Create bot**. `aegis_...` prefix is optional. |
| `node` | Base URL of a public Aegis archive node, for example `http://127.0.0.1:8787`. |
| `timeout` | HTTP timeout in seconds. |
| `lookback` | How many recent blocks to scan for chats and messages on startup. |

### Properties

- `bot.address` — the bot's 64-character hex account address.
- `bot.account` — low-level `Account` with signing and envelope helpers.
- `bot.groups` — discovered chat id → group metadata.

### `bot.updates(*, since=None, poll=1.0, once=False)`

Yields `Message` objects forever, or returns after the current tip when
`once=True`. `since` is a block height; by default the bot scans `lookback`
blocks back so it can find chats created while it was offline.

Transient node errors are raised as `NodeError`; the example loops and retries.
The method verifies every event signature and ignores malformed envelopes.

### `bot.send(chat, text, *, target=None)`

Sends text to the chat id. `target` is the event id being replied to. Returns
the new event id. The bot must already know the chat; `updates()` discovers
chats automatically, and `bot.group(chat)` forces a rescan.

Text is limited to 4096 UTF-8 bytes and must not be empty.

### `bot.reply(message, text)`

Same as `bot.send(message.chat, text, target=message.event)`.

### `bot.group(chat)`

Returns discovered group metadata, or rescans recent blocks and raises
`ProtocolError` if the bot has not received that chat.

### `bot.refresh_groups()`

Scans the last `lookback` blocks without yielding messages. Useful before
`send` if you already know the chat id.

## `Message`

```python
@dataclass(frozen=True)
class Message:
    chat: str
    gid: str
    sender: str
    text: str
    event: str
    sent_at: int
    target: str | None
    members: tuple[dict, ...]
```

`message.reply(bot, "text")` is a convenience wrapper.

## Errors

- `BotError` — base class.
- `NodeError` — HTTP or JSON failure from the node.
- `ProtocolError` — invalid token, envelope, chat or text.

## Node endpoints used

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/info` | Current height and node information. |
| `GET` | `/block/{height}` | Header and transaction for one block. |
| `POST` | `/submit` | Submit a signed transaction. |

The bot needs no wallet funding: profile, group and bot text records are free
in the test network. Read-only access plus `/submit` is enough.

## Token format

A token is `aegis_` followed by the URL-safe base64 encoding of the 32-byte
BIP39 entropy of the bot's 24-word recovery phrase, without `=` padding. The
same entropy derives the wallet key, archive key and address as in the Flutter
client. See [PROTOCOL.md](PROTOCOL.md) for the derivation labels.

Never log the token. Treat it like the bot's recovery phrase.
