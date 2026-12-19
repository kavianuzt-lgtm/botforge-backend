import os
import httpx
from fastapi import APIRouter, Request

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """این endpoint پیام‌های تلگرام را دریافت و با هوش مصنوعی Groq پاسخ می‌دهد"""
    data = await request.json()
    
    if "message" in data and "text" in data["message"]:
        chat_id = data["message"]["chat"]["id"]
        user_text = data["message"]["text"]
        user_name = data["message"].get("from", {}).get("first_name", "کاربر")
        
        response_text = "متأسفانه الان نمی‌توانم پاسخ دهم. لطفاً دوباره تلاش کن."
        
        if GROQ_API_KEY:
            try:
                headers = {
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "llama-3.1-8b-instant",  # مدل جدید و پایدار Groq
                    "messages": [
                        {"role": "system", "content": f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} است. لطفاً کوتاه، جذاب و به زبان فارسی پاسخ بده."},
                        {"role": "user", "content": user_text}
                    ],
                    "temperature": 0.7
                }
                
                async with httpx.AsyncClient() as client:
                    response = await client.post(GROQ_URL, json=payload, headers=headers)
                    response.raise_for_status()  # اگر خطا دهد، اینجا متوقف می‌شود
                    result = response.json()
                    response_text = result["choices"][0]["message"]["content"]
                    
            except httpx.HTTPStatusError as e:
                # این خط دقیقاً به ما می‌گوید Groq چرا ارور داده (مثلاً کلید اشتباه است)
                response_text = f"⚠️ خطای Groq: {e.response.text}"
            except Exception as e:
                response_text = f"خطای هوش مصنوعی: {str(e)}"
        else:
            response_text = "⚠️ کلید API هوش مصنوعی تنظیم نشده است."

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
