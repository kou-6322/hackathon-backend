from fastapi import Header, HTTPException, FastAPI
from api.routers import chats, hello
from api.database import lifespan
from api.routers import users
from api.routers import items
import os
from fastapi.middleware.cors import CORSMiddleware
    
app = FastAPI(lifespan=lifespan)
origins = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)



app.include_router(chats.router)
app.include_router(hello.router)
app.include_router(users.router)
app.include_router(items.router)