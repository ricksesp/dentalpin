"""Signed links that let a patient cancel or change one appointment (#1727, #1950).

Two stateless token formats coexist without ambiguity:

1. **Email JWT** (contains ``.``): HS256 over the clinic, appointment, a
   *version* derived from ``start_time`` and an ``exp`` equal to visit start.
2. **Compact WhatsApp token** (44 URL-safe base64 chars, no ``.``, no ``=``):
   ``base64url(0x01 || appointment_id (16 B) || mac (16 B))`` (33 bytes).
   Uses a domain-separated subkey derived from the signing secret via
   HMAC-SHA256. The 128-bit MAC covers a distinct context label, ``clinic_id``,
   ``appointment_id`` and ``start_time`` (UTC epoch seconds, 8-byte big-endian),
   so moving the visit invalidates it and expiry is enforced by checking
   ``appointment.start_time <= now`` once loaded for ``clinic_id``.

In both formats, confirming keeps links valid while ``MANAGEABLE`` rejects
cancelled, no-show and completed visits, minimum notice is checked per use, and
the token travels in the URL fragment only (posted in a request body).
"""

import base64
import hashlib
import hmac
import struct
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit
from uuid import UUID

from jose import JWTError, jwt

from app.config import settings

AUDIENCE = "appointment-manage"
ALGORITHM = "HS256"
NOTE_PATIENT_CANCEL = "patient_link"
NOTE_REPLACED = "online_booking_replaced"

MANAGEABLE = ("scheduled", "confirmed")

COMPACT_VERSION = 0x01
COMPACT_LENGTH = 44
COMPACT_RAW_LENGTH = 33  # 1 B version + 16 B appointment_id + 16 B MAC
COMPACT_MAC_LENGTH = 16  # 128-bit truncated HMAC-SHA256
COMPACT_KEY_CONTEXT = b"dentalpin/appointment-manage/compact/v1"
COMPACT_MAC_CONTEXT = b"dentalpin/appointment-manage/compact/v1/mac"
_COMPACT_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


class ManageLinkError(Exception):
    """Token missing, malformed, expired, tampered with or stale."""


def _secret() -> str | None:
    key = (settings.APPOINTMENT_LINK_SECRET_KEY or "").strip()
    if key:
        return key
    if settings.ENVIRONMENT == "production":
        return None
    # Outside production, reuse SECRET_KEY; the session decoder rejects the manage-link aud.
    return settings.SECRET_KEY or None


def can_sign() -> bool:
    """Whether this server currently has a signing key for manage links."""
    return _secret() is not None


def appointment_version(start_time: datetime) -> str:
    raw = start_time.astimezone(UTC).isoformat()
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def mint(
    clinic_id: UUID,
    appointment_id: UUID,
    start_time: datetime,
) -> str | None:
    """Return a token, or None when it cannot be signed or is already expired."""
    key = _secret()
    expires = start_time.astimezone(UTC)
    if key is None or expires <= datetime.now(UTC):
        return None
    claims = {
        "aud": AUDIENCE,
        "c": str(clinic_id),
        "a": str(appointment_id),
        "v": appointment_version(start_time),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(claims, key, algorithm=ALGORITHM)


def verify(token: str, clinic_id: UUID) -> tuple[UUID, str]:
    """Return ``(appointment_id, version)`` for a JWT or raise :class:`ManageLinkError`."""
    key = _secret()
    if key is None:
        raise ManageLinkError("Link signing is not configured")
    if "." not in token:
        raise ManageLinkError("Invalid link")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            options={"require_aud": True},
        )
        if UUID(claims["c"]) != clinic_id:
            raise ManageLinkError("Wrong clinic")
        return UUID(claims["a"]), str(claims["v"])
    except (JWTError, KeyError, ValueError) as exc:
        raise ManageLinkError("Invalid link") from exc


def _compact_subkey() -> bytes | None:
    """Derive a dedicated subkey for compact tokens, distinct from the JWT key."""
    key = _secret()
    if key is None:
        return None
    return hmac.new(key.encode("utf-8"), COMPACT_KEY_CONTEXT, hashlib.sha256).digest()


def _compact_mac(
    subkey: bytes, clinic_id: UUID, appointment_id: UUID, start_time: datetime
) -> bytes:
    start_seconds = int(start_time.astimezone(UTC).timestamp())
    payload = (
        COMPACT_MAC_CONTEXT
        + clinic_id.bytes
        + appointment_id.bytes
        + struct.pack(">q", start_seconds)
    )
    return hmac.new(subkey, payload, hashlib.sha256).digest()[:COMPACT_MAC_LENGTH]


def mint_compact(
    clinic_id: UUID,
    appointment_id: UUID,
    start_time: datetime,
) -> str | None:
    """Return a 44-char compact WhatsApp token, or None when unsigned or expired."""
    subkey = _compact_subkey()
    expires = start_time.astimezone(UTC)
    if subkey is None or expires <= datetime.now(UTC):
        return None
    mac = _compact_mac(subkey, clinic_id, appointment_id, expires)
    raw = bytes([COMPACT_VERSION]) + appointment_id.bytes + mac
    return base64.urlsafe_b64encode(raw).decode("ascii")


def parse_compact(token: str) -> tuple[UUID, bytes]:
    """Decode a compact token into ``(appointment_id, mac)`` or raise :class:`ManageLinkError`."""
    if (
        not isinstance(token, str)
        or len(token) != COMPACT_LENGTH
        or any(ch not in _COMPACT_CHARS for ch in token)
    ):
        raise ManageLinkError("Invalid link")
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
    except ValueError as exc:
        raise ManageLinkError("Invalid link") from exc
    if len(raw) != COMPACT_RAW_LENGTH or raw[0] != COMPACT_VERSION:
        raise ManageLinkError("Invalid link")
    return UUID(bytes=raw[1:17]), raw[17:33]


def verify_compact_mac(
    clinic_id: UUID,
    appointment_id: UUID,
    start_time: datetime,
    mac: bytes,
) -> None:
    """Verify a compact token's 128-bit MAC in constant time against live visit state."""
    subkey = _compact_subkey()
    if subkey is None:
        raise ManageLinkError("Link signing is not configured")
    if len(mac) != COMPACT_MAC_LENGTH:
        raise ManageLinkError("Invalid link")
    expected = _compact_mac(subkey, clinic_id, appointment_id, start_time)
    if not hmac.compare_digest(mac, expected):
        raise ManageLinkError("Invalid link")


def build_url(public_url: str, clinic_id: UUID, token: str, intent: str) -> str:
    """Manage page on the origin of the public booking page; token in the fragment."""
    parts = urlsplit(public_url)
    return (
        f"{parts.scheme}://{parts.netloc}/p/booking/manage/{clinic_id}"
        f"#t={quote(token, safe='')}&i={intent}"
    )
