from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Literal

from api.auth import authenticate_user
from api.database import get_db
from api.models import Item, User

from sqlalchemy.exc import IntegrityError
from api.models import Item, Purchase, User

router = APIRouter(prefix="/items", tags=["items"])


class ItemNewRequest(BaseModel):
    name: str
    description: str
    price: int
    category_id: int
    image_url: str
    condition: Literal["new", "like_new", "good", "fair", "poor"]


class ItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str 
    price: int
    category_id: int
    image_url: str
    condition: str
    created_at: datetime
    seller_id: int
    status: str

class PurchaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    buyer_id: int
    price: int
    created_at: datetime


@router.post("", response_model=ItemResponse, status_code=201)
async def create_item(
    body: ItemNewRequest,
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db),
):

    result = await db.execute(select(User).where(User.firebase_uid == uid))
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    else:
        item = Item(
            seller_id=user.id,
            name=body.name,
            description=body.description,
            price=body.price,
            category_id=body.category_id,
            image_url=body.image_url,
            condition=body.condition,
        )
        db.add(item)

    await db.commit()
    await db.refresh(item)
    return item

@router.get((""), response_model=list[ItemResponse], status_code=200)
async def get_items(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Item).where(Item.status == "on_sale").order_by(Item.created_at.desc()))
    items = result.scalars().all()
    return items

@router.get(("/{item_id}"), response_model=ItemResponse, status_code=200)
async def get_item(item_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Item).where(Item.id == item_id))
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@router.post("/{item_id}/purchase", response_model=PurchaseResponse, status_code=201)
async def purchase_item(
    item_id: int,
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db),
):
    buyer = await db.scalar(select(User).where(User.firebase_uid == uid))
    if buyer is None:
        raise HTTPException(status_code=404, detail="User not found")

    item = await db.scalar(select(Item).where(Item.id == item_id).with_for_update())
    if item is None or item.status == "deleted":
        raise HTTPException(status_code=404, detail="Item not found")
    if item.seller_id == buyer.id:
        raise HTTPException(status_code=400, detail="You cannot buy your own item")
    if item.status != "on_sale":
        raise HTTPException(status_code=409, detail="Item already sold")

    item.status = "sold"
    purchase = Purchase(item_id=item.id, buyer_id=buyer.id, price=item.price)
    db.add(purchase)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Item already sold")

    await db.refresh(purchase)
    return purchase