"""Non-secret, clinic-wide Home card preferences."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator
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


def _unique(ids: list[str]) -> list[str]:
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate card id")
    return ids


CardList = Annotated[list[CardId], Field(max_length=60), AfterValidator(_unique)]


class HomeLayoutV1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    order: CardList
    hidden: CardList


class Card(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: CardId
    w: Literal[3, 4, 6, 8, 9, 12]
    h: Literal[1, 2] | None = None

    @field_validator("w", mode="before")
    @classmethod
    def integer_width(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Width must be an integer")
        return value

    @field_validator("h", mode="before")
    @classmethod
    def integer_height(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Height must be an integer")
        return value


class HomeLayoutV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[2]
    items: Annotated[list[Card], Field(max_length=60)]
    hidden: CardList

    @field_validator("items")
    @classmethod
    def unique_items(cls, items: list[Card]) -> list[Card]:
        _unique([item.id for item in items])
        return items


HomeLayout = HomeLayoutV1 | HomeLayoutV2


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
        ui["home_layout"] = layout.model_dump(exclude_none=True)
    if ui:
        settings["ui"] = ui
    else:
        settings.pop("ui", None)
    clinic.settings = settings
    await db.commit()


@router.put("/home", response_model_exclude_none=True)
async def save_home(
    layout: HomeLayout,
    ctx: Annotated[ClinicContext, Depends(get_clinic_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApiResponse[HomeLayout]:
    await _write_layout(db, ctx, layout)
    return ApiResponse(data=layout)


@router.delete("/home")
async def reset_home(
    ctx: Annotated[ClinicContext, Depends(get_clinic_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApiResponse[None]:
    await _write_layout(db, ctx, None)
    return ApiResponse(data=None)
