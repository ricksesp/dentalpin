"""Signed cancel / change links for patient appointment emails (#1727).

Built at delivery, like the calendar data: a queued email or a retry from the
Messages page always gets a link that matches the appointment as it is now.
The optional ``online_booking`` module owns the token; this module only asks
for the URLs, so notifications keeps no dependency on it.
"""

from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plugins import module_registry
from app.modules.agenda.models import Appointment

from .models import ClinicNotificationSettings

LINK_KEYS = ("appointment_cancel_url", "appointment_change_url")
WHATSAPP_LINK_KEY = "appointment_manage_url"
WHATSAPP_SETTING_KEY = "appointment_manage_link_whatsapp"
MANAGE_LINK_TYPES = frozenset({"appointment_confirmation", "appointment_reminder"})
_TYPES = MANAGE_LINK_TYPES
_NON_PUBLIC_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_NON_PUBLIC_SUFFIXES = (".int", ".local", ".internal")


def _is_public_whatsapp_url(url: str) -> bool:
    """Reject hosts that patients cannot reach from outside the clinic network."""
    host = (urlsplit(url).hostname or "").rstrip(".").lower()
    if not host or host in _NON_PUBLIC_HOSTS:
        return False
    return not host.endswith(_NON_PUBLIC_SUFFIXES)


async def prepare_manage_links(
    db: AsyncSession, clinic_id: UUID, patient_id: UUID | None, key: str, context: dict
) -> None:
    """Fill the link variables of a *copy* of the context. Never trust a caller's value."""
    for name in LINK_KEYS:
        context.pop(name, None)
    if key not in _TYPES or patient_id is None or not module_registry.is_active("online_booking"):
        return
    provider = getattr(module_registry.get("online_booking"), "get_appointment_links", None)
    if provider is None:
        return
    try:
        appointment_id = UUID(str(context.get("appointment_id")))
    except ValueError:
        return
    appointment = await db.scalar(
        select(Appointment).where(
            Appointment.id == appointment_id,
            Appointment.clinic_id == clinic_id,
            Appointment.patient_id == patient_id,
        )
    )
    if appointment is not None:
        context.update(await provider(db, appointment))


async def prepare_whatsapp_manage_link(
    db: AsyncSession, clinic_id: UUID, patient_id: UUID | None, key: str, context: dict
) -> None:
    """Fill ``appointment_manage_url`` on a *copy* of a manual WhatsApp context (#1950).

    Always overwrites any caller-supplied value. Leaves the variable as ``""`` on
    eligible appointment types so Jinja's ``StrictUndefined`` evaluates
    ``{% if appointment_manage_url %}`` safely when no link can be minted.
    """
    if key not in MANAGE_LINK_TYPES:
        context.pop(WHATSAPP_LINK_KEY, None)
        return
    context[WHATSAPP_LINK_KEY] = ""
    if patient_id is None or not module_registry.is_active("online_booking"):
        return
    provider = getattr(module_registry.get("online_booking"), "get_appointment_links", None)
    if provider is None:
        return
    try:
        appointment_id = UUID(str(context.get("appointment_id")))
    except ValueError:
        return
    appointment = await db.scalar(
        select(Appointment)
        .join(
            ClinicNotificationSettings,
            ClinicNotificationSettings.clinic_id == Appointment.clinic_id,
        )
        .where(
            Appointment.id == appointment_id,
            Appointment.clinic_id == clinic_id,
            Appointment.patient_id == patient_id,
            ClinicNotificationSettings.settings.contains({WHATSAPP_SETTING_KEY: {"enabled": True}}),
        )
        .execution_options(populate_existing=True)
    )
    if appointment is None:
        return
    links = await provider(db, appointment, compact=True)
    url = links.get(WHATSAPP_LINK_KEY) or links.get("appointment_change_url") or ""
    if url and _is_public_whatsapp_url(url):
        context[WHATSAPP_LINK_KEY] = url
