"""
سرویس اتصال به Gemini AI
برای تحلیل دستور کاربر و ساخت کانفیگ ربات
"""

import google.generativeai as genai
from ..config import settings
from typing import Dict, Optional


class GeminiService:
    def __init__(self):
        if settings.GEMINI_API_KEY:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self.model = genai.GenerativeModel(settings.GEMINI_MODEL)
        else:
            self.model = None
    
    async def analyze_prompt(self, prompt: str, language: str = "fa") -> Optional[Dict]:
        """تحلیل دستور کاربر و ساخت کانفیگ ربات"""
        if not self.model:
            return {"error": "Gemini API Key تنظیم نشده"}
        
        system_prompt = """
        You are a Telegram bot architect. Convert user's request into a complete bot configuration.
        
        Return ONLY valid JSON with this structure:
        {
            "bot_type": "restaurant|shop|education|booking|news|game|support|custom",
            "bot_name": "نام پیشنهادی",
            "description": "توضیح کوتاه",
            "language": "fa|en|multi",
            "tone": "formal|friendly|professional",
            "welcome_message": "پیام خوش‌آمدگویی کامل با ایموجی",
            "main_menu": {
                "buttons": [
                    {"text": "📋 منو", "action": "show_menu"},
                    {"text": "🛒 سفارش", "action": "start_order"}
                ]
            },
            "features": {
                "faq": [{"q": "...", "a": "..."}],
                "forms": [{"name": "order", "fields": [...]}],
                "payments": true
            }
        }
        """
        
        try:
            response = self.model.generate_content(f"{system_prompt}\n\nUser request: {prompt}")
            return {"config": response.text, "status": "success"}
        except Exception as e:
            return {"error": str(e)}
    
    async def smart_reply(self, question: str, context: str = "") -> str:
        """پاسخ هوشمند به سوالات"""
        if not self.model:
            return "متأسفانه سرویس AI در دسترس نیست"
        
        try:
            response = self.model.generate_content(
                f"Context: {context}\n\nQuestion: {question}\n\nAnswer in Persian:"
            )
            return response.text
        except Exception as e:
            return f"خطا: {str(e)}"


gemini_service = GeminiService()