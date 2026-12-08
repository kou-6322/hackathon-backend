from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Literal

from api.auth import authenticate_user
from api.database import get_db
from api.models import Item, User

from sqlalchemy.exc import IntegrityError
from api.models import Item, Purchase, User, Category
from api.price import CONDITIONS, describe, gemini_guess, predict_usd
from api.embedding import embed_text, assign_cluster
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
        vec = await embed_text(body.name)
        cluster = assign_cluster(vec)
        item = Item(
            seller_id=user.id,
            name=body.name,
            description=body.description,
            price=body.price,
            category_id=body.category_id,
            image_url=body.image_url,
            condition=body.condition,
            embedding=vec.tolist() ,
            cluster_id=cluster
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

USD_TO_JPY = 150


class PredictPriceRequest(BaseModel):
    name: str
    category_id: int
    condition: Literal["new", "like_new", "good", "fair", "poor"]


class PredictPriceResponse(BaseModel):
    price_usd: float
    price_jpy: int
    low_jpy: int
    high_jpy: int


@router.post("/predict-price", response_model=PredictPriceResponse)
async def predict_price(
    body: PredictPriceRequest,
    uid: str = Depends(authenticate_user),
    db: AsyncSession = Depends(get_db),
):
    # カテゴリを、選ばれたものから親へたどって、c0・c1・c2 にする
    levels = {}
    names = {}
    cat = await db.scalar(select(Category).where(Category.id == body.category_id))
    while cat is not None:
        levels[cat.level] = cat.id
        names[cat.level] = cat.name_en
        cat = await db.scalar(select(Category).where(Category.id == cat.parent_id)) if cat.parent_id else None
    cat_path = " > ".join(names.get(lv, "?") for lv in (0, 1, 2))

    cond_id, cond_name = CONDITIONS[body.condition]

    vec = await embed_text(body.name)
    gemini_usd = await gemini_guess(describe(body.name, cat_path, cond_name))
    usd = predict_usd(vec, cond_id, levels.get(0), levels.get(1), levels.get(2), gemini_usd)

    jpy = usd * USD_TO_JPY
    return PredictPriceResponse(
        price_usd=round(usd, 2),
        price_jpy=int(round(jpy, -1)),
        low_jpy=int(round(jpy * 0.7, -1)),
        high_jpy=int(round(jpy * 1.4, -1)),
    )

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

@router.get("/{item_id}/similar", response_model=list[ItemResponse])
async def get_similar(
    item_id: int,
    db: AsyncSession = Depends(get_db)
):
    item = await db.scalar(select(Item).where(Item.id == item_id))
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    cluster_id = item.cluster_id
    if item.embedding is None: return []
    vec = np.array(item.embedding, dtype=np.float32)
    clusters = (await db.execute(select(Item).where(Item.cluster_id == cluster_id, Item.id != item_id, Item.status == "on_sale"))).scalars().all()
    clusters = [c for c in clusters if c.embedding is not None]
    if not clusters:
        return []
    vecs = np.array([c.embedding for c in clusters], dtype=np.float32)
    distances = np.linalg.norm(vecs - vec, axis=1)
    order = np.argsort(distances)[:8]
    results = [clusters[i] for i in order]
    return results