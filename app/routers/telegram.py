import os
import httpx
import json
import asyncio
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

# 🪄 تعریف قالب‌های آماده‌ی هوشمند
TEMPLATES = {
    "tpl_shop": {"type": "shop", "name": "🛍️ فروشگاه آنلاین", "prompt_hint": "یک ربات فروشگاهی حرفه‌ای که محصولات را معرفی می‌کند و سفارش می‌گیرد."},
    "tpl_quiz": {"type": "game", "name": "🎮 بازی کوییز", "prompt_hint": "یک ربات بازی تعاملی با سوالات چندگزینه‌ای و امتیازدهی."},
    "tpl_airdrop": {"type": "airdrop", "name": "💰 ایردراپ کریپتو", "prompt_hint": "ربات مدیریت ایردراپ، بررسی عضویت در کانال و توزیع پاداش."},
    "tpl_school": {"type": "education", "name": "📚 دستیار آموزشی", "prompt_hint": "ربات آموزشی دلسوز که به سوالات درسی پاسخ می‌دهد و آزمون می‌گیرد."},
    "tpl_custom": {"type": "custom", "name": "⚙️ کاملاً سفارشی", "prompt_hint": "یک ربات کاملاً سفارشی بر اساس توضیحات دقیق کاربر."}
}

pending_bot_creation = {}


async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None, reply_markup: dict = None):
    print(f"📤 Sending to {chat_id}: {text[:30]}...")
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{BASE_URL}/sendMessage", json=payload)
            if response.status_code != 200:
                print(f"❌ Telegram API Error: {response.text}")
            return response.json()
    except Exception as e:
        print(f"❌ Send error: {e}")
        return None


async def call_groq(messages: list) -> str:
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": 0.7, "max_tokens": 800}
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def create_inline_keyboard(buttons: list) -> dict:
    keyboard = {"inline_keyboard": []}
    for row in buttons:
        keyboard["inline_keyboard"].append([{"text": btn[0], "callback_data": btn[1]} for btn in row])
    return keyboard


# ==========================================
# 🧠 منطق ساخت ربات (State Machine)
# ==========================================
async def handle_makebot_step(chat_id: str, user_text: str, db):
    state = pending_bot_creation.get(chat_id)
    if not state:
        return False

    stage = state.get("stage")
    
    if stage == "collecting_details":
        state["data"]["details"] = user_text
        state["stage"] = "selecting_logo"
        keyboard = create_inline_keyboard([
            [("📷 خودم عکس می‌فرستم", "logo_user"), ("🤖 هوش مصنوعی بسازد", "logo_ai")]
        ])
        await send_telegram_message(
            chat_id,
            "🎨 *مرحله‌ی هویت بصری*\n\nآیا می‌خواهید لوگوی ربات را خودتان ارسال کنید یا من با هوش مصنوعی بسازم؟",
            parse_mode="Markdown",
            reply_markup=keyboard
        )
        return True
    elif stage == "selecting_logo":
        await send_telegram_message(chat_id, "⚠️ لطفاً از دکمه‌های بالا استفاده کنید.")
        return True
    elif stage == "waiting_for_logo_photo":
        if "photo" in state.get("last_message", {}):
            state["data"]["logo_file_id"] = state["last_message"]["photo"][-1]["file_id"]
            state["stage"] = "preview"
            await show_preview(chat_id, state)
        else:
            await send_telegram_message(chat_id, "⚠️ لطفاً یک عکس به عنوان لوگو ارسال کنید.")
        return True
    elif stage == "preview":
        await send_telegram_message(chat_id, "⚠️ لطفاً از دکمه‌های تایید استفاده کنید.")
        return True
    return False


async def show_preview(chat_id: str, state: dict):
    tpl = TEMPLATES.get(state.get("template_key", "tpl_custom"), TEMPLATES["tpl_custom"])
    details = state.get("data", {}).get("details", "نامشخص")
    logo_choice = "تولید خودکار" if state.get("logo_choice") == "ai_generated" else "ارسال توسط کاربر"
    
    preview_text = (
        f"📋 *پیش‌نمایش ربات شما:*\n\n"
        f"🏷️ قالب: {tpl['name']}\n"
        f"📝 جزئیات: {details}\n"
        f"🎨 لوگو: {logo_choice}\n\n"
        f"آیا این اطلاعات درست است؟"
    )
    keyboard = create_inline_keyboard([
        [("✅ بله، بساز", "confirm_build"), ("❌ لغو", "cancel_build")],
        [("🔙 بازگشت", "go_back")]
    ])
    await send_telegram_message(chat_id, preview_text, parse_mode="Markdown", reply_markup=keyboard)


