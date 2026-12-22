import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware

from .realtime.hub import Hub
from .realtime.postgres_listener import listen
from .routers import auth, bookmark, comment, message, notification, post, realtime, tag, user, vote


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.hub = Hub()
    task = asyncio.create_task(listen(app.state.hub))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(lifespan=lifespan)
app.include_router(realtime.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(realtime.ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(vote.router)
app.include_router(post.router)
app.include_router(user.router)
app.include_router(comment.router)
app.include_router(bookmark.router)
app.include_router(tag.router)
app.include_router(notification.router)
app.include_router(message.router)


@app.get("/", status_code=status.HTTP_200_OK) 
def get_user(): 
    return {
        "name": "Emberly Life API",
        "status": "online",
        "version": "1.0.0"
    }



