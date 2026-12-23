import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import settings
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
    allow_origins=sorted(settings.browser_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Never echo a malformed request body, password or reset token.
    details = [
        {key: error[key] for key in ("loc", "msg", "type")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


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



