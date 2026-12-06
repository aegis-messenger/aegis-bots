"""Aegis Bot library: run a bot on your own server with a profile token."""

from .client import AegisBot, Message
from .crypto import Account, decode_token, encode_token
from .errors import BotError

__all__ = [
    "AegisBot",
    "Account",
    "BotError",
    "Message",
    "decode_token",
    "encode_token",
]
__version__ = "0.1.0"
