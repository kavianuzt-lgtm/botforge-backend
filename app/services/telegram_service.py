"""
سرویس اتصال به Telegram Bot API
برای اعتبارسنجی توکن و مدیریت ربات‌ها
"""

import httpx
from ..config import settings
from typing import Optional, Dict


class TelegramService:
    def __init__(self):
        self.base_url = settings.TELEGRAM_API_BASE_URL
    
    async def validate_token(self, token: str) -> Optional[Dict]:
        """اعتبارسنجی توکن BotFather"""
        url = f"{self.base_url}/bot{token}/getMe"
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url)
                data = response.json()
                
                if data.get("ok"):
                    return {
                        "success": True,
                        "username": data["result"]["username"],
                        "first_name": data["result"]["first_name"]
                    }
                else:
                    return {"success": False, "error": "توکن نامعتبر است"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def send_message(self, token: str, chat_id: str, text: str) -> Dict:
        """ارسال پیام"""
        url = f"{self.base_url}/bot{token}/sendMessage"
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, json={
                    "chat_id": chat_id,
                    "text": text
                })
                return response.json()
        except Exception as e:
            return {"error": str(e)}


telegram_service = TelegramService()