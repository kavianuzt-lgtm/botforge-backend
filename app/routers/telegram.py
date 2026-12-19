from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
import httpx
import os

router = APIRouter()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


class WebhookUpdate(BaseModel):
    update_id: int
    message: dict = None


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """این endpoint پیام‌های تلگرام را دریافت می‌کند"""
    data = await request.json()
    
    # اگر پیام متنی بود
    if "message" in data and "text" in data["message"]:
        chat_id = data["message"]["chat"]["id"]
        user_text = data["message"]["text"]
        user_name = data["message"].get("from", {}).get("first_name", "کاربر")
        
        # پاسخ ربات
        response_text = f"سلام {user_name}! 🤖\nمن ربات کاویان هستم.\nپیام تو: {user_text}"
        
        # ارسال پاسخ به تلگرام
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{BASE_URL}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": response_text
                }
            )
    
    return {"ok": True}


@router.get("/set-webhook")
async def set_webhook():
    """این endpoint را یک بار صدا بزن تا Webhook تنظیم شود"""
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BASE_URL}/setWebhook",
            json={"url": webhook_url}
        )
    
    return response.json()


@router.get("/get-me")
async def get_bot_info():
    """اطلاعات ربات را نشان می‌دهد"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/getMe")
    
    return response.json()
