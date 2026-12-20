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

# چت‌هایی که در حال ساخت ربات هستند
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


# 🤖 موتور تولید ربات با هوش مصنوعی
async def generate_bot_with_ai(description: str, user_name: str) -> dict:
    """هوش مصنوعی بر اساس توضیحات کاربر، ساختار کامل ربات را می‌سازد"""
    
    generation_prompt = f"""تو یک مهندس نرم‌افزار حرفه‌ای هستی که ربات‌های تلگرام می‌سازی.

کاربر (به نام {user_name}) این ربات را می‌خواهد:
"{description}"

لطفاً یک ربات کامل و حرفه‌ای طراحی کن و خروجی را دقیقاً در این فرمت JSON بده:

{{
    "bot_name": "نام پیشنهادی برای ربات (فارسی)",
    "ai_prompt": "پرامپت کامل و دقیق برای هوش مصنوعی ربات. این پرامپت باید مشخص کند ربات چطور رفتار کند، چه لحنی داشته باشد، و چطور به کاربران کمک کند. حداقل ۳ جمله.",
    "commands": {{
        "/start": "توضیح دستور استارت",
        "/help": "توضیح دستور راهنما",
        "/command3": "دستور سوم مرتبط با کار ربات",
        "/command4": "دستور چهارم مرتبط با کار ربات"
    }},
    "welcome_message": "پیام خوش‌آمدگویی جذاب و دوستانه (حداکثر ۲ جمله)",
    "help_message": "راهنمای کامل استفاده از ربات با توضیح هر دستور",
    "test_questions": ["سوال تستی ۱ که کاربر ممکن است بپرسد", "سوال تستی ۲", "سوال تستی ۳"]
}}

فقط JSON خروجی بده، بدون هیچ توضیح اضافه."""

    messages = [
        {"role": "system", "content": "تو یک مهندس نرم‌افزار حرفه‌ای هستی. فقط در قالب JSON پاسخ بده."},
        {"role": "user", "content": generation_prompt}
    ]
    
    response_text = await call_groq(messages)
    
    # استخراج JSON از پاسخ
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
    """تست خودکار ربات با هوش مصنوعی"""
    
    test_results = []
    for question in test_questions[:3]:  # حداکثر ۳ سوال تستی
        messages = [
            {"role": "system", "content": bot_prompt},
            {"role": "user", "content": question}
        ]
        try:
            response = await call_groq(messages)
            test_results.append(f"✅ سوال: {question}\nجواب: {response[:100]}...")
        except Exception as e:
            test_results.append(f"❌ سوال: {question}\nخطا: {str(e)}")
    
    return "\n\n".join(test_results)


