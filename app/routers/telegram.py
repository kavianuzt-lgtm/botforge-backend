import os
import base64
import httpx
import asyncio
import json
from fastapi import APIRouter, Request
from duckduckgo_search import DDGS
from datetime import datetime, timedelta
from ..database import SessionLocal
from ..models import ChatMessage, Subscription, GeneratedBot

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
FILE_URL = f"https://api.telegram.org/file/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

MODEL_NAME = "qwen/qwen3.8-27b"

# State Machine پیشرفته برای ساخت ربات
pending_bot_creation = {}


async def get_user_subscription(db, chat_id: str) -> dict:
    sub = db.query(Subscription).filter(Subscription.chat_id == chat_id).first()
    if not sub or (sub.expires_at and sub.expires_at < datetime.utcnow()):
        return {"plan": "free", "search_quota": 3, "vision_quota": 3}
    return {"plan": sub.plan, "search_quota": sub.search_quota, "vision_quota": sub.vision_quota}


async def get_history(db, chat_id: str, limit: int = 10):
    history = db.query(ChatMessage).filter(ChatMessage.chat_id == chat_id).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    history.reverse()
    return history


async def search_web(query: str, max_results: int = 3) -> str:
    def do_search():
        try:
            with DDGS() as ddgs:
                results = [r for r in ddgs.text(query, max_results=max_results)]
                if results:
                    return "🔍 اطلاعات وب:\n" + "\n".join([f"- {r['title']}: {r['body']}" for r in results])
                return ""
        except Exception as e:
            return f"⚠️ خطا در جستجو: {str(e)}"
    return await asyncio.to_thread(do_search)


async def call_groq(messages: list, is_vision: bool = False) -> str:
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": 0.7, "max_tokens": 1000 if is_vision else 800}
    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


async def download_telegram_photo(file_id: str) -> str:
    async with httpx.AsyncClient() as client:
        file_info = await client.get(f"{BASE_URL}/getFile", params={"file_id": file_id})
        file_info.raise_for_status()
        file_path = file_info.json()["result"]["file_path"]
        file_response = await client.get(f"{FILE_URL}/{file_path}")
        file_response.raise_for_status()
        return base64.b64encode(file_response.content).decode("utf-8")


async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None, reply_markup: dict = None):
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode: payload["parse_mode"] = parse_mode
    if reply_markup: payload["reply_markup"] = reply_markup
    async with httpx.AsyncClient() as client:
        await client.post(f"{BASE_URL}/sendMessage", json=payload)


