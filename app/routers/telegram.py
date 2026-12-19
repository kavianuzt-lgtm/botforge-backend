import os
import base64
import httpx
from fastapi import APIRouter, Request
from ..database import SessionLocal
from ..models import ChatMessage

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
FILE_URL = f"https://api.telegram.org/file/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# مدل متنی (برای پیام‌های متنی)
TEXT_MODEL = "qwen/qwen3.8-27b"
# مدل بینایی (برای تحلیل عکس)
VISION_MODEL = "meta-llama/llama-4-scout-17b-128e-instruct"


async def get_history(db, chat_id: str, limit: int = 10):
    """دریافت تاریخچه مکالمه از دیتابیس"""
    history = db.query(ChatMessage).filter(
        ChatMessage.chat_id == chat_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    history.reverse()
    return history


async def call_groq_text(messages: list) -> str:
    """تماس با مدل متنی Groq"""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": TEXT_MODEL,
        "messages": messages,
        "temperature": 0.7
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def call_groq_vision(image_base64: str, user_prompt: str) -> str:
    """تماس با مدل بینایی Groq برای تحلیل عکس"""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_base64}"
                        }
                    }
                ]
            }
        ],
        "max_tokens": 1000
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def download_telegram_photo(file_id: str) -> str:
    """دانلود عکس از تلگرام و تبدیل به base64"""
    async with httpx.AsyncClient() as client:
        # ۱. گرفتن اطلاعات فایل
        file_info = await client.get(f"{BASE_URL}/getFile", params={"file_id": file_id})
        file_info.raise_for_status()
        file_path = file_info.json()["result"]["file_path"]
        
        # ۲. دانلود فایل
        file_response = await client.get(f"{FILE_URL}/{file_path}")
        file_response.raise_for_status()
        
        # ۳. تبدیل به base64
        return base64.b64encode(file_response.content).decode("utf-8")


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """این endpoint هم پیام متنی و هم عکس را پردازش می‌کند"""
    data = await request.json()
    
    if "message" not in data:
        return {"ok": True}
    
    message = data["message"]
    chat_id = str(message["chat"]["id"])
    user_name = message.get("from", {}).get("first_name", "کاربر")
    
    response_text = "متأسفانه الان نمی‌توانم پاسخ دهم."
    user_content = ""
    is_image = False
    
    db = SessionLocal()
    try:
        history = await get_history(db, chat_id)
        
        # حالت ۱: پیام عکس 📸
        if "photo" in message:
            is_image = True
            # گرفتن بزرگترین سایز عکس
            photo = message["photo"][-1]
            file_id = photo["file_id"]
            caption = message.get("caption", "این عکس را به زبان فارسی و با جزئیات تحلیل کن.")
            
            user_content = f"📸 [عکس] {caption}"
            
            try:
                # دانلود و تحلیل عکس
                image_base64 = await download_telegram_photo(file_id)
                vision_prompt = f"تو یک دستیار هوشمند به نام 'ربات کاویان' هستی. کاربر با نام {user_name} این عکس را فرستاده و گفته: '{caption}'. عکس را دقیق و به فارسی تحلیل کن. اگر مسئله ریاضی است، حلش کن. اگر نمودار است، توضیحش بده."
                response_text = await call_groq_vision(image_base64, vision_prompt)
            except Exception as e:
                response_text = f"⚠️ خطا در تحلیل عکس: {str(e)}"
        
        # حالت ۲: پیام متنی 💬
        elif "text" in message:
            user_text = message["text"]
            user_content = user_text
            
            messages = [
                {"role": "system", "content": f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} است. کوتاه، جذاب و به فارسی پاسخ بده. به تاریخچه مکالمه توجه کن."}
            ]
            
            for msg in history:
                messages.append({"role": msg.role, "content": msg.content})
            
            messages.append({"role": "user", "content": user_text})
            
            try:
                response_text = await call_groq_text(messages)
            except Exception as e:
                response_text = f"⚠️ خطا: {str(e)}"
        
        # ذخیره در دیتابیس (حافظه)
        if user_content:
            db.add(ChatMessage(chat_id=chat_id, role="user", content=user_content))
            db.add(ChatMessage(chat_id=chat_id, role="assistant", content=response_text))
            db.commit()
            
    except Exception as e:
        db.rollback()
        response_text = f"⚠️ خطای دیتابیس: {str(e)}"
    finally:
        db.close()
    
    # ارسال پاسخ به تلگرام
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
                
