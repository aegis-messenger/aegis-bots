# Bot protocol

This document describes what the Aegis client does when it creates a bot and
when it chats with one. It is the contract implemented by `aegis_bot`.

## 1. Token and identity

A bot is a normal Aegis account. Creating one generates a 24-word BIP39 phrase,
but the app gives the operator a compact token instead of asking them to store
the phrase:

```text
aegis_<base64url(entropy) without '='>
```

For a phrase with entropy `E` (32 bytes), the keys are:

```text
wallet seed   = HKDF-SHA256(secret=E, salt=empty, info="aegis-lab-1/payments")
archive seed  = HKDF-SHA256(secret=E, salt=empty, info="aegis-lab-1/history")
backup seed   = HKDF-SHA256(secret=E, salt=empty, info="aegis-lab-1/backup")
```

The wallet is Ed25519; the archive key is X25519. The account address is the
wallet public key in lowercase hex. The archive key is the X25519 public key in
lowercase hex.

`backup` is reserved for encrypted chat transfer and is not needed to run a
bot.

## 2. Bot profile

Profiles are signed `profile` transactions on the profile topic. Legacy human
profiles are a JSON array:

```json
["alice", "Alice"]
```

Bot profiles are a four-element JSON array:

```json
["echo_bot", "Echo bot", true, "<64 hex archive key>"]
```

The node accepts both shapes. The app decodes the four-field form only when the
third field is a boolean and, for a bot, the fourth field is a 64-character
lowercase hex archive key.

The profile is signed by the bot wallet. The app derives the bot directly from
its token, publishes the profile, lists the bot under **Profile → Bots**, and
shows the token.

## 3. Starting a bot chat

A bot chat is a normal direct group record with `bot: true` and no invitation
or MLS welcome:

```json
{
  "type": "group",
  "bot": true,
  "direct": true,
  "name": "Echo bot · @echo_bot",
  "owner": "<user address>",
  "gid": "<32 random bytes hex>",
  "chat": "sha256(json([owner, gid]))",
  "members": [
    {"account": "<user address>", "archive": "<user archive key>", "device": "<user device>"},
    {"account": "<bot address>", "archive": "<bot archive key>", "device": "<bot address>"}
  ],
  "issuer": "<user device>",
  "proof": "<Ed25519 signature>"
}
```

The group record is addressed to both members using the normal archive
envelope, so the bot discovers the chat by decrypting its inbox. No MLS state
is created for a bot chat.

## 4. Bot text

A text message in a bot chat is a `botText` event:

```json
{
  "type": "botText",
  "bot": true,
  "chat": "<chat id>",
  "gid": "<gid>",
  "body": "Hello",
  "event": "<32 random bytes hex>",
  "device": "<issuer address>",
  "issuer": "<issuer address>",
  "target": "<optional replied event id>",
  "sentAt": 1760000000000,
  "proof": "<Ed25519 signature>"
}
```

Rules enforced by the client:

- `bot` must be `true`.
- `device` must equal `issuer`, both 64-character hex.
- `chat` and `gid` are 64-character hex.
- `body` is a string of at most 4096 characters.
- `event` is a string of at most 128 characters.
- `sentAt`, if present, is an integer.
- `target`, if present, is a string.

The event is signed exactly like other archive events:

```text
Ed25519_sign(issuer, json([
  "aegis-lab-1",
  "archive-event",
  author,
  event_without_from_and_proof
]))
```

`author` is the transaction sender: the user's account for user messages, the
bot's address for bot messages. The signature is checked against `issuer`, so a
bot signs with its wallet and sets `issuer = device = bot address`.

Bot text is stored in the archive copy of the chat, but it has no `mls` field.
The client skips MLS processing for `botText` and for bot groups.

## 5. Archive envelope

Envelopes are unchanged from Aegis:

```text
ephemeral = X25519 key pair
context   = "aegis-lab-1/archive/" + ephemeral_public_hex + "/" + recipient_archive_hex
shared    = X25519(ephemeral_private, recipient_archive_public)
key       = HKDF-SHA256(shared, info=context)
wire      = base64(nonce(12) || AES-256-GCM(key, json(event), aad=context))
envelope  = [ephemeral_public_hex, wire]
```

The transaction is a normal signed `put`:

```text
[network, "put", author, random_nonce, inbox(recipient), base64(json(envelope)), signature]
```

`inbox(account) = sha256(json(["inbox", network, account]))`.

## 6. Bot behavior

A conforming bot should:

1. Decrypt every transaction on its inbox.
2. Verify the archive event signature before using it.
3. Remember `group` events where `bot` is true and the bot is a member.
4. Yield `botText` events from other accounts in known chats.
5. Reply by signing a `botText` event and sending an envelope to every member.
6. Ignore its own outgoing messages.

The reference implementation in `aegis_bot/client.py` does exactly this.

## 7. Limitations

- Bot text only. Media, voice, GIF, stickers and reactions are disabled by the
  client for bot chats.
- No MLS. A bot chat is a direct two-member chat; membership changes are not
  supported.
- Messages are archive records, not end-to-end MLS messages. The node already
  sees archive envelopes, so this does not reduce the privacy of the archive
  copy. The bot operator can read all messages sent to the bot, which is the
  point of a bot.
- Bots are not discoverable outside the profile/`@username` directory.