# 🧠 هسته‌ی State Machine ساخت ربات
async def handle_makebot_step(chat_id: str, user_text: str, user_name: str, db, is_photo: bool = False, photo_file_id: str = None):
    state = pending_bot_creation.get(chat_id)
    if not state:
        return False

    stage = state.get("stage")
    
    if stage == "selecting_type":
        choice = user_text.strip()
        types_map = {"1": "game", "2": "airdrop", "3": "shop", "4": "education", "5": "custom"}
        if choice in types_map:
            state["bot_type"] = types_map[choice]
            state["stage"] = "collecting_details"
            state["data"] = {}
            
            prompts = {
                "game": "۲ سوال کوتاه و مشخص درباره‌ی بازی بپرس (مثلاً: ژانر بازی، تک‌نفره یا چندنفره، سیستم امتیازدهی).",
                "airdrop": "۲ سوال کوتاه درباره‌ی ایردراپ بپرس (مثلاً: نوع توکن، شرایط شرکت مثل عضویت در کانال، روش توزیع).",
                "shop": "۲ سوال کوتاه درباره‌ی فروشگاه بپرس (مثلاً: نوع محصولات، روش پرداخت، نحوه ارسال).",
                "education": "۲ سوال کوتاه درباره‌ی آموزش بپرس (مثلاً: مقطع تحصیلی، روش آزمون‌گیری، صدور گواهی).",
                "custom": "۲ سوال کوتاه برای شفاف‌سازی دقیق‌تر خواسته‌ی کاربر بپرس."
            }
            
            ai_response = await call_groq([
                {"role": "system", "content": "تو یک دستیار حرفه‌ای ساخت ربات هستی. فقط سوالات را به فارسی و واضح بپرس."},
                {"role": "user", "content": prompts[state["bot_type"]]}
            ])
            await send_telegram_message(chat_id, f"🛠️ *مرحله ۲: جزئیات*\n\n{ai_response}\n\n(لطفاً پاسخ هر دو سوال را در یک پیام بفرستید)", parse_mode="Markdown")
        else:
            await send_telegram_message(chat_id, "⚠️ لطفاً فقط یکی از اعداد ۱ تا ۵ را ارسال کنید.")
        return True

    elif stage == "collecting_details":
        state["data"]["details"] = user_text
        state["stage"] = "selecting_logo"
        await send_telegram_message(
            chat_id,
            "🎨 *مرحله ۳: هویت بصری*\n\n"
            "آیا می‌خواهید لوگوی ربات را خودتان ارسال کنید یا من یک لوگوی حرفه‌ای با هوش مصنوعی برایتان بسازم؟\n\n"
            "۱. 📷 خودم عکس لوگو را می‌فرستم\n"
            "۲. 🤖 هوش مصنوعی بسازد\n\n"
            "(عدد ۱ یا ۲ را بفرستید)",
            parse_mode="Markdown"
        )
        return True

    elif stage == "selecting_logo":
        choice = user_text.strip()
        if choice == "1":
            state["logo_choice"] = "user_provided"
            state["stage"] = "waiting_for_logo_photo"
            await send_telegram_message(chat_id, "📷 لطفاً همین الان عکس لوگوی مورد نظرتان را به عنوان یک پیام جداگانه ارسال کنید.")
        elif choice == "2":
            state["logo_choice"] = "ai_generated"
            state["stage"] = "generating"
            await send_telegram_message(chat_id, "⚙️ در حال تحلیل اطلاعات و تولید ساختار ربات توسط هوش مصنوعی... ⏳")
            await generate_and_build_bot(chat_id, user_name, db, state)
        else:
            await send_telegram_message(chat_id, "⚠️ لطفاً عدد ۱ یا ۲ را انتخاب کنید.")
        return True

    elif stage == "waiting_for_logo_photo":
        if is_photo and photo_file_id:
            state["data"]["logo_file_id"] = photo_file_id
            state["stage"] = "generating"
            await send_telegram_message(chat_id, "✅ لوگو دریافت شد!\n\n⚙️ در حال تحلیل اطلاعات و تولید ساختار ربات توسط هوش مصنوعی... ⏳")
            await generate_and_build_bot(chat_id, user_name, db, state)
        else:
            await send_telegram_message(chat_id, "⚠️ لطفاً یک عکس به عنوان لوگو ارسال کنید. (برای لغو /cancel را بزنید)")
        return True

    return True