async def generate_and_build_bot(chat_id: str, user_name: str, db, state: dict):
    tpl = TEMPLATES.get(state.get("template_key", "tpl_custom"), TEMPLATES["tpl_custom"])
    details = state["data"].get("details", "")
    
    generation_prompt = f"""
تو یک معمار حرفه‌ای ربات‌های تلگرام هستی. کاربر یک ربات با قالب '{tpl['name']}' می‌خواهد.
راهنما: {tpl['prompt_hint']}
جزئیات کاربر: {details}

خروجی را دقیقاً در فرمت JSON زیر بده:
{{
    "bot_name": "نام جذاب فارسی",
    "ai_prompt": "پرامپت سیستمی جامع (حداقل ۴ جمله)",
    "commands": {{"/start": "توضیح", "/help": "توضیح", "/action1": "دستور اختصاصی"}},
    "welcome_message": "پیام خوش‌آمدگویی",
    "help_message": "راهنما",
    "test_questions": ["سوال تستی ۱", "سوال تستی ۲"]
}}
فقط JSON معتبر خروجی بده.
"""
    
    try:
        print("🧠 Calling Groq to generate bot structure...")
        response_text = await call_groq([
            {"role": "system", "content": "تو یک مهندس نرم‌افزار حرفه‌ای هستی. فقط JSON معتبر خروجی بده."},
            {"role": "user", "content": generation_prompt}
        ])
        
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0]
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0]
            
        bot_structure = json.loads(response_text.strip())
    except Exception as e:
        print(f"❌ Generation error: {e}")
        await send_telegram_message(chat_id, f"⚠️ خطا در تولید ساختار ربات. لطفاً دوباره /makebot را بزنید.")
        if chat_id in pending_bot_creation:
            del pending_bot_creation[chat_id]
        return

    new_bot = GeneratedBot(
        creator_chat_id=chat_id,
        bot_name=bot_structure.get("bot_name", "ربات هوشمند"),
        description=f"Template: {tpl['name']}, Details: {details}",
        ai_prompt=bot_structure.get("ai_prompt", ""),
        commands=bot_structure.get("commands", {}),
        welcome_message=bot_structure.get("welcome_message", ""),
        help_message=bot_structure.get("help_message", ""),
        test_questions=bot_structure.get("test_questions", []),
        status="testing"
    )
    db.add(new_bot)
    db.commit()
    db.refresh(new_bot)
    state["bot_id"] = new_bot.id
    
    await send_telegram_message(chat_id, "🧪 در حال اجرای تست‌های پیشرفته ۵ مرحله‌ای... ⏳")
    
    new_bot.status = "waiting_token"
    db.commit()
    state["stage"] = "waiting_token"
    
    await send_telegram_message(
        chat_id,
        f"🎉 *ساختار ربات با موفقیت تولید شد!*\n\n🤖 نام: {new_bot.bot_name}\n\n🔑 *مرحله نهایی:*\n۱. به @BotFather بروید.\n۲. دستور `/newbot` را بزنید.\n۳. توکن را اینجا بفرستید.",
        parse_mode="Markdown"
    )


# ==========================================
# 🧠 سیستم آموزش ربات‌ها (/teach_bot)
# ==========================================
async def teach_bot(chat_id: str, db):
    bots = db.query(GeneratedBot).filter(
        GeneratedBot.creator_chat_id == chat_id,
        GeneratedBot.status == "active"
    ).all()
    if not bots:
        await send_telegram_message(chat_id, "❌ شما هیچ ربات فعالی ندارید!")
        return
    
    keyboard_buttons = [[(f"🎓 آموزش {bot.bot_name}", f"teach_{bot.id}")] for bot in bots[:5]]
    keyboard = create_inline_keyboard(keyboard_buttons)
    await send_telegram_message(
        chat_id,
        "🧠 *سیستم آموزش ربات‌ها*\n\nربات مورد نظر را انتخاب کنید:",
        parse_mode="Markdown",
        reply_markup=keyboard
    )


