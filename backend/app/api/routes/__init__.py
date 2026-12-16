from fastapi import APIRouter
from app.api.routes import (
    auth,
    users,
    wardrobe,
    clothing,
    clothing_ai,
    outfits,
    recommendations,
    weather,
    calendar,
    media,
    planner,
    wardrobe_gap,
    laundry,
    vault,
    model_learning,
    admin_auth,
    admin_dashboard,
    admin_models,
    admin_training,
)

api_router = APIRouter()

# Admin routes
api_router.include_router(admin_auth.router)
api_router.include_router(admin_dashboard.router)
api_router.include_router(admin_models.router)
api_router.include_router(admin_training.router)

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(wardrobe_gap.router)
api_router.include_router(wardrobe.router)
api_router.include_router(clothing.router)
api_router.include_router(clothing_ai.router)
api_router.include_router(outfits.router)
api_router.include_router(recommendations.router)
api_router.include_router(laundry.router)
api_router.include_router(vault.router)
api_router.include_router(model_learning.router)
api_router.include_router(weather.router)
api_router.include_router(calendar.router)
api_router.include_router(media.router)
api_router.include_router(planner.router)

__all__ = ["api_router"]
