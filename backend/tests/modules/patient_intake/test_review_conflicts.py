"""Conflict decisions must be explicit and scoped to selected changes."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.auth.models import ClinicMembership
from app.modules.patient_intake import service
from app.modules.patient_intake.schemas import AdministrativeReview, ClinicalReview, SignedAnswers
from app.modules.patients_clinical.service import PatientsClinicalService as Clinical

from .test_intake import issue


async def signed(db, clinic, patient, user_id):
    intake = await issue(db, clinic, patient, user_id)
    answers = SignedAnswers.model_validate(
        {
            "contact": {"phone": "600000000", "first_name": "Marta Demo"},
            "health": {"context": {"is_on_anticoagulants": True}, "allergies": [{"name": "Demo"}]},
            "acknowledged_notice": True,
        }
    )
    await service.record_signed_submission(db, clinic.id, intake.id, answers, datetime.now(UTC))
    return intake


@pytest.fixture(name="desk")
async def reviewer(db_session, test_clinic):
    return await db_session.scalar(
        select(ClinicMembership).where(ClinicMembership.clinic_id == test_clinic.id)
    )


@pytest.mark.parametrize("current", [None, "600000001"])
async def test_contact_conflict_requires_confirmation(
    db_session, test_clinic, test_patient, desk, current
):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    test_patient.phone = current
    test_patient.updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.flush()
    with pytest.raises(HTTPException) as exc:
        await service.review_admin(
            db_session,
            test_clinic.id,
            intake.id,
            desk.user_id,
            AdministrativeReview(fields={"phone", "first_name"}),
        )
    assert exc.value.status_code == 409
    assert exc.value.detail == {"code": "contact_conflict", "fields": ["first_name", "phone"]}
    assert test_patient.phone == current
    assert intake.administrative_review is None
    await service.review_admin(
        db_session,
        test_clinic.id,
        intake.id,
        desk.user_id,
        AdministrativeReview(
            fields={"phone"}, overwrite={"phone"}, seen_updated_at=test_patient.updated_at
        ),
    )
    assert test_patient.phone == "600000000"


async def test_unselected_conflict_and_empty_review(db_session, test_clinic, test_patient, desk):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    test_patient.phone = None
    test_patient.updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.flush()
    await service.review_admin(
        db_session, test_clinic.id, intake.id, desk.user_id, AdministrativeReview()
    )
    assert test_patient.phone is None
    assert intake.administrative_review is not None
    with pytest.raises(HTTPException) as exc:
        await service.review_clinical(
            db_session, uuid4(), intake.id, desk.user_id, ClinicalReview()
        )
    assert exc.value.status_code == 404


async def test_clinical_conflict_and_mark_without_applying(
    db_session, test_clinic, test_patient, desk
):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    context = await Clinical.upsert_medical_context(
        db_session, test_clinic.id, test_patient.id, {"is_on_anticoagulants": False}, desk.user_id
    )
    context.last_updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.flush()
    with pytest.raises(HTTPException) as exc:
        await service.review_clinical(
            db_session,
            test_clinic.id,
            intake.id,
            desk.user_id,
            ClinicalReview(fields={"is_on_anticoagulants"}, allergies={0: "high"}),
        )
    assert exc.value.detail == {"code": "clinical_conflict", "fields": ["is_on_anticoagulants"]}
    assert not context.is_on_anticoagulants
    assert await Clinical.list_allergies(db_session, test_clinic.id, test_patient.id) == []
    result = await service.review_clinical(
        db_session, test_clinic.id, intake.id, desk.user_id, ClinicalReview()
    )
    assert result is None
    assert not context.is_on_anticoagulants
    assert intake.clinical_review is not None


async def test_clinical_confirm_and_equal_value(db_session, test_clinic, test_patient, desk):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    context = await Clinical.upsert_medical_context(
        db_session, test_clinic.id, test_patient.id, {"is_on_anticoagulants": False}, desk.user_id
    )
    context.last_updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.flush()
    await service.review_clinical(
        db_session,
        test_clinic.id,
        intake.id,
        desk.user_id,
        ClinicalReview(
            fields={"is_on_anticoagulants"},
            overwrite={"is_on_anticoagulants"},
            seen_updated_at=context.last_updated_at,
        ),
    )
    assert context.is_on_anticoagulants


async def test_http_conflict_exposes_field_list(
    client, db_session, auth_headers, test_clinic, test_patient, desk
):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    test_patient.phone = None
    test_patient.updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.commit()
    response = await client.post(
        f"/api/v1/patient_intake/intakes/{intake.id}/admin",
        headers={**auth_headers, "X-Clinic-Id": str(test_clinic.id)},
        json={"fields": ["phone"]},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "contact_conflict", "fields": ["phone"]}
    await db_session.refresh(intake)
    assert intake.administrative_review is None


async def test_empty_clinical_value_conflicts_and_equal_value_does_not(
    db_session, test_clinic, test_patient, desk
):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    intake.answers = {
        **intake.answers,
        "health": {
            **intake.answers["health"],
            "context": {"is_on_anticoagulants": True, "smoking_frequency": "occasional"},
        },
    }
    context = await Clinical.upsert_medical_context(
        db_session, test_clinic.id, test_patient.id, {"is_on_anticoagulants": True}, desk.user_id
    )
    context.last_updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.flush()
    with pytest.raises(HTTPException) as exc:
        await service.review_clinical(
            db_session,
            test_clinic.id,
            intake.id,
            desk.user_id,
            ClinicalReview(fields={"is_on_anticoagulants", "smoking_frequency"}),
        )
    assert exc.value.detail == {"code": "clinical_conflict", "fields": ["smoking_frequency"]}
    assert context.smoking_frequency is None
    await service.review_clinical(
        db_session,
        test_clinic.id,
        intake.id,
        desk.user_id,
        ClinicalReview(
            fields={"is_on_anticoagulants", "smoking_frequency"},
            overwrite={"smoking_frequency"},
            seen_updated_at=context.last_updated_at,
        ),
    )
    assert context.smoking_frequency == "occasional"


async def test_confirmed_overwrite_is_refused_if_record_moved_after_opening(
    db_session, test_clinic, test_patient, desk
):
    intake = await signed(db_session, test_clinic, test_patient, desk.user_id)
    test_patient.phone = "600000001"
    test_patient.updated_at = intake.signed_at + timedelta(seconds=1)
    context = await Clinical.upsert_medical_context(
        db_session, test_clinic.id, test_patient.id, {"is_on_anticoagulants": False}, desk.user_id
    )
    context.last_updated_at = intake.signed_at + timedelta(seconds=1)
    await db_session.flush()
    seen_record = test_patient.updated_at
    seen_context = context.last_updated_at
    # Somebody edits both after the reviewer opened the screen.
    test_patient.updated_at = seen_record + timedelta(seconds=5)
    context.last_updated_at = seen_context + timedelta(seconds=5)
    await db_session.flush()
    for call, review in (
        (
            service.review_admin,
            AdministrativeReview(
                fields={"phone"}, overwrite={"phone"}, seen_updated_at=seen_record
            ),
        ),
        (
            service.review_clinical,
            ClinicalReview(
                fields={"is_on_anticoagulants"},
                overwrite={"is_on_anticoagulants"},
                seen_updated_at=seen_context,
            ),
        ),
        (
            service.review_admin,
            AdministrativeReview(fields={"phone"}, overwrite={"phone"}),
        ),
    ):
        with pytest.raises(HTTPException) as exc:
            await call(db_session, test_clinic.id, intake.id, desk.user_id, review)
        assert exc.value.status_code == 409
        assert exc.value.detail == {"code": "record_changed_again"}
    assert test_patient.phone == "600000001"
    assert context.is_on_anticoagulants is False
    assert intake.administrative_review is None
    assert intake.clinical_review is None