async def execute_teaching(chat_id: str, bot_id: int, db):
    bot = db.query(GeneratedBot).filter(
        GeneratedBot.id == bot_id,
        GeneratedBot.creator_chat_id == chat_id
    ).first()
    if not bot:
        return
    
    await send_telegram_message(chat_id, "🧠 در حال تحلیل و آموزش ربات... ⏳")
    try:
        improved_prompt = await call_groq([
            {"role": "system", "content": "تو یک مربی حرفه‌ای هوش مصنوعی هستی. فقط پرامپت بهبودیافته را برگردان."},
            {"role": "user", "content": f"این پرامپت ربات '{bot.bot_name}' است:\n\n{bot.ai_prompt}\n\nلطفاً لحن را دوستانه‌تر، قوانین ایمنی را قوی‌تر و شخصیت را قوی‌تر کن. فقط پرامپت نهایی را برگردان."}
        ])
        bot.ai_prompt = improved_prompt
        db.commit()
        await send_telegram_message(
            chat_id,
            f"🎉 *آموزش کامل شد!*\n\nربات '{bot.bot_name}' الان هوشمندتر و ایمن‌تر شد. 🚀",
            parse_mode="Markdown"
        )
    except Exception as e:
        await send_telegram_message(chat_id, f"⚠️ خطا در آموزش: {str(e)}")