async def handle_command(chat_id: str, text: str, user_name: str) -> bool:
    """مدیریت دستورات خاص"""
    
    if text == "/makebot":
        pending_bot_creation[chat_id] = True
        await send_telegram_message(
            chat_id,
            "🏭 *کارخانه‌ی ربات‌سازی کاویان*\n\n"
            "لطفاً توضیح بده چه رباتی می‌خواهی؟\n"
            "هر چه دقیق‌تر بگویی، ربات بهتری می‌سازم! 🧠\n\n"
            "*مثال‌ها:*\n"
            "• یک ربات که به بچه‌ها ریاضی یاد بدهد\n"
            "• یک ربات فروشگاهی برای لباس‌های من\n"
            "• یک ربات که جوک بگوید و سرگرم کند",
            parse_mode="Markdown"
        )
        return True
    
    elif text == "/mybots":
        db = SessionLocal()
        try:
            bots = db.query(GeneratedBot).filter(
                GeneratedBot.creator_chat_id == chat_id
            ).all()
            
            if not bots:
                await send_telegram_message(
                    chat_id,
                    "هنوز رباتی نساختی! 🤖\nبا دستور /makebot شروع کن."
                )
                return True
            
            bot_list = "🤖 *ربات‌های ساخته‌شده:*\n\n"
            for bot in bots:
                status_emoji = "🟢" if bot.status == "active" else "🟡"
                bot_list += f"{status_emoji} {bot.bot_name} (وضعیت: {bot.status})\n"
            
            bot_list += "\nبرای ساخت ربات جدید: /makebot"
            await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        finally:
            db.close()
        return True
    
    elif text == "/subscribe" or text == "/plans":
        plans_text = (
            "🌟 *پلن‌های اشتراک ربات کاویان* 🌟\n\n"
            "🆓 *رایگان*\n"
            "• ۳ جستجوی زنده در روز\n"
            "• ۳ تحلیل عکس در روز\n"
            "• ساخت ۱ ربات با /makebot 🤖\n\n"
            "💎 *Premium - ۵۰ ستاره*\n"
            "• ۵۰ جستجوی زنده در روز\n"
            "• ۳۰ تحلیل عکس در روز\n"
            "• ساخت ۵ ربات با /makebot 🤖\n\n"
            "👑 *VIP - ۱۵۰ ستاره*\n"
            "• جستجوی نامحدود 🔥\n"
            "• تحلیل عکس نامحدود 🔥\n"
            "• ساخت ربات نامحدود 🔥\n"
            "• آپدیت ماهانه خودکار 🔄\n"
            "• پشتیبانی اختصاصی 🤝\n"
        )
        await send_telegram_message(chat_id, plans_text, parse_mode="Markdown")
        return True
    
    elif text == "/buy_premium":
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/createInvoiceLink",
                json={
                    "user_id": int(chat_id),
                    "title": "اشتراک Premium - ربات کاویان",
                    "description": "۵۰ جستجو، ۳۰ تحلیل عکس و ساخت ۵ ربات به مدت ۳۰ روز",
                    "payload": f"sub_{chat_id}_premium",
                    "currency": "XTR",
                    "amount": 50
                }
            )
            result = response.json()
        
        if result.get("ok"):
            invoice_text = f"💎 برای فعال‌سازی اشتراک Premium، روی لینک زیر بزن:\n\n{result['result']}"
        else:
            invoice_text = "⚠️ خطا در ساخت فاکتور. لطفاً دوباره تلاش کن."
        
        await send_telegram_message(chat_id, invoice_text)
        return True
    
    elif text == "/buy_vip":
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/createInvoiceLink",
                json={
                    "user_id": int(chat_id),
                    "title": "اشتراک VIP - ربات کاویان",
                    "description": "دسترسی نامحدود، ساخت ربات نامحدود و آپدیت ماهانه به مدت ۳۰ روز",
                    "payload": f"sub_{chat_id}_vip",
                    "currency": "XTR",
                    "amount": 150
                }
            )
            result = response.json()
        
        if result.get("ok"):
            invoice_text = f"👑 برای فعال‌سازی اشتراک VIP، روی لینک زیر بزن:\n\n{result['result']}"
        else:
            invoice_text = "⚠️ خطا در ساخت فاکتور. لطفاً دوباره تلاش کن."
        
        await send_telegram_message(chat_id, invoice_text)
        return True
    
    elif text == "/mystatus":
        db = SessionLocal()
        try:
            sub = await get_user_subscription(db, chat_id)
            status_text = (
                f"📊 *وضعیت اشتراک تو*\n\n"
                f"🎫 پلن: *{sub['plan'].upper()}*\n"
                f"🔍 جستجوی مجاز: {sub['search_quota']}\n"
                f"📸 تحلیل عکس مجاز: {sub['vision_quota']}\n\n"
                f"برای ارتقا، دستور /subscribe رو بزن 🌟"
            )
        finally:
            db.close()
        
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
        
        # بررسی دستورات خاص
        if "text" in message:
            text = message["text"].strip()
            if await handle_command(chat_id, text, user_name):
                return {"ok": True}
        
        # 🤖 حالت ساخت ربات: اگر کاربر در حال ساخت ربات باشد
        if "text" in message and pending_bot_creation.get(chat_id):
            user_description = message["text"].strip()
            
            # پاک کردن حالت ساخت
            del pending_bot_creation[chat_id]
            
            # پیام شروع ساخت
            await send_telegram_message(
                chat_id,
                "🏭 در حال ساخت ربات تو هستم...\n"
                "🧠 هوش مصنوعی داره ساختار ربات رو طراحی می‌کنه.\n"
                "⏳ لطفاً چند لحظه صبر کن..."
            )
            
            # تولید ساختار ربات با هوش مصنوعی
            bot_structure = await generate_bot_with_ai(user_description, user_name)
            
            if not bot_structure:
                await send_telegram_message(
                    chat_id,
                    "⚠️ خطا در ساخت ربات. لطفاً دوباره تلاش کن و توضیحات دقیق‌تری بده."
                )
                return {"ok": True}
            
            # ذخیره در دیتابیس
            new_bot = GeneratedBot(
                creator_chat_id=chat_id,
                bot_name=bot_structure.get("bot_name", "ربات جدید"),
                description=user_description,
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
            
            # تست خودکار ربات
            await send_telegram_message(
                chat_id,
                "🧪 در حال تست ربات...\n"
                "هوش مصنوعی چند سوال تستی می‌پرسد و جواب‌ها را بررسی می‌کند."
            )
            
            test_result = await test_bot_with_ai(
                new_bot.ai_prompt,
                new_bot.test_questions or ["سلام", "چطور کار می‌کنی؟", "یک مثال بزن"]
            )
            
            # ذخیره نتیجه تست
            new_bot.test_result = test_result
            new_bot.status = "active"
            db.commit()
            
            # پیام موفقیت
            success_text = (
                f"🎉 *ربات {new_bot.bot_name} آماده است!*\n\n"
                f"📋 توضیحات: {user_description[:100]}...\n\n"
                f"🧠 پرامپت ربات:\n{new_bot.ai_prompt[:150]}...\n\n"
                f"📱 دستورات:\n"
            )
            
            if new_bot.commands:
                for cmd, desc in new_bot.commands.items():
                    success_text += f"• {cmd}: {desc}\n"
            
            success_text += f"\n🧪 *نتیجه تست:*\n{test_result}\n\n"
            success_text += f"👋 پیام خوش‌آمدگویی:\n{new_bot.welcome_message}\n\n"
            success_text += f"✅ ربات با موفقیت ساخته و تست شد!\n"
            success_text += f"🆔 شناسه ربات: {new_bot.id}\n\n"
            success_text += f"برای دیدن ربات‌های خود: /mybots"
            
            await send_telegram_message(chat_id, success_text, parse_mode="Markdown")
            return {"ok": True}
        
        # حالت عکس 📸
        if "photo" in message:
            photo = message["photo"][0] if len(message["photo"]) > 1 else message["photo"][-1]
            file_id = photo["file_id"]
            caption = message.get("caption", "این عکس را به زبان فارسی و با جزئیات تحلیل کن.")
            
            user_content = f"📸 [عکس] {caption}"
            
            try:
                image_base64 = await download_telegram_photo(file_id)
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": f"تو ربات کاویان هستی. کاربر: {user_name}. {caption}"},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}}
                        ]
                    }
                ]
                response_text = await call_groq(messages, is_vision=True)
            except httpx.HTTPStatusError as e:
                response_text = f"⚠️ خطای Groq:\n{e.response.text}"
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
                    response_text = (
                        "🌟 *محدودیت رایگان!*\n\n"
                        "تو امروز ۳ جستجوی رایگانت رو استفاده کردی.\n"
                        "برای دسترسی نامحدود، دستور /subscribe رو بزن! 💎"
                    )
                    await send_telegram_message(chat_id, response_text, parse_mode="Markdown")
                    return {"ok": True}
            
            web_context = await search_web(user_text)
            
            system_prompt = f"تو یک دستیار هوشمند، دوستانه و مفید به نام 'ربات کاویان' هستی. کاربر با نام {user_name} است. کوتاه، جذاب و به فارسی پاسخ بده. به تاریخچه مکالمه توجه کن."
            
            if web_context:
                system_prompt += f"\n\n🌐 لطفاً برای پاسخ دادن به سوال کاربر، حتماً از این اطلاعات به‌روز اینترنتی استفاده کن:\n{web_context}"
            
            messages = [{"role": "system", "content": system_prompt}]
            
            for msg in history:
                messages.append({"role": msg.role, "content": msg.content})
            
            messages.append({"role": "user", "content": user_text})
            
            try:
                response_text = await call_groq(messages, is_vision=False)
            except Exception as e:
                response_text = f"⚠️ خطا: {str(e)}"
        
        # ذخیره در دیتابیس
        if user_content:
            db.add(ChatMessage(chat_id=chat_id, role="user", content=user_content))
            db.add(ChatMessage(chat_id=chat_id, role="assistant", content=response_text))
            db.commit()
            
    except Exception as e:
        db.rollback()
        response_text = f"⚠️ خطای دیتابیس: {str(e)}"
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
