from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import Optional
from ..database import SessionLocal, get_db
from ..models import APIMarketplace, UserAPISubscription, APIUsageLog, GeneratedBot
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


# ==========================================
# 📚 نمایش لیست APIها
# ==========================================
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


# ==========================================
# 💳 خرید اشتراک API
# ==========================================
@router.post("/apis/subscribe")
async def subscribe_to_api(
    user_chat_id: str, 
    api_id: int, 
    bot_id: Optional[int] = None, 
    db: Session = Depends(get_db)
):
    """خرید اشتراک ماهانه برای یک API"""
    try:
        # بررسی وجود API
        api = db.query(APIMarketplace).filter(APIMarketplace.id == api_id).first()
        if not api:
            raise HTTPException(status_code=404, detail="API not found")
        
        # بررسی وجود ربات (اگر bot_id داده شده)
        if bot_id:
            bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
            if not bot:
                raise HTTPException(status_code=404, detail="Bot not found")
        
        # بررسی اشتراک فعلی
        existing_sub = db.query(UserAPISubscription).filter(
            UserAPISubscription.user_chat_id == user_chat_id,
            UserAPISubscription.api_id == api_id,
            UserAPISubscription.status == "active"
        ).first()
        
        if existing_sub:
            return {
                "message": "You already have an active subscription", 
                "subscription_id": existing_sub.id,
                "expires_at": existing_sub.expires_at.isoformat() if existing_sub.expires_at else None
            }
        
        # ایجاد اشتراک جدید (۳۰ روزه)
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
            "price": api.price_monthly,
            "expires_at": new_sub.expires_at.isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error subscribing to API: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==========================================
# 📊 بررسی وضعیت اشتراک‌های کاربر
# ==========================================
@router.get("/apis/my-subscriptions")
async def get_my_subscriptions(user_chat_id: str, db: Session = Depends(get_db)):
    """نمایش اشتراک‌های فعال کاربر"""
    try:
        subs = db.query(UserAPISubscription).filter(
            UserAPISubscription.user_chat_id == user_chat_id,
            UserAPISubscription.status == "active"
        ).all()
        
        return {
            "total": len(subs),
            "subscriptions": [
                {
                    "id": sub.id,
                    "api_id": sub.api_id,
                    "api_name": sub.api.name,
                    "api_icon": sub.api.icon,
                    "price": sub.api.price_monthly,
                    "started_at": sub.started_at.isoformat(),
                    "expires_at": sub.expires_at.isoformat() if sub.expires_at else None
                }
                for sub in subs
            ]
        }
    except Exception as e:
        logger.error(f"Error fetching subscriptions: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ==========================================
# 📈 ثبت استفاده از API (Fair Use Policy)
# ==========================================
@router.post("/apis/log-usage")
async def log_api_usage(
    subscription_id: int, 
    bot_id: int, 
    request_count: int = 1, 
    db: Session = Depends(get_db)
):
    """ثبت استفاده از API برای Fair Use Policy"""
    try:
        # بررسی اشتراک
        sub = db.query(UserAPISubscription).filter(
            UserAPISubscription.id == subscription_id,
            UserAPISubscription.status == "active"
        ).first()
        
        if not sub:
            raise HTTPException(status_code=404, detail="Active subscription not found")
        
        # بررسی تاریخ انقضا
        if sub.expires_at and sub.expires_at < datetime.utcnow():
            sub.status = "expired"
            db.commit()
            raise HTTPException(status_code=403, detail="Subscription expired")
        
        # محاسبه استفاده فعلی در ماه جاری
        start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        total_usage = db.query(APIUsageLog).filter(
            APIUsageLog.subscription_id == subscription_id,
            APIUsageLog.timestamp >= start_of_month
        ).all()
        
        current_usage = sum(log.request_count for log in total_usage)
        
        # بررسی سقف استفاده
        if current_usage >= sub.api.fair_use_limit:
            return {
                "status": "limit_exceeded",
                "message": f"You have reached your monthly limit of {sub.api.fair_use_limit} requests",
                "current_usage": current_usage,
                "limit": sub.api.fair_use_limit
            }
        
        # ثبت لاگ جدید
        new_log = APIUsageLog(
            subscription_id=subscription_id,
            bot_id=bot_id,
            request_count=request_count
        )
        
        db.add(new_log)
        db.commit()
        
        remaining = sub.api.fair_use_limit - (current_usage + request_count)
        
        return {
            "status": "success",
            "current_usage": current_usage + request_count,
            "remaining": remaining,
            "limit": sub.api.fair_use_limit
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error logging usage: {e}")
        raise HTTPException(status_code=500, detail=str(e))
