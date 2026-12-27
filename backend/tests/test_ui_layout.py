"""Clinic-wide Home preferences. IDs are the case-sensitive module registrations."""

import asyncio

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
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


V2 = {
    "version": 2,
    "items": [{"id": name, "w": [4, 6, 8, 12][i % 4]} for i, name in enumerate(CARDS)],
    "hidden": [CARDS[0], CARDS[5]],
}

V2_DRAG = {
    "version": 2,
    "items": [
        {"id": CARDS[0], "w": 3},
        {"id": CARDS[1], "w": 4, "h": 1},
        {"id": CARDS[2], "w": 3, "h": 2},
        {"id": CARDS[3], "w": 9},
        {"id": CARDS[4], "w": 6, "h": 1},
        {"id": CARDS[5], "w": 6},
        {"id": CARDS[6], "w": 8, "h": 2},
        {"id": CARDS[7], "w": 4},
        {"id": CARDS[8], "w": 12},
    ],
    "hidden": [CARDS[2]],
}


async def settings(client: AsyncClient, headers: dict) -> dict:
    response = await client.get("/api/v1/auth/clinics", headers=headers)
    assert response.status_code == 200
    return response.json()["data"][0]["settings"]


@pytest.mark.parametrize("payload", [PAYLOAD, V2, V2_DRAG])
@pytest.mark.parametrize("extra", [{}, {"ui": {"other": True}}])
async def test_nine_cards_round_trip(
    client: AsyncClient,
    auth_headers: dict,
    test_clinic: Clinic,
    db_session: AsyncSession,
    extra: dict,
    payload: dict,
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
    response = await client.put(URL, headers=auth_headers, json=payload)
    assert response.status_code == 200
    layout = {"version": 1, **payload}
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
    for body in (PAYLOAD, V2):
        assert (await client.put(URL, headers=auth_headers, json=body)).status_code == 403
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
    for body in (PAYLOAD, V2):
        assert (await client.put(target, headers=headers, json=body)).status_code == 403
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


async def test_invalid_v2(client: AsyncClient, auth_headers: dict, test_clinic: Clinic) -> None:
    before = await settings(client, auth_headers)
    card = {"id": "test", "w": 4}
    for invalid in (
        *[
            {"items": [{"id": "test", "w": w}]}
            for w in [0, 2, 5, 7, 10, 11, 13, "4", 4.0, True, None]
        ],
        *[
            {"items": [{"id": "test", "w": 4, "h": h}]}
            for h in [0, -1, 3, "1", 1.0, True, False, None]
        ],
        {"items": [{"id": "test", "w": 4, "extra": 1}]},
        {"items": [card, card]},
        {"items": [{"id": "a/b", "w": 4}]},
        {"items": [{"id": str(i), "w": 4} for i in range(61)]},
        {"hidden": ["a", "a"]},
        {"hidden": ["?"]},
        {"hidden": list(map(str, range(61)))},
        {"version": 3},
        {"order": []},
    ):
        response = await client.put(URL, headers=auth_headers, json={**V2, **invalid})
        assert response.status_code == 422, invalid
    assert await settings(client, auth_headers) == before


async def test_waits_for_clinic_lock_and_merges_latest_settings(
    client: AsyncClient, auth_headers: dict, test_clinic: Clinic, db_session: AsyncSession
) -> None:
    # A second PostgreSQL session holds the row until the request is actually blocked.
    async with AsyncSession(db_session.bind, expire_on_commit=False) as writer:
        await writer.execute(
            update(Clinic)
            .where(Clinic.id == test_clinic.id)
            .values(settings={"billing": {"days": 7}})
        )
        request = asyncio.create_task(client.put(URL, headers=auth_headers, json=V2))
        try:
            async with asyncio.timeout(10):
                while not await writer.scalar(
                    text(
                        "SELECT EXISTS (SELECT FROM pg_stat_activity WHERE "
                        "pg_backend_pid() = ANY(pg_blocking_pids(pid)) AND query ILIKE '%FOR UPDATE%')"
                    )
                ):
                    await writer.execute(text("SELECT pg_stat_clear_snapshot()"))
                    await asyncio.sleep(0.02)
        finally:
            await writer.commit()
            response = await request
    assert response.status_code == 200
    assert await settings(client, auth_headers) == {
        "billing": {"days": 7},
        "ui": {"home_layout": V2},
    }
