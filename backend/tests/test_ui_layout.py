"""Clinic-wide Home preferences. IDs are the case-sensitive module registrations."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.models import Clinic, ClinicMembership, User
from app.core.auth.service import create_access_token

URL = "/api/v1/clinic/ui-layout/home"
CARDS = [
    "agenda.dashboard.todayAppointments",
    "agenda.dashboard.inClinicNow",
    "reports.dashboard.overdueHero",
    "agenda.dashboard.todayTimeline",
    "agenda.dashboard.unconfirmed",
    "reports.dashboard.overduePanel",
    "recalls.dashboard.due-overdue",
    "patients.dashboard.recent",
    "reports.dashboard.weekGlance",
]
PAYLOAD = {"order": CARDS, "hidden": [CARDS[1], CARDS[4]]}


async def settings(client: AsyncClient, headers: dict) -> dict:
    response = await client.get("/api/v1/auth/clinics", headers=headers)
    assert response.status_code == 200
    return response.json()["data"][0]["settings"]


@pytest.mark.parametrize("extra", [{}, {"ui": {"other": True}}])
async def test_nine_cards_round_trip(
    client: AsyncClient,
    auth_headers: dict,
    test_clinic: Clinic,
    db_session: AsyncSession,
    extra: dict,
) -> None:
    before = {
        "country": "ES",
        "communication_language": "es",
        "budget_expiry_days": 45,
        "budget_reminder_days": 3,
        "billing": {"default_payment_term_days": 15},
        **extra,
    }
    # Keep a stale ORM object in the session to exercise the locked refresh.
    await db_session.execute(
        update(Clinic)
        .where(Clinic.id == test_clinic.id)
        .values(settings=before)
        .execution_options(synchronize_session=False)
    )
    await db_session.commit()
    response = await client.put(URL, headers=auth_headers, json=PAYLOAD)
    assert response.status_code == 200
    layout = {"version": 1, **PAYLOAD}
    assert response.json()["data"] == layout
    assert await settings(client, auth_headers) == {
        **before,
        "ui": {**before.get("ui", {}), "home_layout": layout},
    }
    for _ in range(2):
        response = await client.delete(URL, headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["data"] is None
        assert await settings(client, auth_headers) == before


async def test_member_can_only_read(
    client: AsyncClient, auth_headers: dict, test_clinic: Clinic, db_session: AsyncSession
) -> None:
    payload = {"order": ["Future", "future"], "hidden": ["Future"]}
    assert (await client.put(URL, headers=auth_headers, json=payload)).status_code == 200
    membership = await db_session.scalar(
        select(ClinicMembership).where(ClinicMembership.clinic_id == test_clinic.id)
    )
    membership.role = "assistant"
    await db_session.commit()
    assert (await client.put(URL, headers=auth_headers, json=PAYLOAD)).status_code == 403
    assert (await client.delete(URL, headers=auth_headers)).status_code == 403
    assert (await settings(client, auth_headers))["ui"]["home_layout"] == {"version": 1, **payload}


async def test_other_clinic(
    client: AsyncClient, auth_headers: dict, test_clinic: Clinic, db_session: AsyncSession
) -> None:
    other = Clinic(name="Other", tax_id="B98765432", address={}, settings={})
    user = User(
        email="other@example.test", first_name="Other", last_name="Admin", password_hash="x"
    )
    db_session.add_all([other, user])
    await db_session.flush()
    db_session.add(ClinicMembership(user_id=user.id, clinic_id=other.id, role="admin"))
    await db_session.commit()
    token = create_access_token(user.id, token_version=user.token_version)
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.put(URL, headers=auth_headers, json=PAYLOAD)).status_code == 200
    assert await settings(client, headers) == {}
    target = f"{URL}?clinic_id={test_clinic.id}"
    assert (await client.put(target, headers=headers, json=PAYLOAD)).status_code == 403
    assert (await client.delete(target, headers=headers)).status_code == 403
    assert (await client.delete(URL, headers=headers)).status_code == 200
    assert (await settings(client, auth_headers))["ui"]["home_layout"]["order"] == CARDS


@pytest.mark.parametrize("field", ["order", "hidden"])
async def test_invalid_lists(
    client: AsyncClient, auth_headers: dict, test_clinic: Clinic, field: str
) -> None:
    before = await settings(client, auth_headers)
    for invalid in ([""], ["a/b"], ["x" * 101], [1], "x", ["a", "a"], list(map(str, range(61)))):
        response = await client.put(URL, headers=auth_headers, json={**PAYLOAD, field: invalid})
        assert response.status_code == 422, invalid
    assert await settings(client, auth_headers) == before
