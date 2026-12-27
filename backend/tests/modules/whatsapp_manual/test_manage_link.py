"""Tests for the optional WhatsApp manual appointment manage link (#1950).

Synthetic records only.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.config import settings as app_settings
from app.core.auth.models import Clinic, ClinicMembership, User
from app.core.auth.service import hash_password
from app.core.plugins import module_registry
from app.modules.agenda.models import Appointment
from app.modules.notifications import manage_links
from app.modules.notifications.channels import Channel, OutboundMessage, SendStatus
from app.modules.notifications.channels.email_adapter import EmailAdapter
from app.modules.notifications.gateway import NotificationGateway
from app.modules.notifications.models import (
    ClinicChannelSettings,
    CommunicationMessage,
    NotificationPreference,
    NotificationTemplate,
)
from app.modules.notifications.service import NotificationService
from app.modules.notifications.template_variables import (
    _OPTIONAL,
    _PRIVATE_ON_WHATSAPP,
    available_fields,
    example_context,
)
from app.modules.online_booking import manage
from app.modules.online_booking.models import BookingSettings
from app.modules.patients.models import Patient
from app.modules.whatsapp_manual.adapter import ADAPTER_NAME, ManualWhatsAppAdapter
from app.modules.whatsapp_manual.service import unavailable_reason

WA_BASE = "/api/v1/whatsapp_manual"
EDITOR_BASE = "/api/v1/notifications/templates/editor"
TEST_MOBILE = "+34666123456"
PUBLIC_ORIGIN = "https://reservas.ejemplo.es"

CONFIRMATION_TEMPLATE = (
    "Hola {{ patient_name }}, te confirmamos tu cita en {{ clinic_name }} "
    "el {{ appointment_date }} a las {{ appointment_time }}.\n"
    "{% if appointment_manage_url %}\n"
    "Si no puedes venir, desde aquí puedes cancelarla o cambiarla:\n"
    "{{ appointment_manage_url }}\n"
    "{% endif %}{% if clinic_phone %}\n"
    "Para cualquier cosa, llámanos al {{ clinic_phone }}.{% endif %}\n"
    "¡Te esperamos!"
)

REMINDER_TEMPLATE = (
    "Hola {{ patient_name }}, te recordamos tu cita en {{ clinic_name }} "
    "el {{ appointment_date }} a las {{ appointment_time }}.\n"
    "{% if appointment_manage_url %}\n"
    "Si no puedes venir, cancélala o cámbiala aquí:\n"
    "{{ appointment_manage_url }}\n"
    "{% endif %}{% if clinic_phone %}\n"
    "Si lo prefieres, llámanos al {{ clinic_phone }}.{% endif %}\n"
    "¡Te esperamos!"
)


def _extract_manage_url(text_body: str) -> str | None:
    for line in text_body.splitlines():
        candidate = line.strip()
        if "/p/booking/manage/" in candidate:
            return candidate
    return None


def _extract_token(url: str) -> tuple[str, str]:
    parsed = urlsplit(url)
    params = parse_qs(parsed.fragment)
    return unquote(params["t"][0]), params["i"][0]


async def _setup_clinic_world(
    db,
    clinic: Clinic,
    patient: Patient,
    *,
    wa_manage_enabled: bool = True,
    booking_enabled: bool = True,
    manage_links_enabled: bool = True,
    public_url: str | None = PUBLIC_ORIGIN,
    min_notice_hours: int = 24,
    start_offset: timedelta = timedelta(days=3),
    status: str = "scheduled",
    with_consent: bool = True,
    template_key: str = "appointment_confirmation",
    template_body: str = CONFIRMATION_TEMPLATE,
):
    now = datetime.now(UTC)
    clinic.settings = {**(clinic.settings or {}), "country": "ES"}
    clinic.phone = "+34 910 000 000"
    patient.phone = TEST_MOBILE

    pro = User(
        id=uuid4(),
        email=f"pro-{uuid4().hex[:8]}@ejemplo.invalid",
        password_hash=hash_password("Synthetic123!"),
        first_name="Lucía",
        last_name="Ejemplo",
        is_active=True,
    )
    db.add(pro)
    await db.flush()
    db.add(
        ClinicMembership(
            id=uuid4(),
            user_id=pro.id,
            clinic_id=clinic.id,
            role="dentist",
            is_professional=True,
        )
    )
    await db.flush()

    start_time = (now + start_offset).replace(second=0, microsecond=0)
    visit = Appointment(
        clinic_id=clinic.id,
        patient_id=patient.id,
        professional_id=pro.id,
        start_time=start_time,
        end_time=start_time + timedelta(minutes=30),
        status=status,
    )
    db.add(visit)

    db.add(
        ClinicChannelSettings(
            clinic_id=clinic.id,
            channel="whatsapp",
            adapter_name=ADAPTER_NAME,
            is_enabled=True,
        )
    )

    if with_consent:
        db.add(
            NotificationPreference(
                clinic_id=clinic.id,
                patient_id=patient.id,
                whatsapp_enabled=True,
                whatsapp_opt_in_at=now,
            )
        )

    db.add(
        NotificationTemplate(
            clinic_id=clinic.id,
            channel="whatsapp",
            template_key=template_key,
            locale="es",
            body_text=template_body,
        )
    )

    booking_cfg = BookingSettings(
        clinic_id=clinic.id,
        enabled=booking_enabled,
        professional_id=pro.id,
        public_url=public_url,
        manage_links_enabled=manage_links_enabled,
        manage_min_notice_hours=min_notice_hours,
    )
    db.add(booking_cfg)

    notif_settings = await NotificationService.get_or_create_clinic_settings(db, clinic.id)
    merged = dict(notif_settings.settings or {})
    if wa_manage_enabled:
        merged["appointment_manage_link_whatsapp"] = {"enabled": True}
    else:
        merged.pop("appointment_manage_link_whatsapp", None)
    notif_settings.settings = merged
    await db.commit()
    await db.refresh(visit)
    return pro, booking_cfg, visit


def _appointment_context(clinic: Clinic, visit: Appointment, **extra) -> dict:
    return {
        "patient_name": "María Ejemplo",
        "clinic_name": clinic.name,
        "clinic_phone": clinic.phone,
        "appointment_id": str(visit.id),
        "appointment_start_at": visit.start_time.isoformat(),
        "appointment_date": "12/01/2027",
        "appointment_time": "10:30",
        **extra,
    }


def test_variable_exposure_rules_and_email_isolation():
    """appointment_manage_url is WhatsApp-only on confirmation/reminder; private keys stay private."""
    assert {"appointment_cancel_url", "appointment_change_url", "calendar_google_url"} <= (
        _PRIVATE_ON_WHATSAPP
    )
    assert "appointment_manage_url" in _OPTIONAL
    assert "appointment_manage_url" not in _PRIVATE_ON_WHATSAPP

    for key in ("appointment_confirmation", "appointment_reminder"):
        wa_fields = available_fields(key, Channel.WHATSAPP)
        email_fields = available_fields(key, Channel.EMAIL)
        assert "appointment_manage_url" in wa_fields
        assert "appointment_cancel_url" not in wa_fields
        assert "appointment_change_url" not in wa_fields
        assert "calendar_google_url" not in wa_fields
        assert "appointment_manage_url" not in email_fields
        assert "appointment_cancel_url" in email_fields
        assert "appointment_change_url" in email_fields
        assert available_fields(key, Channel.SMS) == ()
        assert available_fields(key, Channel.PUSH) == ()

        wa_sample = example_context(key, "es", None, channel=Channel.WHATSAPP)
        wa_minimal = example_context(key, "es", None, minimal=True, channel=Channel.WHATSAPP)
        email_sample = example_context(key, "es", None, channel=Channel.EMAIL)
        assert "appointment_manage_url" in wa_sample
        assert "appointment_manage_url" not in wa_minimal
        assert "appointment_manage_url" not in email_sample

    for other in (
        "appointment_cancelled",
        "welcome",
        "budget_sent",
        "invoice_sent",
        "recall_reminder",
    ):
        assert "appointment_manage_url" not in available_fields(other, Channel.WHATSAPP)
        assert "appointment_manage_url" not in available_fields(other, Channel.EMAIL)


@pytest.mark.asyncio
async def test_template_editor_saves_and_previews_whatsapp_manage_url(
    client, auth_headers, db_session, test_clinic
):
    db_session.add(
        ClinicChannelSettings(
            clinic_id=test_clinic.id,
            channel="whatsapp",
            adapter_name=ADAPTER_NAME,
            is_enabled=True,
        )
    )
    await db_session.commit()
    headers = {**auth_headers, "X-Clinic-Id": str(test_clinic.id)}

    for key, body in (
        ("appointment_confirmation", CONFIRMATION_TEMPLATE),
        ("appointment_reminder", REMINDER_TEMPLATE),
    ):
        params = {"channel": "whatsapp", "locale": "es"}
        sel = await client.get(f"{EDITOR_BASE}/{key}", headers=headers, params=params)
        assert sel.status_code == 200, sel.text
        variables = {v["key"]: v for v in sel.json()["data"]["variables"]}
        assert "appointment_manage_url" in variables
        assert variables["appointment_manage_url"]["optional"] is True
        assert "appointment_cancel_url" not in variables
        assert "appointment_change_url" not in variables
        assert "calendar_google_url" not in variables

        # Preview with optional variable present
        full = await client.post(
            f"{EDITOR_BASE}/{key}/preview",
            headers=headers,
            params=params,
            json={"content": {"body_text": body}, "minimal": False},
        )
        assert full.status_code == 200, full.text
        full_text = full.json()["data"]["body_text"]
        assert "https://example.invalid/p/booking/manage/clinic#t=example&i=change" in full_text

        # Preview without optional variable (no dangling phrase or extra blank block)
        minimal = await client.post(
            f"{EDITOR_BASE}/{key}/preview",
            headers=headers,
            params=params,
            json={"content": {"body_text": body}, "minimal": True},
        )
        assert minimal.status_code == 200, minimal.text
        min_text = minimal.json()["data"]["body_text"]
        assert "#t=" not in min_text
        assert "cancelarla o cambiarla" not in min_text
        assert "cancélala o cámbiala" not in min_text
        assert "\n\n\n" not in min_text

        # Unguarded interpolation is rejected when saving
        unguarded = await client.put(
            f"{EDITOR_BASE}/{key}",
            headers=headers,
            params=params,
            json={"body_text": "Hola {{ patient_name }} {{ appointment_manage_url }}"},
        )
        assert unguarded.status_code == 422
        assert unguarded.json()["detail"]["code"] == "missing_value"

        # Guarded template saves cleanly
        saved = await client.put(
            f"{EDITOR_BASE}/{key}",
            headers=headers,
            params=params,
            json={"body_text": body},
        )
        assert saved.status_code == 204, saved.text

    # Disallowed on other notification types and on email
    bad_type = await client.put(
        f"{EDITOR_BASE}/appointment_cancelled",
        headers=headers,
        params={"channel": "whatsapp", "locale": "es"},
        json={
            "body_text": "{% if appointment_manage_url %}{{ appointment_manage_url }}{% endif %}"
        },
    )
    assert bad_type.status_code == 422
    assert bad_type.json()["detail"]["code"] == "unknown_variable"

    bad_email = await client.put(
        f"{EDITOR_BASE}/appointment_confirmation",
        headers=headers,
        params={"channel": "email", "locale": "es"},
        json={
            "body_html": "<p>{% if appointment_manage_url %}{{ appointment_manage_url }}{% endif %}</p>"
        },
    )
    assert bad_email.status_code == 422
    assert bad_email.json()["detail"]["code"] == "unknown_variable"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("template_key", "template_body"),
    [
        ("appointment_confirmation", CONFIRMATION_TEMPLATE),
        ("appointment_reminder", REMINDER_TEMPLATE),
    ],
)
async def test_enabled_setting_generates_verifiable_link_and_keeps_token_out_of_context(
    client, db_session, test_clinic, test_patient, template_key, template_body
):
    _, _, visit = await _setup_clinic_world(
        db_session,
        test_clinic,
        test_patient,
        wa_manage_enabled=True,
        template_key=template_key,
        template_body=template_body,
    )

    row = await NotificationGateway.enqueue(
        db_session,
        test_clinic.id,
        template_key,
        context=_appointment_context(
            test_clinic,
            visit,
            appointment_manage_url="https://spoof.invalid/p/booking/manage/fake",
        ),
        patient_id=test_patient.id,
        channels=["whatsapp"],
        force_send=True,
    )
    assert row is not None
    assert await NotificationGateway.dispatch_outbox(db_session) == 1
    await db_session.refresh(row)

    assert row.status == "awaiting_manual"
    assert row.provider == ADAPTER_NAME
    assert "spoof.invalid" not in (row.body_text or "")

    link = _extract_manage_url(row.body_text or "")
    assert link is not None
    assert link.startswith(f"{PUBLIC_ORIGIN}/p/booking/manage/{test_clinic.id}#t=")
    assert len(link) <= 150
    token, intent = _extract_token(link)
    assert intent == "change"
    assert len(token) == 44 and "." not in token
    parsed_id, mac = manage.parse_compact(token)
    assert parsed_id == visit.id
    manage.verify_compact_mac(test_clinic.id, visit.id, visit.start_time, mac)
    with pytest.raises(manage.ManageLinkError):
        manage.verify(token, test_clinic.id)

    # Compact link works end-to-end against the public manage API
    meta = await client.post(
        f"/api/v1/online_booking/public/{test_clinic.id}/appointment/meta",
        json={"token": token},
    )
    assert meta.status_code == 200, meta.text

    # Token is only in the rendered draft text, never stored in context_data.
    assert "appointment_manage_url" not in (row.context_data or {}) or (
        PUBLIC_ORIGIN not in str((row.context_data or {}).get("appointment_manage_url", ""))
    )


@pytest.mark.asyncio
async def test_setting_off_by_default_omits_link_cleanly_and_ignores_caller_value(
    db_session, test_clinic, test_patient
):
    _, _, visit = await _setup_clinic_world(
        db_session,
        test_clinic,
        test_patient,
        wa_manage_enabled=False,
    )

    row = await NotificationGateway.enqueue(
        db_session,
        test_clinic.id,
        "appointment_confirmation",
        context=_appointment_context(
            test_clinic,
            visit,
            appointment_manage_url="https://spoof.invalid/fake",
        ),
        patient_id=test_patient.id,
        channels=["whatsapp"],
        force_send=True,
    )
    assert await NotificationGateway.dispatch_outbox(db_session) == 1
    await db_session.refresh(row)

    assert row.status == "awaiting_manual"
    assert "spoof.invalid" not in row.body_text
    assert "/p/booking/manage/" not in row.body_text
    assert "cancelarla o cambiarla" not in row.body_text
    assert "\n\n\n" not in row.body_text
    assert "¡Te esperamos!" in row.body_text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "expected_reason"),
    [
        ("moved", "appointment_changed"),
        ("cancelled", "appointment_changed"),
        ("started", "appointment_expired"),
    ],
)
async def test_open_draft_blocks_after_appointment_lifecycle_change(
    client, auth_headers, db_session, test_clinic, test_patient, case, expected_reason
):
    """One test per case: moved, cancelled, or started between draft creation and opening."""
    headers = {**auth_headers, "X-Clinic-Id": str(test_clinic.id)}
    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )

    row = await NotificationGateway.enqueue(
        db_session,
        test_clinic.id,
        "appointment_confirmation",
        context=_appointment_context(test_clinic, visit),
        patient_id=test_patient.id,
        channels=["whatsapp"],
        force_send=True,
    )
    assert await NotificationGateway.dispatch_outbox(db_session) == 1
    await db_session.refresh(row)

    link = _extract_manage_url(row.body_text or "")
    assert link is not None
    old_token, _ = _extract_token(link)

    # Sanity: while unchanged, open_draft returns the wa.me URL containing the link
    ok_resp = await client.post(f"{WA_BASE}/tray/{row.id}/open", headers=headers)
    assert ok_resp.status_code == 200
    wa_url = ok_resp.json()["data"]
    assert wa_url.startswith("https://wa.me/34666123456?")
    assert link in unquote(wa_url)

    if case == "moved":
        visit.start_time = visit.start_time + timedelta(hours=2)
        visit.end_time = visit.start_time + timedelta(minutes=30)
        await db_session.commit()
        parsed_id, old_mac = manage.parse_compact(old_token)
        assert parsed_id == visit.id
        with pytest.raises(manage.ManageLinkError):
            manage.verify_compact_mac(test_clinic.id, visit.id, visit.start_time, old_mac)
    elif case == "cancelled":
        visit.status = "cancelled"
        await db_session.commit()
    else:
        # Also verify unavailable_reason directly at an instant right after start_time
        assert (
            await unavailable_reason(db_session, row, visit.start_time + timedelta(minutes=1))
            == "appointment_expired"
        )
        past_start = datetime.now(UTC) - timedelta(minutes=10)
        visit.start_time = past_start
        visit.end_time = past_start + timedelta(minutes=30)
        row.context_data = {
            **(row.context_data or {}),
            "appointment_start_at": past_start.isoformat(),
        }
        await db_session.commit()
        assert manage.mint(test_clinic.id, visit.id, past_start) is None

    blocked = await client.post(f"{WA_BASE}/tray/{row.id}/open", headers=headers)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["message"] == expected_reason


@pytest.mark.asyncio
async def test_wrong_clinic_or_wrong_patient_gets_no_link(db_session, test_clinic, test_patient):
    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )

    other_patient = Patient(
        clinic_id=test_clinic.id,
        first_name="Otro",
        last_name="Paciente",
        phone="+34666999888",
    )
    other_clinic = Clinic(name="Otra Clínica", tax_id="B00000099")
    db_session.add_all([other_patient, other_clinic])
    await db_session.commit()

    wrong_patient_ctx = {"appointment_id": str(visit.id)}
    await manage_links.prepare_whatsapp_manage_link(
        db_session, test_clinic.id, other_patient.id, "appointment_confirmation", wrong_patient_ctx
    )
    assert wrong_patient_ctx["appointment_manage_url"] == ""

    wrong_clinic_ctx = {"appointment_id": str(visit.id)}
    await manage_links.prepare_whatsapp_manage_link(
        db_session, other_clinic.id, test_patient.id, "appointment_confirmation", wrong_clinic_ctx
    )
    assert wrong_clinic_ctx["appointment_manage_url"] == ""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "overrides"),
    [
        ("booking_disabled", {"booking_enabled": False}),
        ("manage_links_disabled", {"manage_links_enabled": False}),
        ("missing_public_url", {"public_url": None}),
        ("inside_min_notice_window", {"min_notice_hours": 24, "start_offset": timedelta(hours=23)}),
        ("cancelled_appointment", {"status": "cancelled"}),
        ("past_appointment", {"start_offset": timedelta(hours=-1)}),
        ("localhost_url", {"public_url": "https://localhost:3000"}),
        ("int_tld_url", {"public_url": "https://gestion.int"}),
        ("local_tld_url", {"public_url": "https://clinica.local"}),
        ("internal_tld_url", {"public_url": "https://booking.internal"}),
    ],
)
async def test_unavailable_link_conditions_render_clean_message(
    db_session, test_clinic, test_patient, scenario, overrides
):
    _, _, visit = await _setup_clinic_world(
        db_session,
        test_clinic,
        test_patient,
        wa_manage_enabled=True,
        **overrides,
    )

    result = await ManualWhatsAppAdapter().send(
        db_session,
        OutboundMessage(
            channel=Channel.WHATSAPP,
            to_address=TEST_MOBILE,
            clinic_id=test_clinic.id,
            patient_id=test_patient.id,
            template_key="appointment_reminder",
            locale="es",
            body_text=REMINDER_TEMPLATE,
            context=_appointment_context(test_clinic, visit),
        ),
    )
    assert result.status == SendStatus.DEFERRED, scenario
    assert result.body_text is not None
    assert "/p/booking/manage/" not in result.body_text
    assert "cancélala o cámbiala" not in result.body_text
    assert "\n\n\n" not in result.body_text
    assert "¡Te esperamos!" in result.body_text


@pytest.mark.asyncio
async def test_online_booking_module_inactive_and_missing_signing_key_omit_link(
    db_session, test_clinic, test_patient, monkeypatch
):
    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )

    # 1. online_booking module not active in registry
    orig_is_active = module_registry.is_active
    monkeypatch.setattr(
        module_registry,
        "is_active",
        lambda name: False if name == "online_booking" else orig_is_active(name),
    )
    ctx = {"appointment_id": str(visit.id)}
    await manage_links.prepare_whatsapp_manage_link(
        db_session, test_clinic.id, test_patient.id, "appointment_confirmation", ctx
    )
    assert ctx["appointment_manage_url"] == ""
    monkeypatch.undo()

    # 2. production environment without APPOINTMENT_LINK_SECRET_KEY
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(app_settings, "APPOINTMENT_LINK_SECRET_KEY", "")
    ctx2 = {"appointment_id": str(visit.id)}
    await manage_links.prepare_whatsapp_manage_link(
        db_session, test_clinic.id, test_patient.id, "appointment_confirmation", ctx2
    )
    assert ctx2["appointment_manage_url"] == ""


@pytest.mark.asyncio
async def test_database_error_in_prepare_uses_savepoint_and_delivers_clean_draft(
    db_session, test_clinic, test_patient, monkeypatch, caplog
):
    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )

    async def failing_prepare(session, *args, **kwargs):
        await session.execute(text("SELECT * FROM table_that_does_not_exist_el"))

    monkeypatch.setattr(
        "app.modules.whatsapp_manual.adapter.prepare_whatsapp_manage_link",
        failing_prepare,
    )

    with caplog.at_level(logging.ERROR, logger="app.modules.whatsapp_manual.adapter"):
        result = await ManualWhatsAppAdapter().send(
            db_session,
            OutboundMessage(
                channel=Channel.WHATSAPP,
                to_address=TEST_MOBILE,
                clinic_id=test_clinic.id,
                patient_id=test_patient.id,
                template_key="appointment_confirmation",
                locale="es",
                body_text=CONFIRMATION_TEMPLATE,
                context=_appointment_context(
                    test_clinic, visit, appointment_manage_url="https://spoof.invalid/bad"
                ),
            ),
        )

    assert result.status == SendStatus.DEFERRED
    assert result.body_text is not None
    assert "spoof.invalid" not in result.body_text
    assert "/p/booking/manage/" not in result.body_text
    assert "cancelarla o cambiarla" not in result.body_text
    assert "\n\n\n" not in result.body_text
    assert any(
        r.name == "app.modules.whatsapp_manual.adapter" and r.exc_info for r in caplog.records
    )
    # Outer transaction is still healthy after savepoint rollback
    assert await db_session.scalar(text("SELECT 1")) == 1


@pytest.mark.asyncio
async def test_retry_from_messages_generates_manage_link(
    client, auth_headers, db_session, test_clinic, test_patient
):
    headers = {**auth_headers, "X-Clinic-Id": str(test_clinic.id)}
    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )

    failed_row = CommunicationMessage(
        clinic_id=test_clinic.id,
        patient_id=test_patient.id,
        channel="whatsapp",
        direction="outbound",
        message_kind="template",
        to_address=TEST_MOBILE,
        template_key="appointment_confirmation",
        status="failed",
        attempts=1,
        max_attempts=5,
        error_message="temporary failure",
        context_data=_appointment_context(test_clinic, visit),
    )
    db_session.add(failed_row)
    await db_session.commit()

    retry_resp = await client.post(
        f"/api/v1/notifications/messages/{failed_row.id}/retry",
        headers=headers,
    )
    assert retry_resp.status_code == 200, retry_resp.text
    assert retry_resp.json()["data"]["status"] == "queued"

    assert await NotificationGateway.dispatch_outbox(db_session) == 1
    await db_session.refresh(failed_row)
    assert failed_row.status == "awaiting_manual"
    link = _extract_manage_url(failed_row.body_text or "")
    assert link is not None
    assert len(link) <= 150
    token, intent = _extract_token(link)
    assert intent == "change"
    assert len(token) == 44 and "." not in token
    parsed_id, mac = manage.parse_compact(token)
    assert parsed_id == visit.id
    manage.verify_compact_mac(test_clinic.id, visit.id, visit.start_time, mac)


@pytest.mark.asyncio
async def test_non_confirmation_non_reminder_types_never_get_manage_link(
    db_session, test_clinic, test_patient
):
    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )

    for key in ("appointment_cancelled", "welcome", "budget_sent"):
        ctx = {
            "appointment_id": str(visit.id),
            "appointment_manage_url": "https://spoof.invalid/bad",
        }
        await manage_links.prepare_whatsapp_manage_link(
            db_session, test_clinic.id, test_patient.id, key, ctx
        )
        assert "appointment_manage_url" not in ctx


@pytest.mark.asyncio
async def test_whatsapp_consent_gate_remains_enforced(db_session, test_clinic, test_patient):
    _, _, visit = await _setup_clinic_world(
        db_session,
        test_clinic,
        test_patient,
        wa_manage_enabled=True,
        with_consent=False,
    )

    row = await NotificationGateway.enqueue(
        db_session,
        test_clinic.id,
        "appointment_confirmation",
        context=_appointment_context(test_clinic, visit),
        patient_id=test_patient.id,
        channels=["whatsapp"],
        force_send=True,
    )
    assert row is not None
    assert row.status == "skipped"
    assert (row.context_data or {}).get("channel_reasons", {}).get("whatsapp") == (
        "whatsapp_consent_required"
    )


@pytest.mark.asyncio
async def test_email_channel_unchanged(db_session, test_clinic, test_patient, monkeypatch):
    from app.core.email import email_service
    from app.core.email.providers.base import EmailResult, EmailStatus

    _, _, visit = await _setup_clinic_world(
        db_session, test_clinic, test_patient, wa_manage_enabled=True
    )
    captured = []

    async def capture(message, **kwargs):
        captured.append(message)
        return EmailResult(status=EmailStatus.SUCCESS, provider="test")

    monkeypatch.setattr(email_service, "send", capture)
    msg = OutboundMessage(
        channel=Channel.EMAIL,
        to_address="paciente@ejemplo.invalid",
        clinic_id=test_clinic.id,
        patient_id=test_patient.id,
        template_key="appointment_confirmation",
        locale="es",
        context=_appointment_context(test_clinic, visit),
    )
    result = await EmailAdapter().send(db_session, msg)
    assert result.is_sent
    (sent_email,) = captured
    assert "&amp;i=cancel" in sent_email.body_html or "&i=cancel" in sent_email.body_html
    assert "&amp;i=change" in sent_email.body_html or "&i=change" in sent_email.body_html
