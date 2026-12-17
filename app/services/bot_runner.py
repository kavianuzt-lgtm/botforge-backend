"""
سرویس اجرای ربات‌های تلگرام
این سرویس مسئول شروع و توقف ربات‌ها است
"""

from typing import Dict
import asyncio


class BotRunner:
    def __init__(self):
        self.active_bots: Dict[int, dict] = {}
    
    async def start_bot(self, bot_id: int, token: str, config: dict):
        """شروع یک ربات"""
        self.active_bots[bot_id] = {
            "token": token,
            "config": config,
            "status": "running"
        }
        return {"message": f"ربات {bot_id} شروع شد"}
    
    async def stop_bot(self, bot_id: int):
        """توقف یک ربات"""
        if bot_id in self.active_bots:
            del self.active_bots[bot_id]
            return {"message": f"ربات {bot_id} متوقف شد"}
        return {"message": "ربات پیدا نشد"}
    
    def get_status(self, bot_id: int):
        """گرفتن وضعیت ربات"""
        if bot_id in self.active_bots:
            return self.active_bots[bot_id]
        return {"status": "inactive"}


bot_runner = BotRunner()