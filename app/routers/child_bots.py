from fastapi import APIRouter, Request
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import GeneratedBot
import os
import httpx

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"


@router.post("/webhook/{bot_id}")
async def child_bot_webhook(bot_id: int, request: Request):
    """
    این endpoint پیام‌های ربات‌های فرزند را مدیریت می‌کند.
    هر ربات فرزند، وب‌هوک جداگانه‌ای دارد که به اینجا وصل است.
    """
    
    db = SessionLocal()
    try:
        # پیدا کردن ربات فرزند در دیتابیس
        child_bot = db.query(GeneratedBot).filter(
            GeneratedBot.id == bot_id,
            GeneratedBot.is_connected == True,
            GeneratedBot.status == "active"
        ).first()
        
        if not child_bot:
            return {"ok": False, "error": "Bot not found or not connected"}
        
        if not child_bot.bot_token:
            return {"ok": False, "error": "Bot token not found"}
        
        data = await request.json()
        
        if "message" not in data:
            return {"ok": True}
        
        message = data["message"]
        
        # فقط پیام‌های متنی را پردازش کن
        if "text" not in message:
            chat_id = str(message["chat"]["id"])
            await send_child_message(
                child_bot.bot_token,
                chat_id,
                "من فعلاً فقط پیام‌های متنی را متوجه می‌شوم. 🙏"
            )
            return {"ok": True}
        
        chat_id = str(message["chat"]["id"])
        user_text = message["text"]
        user_name = message.get("from", {}).get("first_name", "کاربر")
        
        # اگر دستور /start بود، پیام خوش‌آمد بفرست
        if user_text == "/start":
            welcome = child_bot.welcome_message or f"سلام {user_name}! 👋 به {child_bot.bot_name} خوش آمدی!"
            await send_child_message(child_bot.bot_token, chat_id, welcome)
            return {"ok": True}
        
        # اگر دستور /help بود، راهنما بفرست
        if user_text == "/help":
            help_text = child_bot.help_message or "از من هر سوالی داری بپرس! 🤖"
            await send_child_message(child_bot.bot_token, chat_id, help_text)
            return {"ok": True}
        
        # 🧠 استفاده از هوش مصنوعی با پرامپت اختصاصی این ربات
        system_prompt = child_bot.ai_prompt or "تو یک ربات هوشمند و مفید هستی."
        system_prompt += f"\nنام ربات: {child_bot.bot_name}"
        system_prompt += f"\nنام کاربر: {user_name}"
        system_prompt += "\nهمیشه به زبان فارسی، دوستانه و مفید پاسخ بده."
        
        try:
            response_text = await call_child_groq(system_prompt, user_text)
        except Exception as e:
            response_text = f"⚠️ خطا در پردازش: {str(e)}"
        
        # ارسال پاسخ با توکن ربات فرزند
        await send_child_message(child_bot.bot_token, chat_id, response_text)
        
    except Exception as e:
        print(f"Child bot error: {str(e)}")
    finally:
        db.close()
    
    return {"ok": True}


async def call_child_groq(system_prompt: str, user_text: str) -> str:
    """فراخوانی هوش مصنوعی برای ربات فرزند"""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text}
        ],
        "temperature": 0.7,
        "max_tokens": 500
    }
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def send_child_message(bot_token: str, chat_id: str, text: str):
    """ارسال پیام با توکن ربات فرزند"""
    async with httpx.AsyncClient() as client:
        await client.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text}
        )
