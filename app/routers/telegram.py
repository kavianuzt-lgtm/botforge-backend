import os
import base64
import httpx
import asyncio
from fastapi import APIRouter, Request
from duckduckgo_search import DDGS
from datetime import datetime, timedelta
from ..database import SessionLocal
from ..models import ChatMessage, Subscription

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
FILE_URL = f"https://api.telegram.org/file/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

MODEL_NAME = "qwen/qwen3.8-27b"


async def get_user_subscription(db, chat_id: str) -> dict:
    """دریافت وضعیت اشتراک کاربر"""
    sub = db.query(Subscription).filter(
        Subscription.chat_id == chat_id
    ).first()
    
    if not sub:
        return {"plan": "free", "search_quota": 3, "vision_quota": 3}
    
    if sub.expires_at and sub.expires_at < datetime.utcnow():
        return {"plan": "free", "search_quota": 3, "vision_quota": 3}
    
    return {
        "plan": sub.plan,
        "search_quota": sub.search_quota,
        "vision_quota": sub.vision_quota
    }


async def get_history(db, chat_id: str, limit: int = 10):
    history = db.query(ChatMessage).filter(
        ChatMessage.chat_id == chat_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    history.reverse()
    return history


async def search_web(query: str, max_results: int = 3) -> str:
    """جستجوی زنده در اینترنت"""
    def do_search():
        try:
            with DDGS() as ddgs:
                results = [r for r in ddgs.text(query, max_results=max_results)]
                if results:
                    context = "\n".join([f"- {r['title']}: {r['body']}" for r in results])
                    return f"🔍 اطلاعات یافت‌شده در وب:\n{context}"
                return ""
        except Exception as e:
            return f"⚠️ خطا در جستجو: {str(e)}"
    
    return await asyncio.to_thread(do_search)


async def call_groq(messages: list, is_vision: bool = False) -> str:
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 1000 if is_vision else 500
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def download_telegram_photo(file_id: str) -> str:
    async with httpx.AsyncClient() as client:
        file_info = await client.get(f"{BASE_URL}/getFile", params={"file_id": file_id})
        file_info.raise_for_status()
        file_path = file_info.json()["result"]["file_path"]
        
        file_response = await client.get(f"{FILE_URL}/{file_path}")
        file_response.raise_for_status()
        
        return base64.b64encode(file_response.content).decode("utf-8")


async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None):
    """ارسال پیام به تلگرام"""
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    
    async with httpx.AsyncClient() as client:
        await client.post(f"{BASE_URL}/sendMessage", json=payload)


async def handle_command(chat_id: str, text: str) -> bool:
    """مدیریت دستورات خاص. اگر دستور بود، پاسخ می‌دهد و True برمی‌گرداند."""
    
    if text == "/subscribe" or text == "/plans":
        plans_text = (
            "🌟 *پلن‌های اشتراک ربات کاویان* 🌟\n\n"
            "🆓 *رایگان*\n"
            "• ۳ جستجوی زنده در روز\n"
            "• ۳ تحلیل عکس در روز\n"
            "• حافظه مکالمه فعال ✅\n"
            "• تحلیل عکس فعال ✅\n\n"
            "💎 *Premium - ۵۰ ستاره*\n"
            "• ۵۰ جستجوی زنده در روز\n"
            "• ۳۰ تحلیل عکس در روز\n"
            "• ۳۰ روز اعتبار ⏳\n\n"
            "👑 *VIP - ۱۵۰ ستاره*\n"
            "• جستجوی نامحدود 🔥\n"
            "• تحلیل عکس نامحدود 🔥\n"
            "• ۳۰ روز اعتبار ⏳\n"
            "• پشتیبانی اختصاصی 🤝\n\n"
            "برای خرید، یکی از دستورات زیر را بفرست:\n"
            "/buy_premium\n"
            "/buy_vip\n\n"
            "برای دیدن وضعیت فعلی‌ات:\n"
            "/mystatus"
        )
        await send_telegram_message(chat_id, plans_text, parse_mode="Markdown")
        return True
    
    elif text == "/buy_premium":
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/createInvoiceLink",
                json={
                    "user_id": int(chat_id),
                    "title": "اشتراک Premium - ربات کاویان",
                    "description": "۵۰ جستجو و ۳۰ تحلیل عکس به مدت ۳۰ روز",
                    "payload": f"sub_{chat_id}_premium",
                    "currency": "XTR",
                    "amount": 50
                }
            )
            result = response.json()
        
        if result.get("ok"):
            invoice_text = f"💎 برای فعال‌سازی اشتراک Premium، روی لینک زیر بزن:\n\n{result['result']}"
        else:
            invoice_text = "⚠️ خطا در ساخت فاکتور. لطفاً دوباره تلاش کن."
        
        await send_telegram_message(chat_id, invoice_text)
        return True
    
    elif text == "/buy_vip":
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/createInvoiceLink",
                json={
                    "user_id": int(chat_id),
                    "title": "اشتراک VIP - ربات کاویان",
                    "description": "دسترسی نامحدود به مدت ۳۰ روز",
                    "payload": f"sub_{chat_id}_vip",
                    "currency": "XTR",
                    "amount": 150
                }
            )
            result = response.json()
        
        if result.get("ok"):
            invoice_text = f"👑 برای فعال‌سازی اشتراک VIP، روی لینک زیر بزن:\n\n{result['result']}"
        else:
            invoice_text = "⚠️ خطا در ساخت فاکتور. لطفاً دوباره تلاش کن."
        
        await send_telegram_message(chat_id, invoice_text)
        return True
    
    elif text == "/mystatus":
        db = SessionLocal()
        try:
            sub = await get_user_subscription(db, chat_id)
            status_text = (
                f"📊 *وضعیت اشتراک تو*\n\n"
                f"🎫 پلن: *{sub['plan'].upper()}*\n"
                f"🔍 جستجوی مجاز: {sub['search_quota']}\n"
                f"📸 تحلیل عکس مجاز: {sub['vision_quota']}\n\n"
                f"برای ارتقا، دستور /subscribe رو بزن 🌟"
            )
        finally:
            db.close()
        
        await send_telegram_message(chat_id, status_text, parse_mode="Markdown")
        return True
    
    return False


