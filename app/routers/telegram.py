import os
import base64
import httpx
import asyncio
from fastapi import APIRouter, Request
from duckduckgo_search import DDGS
from ..database import SessionLocal
from ..models import ChatMessage

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
FILE_URL = f"https://api.telegram.org/file/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

MODEL_NAME = "qwen/qwen3.8-27b"


async def get_history(db, chat_id: str, limit: int = 10):
    history = db.query(ChatMessage).filter(
        ChatMessage.chat_id == chat_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    history.reverse()
    return history


async def search_web(query: str, max_results: int = 3) -> str:
    """جستجوی زنده در اینترنت با DuckDuckGo (دریافت ۳ نتیجه برای دقت بیشتر)"""
    def do_search():
        try:
            with DDGS() as ddgs:
                results = [r for r in ddgs.text(query, max_results=max_results)]
                if results:
                    # ترکیب ۳ نتیجه برتر برای دادن زمینه (Context) غنی‌تر به هوش مصنوعی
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
        
        # حالت ۲: پیام متنی 💬 (با جستجوی هوشمند تقویت‌شده)
        elif "text" in message:
            user_text = message["text"]
            user_content = user_text
            
            # ۱. جستجوی زنده در اینترنت
            web_context = await search_web(user_text)
            
            # ۲. ساخت پرامپت هوشمند
            system_prompt = f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} است. کوتاه، جذاب و به فارسی پاسخ بده. به تاریخچه مکالمه توجه کن."
            
            if web_context:
                system_prompt += f"\n\n🌐 لطفاً برای پاسخ دادن به سوال کاربر، حتماً از این اطلاعات به‌روز اینترنتی استفاده کن:\n{web_context}"
            else:
                system_prompt += "\n\n⚠️ نکته: جستجو در اینترنت نتیجه‌ای نداشت. اگر سوال درباره اطلاعات لحظه‌ای است، صادقانه بگو که جستجو نتیجه‌ای نداد."
            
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
    
    async with httpx.AsyncClient() as client:
        await client.post(
            f"{BASE_URL}/sendMessage",
            json={"chat_id": chat_id, "text": response_text}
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