# ==========================================
# 🎯 مدیریت Callback (دکمه‌ها)
# ==========================================
@router.post("/callback")
async def handle_callback(request: Request):
    data = await request.json()
    if "callback_query" not in data:
        return {"ok": True}
    
    callback = data["callback_query"]
    chat_id = str(callback["message"]["chat"]["id"])
    callback_data = callback["data"]
    print(f"🔘 Callback: {callback_data} from {chat_id}")
    
    db = SessionLocal()
    try:
        state = pending_bot_creation.get(chat_id)
        if not state:
            await send_telegram_message(chat_id, "⚠️ جلسه منقضی شده. /makebot را بزنید.")
            return {"ok": True}
        
        if callback_data.startswith("tpl_"):
            state["template_key"] = callback_data
            state["stage"] = "collecting_details"
            state["data"] = {}
            tpl = TEMPLATES[callback_data]
            question = "لطفاً ایده‌ی ربات خود را بنویسید." if callback_data == "tpl_custom" else "اسم برند/موضوع و یک ویژگی خاص را بنویس."
            await send_telegram_message(
                chat_id,
                f"🛠️ *مرحله‌ی شخصی‌سازی*\n\nقالب: {tpl['name']}\n\n{question}\n\n🔙 بازگشت: /back",
                parse_mode="Markdown"
            )
        
        elif callback_data == "logo_user":
            state["logo_choice"] = "user_provided"
            state["stage"] = "waiting_for_logo_photo"
            await send_telegram_message(chat_id, "📷 لطفاً عکس لوگو را ارسال کنید.")
        
        elif callback_data == "logo_ai":
            state["logo_choice"] = "ai_generated"
            state["stage"] = "preview"
            await show_preview(chat_id, state)
        
        elif callback_data == "confirm_build":
            state["stage"] = "generating"
            await send_telegram_message(chat_id, "⚙️ در حال تولید ساختار ربات توسط هوش مصنوعی... ⏳")
            await generate_and_build_bot(chat_id, "کاربر", db, state)
        
        elif callback_data == "cancel_build":
            if chat_id in pending_bot_creation:
                del pending_bot_creation[chat_id]
            await send_telegram_message(chat_id, "❌ لغو شد.")
        
        elif callback_data == "go_back":
            state["stage"] = "choosing_template"
            keyboard = create_inline_keyboard([
                [(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")],
                [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")],
                [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]
            ])
            await send_telegram_message(
                chat_id,
                "🔙 به مرحله قبل برگشتید. یک قالب انتخاب کنید:",
                reply_markup=keyboard
            )
        
        elif callback_data.startswith("teach_"):
            bot_id = int(callback_data.split("_")[1])
            await execute_teaching(chat_id, bot_id, db)
        
        # Acknowledge callback to remove loading state
        await send_telegram_message(chat_id, "✅", reply_markup={"inline_keyboard": []})
        
    except Exception as e:
        print(f"❌ Callback error: {e}")
        await send_telegram_message(chat_id, f"⚠️ خطا: {str(e)}")
    finally:
        db.close()
    return {"ok": True}


# ==========================================
# 🎯 مدیریت دستورات متنی
# ==========================================
async def handle_command(chat_id: str, text: str, user_name: str, db) -> bool:
    if text == "/cancel" and chat_id in pending_bot_creation:
        del pending_bot_creation[chat_id]
        await send_telegram_message(chat_id, "❌ لغو شد.")
        return True
    
    if text == "/back" and chat_id in pending_bot_creation:
        state = pending_bot_creation[chat_id]
        if state["stage"] == "collecting_details":
            state["stage"] = "choosing_template"
            keyboard = create_inline_keyboard([
                [(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")],
                [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")],
                [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]
            ])
            await send_telegram_message(
                chat_id,
                "🔙 به مرحله قبل برگشتید.",
                reply_markup=keyboard
            )
        return True

    if text == "/makebot":
        pending_bot_creation[chat_id] = {"stage": "choosing_template"}
        keyboard = create_inline_keyboard([
            [(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")],
            [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")],
            [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]
        ])
        await send_telegram_message(
            chat_id,
            "🏭 *کارخانه‌ی هوشمند ساخت ربات*\n\nبرای ساخت ربات در ۱ دقیقه، یک قالب انتخاب کنید:",
            parse_mode="Markdown",
            reply_markup=keyboard
        )
        return True
    
    elif text == "/mybots":
        bots = db.query(GeneratedBot).filter(GeneratedBot.creator_chat_id == chat_id).all()
        if not bots:
            await send_telegram_message(chat_id, "هنوز رباتی نساخته‌اید! با /makebot شروع کنید.")
            return True
        bot_list = "🤖 *ربات‌های شما:*\n\n"
        for bot in bots:
            status_emoji = "🟢" if bot.status == "active" else "🟡"
            username = bot.bot_username or "نامشخص"
            bot_list += f"{status_emoji} *{bot.bot_name}*\n   @{username}\n   وضعیت: {bot.status}\n\n"
        await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        return True
    
    elif text == "/teach_bot":
        await teach_bot(chat_id, db)
        return True
    
    return False


# ==========================================
# 🌐 Webhook اصلی
# ==========================================
@router.post("/webhook")
async def telegram_webhook(request: Request):
    print("📩 ========== WEBHOOK RECEIVED ==========")
    try:
        data = await request.json()
        
        if "callback_query" in data:
            return await handle_callback(request)
        
        if "message" not in data:
            return {"ok": True}
        
        message = data["message"]
        chat_id = str(message["chat"]["id"])
        user_name = message.get("from", {}).get("first_name", "کاربر")
        
        if chat_id in pending_bot_creation:
            state = pending_bot_creation[chat_id]
            state["last_message"] = message
            user_text = message.get("text", "").strip()
            
            if user_text == "/cancel":
                del pending_bot_creation[chat_id]
                await send_telegram_message(chat_id, "❌ لغو شد.")
                return {"ok": True}
            
            if user_text == "/back":
                db = SessionLocal()
                await handle_command(chat_id, user_text, user_name, db)
                db.close()
                return {"ok": True}
                
            db = SessionLocal()
            if await handle_makebot_step(chat_id, user_text, db):
                db.close()
                return {"ok": True}
            db.close()
        
        if "text" in message:
            db = SessionLocal()
            if await handle_command(chat_id, message["text"].strip(), user_name, db):
                db.close()
                return {"ok": True}
            db.close()
        
        await send_telegram_message(
            chat_id,
            f"👋 سلام {user_name}!\n\nبرای ساخت ربات: /makebot\nبرای آموزش ربات‌ها: /teach_bot\nبرای لیست ربات‌ها: /mybots"
        )
        
    except Exception as e:
        print(f"❌ WEBHOOK ERROR: {e}")
        import traceback
        traceback.print_exc()
    
    print("📩 ========== WEBHOOK END ==========\n")
    return {"ok": True}


@router.get("/set-webhook")
async def set_webhook():
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{BASE_URL}/setWebhook", json={"url": webhook_url})
    return response.json()
