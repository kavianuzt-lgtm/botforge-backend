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

# ذخیره‌ی وضعیت کاربران در حال ساخت ربات
pending_bot_creation = {}


async def get_user_subscription(db, chat_id: str) -> dict:
    sub = db.query(Subscription).filter(
        Subscription.chat_id == chat_id
    ).first()
    
    if not sub:
        return {"plan": "free", "search_quota": 3, "vision_quota": 3}
    
    if sub.expires_at and sub.expires_at < datetime.utcnow():
        return {"plan": "free", "search_quota": 3, "vision_quota": 3}
    
    return {
        "plan": sub.plan,
        "search_quota": sub.search_quota,
        "vision_quota": sub.vision_quota
    }


async def get_history(db, chat_id: str, limit: int = 10):
    history = db.query(ChatMessage).filter(
        ChatMessage.chat_id == chat_id
    ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    history.reverse()
    return history


async def search_web(query: str, max_results: int = 3) -> str:
    def do_search():
        try:
            with DDGS() as ddgs:
                results = [r for r in ddgs.text(query, max_results=max_results)]
                if results:
                    context = "\n".join([f"- {r['title']}: {r['body']}" for r in results])
                    return f"🔍 اطلاعات یافت‌شده در وب:\n{context}"
                return ""
        except Exception as e:
            return f"⚠️ خطا در جستجو: {str(e)}"
    return await asyncio.to_thread(do_search)


async def call_groq(messages: list, is_vision: bool = False) -> str:
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 1000 if is_vision else 800
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(GROQ_URL, json=payload, headers=headers)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]


async def download_telegram_photo(file_id: str) -> str:
    async with httpx.AsyncClient() as client:
        file_info = await client.get(f"{BASE_URL}/getFile", params={"file_id": file_id})
        file_info.raise_for_status()
        file_path = file_info.json()["result"]["file_path"]
        file_response = await client.get(f"{FILE_URL}/{file_path}")
        file_response.raise_for_status()
        return base64.b64encode(file_response.content).decode("utf-8")


async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None):
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    async with httpx.AsyncClient() as client:
        await client.post(f"{BASE_URL}/sendMessage", json=payload)


# 🤖 تولید ساختار ربات با هوش مصنوعی
async def generate_bot_with_ai(description: str, user_name: str) -> dict:
    generation_prompt = f"""تو یک مهندس نرم‌افزار حرفه‌ای هستی که ربات‌های تلگرام می‌سازی.
کاربر (به نام {user_name}) این ربات را می‌خواهد: "{description}"

لطفاً یک ربات کامل و حرفه‌ای طراحی کن و خروجی را دقیقاً در این فرمت JSON بده:
{{
    "bot_name": "نام پیشنهادی برای ربات (فارسی، کوتاه)",
    "ai_prompt": "پرامپت کامل برای هوش مصنوعی ربات (حداقل ۳ جمله، مشخص کن چه لحنی داشته باشد و چه کاری انجام دهد)",
    "commands": {{"/start": "شروع", "/help": "راهنما", "/about": "درباره ربات"}},
    "welcome_message": "پیام خوش‌آمدگویی جذاب",
    "help_message": "راهنمای استفاده از ربات",
    "test_questions": ["سوال تستی ۱", "سوال تستی ۲", "سوال تستی ۳"]
}}
فقط JSON خروجی بده، بدون هیچ توضیح اضافه."""

    messages = [
        {"role": "system", "content": "تو یک مهندس نرم‌افزار حرفه‌ای هستی. فقط JSON خروجی بده."},
        {"role": "user", "content": generation_prompt}
    ]
    
    response_text = await call_groq(messages)
    
    try:
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0]
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0]
        return json.loads(response_text.strip())
    except:
        return None


# 🧪 تست خودکار ربات
async def test_bot_with_ai(bot_prompt: str, test_questions: list) -> str:
    test_results = []
    for question in test_questions[:2]:
        messages = [
            {"role": "system", "content": bot_prompt},
            {"role": "user", "content": question}
        ]
        try:
            response = await call_groq(messages)
            test_results.append(f"✅ س: {question}\nج: {response[:80]}...")
        except Exception as e:
            test_results.append(f"❌ خطا: {str(e)}")
    return "\n\n".join(test_results)


