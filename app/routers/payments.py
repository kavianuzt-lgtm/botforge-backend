from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timedelta
from ..database import get_db
from ..models import Subscription
import os
import httpx

router = APIRouter()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


class CreateInvoiceRequest(BaseModel):
    chat_id: str
    plan: str  # "premium" یا "vip"


class SubscriptionResponse(BaseModel):
    chat_id: str
    plan: str
    search_quota: int
    vision_quota: int
    expires_at: datetime | None = None


# تعریف پلن‌ها (قیمت‌ها به ستاره تلگرام)
PLANS = {
    "premium": {
        "stars": 50,
        "search_quota": 50,
        "vision_quota": 30,
        "days": 30
    },
    "vip": {
        "stars": 150,
        "search_quota": 999,
        "vision_quota": 999,
        "days": 30
    }
}


@router.post("/create-invoice")
async def create_invoice(request: CreateInvoiceRequest, db: Session = Depends(get_db)):
    """ساخت فاکتور پرداخت با Telegram Stars"""
    if request.plan not in PLANS:
        raise HTTPException(status_code=400, detail="پلن نامعتبر است")
    
    plan_info = PLANS[request.plan]
    
    payload = {
        "user_id": int(request.chat_id),
        "title": f"اشتراک {request.plan.upper()} - ربات کاویان",
        "description": f"{plan_info['search_quota']} جستجو و {plan_info['vision_quota']} تحلیل عکس به مدت {plan_info['days']} روز",
        "payload": f"sub_{request.chat_id}_{request.plan}",
        "currency": "XTR",
        "amount": plan_info["stars"]
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{BASE_URL}/createInvoiceLink", json=payload)
        response.raise_for_status()
        result = response.json()
    
    if not result.get("ok"):
        raise HTTPException(status_code=500, detail="خطا در ساخت فاکتور")
    
    return {
        "invoice_link": result["result"],
        "plan": request.plan,
        "stars": plan_info["stars"],
        "message": f"برای فعال‌سازی اشتراک {request.plan}، روی لینک زیر بزن و پرداخت را تکمیل کن 🌟"
    }


@router.post("/webhook-payment")
async def payment_webhook(request: dict, db: Session = Depends(get_db)):
    """این endpoint توسط تلگرام پس از پرداخت موفق صدا زده می‌شود"""
    if "pre_checkout_query" in request:
        return {"ok": True}
    
    if "successful_payment" in request.get("message", {}):
        payment = request["message"]["successful_payment"]
        payload = payment.get("invoice_payload", "")
        
        if payload.startswith("sub_"):
            parts = payload.split("_")
            if len(parts) == 3:
                chat_id = parts[1]
                plan = parts[2]
                
                if plan in PLANS:
                    plan_info = PLANS[plan]
                    
                    sub = db.query(Subscription).filter(
                        Subscription.chat_id == chat_id
                    ).first()
                    
                    expires_at = datetime.utcnow() + timedelta(days=plan_info["days"])
                    
                    if sub:
                        sub.plan = plan
                        sub.search_quota = plan_info["search_quota"]
                        sub.vision_quota = plan_info["vision_quota"]
                        sub.expires_at = expires_at
                    else:
                        sub = Subscription(
                            chat_id=chat_id,
                            plan=plan,
                            search_quota=plan_info["search_quota"],
                            vision_quota=plan_info["vision_quota"],
                            expires_at=expires_at
                        )
                        db.add(sub)
                    
                    db.commit()
                    return {"ok": True}
    
    return {"ok": False}


@router.get("/status/{chat_id}", response_model=SubscriptionResponse)
async def get_subscription_status(chat_id: str, db: Session = Depends(get_db)):
    """دریافت وضعیت اشتراک یک کاربر"""
    sub = db.query(Subscription).filter(
        Subscription.chat_id == chat_id
    ).first()
    
    if not sub:
        return SubscriptionResponse(
            chat_id=chat_id,
            plan="free",
            search_quota=3,
            vision_quota=3,
            expires_at=None
        )
    
    if sub.expires_at and sub.expires_at < datetime.utcnow():
        sub.plan = "free"
        sub.search_quota = 3
        sub.vision_quota = 3
        sub.expires_at = None
        db.commit()
    
    return sub


@router.get("/plans")
async def get_available_plans():
    """لیست پلن‌های موجود"""
    return {
        "free": {
            "price": "رایگان",
            "search_quota": 3,
            "vision_quota": 3,
            "description": "۳ جستجو و ۳ تحلیل عکس در روز"
        },
        "premium": {
            "price": "۵۰ ستاره تلگرام",
            "search_quota": 50,
            "vision_quota": 30,
            "duration": "۳۰ روز",
            "description": "۵۰ جستجو و ۳۰ تحلیل عکس در روز"
        },
        "vip": {
            "price": "۱۵۰ ستاره تلگرام",
            "search_quota": "نامحدود",
            "vision_quota": "نامحدود",
            "duration": "۳۰ روز",
            "description": "دسترسی کامل و نامحدود"
        }
    }
