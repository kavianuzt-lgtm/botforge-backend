from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import Optional
from ..database import get_db
from ..models import APIMarketplace, UserAPISubscription, APIUsageLog, GeneratedBot
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/apis")
async def get_all_apis(category: Optional[str] = None, db: Session = Depends(get_db)):
    """نمایش تمام APIهای موجود در مارکت‌پلیس"""
    try:
        query = db.query(APIMarketplace).filter(APIMarketplace.is_active == True)
        if category:
            query = query.filter(APIMarketplace.category == category)
        apis = query.all()
        return {
            "total": len(apis),
            "apis": [
                {
                    "id": api.id,
                    "name": api.name,
                    "category": api.category,
                    "provider": api.provider,
                    "description": api.description,
                    "price_monthly": api.price_monthly,
                    "icon": api.icon,
                    "fair_use_limit": api.fair_use_limit
                }
                for api in apis
            ]
        }
    except Exception as e:
        logger.error(f"Error fetching APIs: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.post("/apis/subscribe")
async def subscribe_to_api(user_chat_id: str, api_id: int, bot_id: Optional[int] = None, db: Session = Depends(get_db)):
    """خرید اشتراک ماهانه برای یک API"""
    try:
        api = db.query(APIMarketplace).filter(APIMarketplace.id == api_id).first()
        if not api:
            raise HTTPException(status_code=404, detail="API not found")
        
        new_sub = UserAPISubscription(
            user_chat_id=user_chat_id,
            api_id=api_id,
            bot_id=bot_id,
            status="active",
            expires_at=datetime.utcnow() + timedelta(days=30)
        )
        db.add(new_sub)
        db.commit()
        db.refresh(new_sub)
        
        return {
            "message": "Subscription successful!",
            "subscription_id": new_sub.id,
            "api_name": api.name,
            "price": api.price_monthly
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error subscribing: {e}")
        raise HTTPException(status_code=500, detail=str(e))
