from fastapi import APIRouter

router = APIRouter()

@router.get("/apis")
async def get_all_apis():
    return {"total": 0, "apis": [], "message": "API Marketplace is ready!"}

@router.post("/apis/subscribe")
async def subscribe_to_api():
    return {"message": "Coming soon!"}

@router.get("/apis/my-subscriptions")
async def get_my_subscriptions():
    return {"total": 0, "subscriptions": []}
