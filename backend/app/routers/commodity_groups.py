from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models import CommodityGroup, User
from app.schemas.requests import CommodityGroupOut
from app.services.commodity_rules import offered_groups, organization_settings

router = APIRouter(prefix="/commodity-groups", tags=["commodity-groups"])


@router.get("", response_model=list[CommodityGroupOut])
def list_commodity_groups(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[CommodityGroupOut]:
    groups = db.scalars(select(CommodityGroup).order_by(CommodityGroup.id))
    return [
        CommodityGroupOut.model_validate(g)
        for g in offered_groups(groups, organization_settings(db, user.id))
    ]
