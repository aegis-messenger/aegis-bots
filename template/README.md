# Aegis bot template

A minimal starter for a bot hosted on your own server.

API and protocol reference: <https://aegis-messenger.github.io/aegis-bots/>.

## 1. Create the bot

In Aegis open **Profile → Bots → Create bot**, choose a name and `@username`,
then copy the token. The token is the bot's identity; keep it private.

## 2. Configure

```bash
cp .env.example .env
$EDITOR .env
```

Set:

```dotenv
AEGIS_BOT_TOKEN=aegis_...
AEGIS_NODE=http://127.0.0.1:8787
```

`AEGIS_NODE` must be reachable from both the bot and the Aegis client. Use a
public node URL if the bot runs on a remote server.

## 3. Run without Docker

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python bot.py
```

## 4. Run with Docker

```bash
docker compose up --build -d
docker compose logs -f
```

## 5. Chat

In Aegis search for the bot's `@username`, open the bot chat, and send
`/start`. The template echoes text and handles `/about`.

Edit `handle()` in `bot.py` to add your own commands. Keep long-running work
off the receive loop; use a queue or worker for slow tasks.

## Security

- The token is a private key. Use a secret manager or `.env` with restrictive
  permissions; never commit it.
- The bot can read messages sent to it. Do not ask users for secrets.
- The test network is not production infrastructure.
