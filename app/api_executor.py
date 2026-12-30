"""
🧠 ماژول اجرای واقعی APIها در ربات‌های فرزند
وقتی کاربر پیامی می‌دهد، این ماژول تصمیم می‌گیرد کدام API را فراخوانی کند
"""
import httpx
import re
from typing import Optional, Dict, Any

# ==========================================
# 🔍 توابع تشخیص نیت کاربر (Intent Detection)
# ==========================================

def detect_intent(user_message: str) -> Optional[str]:
    """تشخیص نیت کاربر از پیام"""
    message_lower = user_message.lower()
    
    # تشخیص درخواست قیمت کریپتو
    crypto_keywords = ["قیمت", "price", "بیت کوین", "bitcoin", "btc", "اتریوم", "ethereum", "eth", "تتر", "usdt"]
    if any(keyword in message_lower for keyword in crypto_keywords):
        return "crypto_price"
    
    # تشخیص درخواست آب و هوا
    weather_keywords = ["آب و هوا", "weather", "هوا", "دما", "temperature"]
    if any(keyword in message_lower for keyword in weather_keywords):
        return "weather"
    
    return None


def extract_crypto_symbol(message: str) -> str:
    """استخراج نماد کریپتو از پیام"""
    message_lower = message.lower()
    
    crypto_map = {
        "بیت کوین": "bitcoin",
        "bitcoin": "bitcoin",
        "btc": "bitcoin",
        "اتریوم": "ethereum",
        "ethereum": "ethereum",
        "eth": "ethereum",
        "تتر": "tether",
        "usdt": "tether",
        "تون": "the-open-network",
        "ton": "the-open-network"
    }
    
    for key, value in crypto_map.items():
        if key in message_lower:
            return value
    
    return "bitcoin"  # پیش‌فرض


def extract_city(message: str) -> str:
    """استخراج نام شهر از پیام"""
    # یک regex ساده برای استخراج نام شهر (بعد از کلمات کلیدی)
    patterns = [
        r"(?:آب و هوا|weather|هوا)\s+(?:در|of|in)\s+(\w+)",
        r"(\w+)\s+(?:آب و هوا|weather)"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return match.group(1)
    
    return "Tehran"  # پیش‌فرض


# ==========================================
# 🌐 توابع اجرای APIها
# ==========================================

async def get_crypto_price(symbol: str) -> Dict[str, Any]:
    """دریافت قیمت لحظه‌ای کریپتو از CoinGecko"""
    try:
        url = f"https://api.coingecko.com/api/v3/simple/price?ids={symbol}&vs_currencies=usd"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
            
            if symbol in data and "usd" in data[symbol]:
                price = data[symbol]["usd"]
                return {
                    "success": True,
                    "symbol": symbol,
                    "price_usd": price,
                    "message": f"💰 قیمت لحظه‌ای {symbol.upper()}: ${price:,.2f}"
                }
            else:
                return {"success": False, "error": "Cryptocurrency not found"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def get_weather(city: str) -> Dict[str, Any]:
    """دریافت آب و هوا از OpenWeatherMap"""
    # برای تست، از یک API رایگان بدون کلید استفاده می‌کنیم
    try:
        url = f"https://wttr.in/{city}?format=j1"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
            
            current = data.get("current_condition", [{}])[0]
            temp_c = current.get("temp_C", "N/A")
            humidity = current.get("humidity", "N/A")
            description = current.get("weatherDesc", [{}])[0].get("value", "N/A")
            
            return {
                "success": True,
                "city": city,
                "temperature": temp_c,
                "humidity": humidity,
                "description": description,
                "message": f"🌤️ آب و هوای {city}:\nدما: {temp_c}°C\nرطوبت: {humidity}%\nوضعیت: {description}"
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ==========================================
# 🎯 تابع اصلی اجرا
# ==========================================

async def execute_api(user_message: str, connected_apis: list) -> Optional[str]:
    """
    اجرای API بر اساس پیام کاربر و APIهای متصل‌شده
    connected_apis: لیست IDهای APIهای متصل‌شده به ربات
    """
    intent = detect_intent(user_message)
    
    if not intent:
        return None  # نیت کاربر شناسایی نشد
    
    # اجرای API بر اساس نیت
    if intent == "crypto_price":
        # بررسی اینکه آیا API CoinGecko متصل است (ID=5 در دیتابیس)
        if 5 in connected_apis:  # CoinGecko ID
            symbol = extract_crypto_symbol(user_message)
            result = await get_crypto_price(symbol)
            if result["success"]:
                return result["message"]
    
    elif intent == "weather":
        # بررسی اینکه آیا API OpenWeatherMap متصل است (ID=7 در دیتابیس)
        if 7 in connected_apis:  # OpenWeatherMap ID
            city = extract_city(user_message)
            result = await get_weather(city)
            if result["success"]:
                return result["message"]
    
    return None  # API متصل نیست یا خطا رخ داد
