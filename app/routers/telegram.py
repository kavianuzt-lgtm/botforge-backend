import os
import httpx
import json
from fastapi import APIRouter, Request
from datetime import datetime
from ..database import SessionLocal
from ..models import ChatMessage, Subscription, GeneratedBot

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"

print(f"🔑 BOT_TOKEN loaded: {BOT_TOKEN[:10]}...{BOT_TOKEN[-5:]}" if BOT_TOKEN else "❌ BOT_TOKEN NOT SET")


async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None, reply_markup: dict = None):
    """ارسال پیام با لاگ کامل"""
    print(f"📤 Sending message to {chat_id}")
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = reply_markup
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{BASE_URL}/sendMessage", json=payload)
            print(f"📡 Telegram API response: {response.status_code}")
            if response.status_code != 200:
                print(f"❌ Error: {response.text}")
            return response.json()
    except Exception as e:
        print(f"❌ Send error: {e}")
        return None


async def call_groq(messages: list) -> str:
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": 0.7, "max_tokens": 800}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def create_inline_keyboard(buttons: list) -> dict:
    keyboard = {"inline_keyboard": []}
    for row in buttons:
        keyboard["inline_keyboard"].append([{"text": btn[0], "callback_data": btn[1]} for btn in row])
    return keyboard


# ==========================================
# 🧪 ENDPOINT تست - برای بررسی توکن
# ==========================================
@router.get("/test-send/{chat_id}")
async def test_send(chat_id: str):
    """این endpoint را بزن تا ببینی توکن درست است یا نه"""
    print(f"🧪 Test send to {chat_id}")
    result = await send_telegram_message(chat_id, "✅ تست موفق! توکن درست است و ربات کار می‌کند. 🎉")
    return {"ok": True, "result": result}


# ==========================================
# 🎯 دستور /start ساده
# ==========================================
async def handle_start(chat_id: str, user_name: str):
    keyboard = create_inline_keyboard([
        [("🏭 ساخت ربات", "cmd_makebot"), ("🤖 ربات‌های من", "cmd_mybots")],
        [("📊 آمار", "cmd_stats"), ("❓ راهنما", "cmd_help")]
    ])
    
    await send_telegram_message(
        chat_id,
        f"👋 سلام {user_name}!\n\n"
        f"🏭 به **Smart Bot Factory** خوش آمدی!\n\n"
        f"من به تو کمک می‌کنم در ۶۰ ثانیه یک ربات هوشمند بسازی.\n\n"
        f"از منوی زیر شروع کن:",
        parse_mode="Markdown",
        reply_markup=keyboard
    )


# ==========================================
# 🎯 دستور /makebot ساده (نسخه تست)
# ==========================================
async def handle_makebot(chat_id: str):
    keyboard = create_inline_keyboard([
        [("🛍️ فروشگاه", "tpl_shop"), ("🎮 بازی", "tpl_quiz")],
        [("💰 ایردراپ", "tpl_airdrop"), ("📚 آموزش", "tpl_school")],
        [("⚙️ سفارشی", "tpl_custom")]
    ])
    
    await send_telegram_message(
        chat_id,
        "🏭 *قالب ربات خود را انتخاب کن:*\n\n"
        "فقط یک دکمه را بزن تا شروع کنیم!",
        parse_mode="Markdown",
        reply_markup=keyboard
    )


# ==========================================
# 🎯 دستور /mybots
# ==========================================
async def handle_mybots(chat_id: str, db):
    bots = db.query(GeneratedBot).filter(GeneratedBot.creator_chat_id == chat_id).all()
    
    if not bots:
        await send_telegram_message(chat_id, "🤖 هنوز رباتی نساختی!\n\nبا /makebot شروع کن.")
        return
    
    bot_list = "🤖 *ربات‌های تو:*\n\n"
    for bot in bots:
        status = "🟢 فعال" if bot.status == "active" else "🟡 در انتظار"
        username = bot.bot_username or "تنظیم نشده"
        bot_list += f"• *{bot.bot_name}*\n  @{username} - {status}\n\n"
    
    await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")


