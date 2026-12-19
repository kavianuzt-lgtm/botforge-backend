import os
import httpx
from fastapi import APIRouter, Request
from ..database import SessionLocal
from ..models import ChatMessage

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """این endpoint پیام‌ها را دریافت، تاریخچه را می‌خواند و با هوش مصنوعی پاسخ می‌دهد"""
    data = await request.json()
    
    if "message" in data and "text" in data["message"]:
        chat_id = str(data["message"]["chat"]["id"])
        user_text = data["message"]["text"]
        user_name = data["message"].get("from", {}).get("first_name", "کاربر")
        
        response_text = "متأسفانه الان نمی‌توانم پاسخ دهم. لطفاً دوباره تلاش کن."
        
        if GROQ_API_KEY:
            db = SessionLocal()
            try:
                # ۱. دریافت ۱۰ پیام آخر این چت از دیتابیس
                history = db.query(ChatMessage).filter(
                    ChatMessage.chat_id == chat_id
                ).order_by(ChatMessage.created_at.desc()).limit(10).all()
                
                # معکوس کردن لیست تا پیام‌ها از قدیم به جدید مرتب شوند
                history.reverse()

                # ۲. ساخت آرایه پیام‌ها برای Groq
                messages = [
                    {"role": "system", "content": f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} است. لطفاً کوتاه، جذاب و به زبان فارسی پاسخ بده. به تاریخچه مکالمه توجه کن."}
                ]
                
                for msg in history:
                    messages.append({"role": msg.role, "content": msg.content})
                
                # اضافه کردن پیام جدید کاربر
                messages.append({"role": "user", "content": user_text})

                # ۳. ارسال به هوش مصنوعی
                headers = {
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "qwen/qwen3.8-27b",
                    "messages": messages,
                    "temperature": 0.7
                }
                
                async with httpx.AsyncClient() as client:
                    response = await client.post(GROQ_URL, json=payload, headers=headers)
                    response.raise_for_status()
                    result = response.json()
                    response_text = result["choices"][0]["message"]["content"]
                    
                # ۴. ذخیره پیام کاربر و پاسخ ربات در دیتابیس
                db.add(ChatMessage(chat_id=chat_id, role="user", content=user_text))
                db.add(ChatMessage(chat_id=chat_id, role="assistant", content=response_text))
                db.commit()
                
            except Exception as e:
                db.rollback()
                response_text = f"⚠️ خطا: {str(e)}"
            finally:
                db.close()
        else:
            response_text = "⚠️ کلید API هوش مصنوعی تنظیم نشده است."

        # ۵. ارسال پاسخ به تلگرام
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
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{BASE_URL}/setWebhook", json={"url": webhook_url})
    return response.json()


@router.get("/get-me")
async def get_bot_info():
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/getMe")
    return response.json()
