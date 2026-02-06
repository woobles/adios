from fastapi import APIRouter

from .feeds import router as feeds_router
from .episodes import router as episodes_router
from .segments import router as segments_router
from .rss import router as rss_router

api_router = APIRouter()

api_router.include_router(feeds_router, prefix="/feeds", tags=["feeds"])
api_router.include_router(episodes_router, prefix="/episodes", tags=["episodes"])
api_router.include_router(segments_router, prefix="/segments", tags=["segments"])
api_router.include_router(rss_router, prefix="/rss", tags=["rss"])