# ==========================================
# 🎯 Webhook اصلی
# ==========================================
@router.post("/webhook")
async def telegram_webhook(request: Request):
    print("📩 ========== WEBHOOK RECEIVED ==========")
    
    try:
        data = await request.json()
        print(f"📋 Data keys: {list(data.keys())}")
        
        # مدیریت callback_query
        if "callback_query" in data:
            print("🔘 Callback query detected")
            callback = data["callback_query"]
            chat_id = str(callback["message"]["chat"]["id"])
            callback_data = callback["data"]
            user_name = callback.get("from", {}).get("first_name", "کاربر")
            
            print(f"👤 User: {user_name}, Callback: {callback_data}")
            
            # مدیریت دکمه‌ها
            if callback_data == "cmd_makebot":
                await handle_makebot(chat_id)
            elif callback_data == "cmd_mybots":
                db = SessionLocal()
                await handle_mybots(chat_id, db)
                db.close()
            elif callback_data == "cmd_help":
                await send_telegram_message(chat_id, "📚 راهنما:\n\n/makebot - ساخت ربات جدید\n/mybots - لیست ربات‌های تو\n\nاگر سوالی داری بپرس!")
            elif callback_data == "cmd_stats":
                await send_telegram_message(chat_id, "📊 آمار به‌زودی اضافه می‌شود!")
            elif callback_data.startswith("tpl_"):
                await send_telegram_message(chat_id, f"✅ قالب {callback_data} انتخاب شد! (به‌زودی کامل می‌شود)")
            
            # Acknowledge callback
            await send_telegram_message(chat_id, "✅", reply_markup={"inline_keyboard": []})
            print("✅ Callback handled")
            return {"ok": True}
        
        # مدیریت message
        if "message" not in data:
            print("⚠️ No message in data")
            return {"ok": True}
        
        message = data["message"]
        chat_id = str(message["chat"]["id"])
        user_name = message.get("from", {}).get("first_name", "کاربر")
        
        print(f"💬 Message from {user_name} ({chat_id})")
        
        if "text" not in message:
            print("⚠️ No text in message")
            await send_telegram_message(chat_id, "👋 سلام! من فقط پیام متنی را می‌فهمم.")
            return {"ok": True}
        
        text = message["text"].strip()
        print(f"📝 Text: {text}")
        
        # مدیریت دستورات
        if text == "/start":
            print("🚀 Handling /start")
            await handle_start(chat_id, user_name)
        elif text == "/makebot":
            print("🏭 Handling /makebot")
            await handle_makebot(chat_id)
        elif text == "/mybots":
            print("🤖 Handling /mybots")
            db = SessionLocal()
            await handle_mybots(chat_id, db)
            db.close()
        elif text == "/help":
            print("❓ Handling /help")
            await send_telegram_message(chat_id, "📚 راهنما:\n\n/makebot - ساخت ربات جدید\n/mybots - لیست ربات‌های تو")
        else:
            print(f"💬 Unknown command: {text}")
            await send_telegram_message(
                chat_id,
                f"👋 سلام {user_name}!\n\n"
                f"برای شروع:\n"
                f"/makebot - ساخت ربات جدید\n"
                f"/mybots - ربات‌های من\n"
                f"/help - راهنما"
            )
        
        print("✅ Message handled successfully")
        
    except Exception as e:
        print(f"❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
    
    print("📩 ========== WEBHOOK END ==========\n")
    return {"ok": True}


@router.get("/set-webhook")
async def set_webhook():
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    print(f"🔗 Setting webhook to: {webhook_url}")
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{BASE_URL}/setWebhook", json={"url": webhook_url})
    print(f"📡 Set webhook response: {response.json()}")
    return response.json()


@router.get("/get-me")
async def get_me():
    """بررسی اطلاعات ربات"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/getMe")
    return response.json()
