from fastapi import APIRouter, Request
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import GeneratedBot, ChildBotMemory
import os
import httpx
import asyncio

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"

# 📢 سیستم مدیریت وضعیت پیام همگانی (فقط در حافظه موقت)
pending_broadcasts = {}


@router.post("/webhook/{bot_id}")
async def child_bot_webhook(bot_id: int, request: Request):
    """مدیریت پیام‌های ربات‌های فرزند با حافظه، امضا و پیام همگانی"""
    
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
            await send_child_message(
                child_bot.bot_token, chat_id, 
                "📢 *حالت پیام همگانی فعال شد*\n\nلطفاً پیامی که می‌خواهید برای تمام کاربران ارسال شود را بفرستید.\n(برای لغو، کلمه‌ی /cancel را بفرستید)",
                parse_mode="Markdown"
            )
            return {"ok": True}
        
        # اگر در حالت انتظار برای پیام همگانی هستیم
        if pending_broadcasts.get(bot_id):
            if user_text == "/cancel":
                del pending_broadcasts[bot_id]
                await send_child_message(child_bot.bot_token, chat_id, "❌ پیام همگانی لغو شد.")
                return {"ok": True}
            
            await send_child_message(child_bot.bot_token, chat_id, "⏳ در حال ارسال پیام به تمام کاربران... لطفاً صبر کنید.")
            
            # دریافت تمام chat_idهای منحصر‌به‌فرد که با این ربات چت کرده‌اند
            unique_users = db.query(ChildBotMemory.chat_id).filter(
                ChildBotMemory.bot_id == bot_id
            ).distinct().all()
            
            success_count = 0
            fail_count = 0
            
            for (target_chat_id,) in unique_users:
                try:
                    # ارسال پیام به هر کاربر
                    await send_child_message(child_bot.bot_token, target_chat_id, user_text)
                    success_count += 1
                    # تأخیر بسیار کوتاه برای جلوگیری از محدودیت Flood Control تلگرام
                    await asyncio.sleep(0.05)
                except Exception:
                    fail_count += 1 # احتمالاً کاربر ربات را مسدود (Block) کرده است
            
            del pending_broadcasts[bot_id]
            
            report = (
                f"✅ *پیام همگانی با موفقیت ارسال شد!*\n\n"
                f"📊 *گزارش آماری:*\n"
                f"🟢 ارسال موفق: {success_count} کاربر\n"
                f"🔴 ارسال ناموفق: {fail_count} کاربر (احتمالاً ربات را مسدود کرده‌اند)\n\n"
                f"🚀 ربات شما به‌طور کامل مدیریت می‌شود!"
            )
            await send_child_message(child_bot.bot_token, chat_id, report, parse_mode="Markdown")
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
        
        # 🧠 دریافت حافظه مکالمه (آخرین ۸ پیام)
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
        
        messages = [{"role": "system", "content": system_prompt}]
        for msg in history:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_text})
        
        try:
            response_text = await call_child_groq(messages)
        except Exception as e:
            response_text = f"⚠️ خطا در پردازش: {str(e)}"
        
        # 💾 ذخیره در حافظه
        db.add(ChildBotMemory(bot_id=bot_id, chat_id=chat_id, role="user", content=user_text))
        db.add(ChildBotMemory(bot_id=bot_id, chat_id=chat_id, role="assistant", content=response_text))
        db.commit()
        
        # ارسال پاسخ با امضای دیجیتال
        await send_child_message(child_bot.bot_token, chat_id, response_text)
        
    except Exception as e:
        print(f"Child bot error: {str(e)}")
    finally:
        db.close()
    
    return {"ok": True}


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
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def send_child_message(bot_token: str, chat_id: str, text: str, parse_mode: str = None):
    """ارسال پیام با توکن ربات فرزند + امضای دیجیتال ویروسی"""
    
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
