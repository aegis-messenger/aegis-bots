"""Errors raised by the Aegis Bot library."""


class BotError(Exception):
    """A node, token or protocol error."""


class NodeError(BotError):
    """The archive node returned an error."""


class ProtocolError(BotError):
    """An event or token could not be verified."""
