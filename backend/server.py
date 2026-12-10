import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, APIRouter
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
import os
import logging
from pathlib import Path
try:
    from backend.clerk_auth import clerk_router
    from backend.routers.resources import router as resources_router
    from backend.routers.ai import router as ai_router
except ModuleNotFoundError:
    from clerk_auth import clerk_router
    from routers.resources import router as resources_router
    from routers.ai import router as ai_router


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
from lib.db import client, db, ensure_indexes


# Startup runs before the yield, shutdown after it. Add your own setup/teardown here.
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.index_task = asyncio.create_task(ensure_indexes())  # background: a big index build must not block boot
    yield
    app.state.index_task.cancel()  # stop a build still running before its client closes
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()


# Create the main app without a prefix
app = FastAPI(lifespan=lifespan)

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Hello World"}

api_router.include_router(resources_router)
api_router.include_router(ai_router)

@api_router.get("/status")
async def get_status():
    return {"status": "online", "service": "violencewatch-api"}

# Socket.IO lives under /api so the same ingress rule reaches it; mounted before the API router.
from lib.realtime import SOCKET_PATH, asgi_app as socketio_asgi_app
app.mount(SOCKET_PATH, socketio_asgi_app())

# Include the router in the main app
app.include_router(clerk_router)
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)
