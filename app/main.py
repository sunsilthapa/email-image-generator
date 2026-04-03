from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from pathlib import Path

from app.database import init_db
from app.config import UPLOADS_DIR, GENERATED_DIR
from app.routers import clients, brands, templates, generations

app = FastAPI(title="Email Image Generator")


# Disable caching for static JS/CSS/HTML files during development
class NoCacheStaticMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/static/") or path == "/":
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


app.add_middleware(NoCacheStaticMiddleware)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/generated", StaticFiles(directory=str(GENERATED_DIR)), name="generated")

app.include_router(clients.router, prefix="/api")
app.include_router(brands.router, prefix="/api")
app.include_router(templates.router, prefix="/api")
app.include_router(generations.router, prefix="/api")


@app.on_event("startup")
def startup():
    init_db()


@app.get("/")
async def root():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/{path:path}")
async def catch_all(path: str):
    file_path = STATIC_DIR / path
    if file_path.is_file():
        return FileResponse(str(file_path))
    return FileResponse(str(STATIC_DIR / "index.html"))
