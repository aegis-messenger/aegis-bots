"""A tiny echo bot. Run with AEGIS_BOT_TOKEN and AEGIS_NODE set."""

from __future__ import annotations

import os
import time

from . import AegisBot
from .errors import BotError


def main() -> None:
    token = os.environ.get("AEGIS_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set AEGIS_BOT_TOKEN to the token from Aegis → Profile → Bots")
    node = os.environ.get("AEGIS_NODE", "http://127.0.0.1:8787").strip()
    bot = AegisBot(token, node)
    print(f"Aegis bot {bot.address} is listening on {bot.node}", flush=True)
    while True:
        try:
            for message in bot.updates():
                text = message.text.strip()
                if text in {"/start", "/help"}:
                    bot.reply(
                        message,
                        "Hello! Send me text and I will echo it. "
                        "See https://github.com/aegis-messenger/aegis-bots",
                    )
                else:
                    bot.reply(message, text)
        except KeyboardInterrupt:
            return
        except BotError as error:
            print(f"node error: {error}; retrying", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
