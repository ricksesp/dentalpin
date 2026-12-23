"""API for production settlement inputs."""

from collections.abc import Awaitable, Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.dependencies import ClinicContext, get_clinic_context, require_permission
from app.core.schemas import ApiResponse
from app.database import get_db
from app.modules.payments.payout_service import (
    DuplicatePayoutRateError,
    PayoutNotFoundError,
    ProductionPayoutService,
)


class PayoutRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                response = await handler(request)
            except PayoutNotFoundError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except DuplicatePayoutRateError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


router = APIRouter(prefix="/payments/production-by-professional", route_class=PayoutRoute)
Clinic = Annotated[ClinicContext, Depends(get_clinic_context)]
ReadAccess = Annotated[None, Depends(require_permission("reports.production.read"))]
ManageAccess = Annotated[None, Depends(require_permission("reports.production.manage"))]
Database = Annotated[AsyncSession, Depends(get_db)]


class RateCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    percent: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]


class RateCreate(RateCorrection):
    professional_id: UUID
    effective_from: date


class RateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    professional_id: UUID
    percent: Decimal
    effective_from: date
    created_by: UUID
    created_at: datetime
    updated_by: UUID | None
    updated_at: datetime | None


class ProfessionalRates(BaseModel):
    professional_id: UUID
    professional_name: str
    can_add: bool
    rates: list[RateResponse]


class LabChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: Annotated[Decimal, Field(max_digits=12, decimal_places=2)]
    note: Annotated[str | None, Field(max_length=160)] = None


class LabResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    amount: Decimal
    note: str | None
    created_by: UUID
    created_at: datetime
    updated_by: UUID | None
    updated_at: datetime | None


class LabEntries(BaseModel):
    entries: list[LabResponse]
    total: Decimal


@router.get("/rates", response_model=ApiResponse[list[ProfessionalRates]])
async def list_rates(
    ctx: Clinic, db: Database, _: ReadAccess
) -> ApiResponse[list[ProfessionalRates]]:
    groups = await ProductionPayoutService.professionals(db, ctx.clinic_id)
    return ApiResponse(
        data=[
            ProfessionalRates(
                professional_id=professional_id,
                professional_name=name,
                can_add=can_add,
                rates=[RateResponse.model_validate(rate) for rate in rates],
            )
            for professional_id, name, can_add, rates in groups
        ]
    )


@router.post("/rates", response_model=ApiResponse[RateResponse], status_code=201)
async def add_rate(
    payload: RateCreate, ctx: Clinic, db: Database, _: ManageAccess
) -> ApiResponse[RateResponse]:
    rate = await ProductionPayoutService.create_rate(
        db,
        ctx.clinic_id,
        ctx.user_id,
        payload.professional_id,
        payload.effective_from,
        payload.percent,
    )
    return ApiResponse(data=RateResponse.model_validate(rate))


@router.patch("/rates/{rate_id}", response_model=ApiResponse[RateResponse])
async def correct_rate(
    rate_id: UUID, payload: RateCorrection, ctx: Clinic, db: Database, _: ManageAccess
) -> ApiResponse[RateResponse]:
    rate = await ProductionPayoutService.correct_rate(
        db, ctx.clinic_id, ctx.user_id, rate_id, payload.percent
    )
    return ApiResponse(data=RateResponse.model_validate(rate))


@router.get("/works/{work_id}/lab", response_model=ApiResponse[LabEntries])
async def list_lab(
    work_id: UUID, ctx: Clinic, db: Database, _: ReadAccess
) -> ApiResponse[LabEntries]:
    entries, total = await ProductionPayoutService.lab_entries(db, ctx.clinic_id, work_id)
    return ApiResponse(
        data=LabEntries(
            entries=[LabResponse.model_validate(entry) for entry in entries], total=total
        )
    )


@router.post("/works/{work_id}/lab", response_model=ApiResponse[LabResponse], status_code=201)
async def add_lab(
    work_id: UUID, payload: LabChange, ctx: Clinic, db: Database, _: ManageAccess
) -> ApiResponse[LabResponse]:
    entry = await ProductionPayoutService.create_lab_entry(
        db, ctx.clinic_id, ctx.user_id, work_id, payload.amount, payload.note
    )
    return ApiResponse(data=LabResponse.model_validate(entry))


@router.patch("/works/{work_id}/lab/{entry_id}", response_model=ApiResponse[LabResponse])
async def update_lab(
    work_id: UUID, entry_id: UUID, payload: LabChange, ctx: Clinic, db: Database, _: ManageAccess
) -> ApiResponse[LabResponse]:
    entry = await ProductionPayoutService.update_lab_entry(
        db, ctx.clinic_id, ctx.user_id, work_id, entry_id, payload.amount, payload.note
    )
    return ApiResponse(data=LabResponse.model_validate(entry))


@router.delete("/works/{work_id}/lab/{entry_id}", status_code=204)
async def delete_lab(
    work_id: UUID, entry_id: UUID, ctx: Clinic, db: Database, _: ManageAccess
) -> Response:
    await ProductionPayoutService.delete_lab_entry(
        db, ctx.clinic_id, ctx.user_id, work_id, entry_id
    )
    return Response(status_code=204)
