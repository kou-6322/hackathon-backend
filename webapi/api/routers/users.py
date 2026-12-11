from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import authenticate_user
from api.database import get_db
from api.models import User

from api.models import Item, Purchase, User
from api.routers.items import ItemResponse

router = APIRouter(prefix="/users", tags=["users"])


class UserMeRequest(BaseModel):
    name: str | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    firebase_uid: str
    last_login_at: datetime | None
    created_at: datetime


@router.post("/me", response_model=UserResponse)
async def upsert_me(
    body: UserMeRequest | None = None,
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db),
):

    result = await db.execute(select(User).where(User.firebase_uid == uid))
    user = result.scalar_one_or_none()

    now = datetime.utcnow()
    if user is None:
        user = User(
            firebase_uid=uid,
            name=body.name if body else None,
            last_login_at=now,
        )
        db.add(user)
    else:
        user.last_login_at = now

    await db.commit()
    await db.refresh(user)
    return user

# 自分のユーザー情報を見るだけ（ログイン日時は更新しない）。商品詳細で「自分の商品か」を判定するのに使う
@router.get("/me", response_model=UserResponse)
async def get_me(
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.scalar(select(User).where(User.firebase_uid == uid))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.get("/me/purchases", response_model=list[ItemResponse])
async def get_my_purchases(
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.scalar(select(User).where(User.firebase_uid == uid))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    result = await db.execute(
        select(Item)
        .join(Purchase, Purchase.item_id == Item.id)
        .where(Purchase.buyer_id == user.id)
        .order_by(Purchase.created_at.desc())
    )
    return result.scalars().all()

@router.get("/me/items", response_model=list[ItemResponse])
async def get_my_items(
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db)
):
    user = await db.scalar(select(User).where(User.firebase_uid == uid))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    items = await db.execute(select(Item).where(Item.seller_id == user.id).order_by(Item.created_at.desc()))
    return items.scalars().all()

from api.models import Notification  

class NotificationResponse(BaseModel):
    id: int
    item_id: int
    item_name: str
    reason: str
    is_read: bool
    created_at: datetime


@router.get("/me/notifications", response_model=list[NotificationResponse])
async def get_notifications(uid: str = Depends(authenticate_user), db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.firebase_uid == uid))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    rows = (await db.execute(
        select(Notification, Item.name)
        .join(Item, Notification.item_id == Item.id)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
    )).all()
    return [
        NotificationResponse(
            id=n.id, item_id=n.item_id, item_name=name,
            reason=n.reason, is_read=n.is_read, created_at=n.created_at,
        )
        for n, name in rows
    ]