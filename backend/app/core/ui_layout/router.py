"""Non-secret, clinic-wide Home card preferences."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.dependencies import ClinicContext, get_clinic_context, require_permission
from app.core.auth.models import Clinic
from app.core.schemas import ApiResponse
from app.database import get_db

router = APIRouter(
    prefix="/clinic/ui-layout",
    tags=["clinic"],
    dependencies=[Depends(require_permission("admin.clinic.write"))],
)
CardId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.-]{1,100}$")]
CardList = Annotated[list[CardId], Field(max_length=60)]


class HomeLayoutInput(BaseModel):
    order: CardList
    hidden: CardList

    @field_validator("order", "hidden")
    @classmethod
    def unique_ids(cls, ids: list[str]) -> list[str]:
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate card id")
        return ids


class HomeLayout(HomeLayoutInput):
    version: Literal[1] = 1


async def _write_layout(db: AsyncSession, ctx: ClinicContext, layout: HomeLayout | None) -> None:
    # Refresh the instance already loaded by get_clinic_context after taking the lock.
    result = await db.execute(
        select(Clinic)
        .where(Clinic.id == ctx.clinic_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    clinic = result.scalar_one()
    settings = dict(clinic.settings or {})
    ui = dict(settings["ui"]) if isinstance(settings.get("ui"), dict) else {}
    if layout is None:
        ui.pop("home_layout", None)
    else:
        ui["home_layout"] = layout.model_dump()
    if ui:
        settings["ui"] = ui
    else:
        settings.pop("ui", None)
    clinic.settings = settings
    await db.commit()


@router.put("/home")
async def save_home(
    data: HomeLayoutInput,
    ctx: Annotated[ClinicContext, Depends(get_clinic_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApiResponse[HomeLayout]:
    layout = HomeLayout(**data.model_dump())
    await _write_layout(db, ctx, layout)
    return ApiResponse(data=layout)


@router.delete("/home")
async def reset_home(
    ctx: Annotated[ClinicContext, Depends(get_clinic_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApiResponse[None]:
    await _write_layout(db, ctx, None)
    return ApiResponse(data=None)
