from fastapi import APIRouter, Request
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import GeneratedBot, ChildBotMemory
import os
import httpx
import asyncio
import json

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"

# 📢 سیستم مدیریت وضعیت پیام همگانی
pending_broadcasts = {}

# 🌌 موتور تصمیم‌گیری کوانتومی (شخصیت‌های موازی)
QUANTUM_PERSONAS = [
    {
        "name": "متخصص دقیق",
        "prompt": "تو یک متخصص بسیار دقیق و منطقی هستی. پاسخ‌هایت باید مستند، دقیق و بدون ابهام باشد."
    },
    {
        "name": "دوست خلاق",
        "prompt": "تو یک دوست خلاق و صمیمی هستی. پاسخ‌هایت باید جذاب، ساده و کاربردی باشد."
    },
    {
        "name": "منتقد سخت‌گیر",
        "prompt": "تو یک منتقد سخت‌گیر هستی. پاسخ‌هایت باید چالش‌برانگیز باشد و نقاط ضعف را نشان دهد."
    }
]


@router.post("/webhook/{bot_id}")
async def child_bot_webhook(bot_id: int, request: Request):
    """مدیریت پیام‌های ربات‌های فرزند با موتور کوانتومی"""
    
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
        user_id = str(message["from"]["id"])
        
        # ==========================================
        # 📢 منطق پیام همگانی (فقط برای سازنده)
        # ==========================================
        if user_text == "/broadcast":
            if user_id != child_bot.creator_chat_id:
                await send_child_message(child_bot.bot_token, chat_id, "❌ فقط سازنده‌ی اصلی ربات می‌تواند از این دستور استفاده کند.")
                return {"ok": True}
            
            pending_broadcasts[bot_id] = True
            await send_child_message(child_bot.bot_token, chat_id, "📢 حالت پیام همگانی فعال شد. لطفاً پیام خود را بفرستید.")
            return {"ok": True}
        
        if pending_broadcasts.get(bot_id):
            if user_text == "/cancel":
                del pending_broadcasts[bot_id]
                await send_child_message(child_bot.bot_token, chat_id, "❌ پیام همگانی لغو شد.")
                return {"ok": True}
            
            await send_child_message(child_bot.bot_token, chat_id, "⏳ در حال ارسال پیام به تمام کاربران...")
            unique_users = db.query(ChildBotMemory.chat_id).filter(ChildBotMemory.bot_id == bot_id).distinct().all()
            success_count = 0
            fail_count = 0
            
            for (target_chat_id,) in unique_users:
                try:
                    await send_child_message(child_bot.bot_token, target_chat_id, user_text)
                    success_count += 1
                    await asyncio.sleep(0.05)
                except:
                    fail_count += 1
            
            del pending_broadcasts[bot_id]
            report = f"✅ پیام همگانی ارسال شد!\n📊 موفق: {success_count} | ناموفق: {fail_count}"
            await send_child_message(child_bot.bot_token, chat_id, report)
            return {"ok": True}
        # ==========================================
        
        # مدیریت دستورات عادی
        if user_text == "/start":
            welcome = child_bot.welcome_message or f"سلام {user_name}! 👋 به {child_bot.bot_name} خوش آمدی!"
            await send_child_message(child_bot.bot_token, chat_id, welcome)
            return {"ok": True}
        
        if user_text == "/help":
            help_text = child_bot.help_message or "از من هر سوالی داری بپرس! 🤖"
            await send_child_message(child_bot.bot_token, chat_id, help_text)
            return {"ok": True}
        
        # 🧠 دریافت حافظه مکالمه
        history = db.query(ChildBotMemory).filter(
            ChildBotMemory.bot_id == bot_id,
            ChildBotMemory.chat_id == chat_id
        ).order_by(ChildBotMemory.created_at.desc()).limit(5).all()
        history.reverse()
        
        # ساخت پرامپت پایه
        base_system_prompt = child_bot.ai_prompt or "تو یک ربات هوشمند و مفید هستی."
        base_system_prompt += f"\nنام ربات: {child_bot.bot_name}"
        base_system_prompt += f"\nنام کاربر: {user_name}"
        base_system_prompt += "\nهمیشه به زبان فارسی، دوستانه و مفید پاسخ بده."
        
        # 🌌 فعال‌سازی موتور تصمیم‌گیری کوانتومی
        await send_child_message(child_bot.bot_token, chat_id, "🌌 در حال تحلیل چندگانه با موتور کوانتومی... ⏳")
        
        try:
            response_text = await quantum_decision_engine(
                base_system_prompt,
                history,
                user_text
            )
        except Exception as e:
            response_text = f"⚠️ خطا در پردازش کوانتومی: {str(e)}"
        
        # 💾 ذخیره در حافظه
        db.add(ChildBotMemory(bot_id=bot_id, chat_id=chat_id, role="user", content=user_text))
        db.add(ChildBotMemory(bot_id=bot_id, chat_id=chat_id, role="assistant", content=response_text))
        db.commit()
        
        # ارسال پاسخ نهایی با امضا
        await send_child_message(child_bot.bot_token, chat_id, response_text)
        
    except Exception as e:
        print(f"Child bot error: {str(e)}")
    finally:
        db.close()
    
    return {"ok": True}


