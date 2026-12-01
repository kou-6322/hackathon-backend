from fastapi import APIRouter
from openai import OpenAI
from contextlib import asynccontextmanager
import os
from sqlalchemy.ext.asyncio import AsyncSession
from api.schemas import ChatRequest, ChatResponse, ChatLogResponse
from api.models import Chat
from api.database import get_db, Base
from sqlalchemy import select
from fastapi import Depends

router = APIRouter()
@router.get("/hello")
def get_hello() -> dict[str, str]:
    return {"message": "Hello World!"}