# Aegis Bots

Aegis bots are ordinary Aegis accounts with a `bot` profile flag. You create a
bot in the Aegis app, receive a **bot token**, and run it on your own server.
The app talks to the bot through the same public archive nodes as any other
account, so there is no central bot hosting service.

This repository contains:

- `aegis_bot` — a small Python library and CLI.
- [`template/`](template/) — a copyable starter project with Docker.
- [API and protocol reference](https://aegis-messenger.github.io/aegis-bots/) — Redoc-rendered Python API, node endpoints and wire schemas.
- [`docs/openapi.json`](docs/openapi.json) — the machine-readable OpenAPI 3.0 source.

## Quick start

### 1. Create the bot in Aegis

Open **Profile → Bots → Create bot**, choose a name and an `@username`, and copy
the token. The token is shown once; keep it secret. Anyone who has it can sign
as the bot.

The app publishes the bot profile, including the bot's public archive key, so
other Aegis users can start a chat with the bot by `@username` without an
invitation.

### 2. Run the bot

```bash
git clone https://github.com/aegis-messenger/aegis-bots.git
cd aegis-bots
python -m venv .venv
. .venv/bin/activate
pip install -e .
export AEGIS_BOT_TOKEN='aegis_...'
export AEGIS_NODE='http://127.0.0.1:8787'
python -m aegis_bot
```

The bot prints its address and starts echoing messages. In Aegis, search for
the bot's `@username`, open the bot chat, and send a message.

The node must be reachable by both the Aegis client and the bot server. On the
Android emulator the default node is `http://10.0.2.2:8787`; on a phone or a
server set `AEGIS_NODE` to the node's public URL.

### 3. Or start from the template

```bash
cp -r template my-bot
cd my-bot
cp .env.example .env
# put the token in .env
docker compose up --build
```

See [`template/README.md`](template/README.md) for the full walkthrough.

## Library example

```python
from aegis_bot import AegisBot

bot = AegisBot("aegis_...", "http://127.0.0.1:8787")

for message in bot.updates():
    if message.text == "/start":
        message.reply(bot, "Welcome!")
    else:
        message.reply(bot, message.text)
```

`bot.updates()` long-polls the node for new blocks, decrypts the bot's inbox,
discovers bot chats, and yields
[`Message`](https://aegis-messenger.github.io/aegis-bots/) objects. The library
verifies every archive event signature before handing it to your code.

## Notes

- Bots receive **text only**. Media, calls and reactions are disabled in bot
  chats by the Aegis client.
- A bot token is the bot's identity. Store it in an environment variable or a
  secret manager, never in a public repository.
- The token can be regenerated only by creating a new bot. Losing it means
  losing control of that bot account.
- No MLS state is needed on the bot server: bot text uses signed archive
  envelopes, just like the archive copy of normal messages.
- This is a test network. Do not use it for sensitive production traffic.

## Development

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
python -m unittest discover -s tests -v
```

The same checks run in GitHub Actions on Python 3.10–3.12.

## License

MIT. See [LICENSE](LICENSE).
