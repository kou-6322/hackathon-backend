from fastapi import FastAPI
from api.routers import chats, hello
from api.database import lifespan
    
app = FastAPI(lifespan=lifespan)

app.include_router(chats.router)
app.include_router(hello.router)