@router.post("/webhook")
async def telegram_webhook(request: Request):
    data = await request.json()
    
    if "message" not in data:
        return {"ok": True}
    
    message = data["message"]
    chat_id = str(message["chat"]["id"])
    user_name = message.get("from", {}).get("first_name", "کاربر")
    
    response_text = "متأسفانه الان نمی‌توانم پاسخ دهم."
    user_content = ""
    
    db = SessionLocal()
    try:
        history = await get_history(db, chat_id)
        
        # حالت ۰: دستورات خاص
        if "text" in message:
            text = message["text"].strip()
            if await handle_command(chat_id, text):
                return {"ok": True}
        
        # حالت ۱: پیام عکس 📸
        if "photo" in message:
            photo = message["photo"][0] if len(message["photo"]) > 1 else message["photo"][-1]
            file_id = photo["file_id"]
            caption = message.get("caption", "این عکس را به زبان فارسی و با جزئیات تحلیل کن.")
            
            user_content = f"📸 [عکس] {caption}"
            
            try:
                image_base64 = await download_telegram_photo(file_id)
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": f"تو ربات کاویان هستی. کاربر: {user_name}. {caption}"},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}}
                        ]
                    }
                ]
                response_text = await call_groq(messages, is_vision=True)
            except httpx.HTTPStatusError as e:
                response_text = f"⚠️ خطای Groq:\n{e.response.text}"
            except Exception as e:
                response_text = f"⚠️ خطا: {str(e)}"
        
        # حالت ۲: پیام متنی 💬 (با جستجوی هوشمند)
        elif "text" in message:
            user_text = message["text"]
            user_content = user_text
            
            # بررسی محدودیت جستجو برای کاربران رایگان
            user_sub = await get_user_subscription(db, chat_id)
            if user_sub["plan"] == "free":
                today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
                today_messages = db.query(ChatMessage).filter(
                    ChatMessage.chat_id == chat_id,
                    ChatMessage.role == "assistant",
                    ChatMessage.created_at >= today_start
                ).count()
                
                if today_messages >= user_sub["search_quota"]:
                    response_text = (
                        "🌟 *محدودیت رایگان!*\n\n"
                        "تو امروز ۳ جستجوی رایگانت رو استفاده کردی.\n\n"
                        "برای دسترسی نامحدود به جستجو و تحلیل عکس، "
                        "دستور /subscribe رو بزن و اشتراک تهیه کن! 💎"
                    )
                    await send_telegram_message(chat_id, response_text, parse_mode="Markdown")
                    return {"ok": True}
            
            # جستجوی زنده در اینترنت
            web_context = await search_web(user_text)
            
            # ساخت پرامپت هوشمند
            system_prompt = f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} است. کوتاه، جذاب و به فارسی پاسخ بده. به تاریخچه مکالمه توجه کن."
            
            if web_context:
                system_prompt += f"\n\n🌐 لطفاً برای پاسخ دادن به سوال کاربر، حتماً از این اطلاعات به‌روز اینترنتی استفاده کن:\n{web_context}"
            
            messages = [{"role": "system", "content": system_prompt}]
            
            for msg in history:
                messages.append({"role": msg.role, "content": msg.content})
            
            messages.append({"role": "user", "content": user_text})
            
            try:
                response_text = await call_groq(messages, is_vision=False)
            except Exception as e:
                response_text = f"⚠️ خطا: {str(e)}"
        
        # ذخیره در دیتابیس
        if user_content:
            db.add(ChatMessage(chat_id=chat_id, role="user", content=user_content))
            db.add(ChatMessage(chat_id=chat_id, role="assistant", content=response_text))
            db.commit()
            
    except Exception as e:
        db.rollback()
        response_text = f"⚠️ خطای دیتابیس: {str(e)}"
    finally:
        db.close()
    
    await send_telegram_message(chat_id, response_text)
    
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
