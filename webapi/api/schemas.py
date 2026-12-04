from pydantic import BaseModel, Field, ConfigDict
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncSession


class ChatRequest(BaseModel):
    question: str

class   ChatResponse(BaseModel):
    response: str
    model_config = ConfigDict(from_attributes=True)


class ChatLogResponse(BaseModel):
    id: int
    question: str
    answer: str
    model_config = ConfigDict(from_attributes=True)
