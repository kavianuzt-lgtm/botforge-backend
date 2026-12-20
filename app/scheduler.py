import asyncio
from datetime import datetime, timedelta
from .database import SessionLocal
from .models import GeneratedBot
import httpx
import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")


async def auto_update_bots():
    """آپدیت خودکار ماهانه ربات‌ها"""
    db = SessionLocal()
    try:
        # پیدا کردن ربات‌هایی که نیاز به آپدیت دارند
        now = datetime.utcnow()
        bots_to_update = db.query(GeneratedBot).filter(
            GeneratedBot.status == "active",
            GeneratedBot.is_connected == True,
            (GeneratedBot.next_update_at == None) | 
            (GeneratedBot.next_update_at <= now)
        ).all()
        
        print(f"🔄 Found {len(bots_to_update)} bots to update")
        
        for bot in bots_to_update:
            try:
                print(f"🔄 Updating bot {bot.id}: {bot.bot_name}")
                
                # بهبود خودکار پرامپت
                improved_prompt = await improve_bot_prompt(bot.ai_prompt, bot.bot_name)
                
                if improved_prompt:
                    bot.ai_prompt = improved_prompt
                    bot.next_update_at = now + timedelta(days=30)
                    db.commit()
                    
                    # ارسال گزارش به سازنده
                    await notify_creator(bot.creator_chat_id, bot.bot_name)
                    print(f"✅ Bot {bot.id} updated successfully")
                else:
                    print(f"⚠️ Failed to improve bot {bot.id}")
                
            except Exception as e:
                print(f"❌ Update error for bot {bot.id}: {e}")
                db.rollback()
                
    finally:
        db.close()


async def improve_bot_prompt(current_prompt: str, bot_name: str) -> str:
    """بهبود خودکار پرامپت با هوش مصنوعی"""
    improvement_request = f"""
تو یک متخصص بهبود ربات‌های هوش مصنوعی هستی.
این پرامپت فعلی ربات '{bot_name}' است:

{current_prompt}

لطفاً این پرامپت را بهبود بده:
- واضح‌تر و دقیق‌تر کن
- لحن دوستانه‌تر اضافه کن
- قوانین ایمنی قوی‌تر اضافه کن
- مثال‌های بیشتری اضافه کن
- فقط پرامپت بهبودیافته را برگردان، بدون هیچ توضیح اضافی یا Markdown.
"""
    
    try:
        headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": MODEL_NAME,
            "messages": [{"role": "user", "content": improvement_request}],
            "temperature": 0.5,
            "max_tokens": 600
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(GROQ_URL, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"Error improving prompt: {e}")
        return None


async def notify_creator(chat_id: str, bot_name: str):
    """ارسال گزارش آپدیت به سازنده"""
    message = (
        f"🔄 *آپدیت خودکار ماهانه*\n\n"
        f"ربات '{bot_name}' شما با موفقیت بهبود یافت! 🚀\n\n"
        f"✅ کیفیت پاسخ‌دهی افزایش یافت\n"
        f"✅ ایمنی بهبود یافت\n"
        f"✅ لحن دوستانه‌تر شد\n\n"
        f"آپدیت بعدی: ۳۰ روز دیگر 📅"
    )
    
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json={"chat_id": chat_id, "text": message, "parse_mode": "Markdown"}
            )
    except Exception as e:
        print(f"Error notifying creator: {e}")


async def start_scheduler():
    """شروع زمان‌بند آپدیت خودکار (بررسی هر ۲۴ ساعت)"""
    print("🔄 Scheduler started - checking for updates every 24 hours")
    
    # صبر اولیه ۱۰ ثانیه برای اطمینان از راه‌اندازی کامل سرور
    await asyncio.sleep(10)
    
    while True:
        try:
            await auto_update_bots()
        except Exception as e:
            print(f"❌ Scheduler error: {e}")
        
        # صبر ۲۴ ساعت (۸۶۴۰۰ ثانیه)
        await asyncio.sleep(86400)