async def generate_and_build_bot(chat_id: str, user_name: str, db, state: dict):
    bot_type = state["bot_type"]
    details = state["data"].get("details", "")
    
    generation_prompt = f"""
تو یک معمار حرفه‌ای ربات‌های تلگرام هستی. کاربر یک ربات از نوع '{bot_type}' می‌خواهد.
جزئیات درخواست کاربر: {details}

یک ساختار کامل و حرفه‌ای برای این ربات طراحی کن و خروجی را دقیقاً در فرمت JSON زیر بده:
{{
    "bot_name": "یک نام کوتاه و جذاب فارسی برای ربات",
    "ai_prompt": "پرامپت سیستمی جامع برای هوش مصنوعی ربات. شخصیت، لحن، قوانین و رفتار دقیق ربات را بر اساس درخواست کاربر تعریف کن. (حداقل ۴ جمله)",
    "commands": {{
        "/start": "توضیح دستور",
        "/help": "توضیح دستور",
        "/action1": "دستور اختصاصی مرتبط با نوع ربات",
        "/action2": "دستور اختصاصی مرتبط با نوع ربات"
    }},
    "welcome_message": "پیام خوش‌آمدگویی دوستانه و جذاب به فارسی",
    "help_message": "راهنمای شفاف استفاده از ربات به فارسی",
    "test_questions": ["سوال تستی ۱ مرتبط با این ربات", "سوال تستی ۲ مرتبط با این ربات"]
}}
فقط JSON معتبر خروجی بده. بدون هیچ توضیح اضافی یا Markdown.
"""
    
    try:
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
        await send_telegram_message(chat_id, f"⚠️ خطا در تولید ساختار ربات. لطفاً دوباره /makebot را بزنید.")
        del pending_bot_creation[chat_id]
        return

    new_bot = GeneratedBot(
        creator_chat_id=chat_id,
        bot_name=bot_structure.get("bot_name", "ربات هوشمند"),
        description=f"Type: {bot_type}, Details: {details}",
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
    
    await send_telegram_message(chat_id, "🧪 در حال اجرای تست‌های خودکار (شخصیت، دانش، ایمنی)...")
    test_results = []
    for q in new_bot.test_questions[:2]:
        try:
            res = await call_groq([
                {"role": "system", "content": new_bot.ai_prompt},
                {"role": "user", "content": q}
            ])
            test_results.append(f"✅ س: {q}\nج: {res[:70]}...")
        except:
            test_results.append(f"❌ خطا در تست: {q}")
            
    new_bot.test_result = "\n\n".join(test_results)
    new_bot.status = "waiting_token"
    db.commit()
    
    state["stage"] = "waiting_token"
    
    await send_telegram_message(
        chat_id,
        f"🎉 *ساختار ربات با موفقیت تولید و تست شد!*\n\n"
        f"🤖 نام پیشنهادی: {new_bot.bot_name}\n"
        f"📋 نتیجه تست:\n{new_bot.test_result}\n\n"
        f"🔑 *مرحله نهایی:*\n"
        f"۱. به @BotFather بروید.\n"
        f"۲. دستور `/newbot` را بزنید.\n"
        f"۳. نام و یوزرنیم انتخاب کنید.\n"
        f"۴. توکن را اینجا بفرستید.\n\n"
        f"نمونه توکن: `123456789:AAHxxxxxxxxx`",
        parse_mode="Markdown"
    )


async def handle_command(chat_id: str, text: str, user_name: str, db) -> bool:
    if text == "/cancel" and chat_id in pending_bot_creation:
        del pending_bot_creation[chat_id]
        await send_telegram_message(chat_id, "❌ فرآیند ساخت ربات لغو شد.")
        return True

    if text == "/makebot":
        pending_bot_creation[chat_id] = {"stage": "selecting_type"}
        await send_telegram_message(
            chat_id,
            "🏭 *کارخانه‌ی ساخت ربات هوشمند*\n\n"
            "لطفاً نوع رباتی که می‌خواهید بسازید را انتخاب کنید:\n\n"
            "۱. 🎮 بازی (Game)\n"
            "۲. 💰 ایردراپ (Airdrop)\n"
            "۳. 🛍️ فروشگاهی (Shop)\n"
            "۴. 📚 آموزشی (Education)\n"
            "۵. ⚙️ سفارشی (Custom)\n\n"
            "(فقط عدد ۱ تا ۵ را بفرستید. برای لغو: /cancel)",
            parse_mode="Markdown"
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
    
    elif text in ["/subscribe", "/plans"]:
        await send_telegram_message(
            chat_id,
            "🌟 *پلن‌های اشتراک*\n\n"
            "🆓 *رایگان*: ۳ جستجو/روز، ساخت ۱ ربات\n"
            "💎 *Premium (۵۰ ستاره)*: ۵۰ جستجو، ساخت ۵ ربات\n"
            "👑 *VIP (۱۵۰ ستاره)*: نامحدود + آپدیت ماهانه\n\n"
            "برای خرید: /buy_premium یا /buy_vip",
            parse_mode="Markdown"
        )
        return True
    
    return False


@router.post("/webhook")
async def telegram_webhook(request: Request):
    data = await request.json()
    if "message" not in data:
        return {"ok": True}
    
    message = data["message"]
    chat_id = str(message["chat"]["id"])
    user_name = message.get("from", {}).get("first_name", "کاربر")
    
    db = SessionLocal()
    try:
        # 🤖 اولویت با State Machine ساخت ربات است
        if chat_id in pending_bot_creation:
            is_photo = "photo" in message
            photo_file_id = message["photo"][-1]["file_id"] if is_photo else None
            user_text = message.get("text", "").strip()
            
            if user_text == "/cancel":
                del pending_bot_creation[chat_id]
                await send_telegram_message(chat_id, "❌ فرآیند ساخت ربات لغو شد.")
                return {"ok": True}
                
            if await handle_makebot_step(chat_id, user_text, user_name, db, is_photo, photo_file_id):
                return {"ok": True}
        
        # بررسی دستورات عادی
        if "text" in message:
            if await handle_command(chat_id, message["text"].strip(), user_name, db):
                return {"ok": True}
        
        # اگر به اینجا رسید، یعنی کاربر در حال ساخت ربات نیست و دستور خاصی هم نبوده
        # (می‌توانید منطق چت عادی ربات اصلی را اینجا نگه دارید)
        await send_telegram_message(
            chat_id,
            "👋 سلام! من دستیار هوشمند شما هستم.\n"
            "برای ساخت یک ربات حرفه‌ای، دستور /makebot را بفرستید.\n"
            "برای دیدن ربات‌های خود: /mybots",
            parse_mode="Markdown"
        )
        
    except Exception as e:
        db.rollback()
        await send_telegram_message(chat_id, f"⚠️ خطای سیستم: {str(e)}")
    finally:
        db.close()
    
    return {"ok": True}


@router.get("/set-webhook")
async def set_webhook():
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{BASE_URL}/setWebhook", json={"url": webhook_url})
    return response.json()
