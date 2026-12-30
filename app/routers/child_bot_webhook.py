"""
🤖 Webhook برای ربات‌های فرزند
این endpoint پیام‌های کاربران ربات‌های فرزند را دریافت و پردازش می‌کند
"""
import os
import httpx
from fastapi import APIRouter, Request
from ..database import SessionLocal
from ..models import GeneratedBot, ChildBotMemory
from .. import quantum_crypto
from . import api_executor

router = APIRouter()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


async def send_child_bot_message(bot_token: str, chat_id: str, text: str):
    """ارسال پیام از طرف ربات فرزند"""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, json=payload)
            return response.json()
    except Exception as e:
        print(f"❌ Child bot send error: {e}")
        return None


@router.post("/child-bot/{bot_token}/webhook")
async def child_bot_webhook(bot_token: str, request: Request):
    """Webhook برای دریافت پیام‌های ربات فرزند"""
    try:
        data = await request.json()
        
        if "message" not in data:
            return {"ok": True}
        
        message = data["message"]
        chat_id = str(message["chat"]["id"])
        user_text = message.get("text", "").strip()
        
        if not user_text:
            return {"ok": True}
        
        # پیدا کردن ربات فرزند بر اساس توکن
        db = SessionLocal()
        try:
            # رمزگشایی توکن‌ها برای مقایسه
            bot = None
            all_bots = db.query(GeneratedBot).filter(GeneratedBot.status == "active").all()
            
            for b in all_bots:
                if b.is_quantum_encrypted and b.bot_token:
                    # رمزگشایی توکن
                    kyber_secret_key = os.getenv("KYBER_SECRET_KEY")
                    if kyber_secret_key:
                        decrypted_token = quantum_crypto.decrypt_token(b.bot_token, kyber_secret_key)
                        if decrypted_token == bot_token:
                            bot = b
                            break
                elif b.bot_token == bot_token:
                    bot = b
                    break
            
            if not bot:
                print(f"❌ Bot not found for token: {bot_token[:10]}...")
                return {"ok": True}
            
            # ذخیره پیام کاربر در حافظه
            user_memory = ChildBotMemory(
                bot_id=bot.id,
                chat_id=chat_id,
                role="user",
                content=user_text
            )
            db.add(user_memory)
            
            # تلاش برای اجرای API
            connected_apis = bot.connected_apis or []
            api_response = await api_executor.execute_api(user_text, connected_apis)
            
            if api_response:
                # API پاسخ داد
                reply_text = api_response
            else:
                # API پاسخ نداد، از هوش مصنوعی استفاده کن
                reply_text = f"🤖 من پیام شما را دریافت کردم: «{user_text}»\n\nبرای استفاده از قابلیت‌های پیشرفته، لطفاً APIهای مرتبط را از فروشگاه خریداری و به ربات وصل کنید."
            
            # ذخیره پاسخ ربات در حافظه
            bot_memory = ChildBotMemory(
                bot_id=bot.id,
                chat_id=chat_id,
                role="assistant",
                content=reply_text
            )
            db.add(bot_memory)
            db.commit()
            
            # ارسال پاسخ به کاربر
            await send_child_bot_message(bot_token, chat_id, reply_text)
            
        finally:
            db.close()
        
        return {"ok": True}
    
    except Exception as e:
        print(f"❌ Child bot webhook error: {e}")
        import traceback
        traceback.print_exc()
        return {"ok": True}