# 🌌 موتور تصمیم‌گیری کوانتومی
async def quantum_decision_engine(system_prompt: str, history: list, user_text: str) -> str:
    """
    این تابع به جای یک جواب، چندین جواب موازی تولید می‌کند
    و سپس بهترین را انتخاب می‌کند.
    """
    
    # مرحله ۱: تولید جواب‌های موازی
    parallel_tasks = []
    
    for persona in QUANTUM_PERSONAS:
        persona_prompt = f"{system_prompt}\n\nشخصیت فعلی تو: {persona['name']}\n{persona['prompt']}"
        
        messages = [{"role": "system", "content": persona_prompt}]
        for msg in history:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_text})
        
        parallel_tasks.append(call_child_groq(messages))
    
    # اجرای موازی تمام شخصیت‌ها
    parallel_responses = await asyncio.gather(*parallel_tasks)
    
    # مرحله ۲: ناظر کوانتومی بهترین جواب را انتخاب می‌کند
    supervisor_prompt = f"""
تو یک ناظر هوشمند و بی‌طرف هستی. کاربر این سوال را پرسیده است:
"{user_text}"

سه نسخه‌ی موازی از هوش مصنوعی این جواب‌ها را داده‌اند:

--- نسخه ۱ (متخصص دقیق): ---
{parallel_responses[0]}

--- نسخه ۲ (دوست خلاق): ---
{parallel_responses[1]}

--- نسخه ۳ (منتقد سخت‌گیر): ---
{parallel_responses[2]}

وظیفه‌ی تو:
۱. هر سه جواب را تحلیل کن.
۲. بهترین جواب را انتخاب کن یا ترکیبی از بهترین بخش‌های هر سه را بساز.
۳. جواب نهایی باید کامل، دقیق، دوستانه و مفید باشد.
۴. فقط جواب نهایی را برگردان، بدون هیچ توضیح اضافی یا اشاره به فرآیند تحلیل.
"""
    
    final_messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": supervisor_prompt}
    ]
    
    final_response = await call_child_groq(final_messages)
    return final_response


async def call_child_groq(messages: list) -> str:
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
    
    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def send_child_message(bot_token: str, chat_id: str, text: str, parse_mode: str = None):
    """ارسال پیام با توکن ربات فرزند + امضای دیجیتال"""
    signature = "\n\n─────────────\n🚀 ساخته شده با Smart Bot Factory"
    if len(text) + len(signature) < 3900:
        text += signature
    
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
        
    async with httpx.AsyncClient() as client:
        await client.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json=payload
        )
