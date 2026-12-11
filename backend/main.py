from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import get_settings
from backend.database import close_database_connection, connect_to_database
from backend.routes.apply import cancel_background_tasks, router as apply_router
from backend.routes.auth import router as auth_router
from backend.routes.jobs import router as jobs_router
from backend.routes.gmail import router as gmail_router
from backend.routes.notifications import router as notifications_router
from backend.routes.resume import router as resume_router
from backend.services.rate_limit import InMemoryRateLimitMiddleware
from backend.services.health_monitor import HealthMonitor

settings = get_settings()
app = FastAPI(title=settings.app_name, debug=settings.debug)
health_monitor = HealthMonitor(interval_seconds=50)

app.add_middleware(InMemoryRateLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup() -> None:
    await connect_to_database()
    await health_monitor.start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    await cancel_background_tasks()
    await health_monitor.stop()
    await close_database_connection()


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception) -> JSONResponse:
    message = str(exc) if settings.debug else "Unexpected server error."
    return JSONResponse(status_code=500, content={"error": "InternalServerError", "detail": message})


@app.get("/health")
async def health() -> dict:
    return {"service": settings.app_name, **health_monitor.snapshot()}


@app.get("/api/health")
async def api_health() -> dict:
    return {"service": settings.app_name, **health_monitor.snapshot()}


@app.get("/")
async def root() -> dict:
    return {"message": "Resume Auto-Apply backend is running."}


app.include_router(auth_router)
app.include_router(jobs_router)
app.include_router(apply_router)
app.include_router(gmail_router)
app.include_router(notifications_router)
app.include_router(resume_router)
