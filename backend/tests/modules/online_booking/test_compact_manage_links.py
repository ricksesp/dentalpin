"""Security and round-trip tests for the compact WhatsApp manage token (#1950).

Synthetic records only.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import UUID, uuid4

import pytest
from booking_helpers import appointment, configure, professional, tomorrow_at
from jose import jwt
from sqlalchemy import select

from app.config import settings as app_settings
from app.core.auth.models import Clinic
from app.modules.notifications.manage_links import prepare_manage_links
from app.modules.online_booking import manage
from app.modules.online_booking.models import BookingRequest
from app.modules.online_booking.service import BookingService

GONE_MESSAGE = "This link is no longer valid"


async def _setup(db, clinic, patient, *, enabled=True, hours=24, days=3, public_url=None):
    pro = await professional(db, clinic.id)
    config = await configure(db, clinic.id, pro.id)
    config.manage_links_enabled = enabled
    config.manage_min_notice_hours = hours
    if public_url is not None:
        config.public_url = public_url
    visit = appointment(clinic.id, pro.id, tomorrow_at(10) + timedelta(days=days - 1))
    visit.patient_id = patient.id
    db.add(visit)
    await db.commit()
    return pro, config, visit


def _url(clinic_id: UUID, action: str) -> str:
    return f"/api/v1/online_booking/public/{clinic_id}/appointment/{action}"


def _extract_compact_token(link: str) -> str:
    params = parse_qs(urlsplit(link).fragment)
    return unquote(params["t"][0])


def _flip_byte(token: str, index: int, xor: int = 0x01) -> str:
    raw = bytearray(base64.urlsafe_b64decode(token.encode("ascii")))
    raw[index] ^= xor
    return base64.urlsafe_b64encode(bytes(raw)).decode("ascii")


def test_compact_token_shape_length_and_subkey_separation():
    clinic_id, visit_id = uuid4(), uuid4()
    start = tomorrow_at(10)

    token = manage.mint_compact(clinic_id, visit_id, start)
    assert token is not None
    assert len(token) == 44
    assert "." not in token
    assert "=" not in token

    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    assert len(raw) == 33
    assert raw[0] == 0x01
    assert UUID(bytes=raw[1:17]) == visit_id
    assert len(raw[17:33]) == 16  # 128-bit MAC

    parsed_id, mac = manage.parse_compact(token)
    assert parsed_id == visit_id
    assert len(mac) == 16
    manage.verify_compact_mac(clinic_id, visit_id, start, mac)

    # Subkey is strictly distinct from the JWT signing secret
    secret = manage._secret()
    subkey = manage._compact_subkey()
    assert secret is not None and subkey is not None
    assert subkey != secret.encode("utf-8")

    # A MAC computed with the raw JWT secret (without subkey derivation) is rejected
    start_seconds = int(start.astimezone(UTC).timestamp())
    payload = (
        manage.COMPACT_MAC_CONTEXT
        + clinic_id.bytes
        + visit_id.bytes
        + struct.pack(">q", start_seconds)
    )
    wrong_key_mac = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()[:16]
    with pytest.raises(manage.ManageLinkError):
        manage.verify_compact_mac(clinic_id, visit_id, start, wrong_key_mac)

    # A MAC shorter than 128 bits is never accepted
    for short_len in (0, 8, 12, 15):
        with pytest.raises(manage.ManageLinkError):
            manage.verify_compact_mac(clinic_id, visit_id, start, mac[:short_len])

    # Length measurements across short, medium, and long public URLs
    short_url = manage.build_url("https://a.es", clinic_id, token, "change")
    medium_url = manage.build_url("https://reservas.ejemplo.es", clinic_id, token, "change")
    long_url = manage.build_url(
        "https://reservas.clinicadental.ejemplo.es", clinic_id, token, "change"
    )
    assert len(short_url) == 122
    assert len(medium_url) == 137
    assert len(long_url) == 151


def test_constant_time_compare_digest_is_used(monkeypatch):
    clinic_id, visit_id = uuid4(), uuid4()
    start = tomorrow_at(10)
    token = manage.mint_compact(clinic_id, visit_id, start)
    assert token is not None
    parsed_id, mac = manage.parse_compact(token)

    calls: list[tuple[bytes, bytes]] = []
    real_compare = hmac.compare_digest

    def spy_compare(a, b):
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr(manage.hmac, "compare_digest", spy_compare)

    manage.verify_compact_mac(clinic_id, parsed_id, start, mac)
    assert len(calls) == 1
    assert len(calls[0][0]) == 16 and len(calls[0][1]) == 16

    bad_mac = bytes([mac[0] ^ 0xFF]) + mac[1:]
    with pytest.raises(manage.ManageLinkError):
        manage.verify_compact_mac(clinic_id, parsed_id, start, bad_mac)
    assert len(calls) == 2


def test_format_confusion_both_directions():
    clinic_id, visit_id = uuid4(), uuid4()
    start = tomorrow_at(10)

    jwt_token = manage.mint(clinic_id, visit_id, start)
    compact_token = manage.mint_compact(clinic_id, visit_id, start)
    assert jwt_token and compact_token

    # JWT rejected by compact parser
    with pytest.raises(manage.ManageLinkError):
        manage.parse_compact(jwt_token)

    # Compact token rejected by JWT verifier
    with pytest.raises(manage.ManageLinkError):
        manage.verify(compact_token, clinic_id)

    # JWT stripped of dots or sliced to 44 chars rejected by compact parser
    with pytest.raises(manage.ManageLinkError):
        manage.parse_compact(jwt_token.replace(".", "")[:44])

    # JWT signed with the compact subkey is rejected by JWT verifier
    subkey = manage._compact_subkey()
    assert subkey is not None
    jwt_with_subkey = jwt.encode(
        {
            "aud": manage.AUDIENCE,
            "c": str(clinic_id),
            "a": str(visit_id),
            "v": manage.appointment_version(start),
            "exp": int(start.astimezone(UTC).timestamp()),
        },
        subkey,
        algorithm=manage.ALGORITHM,
    )
    with pytest.raises(manage.ManageLinkError):
        manage.verify(jwt_with_subkey, clinic_id)


@pytest.mark.asyncio
async def test_compact_roundtrip_meta_cancel_and_change(
    client, db_session, test_clinic, test_patient, open_hours
):
    pro, _, visit_cancel = await _setup(
        db_session, test_clinic, test_patient, public_url="https://reservas.ejemplo.es"
    )
    links = await BookingService.appointment_links(db_session, visit_cancel, compact=True)
    assert set(links) == {"appointment_manage_url"}
    assert links["appointment_manage_url"].endswith("&i=change")
    tok_cancel = _extract_compact_token(links["appointment_manage_url"])
    assert len(tok_cancel) == 44 and "." not in tok_cancel

    # Meta works
    meta_resp = await client.post(_url(test_clinic.id, "meta"), json={"token": tok_cancel})
    assert meta_resp.status_code == 200, meta_resp.text
    meta = meta_resp.json()["data"]
    assert meta["status"] == "open"
    assert meta["can_cancel"] is True
    assert meta["can_change"] is True

    # Confirming the appointment keeps the compact link valid
    visit_cancel.status = "confirmed"
    await db_session.commit()
    assert (
        await client.post(_url(test_clinic.id, "meta"), json={"token": tok_cancel})
    ).status_code == 200

    # Cancel works
    cancel_resp = await client.post(_url(test_clinic.id, "cancel"), json={"token": tok_cancel})
    assert cancel_resp.status_code == 200, cancel_resp.text
    assert cancel_resp.json()["data"]["status"] == "cancelled"
    await db_session.refresh(visit_cancel)
    assert visit_cancel.status == "cancelled"

    # Reusing the link after cancel fails with 410
    again = await client.post(_url(test_clinic.id, "meta"), json={"token": tok_cancel})
    assert again.status_code == 410
    assert again.json()["message"] == GONE_MESSAGE

    # Change works on a second visit
    visit_change = appointment(test_clinic.id, pro.id, tomorrow_at(10) + timedelta(days=3))
    visit_change.patient_id = test_patient.id
    db_session.add(visit_change)
    await db_session.commit()
    tok_change = manage.mint_compact(test_clinic.id, visit_change.id, visit_change.start_time)
    assert tok_change is not None

    new_start = tomorrow_at(15)
    change_resp = await client.post(
        _url(test_clinic.id, "change"),
        json={"token": tok_change, "start_time": new_start.isoformat(), "language": "es"},
    )
    assert change_resp.status_code == 200, change_resp.text
    req = await db_session.scalar(
        select(BookingRequest).where(
            BookingRequest.clinic_id == test_clinic.id,
            BookingRequest.replaces_appointment_id == visit_change.id,
        )
    )
    assert req is not None and req.status == "confirmed"


@pytest.mark.asyncio
async def test_tampering_every_byte_gives_identical_public_error(
    client, db_session, test_clinic, test_patient
):
    _, _, visit = await _setup(db_session, test_clinic, test_patient)
    token = manage.mint_compact(test_clinic.id, visit.id, visit.start_time)
    assert token is not None

    # Every single byte: version (0), appointment_id (1..16), MAC (17..32)
    for idx in range(33):
        tampered = _flip_byte(token, idx, 0x01)
        resp = await client.post(_url(test_clinic.id, "meta"), json={"token": tampered})
        assert resp.status_code == 410, f"byte {idx} should fail with 410"
        assert resp.json()["message"] == GONE_MESSAGE

    # Explicit alternative version bytes
    for bad_ver in (0x00, 0x02, 0xFF):
        raw = bytearray(base64.urlsafe_b64decode(token.encode("ascii")))
        raw[0] = bad_ver
        tampered = base64.urlsafe_b64encode(bytes(raw)).decode("ascii")
        resp = await client.post(_url(test_clinic.id, "meta"), json={"token": tampered})
        assert resp.status_code == 410
        assert resp.json()["message"] == GONE_MESSAGE


@pytest.mark.asyncio
async def test_truncated_extended_padded_and_malformed_tokens(
    client, db_session, test_clinic, test_patient
):
    _, _, visit = await _setup(db_session, test_clinic, test_patient)
    token = manage.mint_compact(test_clinic.id, visit.id, visit.start_time)
    assert token is not None

    # Unit-level rejections including empty / short strings
    for bad in (
        "",
        "short",
        token[:-1],
        token[1:],
        token + "A",
        token + "==",
        token[:-1] + "=",
        token[:-1] + "!",
        token[:-1] + "+",
        token[:-1] + "/",
        token[:-1] + " ",
    ):
        with pytest.raises(manage.ManageLinkError):
            manage.parse_compact(bad)

    # HTTP-level rejections (tokens >= 30 chars pass Pydantic min_length and hit 410)
    http_bad = [
        token[:-1],  # truncated from end (43 chars)
        token[:30],  # truncated from end (30 chars)
        token[1:],  # truncated from start (43 chars)
        token[14:],  # truncated from start (30 chars)
        token + "A",  # extended (45 chars)
        token + "AAAAAA",  # extended (50 chars)
        token[:-1] + "=",  # padding char
        token + "==",  # trailing padding
        token[:-1] + "!",  # invalid base64url char
        token[:-1] + "+",  # non-urlsafe base64 char
        token[:-1] + "/",  # non-urlsafe base64 char
        token[:-1] + " ",  # whitespace
    ]
    for bad in http_bad:
        resp = await client.post(_url(test_clinic.id, "meta"), json={"token": bad})
        assert resp.status_code == 410, f"token={bad!r} returned {resp.status_code}"
        assert resp.json()["message"] == GONE_MESSAGE


@pytest.mark.asyncio
async def test_other_clinic_and_other_appointment_rejected_identically(
    client, db_session, test_clinic, test_patient
):
    pro, _, visit1 = await _setup(db_session, test_clinic, test_patient)
    token1 = manage.mint_compact(test_clinic.id, visit1.id, visit1.start_time)
    assert token1 is not None

    # Another clinic with manage links enabled cannot redeem clinic 1's token
    other_clinic = Clinic(name="Otra Clínica Compact", tax_id="B00000088")
    db_session.add(other_clinic)
    await db_session.flush()
    other_pro = await professional(db_session, other_clinic.id)
    other_cfg = await configure(db_session, other_clinic.id, other_pro.id)
    other_cfg.manage_links_enabled = True
    await db_session.commit()

    wrong_clinic = await client.post(_url(other_clinic.id, "meta"), json={"token": token1})
    assert wrong_clinic.status_code == 410
    assert wrong_clinic.json()["message"] == GONE_MESSAGE

    # Swapping appointment_id to another valid visit in the same clinic while keeping MAC fails
    visit2 = appointment(test_clinic.id, pro.id, visit1.start_time)
    visit2.patient_id = test_patient.id
    db_session.add(visit2)
    await db_session.commit()
    raw = bytearray(base64.urlsafe_b64decode(token1.encode("ascii")))
    raw[1:17] = visit2.id.bytes
    swapped = base64.urlsafe_b64encode(bytes(raw)).decode("ascii")

    wrong_visit = await client.post(_url(test_clinic.id, "meta"), json={"token": swapped})
    assert wrong_visit.status_code == 410
    assert wrong_visit.json()["message"] == GONE_MESSAGE


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_status", ["cancelled", "completed", "no_show"])
async def test_unmanageable_status_rejected_with_same_410(
    client, db_session, test_clinic, test_patient, bad_status
):
    _, _, visit = await _setup(db_session, test_clinic, test_patient)
    token = manage.mint_compact(test_clinic.id, visit.id, visit.start_time)
    assert token is not None

    visit.status = bad_status
    await db_session.commit()

    resp = await client.post(_url(test_clinic.id, "meta"), json={"token": token})
    assert resp.status_code == 410
    assert resp.json()["message"] == GONE_MESSAGE


@pytest.mark.asyncio
async def test_moved_and_expired_appointments_rejected_with_same_410(
    client, db_session, test_clinic, test_patient
):
    _, _, visit = await _setup(db_session, test_clinic, test_patient)
    original_start = visit.start_time
    token = manage.mint_compact(test_clinic.id, visit.id, original_start)
    assert token is not None

    # Moved appointment -> MAC mismatch -> 410
    visit.start_time = original_start + timedelta(minutes=30)
    visit.end_time = visit.start_time + timedelta(minutes=30)
    await db_session.commit()
    moved = await client.post(_url(test_clinic.id, "meta"), json={"token": token})
    assert moved.status_code == 410
    assert moved.json()["message"] == GONE_MESSAGE

    # Already started -> mint_compact returns None; previously minted token returns 410
    past_start = datetime.now(UTC) - timedelta(minutes=5)
    assert manage.mint_compact(test_clinic.id, visit.id, past_start) is None
    subkey = manage._compact_subkey()
    assert subkey is not None
    past_mac = manage._compact_mac(subkey, test_clinic.id, visit.id, past_start)
    past_token = base64.urlsafe_b64encode(
        bytes([manage.COMPACT_VERSION]) + visit.id.bytes + past_mac
    ).decode("ascii")
    visit.start_time = past_start
    visit.end_time = past_start + timedelta(minutes=30)
    await db_session.commit()

    expired = await client.post(_url(test_clinic.id, "meta"), json={"token": past_token})
    assert expired.status_code == 410
    assert expired.json()["message"] == GONE_MESSAGE


@pytest.mark.asyncio
async def test_disabled_settings_missing_key_notice_window_and_rate_limit(
    client, db_session, test_clinic, test_patient, monkeypatch
):
    _, config, visit = await _setup(db_session, test_clinic, test_patient, hours=72, days=2)
    token = manage.mint_compact(test_clinic.id, visit.id, visit.start_time)
    assert token is not None

    # Inside notice window -> meta says late, cancel returns 409
    late_meta = await client.post(_url(test_clinic.id, "meta"), json={"token": token})
    assert late_meta.status_code == 200
    assert late_meta.json()["data"]["status"] == "late"
    assert late_meta.json()["data"]["can_cancel"] is False
    assert late_meta.json()["data"]["can_change"] is False
    late_cancel = await client.post(_url(test_clinic.id, "cancel"), json={"token": token})
    assert late_cancel.status_code == 409

    # Rate limit on cancel uses token[-24:] (5 attempts allowed, 6th returns 429)
    for _ in range(4):
        r = await client.post(_url(test_clinic.id, "cancel"), json={"token": token})
        assert r.status_code == 409
    limited = await client.post(_url(test_clinic.id, "cancel"), json={"token": token})
    assert limited.status_code == 429

    # Missing signing key in production -> cannot mint, meta returns 410
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(app_settings, "APPOINTMENT_LINK_SECRET_KEY", "")
    assert manage.mint_compact(test_clinic.id, visit.id, visit.start_time) is None
    unsigned = await client.post(_url(test_clinic.id, "meta"), json={"token": token})
    assert unsigned.status_code == 410
    assert unsigned.json()["message"] == GONE_MESSAGE
    monkeypatch.undo()

    # Settings disabled -> 404
    config.manage_links_enabled = False
    await db_session.commit()
    disabled = await client.post(_url(test_clinic.id, "meta"), json={"token": token})
    assert disabled.status_code == 404


@pytest.mark.asyncio
async def test_existing_email_jwt_links_remain_valid_and_email_keeps_jwt(
    client, db_session, test_clinic, test_patient
):
    _, _, visit = await _setup(db_session, test_clinic, test_patient)

    # Email path still emits JWT links (containing '.')
    email_ctx = {"appointment_id": str(visit.id)}
    await prepare_manage_links(
        db_session, test_clinic.id, test_patient.id, "appointment_confirmation", email_ctx
    )
    cancel_url = email_ctx["appointment_cancel_url"]
    change_url = email_ctx["appointment_change_url"]
    jwt_token = _extract_compact_token(cancel_url)
    assert "." in jwt_token and len(jwt_token) > 200
    assert "&i=cancel" in cancel_url and "&i=change" in change_url

    # Previously issued JWT still resolves cleanly in public endpoints
    meta = await client.post(_url(test_clinic.id, "meta"), json={"token": jwt_token})
    assert meta.status_code == 200, meta.text
    assert meta.json()["data"]["can_cancel"] is True

    cancelled = await client.post(_url(test_clinic.id, "cancel"), json={"token": jwt_token})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["data"]["status"] == "cancelled"
