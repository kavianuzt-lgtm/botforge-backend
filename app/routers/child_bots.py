from fastapi import APIRouter, Request
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import GeneratedBot, ChildBotMemory
import os
import httpx
import asyncio
from duckduckgo_search import DDGS

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"


@router.post("/webhook/{bot_id}")
async def child_bot_webhook(bot_id: int, request: Request):
    """مدیریت پیام‌های ربات‌های فرزند با حافظه و امضای دیجیتال"""
    
    db = SessionLocal()
    try:
        child_bot = db.query(GeneratedBot).filter(
            GeneratedBot.id == bot_id,
            GeneratedBot.is_connected == True,
            GeneratedBot.status == "active"
        ).first()
        
        if not child_bot or not child_bot.bot_token:
            return {"ok": False}
        
        data = await request.json()
        if "message" not in data or "text" not in data["message"]:
            return {"ok": True}
        
        message = data["message"]
        chat_id = str(message["chat"]["id"])
        user_text = message["text"].strip()
        user_name = message.get("from", {}).get("first_name", "کاربر")
        
        # مدیریت دستورات خاص
        if user_text == "/start":
            welcome = child_bot.welcome_message or f"سلام {user_name}! 👋 به {child_bot.bot_name} خوش آمدی!"
            await send_child_message(child_bot.bot_token, chat_id, welcome)
            return {"ok": True}
        
        if user_text == "/help":
            help_text = child_bot.help_message or "از من هر سوالی داری بپرس! 🤖"
            await send_child_message(child_bot.bot_token, chat_id, help_text)
            return {"ok": True}
        
        # 🧠 دریافت حافظه مکالمه (آخرین ۸ پیام برای حفظ سرعت و هزینه)
        history = db.query(ChildBotMemory).filter(
            ChildBotMemory.bot_id == bot_id,
            ChildBotMemory.chat_id == chat_id
        ).order_by(ChildBotMemory.created_at.desc()).limit(8).all()
        history.reverse()
        
        # ساخت پرامپت سیستمی هوشمند
        system_prompt = child_bot.ai_prompt or "تو یک ربات هوشمند و مفید هستی."
        system_prompt += f"\nنام ربات: {child_bot.bot_name}"
        system_prompt += f"\nنام کاربر: {user_name}"
        system_prompt += "\nهمیشه به زبان فارسی، دوستانه، کوتاه و مفید پاسخ بده."
        
        # ساخت لیست پیام‌ها با تاریخچه
        messages = [{"role": "system", "content": system_prompt}]
        for msg in history:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_text})
        
        # فراخوانی هوش مصنوعی
        try:
            response_text = await call_child_groq(messages)
        except Exception as e:
            response_text = f"⚠️ خطا در پردازش: {str(e)}"
        
        # 💾 ذخیره در حافظه (هم پیام کاربر و هم پاسخ ربات)
        db.add(ChildBotMemory(bot_id=bot_id, chat_id=chat_id, role="user", content=user_text))
        db.add(ChildBotMemory(bot_id=bot_id, chat_id=chat_id, role="assistant", content=response_text))
        db.commit()
        
        # ارسال پاسخ با توکن ربات فرزند + امضای دیجیتال
        await send_child_message(child_bot.bot_token, chat_id, response_text)
        
    except Exception as e:
        print(f"Child bot error: {str(e)}")
    finally:
        db.close()
    
    return {"ok": True}


async def call_child_groq(messages: list) -> str:
    """فراخوانی هوش مصنوعی با پشتیبانی از تاریخچه مکالمه"""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 500
    }
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def send_child_message(bot_token: str, chat_id: str, text: str):
    """ارسال پیام با توکن ربات فرزند + امضای دیجیتال ویروسی"""
    
    # 🎨 اضافه کردن امضای دیجیتال به انتهای هر پیام
    signature = "\n\n─────────────\n🚀 ساخته شده با Smart Bot Factory"
    
    # فقط اگر پیام خیلی طولانی نیست، امضا را اضافه کن (محدودیت تلگرام ۴۰۰۰ کاراکتر است)
    if len(text) + len(signature) < 3900:
        text += signature
    
    async with httpx.AsyncClient() as client:
        await client.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text}
        )
