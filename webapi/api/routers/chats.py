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
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
@router.post("/chats", response_model=ChatResponse)
async def create_chat(chat_request: ChatRequest, db: AsyncSession = Depends(get_db)):
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "user", "content": chat_request.question},
        ],
    )
    answer = response.choices[0].message.content
    record = Chat(
		question=chat_request.question,
		answer=answer,
    )

    db.add(record)
    await db.commit()
    await db.refresh(record)
    return ChatResponse(response=answer)

@router.get("/chats", response_model=list[ChatLogResponse])
async def get_chats(db: AsyncSession = Depends(get_db)) -> list[ChatLogResponse]:
    statement = select(Chat).order_by(Chat.id.desc())
    result = await db.execute(statement)
    response = result.scalars().all()

    return response