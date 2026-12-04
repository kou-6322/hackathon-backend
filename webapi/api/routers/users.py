from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import authenticate_user
from api.database import get_db
from api.models import User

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