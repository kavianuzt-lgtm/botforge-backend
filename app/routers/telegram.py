import os
import httpx
import google.generativeai as genai
from fastapi import APIRouter, Request

router = APIRouter()

# تنظیمات Gemini
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    # تغییر مدل به gemini-pro برای پایداری بیشتر
    model = genai.GenerativeModel('gemini-pro')
else:
    model = None

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """این endpoint پیام‌های تلگرام را دریافت و با هوش مصنوعی پاسخ می‌دهد"""
    data = await request.json()
    
    # اگر پیام متنی بود
    if "message" in data and "text" in data["message"]:
        chat_id = data["message"]["chat"]["id"]
        user_text = data["message"]["text"]
        user_name = data["message"].get("from", {}).get("first_name", "کاربر")
        
        response_text = "متأسفانه الان نمی‌توانم پاسخ دهم. لطفاً دوباره تلاش کن."
        
        if model:
            try:
                # ساخت پرامپت برای هوش مصنوعی
                prompt = f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} این پیام را فرستاده: '{user_text}'. لطفاً کوتاه، جذاب و به زبان فارسی پاسخ بده."
                
                # دریافت پاسخ از Gemini
                response = model.generate_content(prompt)
                response_text = response.text
                
            except Exception as e:
                response_text = f"خطای هوش مصنوعی: {str(e)}"
        else:
            response_text = "کلید API هوش مصنوعی تنظیم نشده است."

        # ارسال پاسخ به تلگرام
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
    """این endpoint را یک بار صدا بزن تا Webhook تنظیم شود"""
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BASE_URL}/setWebhook",
            json={"url": webhook_url}
        )
    
    return response.json()


@router.get("/get-me")
async def get_bot_info():
    """اطلاعات ربات را نشان می‌دهد"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/getMe")
    
    return response.json()
