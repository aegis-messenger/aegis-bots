"""Starter Aegis bot. Copy this directory and edit handle().

Environment:
  AEGIS_BOT_TOKEN  required token from Aegis -> Profile -> Bots
  AEGIS_NODE       archive node URL (default http://127.0.0.1:8787)
"""

from __future__ import annotations

import os
import time

from aegis_bot import AegisBot, Message
from aegis_bot.errors import BotError


def handle(bot: AegisBot, message: Message) -> None:
    text = message.text.strip()
    if text in {"/start", "/help"}:
        message.reply(
            bot,
            "Hi! I am an Aegis bot. Commands: /start, /about. "
            "Anything else is echoed.",
        )
    elif text == "/about":
        message.reply(bot, f"My account is {bot.address}")
    else:
        message.reply(bot, text)


def main() -> None:
    token = os.environ.get("AEGIS_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set AEGIS_BOT_TOKEN (see .env.example)")
    node = os.environ.get("AEGIS_NODE", "http://127.0.0.1:8787").strip()
    bot = AegisBot(token, node)
    print(f"bot {bot.address} listening on {bot.node}", flush=True)
    while True:
        try:
            for message in bot.updates():
                try:
                    handle(bot, message)
                except BotError as error:
                    print(f"message error: {error}", flush=True)
        except KeyboardInterrupt:
            return
        except BotError as error:
            print(f"node error: {error}; retrying in 3s", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
