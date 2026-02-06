from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from .config import settings
from .api.router import api_router

app = FastAPI(
    title="Adios",
    description="Podcast ad-stripper that rehosts feeds with advertisements removed",
    version="0.1.0",
)

# Include API routes
app.include_router(api_router, prefix="/api")

# Serve static files
static_path = Path(__file__).parent.parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


@app.get("/")
async def root():
    """Serve the main UI or redirect to it."""
    index_path = static_path / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {
        "name": "Adios",
        "description": "Podcast ad-stripper",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    """Health check endpoint for Docker/load balancers."""
    return {"status": "healthy"}
