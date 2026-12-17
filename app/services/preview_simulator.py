"""
شبیه‌ساز پیش‌نمایش ربات
برای نمایش چت با ربات قبل از انتشار واقعی
"""

from typing import Dict, List


class PreviewSimulator:
    def __init__(self):
        self.simulations: Dict[int, List[Dict]] = {}
    
    def load_config(self, bot_id: int, config: Dict):
        """بارگذاری کانفیگ ربات برای شبیه‌سازی"""
        self.simulations[bot_id] = []
        return {"message": "کانفیگ بارگذاری شد"}
    
    def simulate_start(self, bot_id: int) -> Dict:
        """شبیه‌سازی دستور /start"""
        response = {
            "message": "👋 سلام! به ربات من خوش آمدید!",
            "buttons": ["📋 منو", "🛒 سفارش", "📞 تماس"]
        }
        self.simulations[bot_id].append({"type": "start", "response": response})
        return response
    
    def simulate_callback(self, bot_id: int, action: str) -> Dict:
        """شبیه‌سازی کلیک روی دکمه"""
        responses = {
            "show_menu": {"message": "📋 منوی رستوران:\n1. پیتزا - ۱۵۰ هزار تومان\n2. برگر - ۱۲۰ هزار تومان"},
            "start_order": {"message": "🛒 برای ثبت سفارش، لطفاً نام خود را وارد کنید:"},
            "show_contact": {"message": "📞 تماس با ما:\nتلفن: ۰۲۱-۱۲۳۴۵۶۷۸"}
        }
        
        response = responses.get(action, {"message": "این دکمه هنوز تنظیم نشده"})
        self.simulations[bot_id].append({"type": "callback", "action": action, "response": response})
        return response
    
    def get_history(self, bot_id: int) -> List[Dict]:
        """گرفتن تاریخچه شبیه‌سازی"""
        return self.simulations.get(bot_id, [])


preview_simulator = PreviewSimulator()