async def handle_command(chat_id: str, text: str, user_name: str, db_session) -> bool:
    if text == "/makebot":
        user_sub = await get_user_subscription(db_session, chat_id)
        bot_count = db_session.query(GeneratedBot).filter(
            GeneratedBot.creator_chat_id == chat_id
        ).count()
        
        max_bots = 1 if user_sub["plan"] == "free" else (5 if user_sub["plan"] == "premium" else 999)
        
        if bot_count >= max_bots:
            await send_telegram_message(
                chat_id,
                f"🚫 در پلن {user_sub['plan']} فقط {max_bots} ربات می‌توانی بسازی.\nارتقا بده: /subscribe 💎"
            )
            return True
        
        pending_bot_creation[chat_id] = {"step": "description"}
        await send_telegram_message(
            chat_id,
            "🏭 *کارخانه‌ی ربات‌سازی کاویان*\n\n"
            "چه رباتی می‌خواهی؟ توضیح بده:\n\n"
            "*مثال‌ها:*\n"
            "• ربات فروشگاهی لباس 🛍️\n"
            "• ربات آموزش ریاضی 📚\n"
            "• ربات پشتیبانی 🎧\n"
            "• ربات سرگرمی 🎮",
            parse_mode="Markdown"
        )
        return True
    
    elif text == "/mybots":
        bots = db_session.query(GeneratedBot).filter(
            GeneratedBot.creator_chat_id == chat_id
        ).all()
        
        if not bots:
            await send_telegram_message(chat_id, "هنوز رباتی نساختی! با /makebot شروع کن.")
            return True
        
        bot_list = "🤖 *ربات‌های ساخته‌شده:*\n\n"
        for bot in bots:
            status_emoji = "🟢" if bot.status == "active" else "🟡"
            username = bot.bot_username or "نامشخص"
            bot_list += f"{status_emoji} *{bot.bot_name}*\n   @{username}\n   وضعیت: {bot.status}\n\n"
        
        await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        return True
    
    elif text in ["/subscribe", "/plans"]:
        plans_text = (
            "🌟 *پلن‌های اشتراک ربات کاویان* 🌟\n\n"
            "🆓 *رایگان*\n• ۳ جستجو و ۳ تحلیل عکس در روز\n• ساخت ۱ ربات\n\n"
            "💎 *Premium - ۵۰ ستاره*\n• ۵۰ جستجو و ۳۰ تحلیل عکس\n• ساخت ۵ ربات\n• ۳۰ روز\n\n"
            "👑 *VIP - ۱۵۰ ستاره*\n• نامحدود 🔥\n• ربات نامحدود\n• آپدیت ماهانه 🔄\n\n"
            "/buy_premium | /buy_vip"
        )
        await send_telegram_message(chat_id, plans_text, parse_mode="Markdown")
        return True
    
    elif text == "/buy_premium":
        async with httpx.AsyncClient() as client:
            response = await client.post(f"{BASE_URL}/createInvoiceLink", json={
                "user_id": int(chat_id),
                "title": "Premium - ربات کاویان",
                "description": "۵۰ جستجو + ۳۰ عکس + ۵ ربات (۳۰ روز)",
                "payload": f"sub_{chat_id}_premium",
                "currency": "XTR", "amount": 50
            })
            result = response.json()
        if result.get("ok"):
            await send_telegram_message(chat_id, f"💎 لینک پرداخت:\n{result['result']}")
        return True
    
    elif text == "/buy_vip":
        async with httpx.AsyncClient() as client:
            response = await client.post(f"{BASE_URL}/createInvoiceLink", json={
                "user_id": int(chat_id),
                "title": "VIP - ربات کاویان",
                "description": "دسترسی نامحدود + ربات نامحدود (۳۰ روز)",
                "payload": f"sub_{chat_id}_vip",
                "currency": "XTR", "amount": 150
            })
            result = response.json()
        if result.get("ok"):
            await send_telegram_message(chat_id, f"👑 لینک پرداخت:\n{result['result']}")
        return True
    
    elif text == "/mystatus":
        sub = await get_user_subscription(db_session, chat_id)
        status_text = (
            f"📊 *وضعیت تو*\n\n"
            f"🎫 پلن: *{sub['plan'].upper()}*\n"
            f"🔍 جستجو: {sub['search_quota']}\n"
            f"📸 عکس: {sub['vision_quota']}"
        )
        await send_telegram_message(chat_id, status_text, parse_mode="Markdown")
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
    
    response_text = "متأسفانه الان نمی‌توانم پاسخ دهم."
    user_content = ""
    
    db = SessionLocal()
    try:
        history = await get_history(db, chat_id)
        
        # 🤖 منطق ساخت ربات فرزند (دو مرحله‌ای)
        if "text" in message and chat_id in pending_bot_creation:
            state = pending_bot_creation[chat_id]
            user_text = message["text"].strip()
            
            # ═══ مرحله ۱: کاربر توضیحات را داده ═══
            if state["step"] == "description":
                await send_telegram_message(
                    chat_id,
                    "🧠 در حال طراحی ربات توسط هوش مصنوعی...\n⏳ چند ثانیه صبر کن."
                )
                
                bot_structure = await generate_bot_with_ai(user_text, user_name)
                
                if not bot_structure:
                    await send_telegram_message(chat_id, "⚠️ خطا در طراحی. دوباره تلاش کن: /makebot")
                    del pending_bot_creation[chat_id]
                    return {"ok": True}
                
                # ذخیره اولیه
                new_bot = GeneratedBot(
                    creator_chat_id=chat_id,
                    bot_name=bot_structure.get("bot_name", "ربات جدید"),
                    description=user_text,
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
                
                # تست خودکار
                await send_telegram_message(
                    chat_id,
                    f"✅ طراحی انجام شد: *{new_bot.bot_name}*\n\n🧪 در حال تست...",
                    parse_mode="Markdown"
                )
                
                test_result = await test_bot_with_ai(
                    new_bot.ai_prompt,
                    new_bot.test_questions or ["سلام"]
                )
                
                new_bot.test_result = test_result
                new_bot.status = "waiting_token"
                db.commit()
                
                pending_bot_creation[chat_id] = {"step": "token", "bot_id": new_bot.id}
                
                await send_telegram_message(
                    chat_id,
                    f"🧪 *نتیجه تست:*\n{test_result}\n\n"
                    f"✅ *{new_bot.bot_name}* آماده است!\n\n"
                    f"🔑 *قدم آخر:*\n"
                    f"۱. برو به @BotFather\n"
                    f"۲. /newbot بزن\n"
                    f"۳. نام و یوزرنیم انتخاب کن\n"
                    f"۴. توکن را برای من بفرست 🔑\n\n"
                    f"توکن شبیه این است:\n`123456789:AAHxxxxxxxxx`",
                    parse_mode="Markdown"
                )
                return {"ok": True}
            
            # ═══ مرحله ۲: کاربر توکن را فرستاده ═══
            elif state["step"] == "token":
                bot_token = user_text
                bot_id = state["bot_id"]
                
                new_bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
                
                if not new_bot:
                    await send_telegram_message(chat_id, "⚠️ ربات پیدا نشد.")
                    del pending_bot_creation[chat_id]
                    return {"ok": True}
                
                await send_telegram_message(
                    chat_id, "🔑 در حال اعتبارسنجی توکن..."
                )
                
                # اعتبارسنجی توکن
                try:
                    async with httpx.AsyncClient() as client:
                        me_resp = await client.get(f"https://api.telegram.org/bot{bot_token}/getMe")
                        me_data = me_resp.json()
                        
                        if not me_data.get("ok"):
                            raise Exception("Invalid token")
                        
                        bot_username = me_data["result"].get("username", "unknown")
                except:
                    await send_telegram_message(
                        chat_id,
                        "❌ توکن نامعتبر!\nمطمئن شو از @BotFather کپی کرده‌ای.\nتوکن شبیه: `123456789:AAHxxxxxxx`",
                        parse_mode="Markdown"
                    )
                    return {"ok": True}
                
                # تنظیم Webhook
                webhook_url = f"https://botforge-backend-gv5z.onrender.com/api/v1/child/webhook/{bot_id}"
                
                try:
                    async with httpx.AsyncClient() as client:
                        wh_resp = await client.post(
                            f"https://api.telegram.org/bot{bot_token}/setWebhook",
                            json={"url": webhook_url}
                        )
                        if not wh_resp.json().get("ok"):
                            raise Exception("Webhook failed")
                except Exception as e:
                    await send_telegram_message(chat_id, f"❌ خطا در اتصال: {str(e)}")
                    return {"ok": True}
                
                # ذخیره نهایی
                new_bot.bot_token = bot_token
                new_bot.bot_username = bot_username
                new_bot.webhook_url = webhook_url
                new_bot.is_connected = True
                new_bot.status = "active"
                db.commit()
                
                del pending_bot_creation[chat_id]
                
                await send_telegram_message(
                    chat_id,
                    f"🎉🎉🎉 *تبریک! ربات {new_bot.bot_name} متولد شد!* 🎉🎉🎉\n"
                    f"━━━━━━━━━━━━━━━━━\n"
                    f"✅ ربات جداگانه و مستقل است\n"
                    f"✅ مغز هوشمند فعال شد\n"
                    f"✅ وب‌هوک متصل شد\n"
                    f"━━━━━━━━━━━━━━━━━\n"
                    f"🤖 یوزرنیم: @{bot_username}\n"
                    f"🔗 لینک: https://t.me/{bot_username}\n"
                    f"━━━━━━━━━━━━━━━━━\n"
                    f"🚀 الان برو و رباتت را تست کن!\n"
                    f"📋 لیست ربات‌ها: /mybots",
                    parse_mode="Markdown"
                )
                return {"ok": True}
        
        # بررسی دستورات خاص
        if "text" in message:
            text = message["text"].strip()
            if await handle_command(chat_id, text, user_name, db):
                return {"ok": True}
        
        # حالت عکس 📸
        if "photo" in message:
            photo = message["photo"][0] if len(message["photo"]) > 1 else message["photo"][-1]
            file_id = photo["file_id"]
            caption = message.get("caption", "این عکس را به فارسی تحلیل کن.")
            user_content = f"📸 [عکس] {caption}"
            
            try:
                image_base64 = await download_telegram_photo(file_id)
                messages = [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"تو ربات کاویان هستی. کاربر: {user_name}. {caption}"},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}}
                    ]
                }]
                response_text = await call_groq(messages, is_vision=True)
            except Exception as e:
                response_text = f"⚠️ خطا: {str(e)}"
        
        # حالت متنی 💬
        elif "text" in message:
            user_text = message["text"]
            user_content = user_text
            
            user_sub = await get_user_subscription(db, chat_id)
            if user_sub["plan"] == "free":
                today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
                today_messages = db.query(ChatMessage).filter(
                    ChatMessage.chat_id == chat_id,
                    ChatMessage.role == "assistant",
                    ChatMessage.created_at >= today_start
                ).count()
                
                if today_messages >= user_sub["search_quota"]:
                    await send_telegram_message(
                        chat_id,
                        "🌟 *محدودیت رایگان!*\n۳ جستجوی امروزت تمام شد.\nارتقا: /subscribe 💎",
                        parse_mode="Markdown"
                    )
                    return {"ok": True}
            
            web_context = await search_web(user_text)
            system_prompt = f"تو ربات کاویان هستی. کاربر: {user_name}. به فارسی پاسخ بده."
            if web_context:
                system_prompt += f"\n\n🌐 اطلاعات وب:\n{web_context}"
            
            messages = [{"role": "system", "content": system_prompt}]
            for msg in history:
                messages.append({"role": msg.role, "content": msg.content})
            messages.append({"role": "user", "content": user_text})
            
            try:
                response_text = await call_groq(messages, is_vision=False)
            except Exception as e:
                response_text = f"⚠️ خطا: {str(e)}"
        
        if user_content:
            db.add(ChatMessage(chat_id=chat_id, role="user", content=user_content))
            db.add(ChatMessage(chat_id=chat_id, role="assistant", content=response_text))
            db.commit()
            
    except Exception as e:
        db.rollback()
        response_text = f"⚠️ خطا: {str(e)}"
    finally:
        db.close()
    
    await send_telegram_message(chat_id, response_text)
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
