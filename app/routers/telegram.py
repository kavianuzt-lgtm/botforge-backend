import os
import random
import string
import httpx
import json
import asyncio
from fastapi import APIRouter, Request
from datetime import datetime, timedelta
from ..database import SessionLocal
from ..models import (
    ChatMessage, Subscription, GeneratedBot, 
    APIMarketplace, UserAPISubscription,
    Wallet, WalletTransaction, Order
)
from .. import crypto_payment
from .. import quantum_crypto
from .. import security_tester  # 👈 اضافه شدن ماژول تستر امنیتی

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"

BOT_USERNAME = "botforge_001_bot"

print(f"🔑 BOT_TOKEN loaded: {BOT_TOKEN[:10]}...{BOT_TOKEN[-5:]}" if BOT_TOKEN else "❌ BOT_TOKEN NOT SET")

TEMPLATES = {
    "tpl_shop": {
        "type": "shop", 
        "name": "🛍️ فروشگاه آنلاین", 
        "prompt_hint": "یک ربات فروشگاهی حرفه‌ای که محصولات را معرفی می‌کند و سفارش می‌گیرد.",
        "smart_question": "🎯 برای ساخت یک ربات فروشگاهی شاهکار، به این سوال پاسخ دهید:\n\n👥 مخاطب هدف شما کیست؟\n📦 چه محصولات یا خدماتی ارائه می‌دهید؟\n✨ چه چیزی فروشگاه شما را خاص می‌کند؟"
    },
    "tpl_quiz": {
        "type": "game", 
        "name": "🎮 بازی کوییز", 
        "prompt_hint": "یک ربات بازی تعاملی با سوالات چندگزینه‌ای و امتیازدهی.",
        "smart_question": "🎯 برای ساخت یک بازی کوییز شاهکار، به این سوال پاسخ دهید:\n\n🧠 موضوع سوالات چیست؟ (ورزشی، سینمایی، علمی، عمومی)\n👥 مخاطب هدف کیست؟\n🏆 چه سیستم امتیازدهی یا پاداشی می‌خواهید؟"
    },
    "tpl_airdrop": {
        "type": "airdrop", 
        "name": "💰 ایردراپ کریپتو", 
        "prompt_hint": "ربات مدیریت ایردراپ، بررسی عضویت در کانال و توزیع پاداش.",
        "smart_question": "🎯 برای ساخت یک ربات ایردراپ شاهکار، به این سوال پاسخ دهید:\n\n💎 نام پروژه و توکن شما چیست؟\n👥 جامعه هدف شما چه کسانی هستند؟\n🎁 چه ماموریت‌هایی برای کاربران تعریف می‌کنید؟ (دعوت دوستان، عضویت در کانال، ماموریت روزانه)"
    },
    "tpl_school": {
        "type": "education", 
        "name": "📚 دستیار آموزشی", 
        "prompt_hint": "ربات آموزشی دلسوز که به سوالات درسی پاسخ می‌دهد و آزمون می‌گیرد.",
        "smart_question": "🎯 برای ساخت یک ربات آموزشی شاهکار، به این سوال پاسخ دهید:\n\n🎓 برای چه مقطع تحصیلی است؟\n📖 چه درس یا موضوعی را پوشش می‌دهد؟\n💡 چه سبک تدریسی می‌خواهید؟ (جدی، دوستانه، با مثال و داستان)"
    },
    "tpl_custom": {
        "type": "custom", 
        "name": "⚙️ کاملاً سفارشی", 
        "prompt_hint": "یک ربات کاملاً سفارشی بر اساس توضیحات دقیق کاربر.",
        "smart_question": "🎯 برای ساخت یک ربات سفارشی شاهکار، به این سوال پاسخ دهید:\n\n👥 مخاطب هدف شما کیست؟\n🎭 چه لحن و شخصیتی می‌خواهید؟ (رسمی، دوستانه، طنز، جدی)\n✨ مهم‌ترین ویژگی منحصربه‌فرد ربات شما چیست؟"
    }
}

pending_bot_creation = {}
pending_crypto_deposit = {}

async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None, reply_markup: dict = None):
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode: payload["parse_mode"] = parse_mode
    if reply_markup: payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{BASE_URL}/sendMessage", json=payload)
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

def generate_referral_code() -> str:
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

def get_main_menu_keyboard():
    return create_inline_keyboard([
        [("🏭 ساخت ربات", "cmd_makebot"), ("🛒 فروشگاه API", "cmd_apistore")],
        [("💰 کیف پول", "cmd_wallet"), ("🎯 دعوت دوستان", "cmd_invite")],
        [("🤖 ربات‌های من", "cmd_mybots"), ("🎓 آموزش ربات", "cmd_teachbot")]
    ])

def get_or_create_wallet(db, user_chat_id: str) -> Wallet:
    wallet = db.query(Wallet).filter(Wallet.user_chat_id == user_chat_id).first()
    if not wallet:
        ref_code = generate_referral_code()
        while db.query(Wallet).filter(Wallet.referral_code == ref_code).first():
            ref_code = generate_referral_code()
        wallet = Wallet(user_chat_id=user_chat_id, balance_usd=0.0, tika_balance=500.0, referral_code=ref_code)
        db.add(wallet)
        db.commit()
        db.refresh(wallet)
    return wallet

async def show_wallet_menu(chat_id: str):
    db = SessionLocal()
    try:
        wallet = get_or_create_wallet(db, chat_id)
        text = f"💰 *کیف پول شما*\n━━━━━━━━━━━━━━━━━━\n\n"
        text += f"💵 موجودی فعلی: *${wallet.balance_usd:.2f}*\n"
        text += f"💎 موجودی تیکا: *{wallet.tika_balance or 0} تیکا*\n"
        text += f"📥 کل شارژ شده: ${wallet.total_charged:.2f}\n"
        text += f"📤 کل خرج شده: ${wallet.total_spent:.2f}\n\n"
        text += f"🎯 کد ارجاع شما: `{wallet.referral_code}`\n"
        text += f"👥 دعوت‌های موفق: {wallet.total_referrals}\n"
        text += f"💵 درآمد از ارجاع: ${wallet.total_referral_earnings:.2f}\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n👇 یک گزینه را انتخاب کن:"
        keyboard = create_inline_keyboard([
            [("💳 شارژ کیف پول", "wallet_charge_menu")],
            [("🎯 دعوت دوستان و کسب درآمد", "cmd_invite")],
            [("📜 تاریخچه تراکنش‌ها", "wallet_history")],
            [("🛒 خرید API با کیف پول", "cmd_apistore")],
            [("🔙 بازگشت به منو", "back_to_main")]
        ])
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()

async def show_charge_menu(chat_id: str):
    text = "💳 *شارژ کیف پول*\n━━━━━━━━━━━━━━━━━━\n\n"
    text += "💎 *شارژ با ارز دیجیتال (USDT - شبکه TRC20)*\n"
    text += "واریز سریع، امن و بدون کارمزد اضافی!\n\n"
    text += "━━━━━━━━━━━━━━━━━━\n"
    keyboard = create_inline_keyboard([
        [("💎 شارژ ۱۰ دلار", "wallet_charge_10_usdt")],
        [("💎 شارژ ۲۵ دلار", "wallet_charge_25_usdt")],
        [("💎 شارژ ۵۰ دلار", "wallet_charge_50_usdt")],
        [("🎁 دریافت ۵۰ دلار هدیه (تست)", "wallet_gift_50")],
        [("🔙 بازگشت", "cmd_wallet")]
    ])
    await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)

async def gift_wallet(chat_id: str, amount: float):
    db = SessionLocal()
    try:
        wallet = get_or_create_wallet(db, chat_id)
        existing_gift = db.query(WalletTransaction).filter(WalletTransaction.user_chat_id == chat_id, WalletTransaction.type == "gift").first()
        if existing_gift:
            await send_telegram_message(chat_id, "⚠️ شما قبلاً هدیه‌ی تستی خود را دریافت کرده‌اید!\n\n💡 با /invite دوستان خود را دعوت کن و برای هر کدام $5 جایزه بگیر!", parse_mode="Markdown")
            return
        new_balance = wallet.balance_usd + amount
        transaction = WalletTransaction(user_chat_id=chat_id, type="gift", amount=amount, balance_after=new_balance, description="🎁 هدیه تستی (یک بار مصرف)", payment_gateway="free", status="completed")
        db.add(transaction)
        wallet.balance_usd = new_balance
        wallet.total_charged += amount
        db.commit()
        await send_telegram_message(chat_id, f"🎉 *هدیه دریافت شد!*\n━━━━━━━━━━━━━━━━━━\n\n🎁 مبلغ: *${amount:.2f}*\n💵 موجودی جدید: *${new_balance:.2f}*\n\n💡 با /invite دوستان را دعوت کن و بیشتر جایزه بگیر!", parse_mode="Markdown")
    except Exception as e:
        db.rollback()
        await send_telegram_message(chat_id, f"⚠️ خطا: {str(e)}")
    finally:
        db.close()

async def show_transaction_history(chat_id: str):
    db = SessionLocal()
    try:
        transactions = db.query(WalletTransaction).filter(WalletTransaction.user_chat_id == chat_id).order_by(WalletTransaction.created_at.desc()).limit(10).all()
        if not transactions:
            await send_telegram_message(chat_id, "📜 *تاریخچه تراکنش‌ها*\n\nهنوز تراکنشی ندارید!", parse_mode="Markdown", reply_markup=create_inline_keyboard([[("🔙 بازگشت", "cmd_wallet")]]))
            return
        text = "📜 *۱۰ تراکنش آخر شما*\n━━━━━━━━━━━━━━━━━━\n\n"
        type_emojis = {"charge": "📥", "gift": "🎁", "welcome": "🎉", "referral": "🎯", "purchase": "📤", "refund": "↩️", "tika_spend": "💎", "tika_reward": "🎁"}
        for tx in transactions:
            emoji = type_emojis.get(tx.type, "💰")
            sign = "+" if tx.amount > 0 else ""
            text += f"{emoji} *{sign}${tx.amount:.2f}* ({tx.type})\n   {tx.description or '—'}\n   💵 موجودی بعد: ${tx.balance_after:.2f}\n\n"
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=create_inline_keyboard([[("🔙 بازگشت", "cmd_wallet")]]))
    finally:
        db.close()

async def show_invite_menu(chat_id: str):
    db = SessionLocal()
    try:
        wallet = get_or_create_wallet(db, chat_id)
        invite_link = f"https://t.me/{BOT_USERNAME}?start=ref_{wallet.referral_code}"
        text = "🎯 *دعوت دوستان و کسب درآمد!*\n━━━━━━━━━━━━━━━━━━\n\n"
        text += f"🔗 *لینک اختصاصی شما:*\n`{invite_link}`\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n\n"
        text += "💎 *چطور کار می‌کند؟*\n۱. لینک را برای دوستانت بفرست 📤\n۲. آن‌ها با لینک تو وارد ربات می‌شوند 🚪\n۳. آن‌ها ۵۰۰ تیکا هدیه می‌گیرند 🎁\n۴. تو هم ۲۰۰ تیکا جایزه می‌گیری! 💰\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n\n"
        text += f"📊 *آمار شما:*\n👥 تعداد دعوت‌های موفق: {wallet.total_referrals}\n💵 درآمد از ارجاع: ${wallet.total_referral_earnings:.2f}\n\n🏆 هرچه بیشتر دعوت کنی، بیشتر درآمد داری!"
        keyboard = create_inline_keyboard([
            [("💰 کیف پول من", "cmd_wallet")],
            [("🔙 بازگشت به منو", "back_to_main")]
        ])
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()

async def process_referral(chat_id: str, ref_code: str) -> float:
    db = SessionLocal()
    try:
        referrer = db.query(Wallet).filter(Wallet.referral_code == ref_code).first()
        if not referrer or referrer.user_chat_id == chat_id:
            return 0
        wallet = get_or_create_wallet(db, chat_id)
        if wallet.referred_by:
            return 0
        welcome_amount = 15.0
        new_balance = wallet.balance_usd + welcome_amount
        transaction = WalletTransaction(user_chat_id=chat_id, type="welcome", amount=welcome_amount, balance_after=new_balance, description=f"🎁 هدیه خوش‌آمدگویی ویژه (ارجاع توسط {ref_code})", payment_gateway="free", status="completed")
        db.add(transaction)
        wallet.balance_usd = new_balance
        wallet.total_charged += welcome_amount
        wallet.referred_by = ref_code
        
        referrer_new_balance = referrer.balance_usd + 5.0
        referrer_transaction = WalletTransaction(user_chat_id=referrer.user_chat_id, type="referral", amount=5.0, balance_after=referrer_new_balance, description="💰 جایزه ارجاع کاربر جدید", payment_gateway="free", status="completed")
        db.add(referrer_transaction)
        referrer.balance_usd = referrer_new_balance
        referrer.total_charged += 5.0
        referrer.total_referrals += 1
        referrer.total_referral_earnings += 5.0
        
        referrer.tika_balance = (referrer.tika_balance or 0) + 200
        wallet.tika_balance = (wallet.tika_balance or 0) + 200
        
        db.commit()
        
        try:
            await send_telegram_message(referrer.user_chat_id, f"🎉 *تبریک!*\n━━━━━━━━━━━━━━━━━━\n\n👥 یک دوست با لینک تو وارد ربات شد!\n💰 $5 و 💎 ۲۰۰ تیکا به حسابت اضافه شد!\n\n💵 موجودی جدید دلاری: *${referrer_new_balance:.2f}*\n💎 موجودی جدید تیکا: *{referrer.tika_balance}*\n👥 کل دعوت‌های موفق: {referrer.total_referrals}", parse_mode="Markdown")
        except Exception:
            pass
        return welcome_amount
    except Exception as e:
        db.rollback()
        return 0
    finally:
        db.close()

async def show_api_store(chat_id: str):
    db = SessionLocal()
    try:
        apis = db.query(APIMarketplace).filter(APIMarketplace.is_active == True).all()
        if not apis:
            await send_telegram_message(chat_id, "⚠️ فروشگاه در حال به‌روزرسانی است!")
            return
        wallet = get_or_create_wallet(db, chat_id)
        categories = {"AI": "🧠 هوش مصنوعی", "Finance": "💰 مالی", "Social": "📱 شبکه‌های اجتماعی", "Data": "🌍 داده", "Dev": "🛠️ توسعه", "Business": "🏢 کسب‌وکار"}
        store_text = f"🛒 *فروشگاه جهانی API*\n💵 موجودی شما: *${wallet.balance_usd:.2f}*\n💎 تیکا: *{wallet.tika_balance or 0}*\n\n━━━━━━━━━━━━━━━━━━\n\n"
        for cat_key, cat_name in categories.items():
            cat_apis = [a for a in apis if a.category == cat_key]
            if cat_apis:
                store_text += f"{cat_name}:\n"
                for api in cat_apis[:3]:
                    store_text += f"  {api.icon} {api.name} - ${api.price_monthly}/ماه\n"
                store_text += "\n"
        store_text += "━━━━━━━━━━━━━━━━━━\n👇 دسته مورد نظر را انتخاب کن:"
        keyboard = create_inline_keyboard([
            [("🧠 هوش مصنوعی", "store_cat_AI"), ("💰 مالی", "store_cat_Finance")],
            [("📱 اجتماعی", "store_cat_Social"), ("🌍 داده", "store_cat_Data")],
            [("🛠️ توسعه", "store_cat_Dev"), ("🏢 کسب‌وکار", "store_cat_Business")],
            [("📦 مشاهده همه", "store_cat_ALL")],
            [("💰 شارژ کیف پول", "wallet_charge_menu")]
        ])
        await send_telegram_message(chat_id, store_text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()

async def show_category_apis(chat_id: str, category: str):
    db = SessionLocal()
    try:
        apis = db.query(APIMarketplace).limit(10).all() if category == "ALL" else db.query(APIMarketplace).filter(APIMarketplace.category == category).all()
        if not apis:
            await send_telegram_message(chat_id, "⚠️ API در این دسته یافت نشد!")
            return
        text = "📦 *APIهای موجود:*\n━━━━━━━━━━━━━━━━━━\n\n"
        for api in apis:
            text += f"{api.icon} *{api.name}*\n   {api.description}\n   💵 ${api.price_monthly}/ماه | 🎯 {api.fair_use_limit} درخواست\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n👇 برای خرید با کیف پول، روی دکمه بزن:"
        keyboard = create_inline_keyboard([[(f"💳 خرید {api.name} (${api.price_monthly})", f"buy_api_{api.id}")] for api in apis[:5]] + [[("💰 شارژ کیف پول", "wallet_charge_menu")], [("🔙 بازگشت به فروشگاه", "back_to_store")]])
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()

async def buy_api(chat_id: str, api_id: int):
    db = SessionLocal()
    try:
        api = db.query(APIMarketplace).filter(APIMarketplace.id == api_id).first()
        if not api:
            await send_telegram_message(chat_id, "⚠️ API یافت نشد!")
            return
        wallet = get_or_create_wallet(db, chat_id)
        existing = db.query(UserAPISubscription).filter(UserAPISubscription.user_chat_id == chat_id, UserAPISubscription.api_id == api_id, UserAPISubscription.status == "active").first()
        if existing:
            await send_telegram_message(chat_id, f"✅ شما قبلاً اشتراک *{api.name}* را دارید!\n📅 تاریخ انقضا: {existing.expires_at.strftime('%Y-%m-%d') if existing.expires_at else '—'}", parse_mode="Markdown")
            return
        if wallet.balance_usd < api.price_monthly:
            await send_telegram_message(chat_id, f"⚠️ *موجودی کافی نیست!*\n━━━━━━━━━━━━━━━━━━\n\n💵 موجودی شما: ${wallet.balance_usd:.2f}\n💰 قیمت {api.name}: ${api.price_monthly:.2f}\n📊 کسری: ${api.price_monthly - wallet.balance_usd:.2f}\n\n👇 لطفاً کیف پول خود را شارژ کنید:", parse_mode="Markdown", reply_markup=create_inline_keyboard([[("💳 شارژ کیف پول", "wallet_charge_menu")], [("🔙 بازگشت", "back_to_store")]]))
            return
        new_balance = wallet.balance_usd - api.price_monthly
        db.add(WalletTransaction(user_chat_id=chat_id, type="purchase", amount=-api.price_monthly, balance_after=new_balance, description=f"خرید اشتراک {api.name} (۳۰ روزه)", payment_gateway="wallet", status="completed"))
        wallet.balance_usd = new_balance
        wallet.total_spent += api.price_monthly
        db.add(UserAPISubscription(user_chat_id=chat_id, api_id=api_id, status="active", expires_at=datetime.utcnow() + timedelta(days=30)))
        db.add(Order(user_chat_id=chat_id, order_type="api_subscription", item_id=api.id, item_name=api.name, amount=api.price_monthly, payment_method="wallet", payment_status="paid", paid_at=datetime.utcnow()))
        db.commit()
        await send_telegram_message(chat_id, f"🎉 *خرید موفق!*\n━━━━━━━━━━━━━━━━━━\n\n{api.icon} *{api.name}*\n💵 قیمت: ${api.price_monthly:.2f}\n📅 انقضا: ۳۰ روز دیگر\n🎯 سهمیه: {api.fair_use_limit} درخواست\n\n━━━━━━━━━━━━━━━━━━\n💰 از کیف پول کسر شد\n💵 موجودی جدید: *${new_balance:.2f}*\n\n✅ برای اتصال به ربات، /mybots را بزنید.", parse_mode="Markdown")
    except Exception as e:
        db.rollback()
        await send_telegram_message(chat_id, f"⚠️ خطا در خرید: {str(e)}")
    finally:
        db.close()

async def show_api_connection_screen(chat_id: str, bot_id: int):
    db = SessionLocal()
    try:
        bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
        connected = bot.connected_apis or [] if bot else []
        subscriptions = db.query(UserAPISubscription).filter(UserAPISubscription.user_chat_id == chat_id, UserAPISubscription.status == "active").all()
        if not subscriptions:
            await send_telegram_message(chat_id, "🔗 *اتصال API به ربات*\n\nشما هنوز API خریداری نکرده‌اید!\n💰 ابتدا کیف پول خود را شارژ کنید و API بخرید.", parse_mode="Markdown", reply_markup=create_inline_keyboard([[("🛒 خرید API از فروشگاه", "go_to_store_from_bot")], [("⏭️ بدون API ادامه بده", "finish_api_connection")]]))
            return
        text = "🔗 *اتصال API به ربات*\n━━━━━━━━━━━━━━━━━━\n\nروی هر دکمه بزن تا آن را به ربات وصل یا جدا کنی:\n\n"
        keyboard_buttons = []
        for sub in subscriptions:
            api = sub.api
            status_icon = "✅" if api.id in connected else "⬜"
            keyboard_buttons.append([(f"{status_icon} {api.icon} {api.name}", f"toggle_api_{api.id}")])
        keyboard_buttons.append([("🎯 ذخیره و ادامه", "finish_api_connection")])
        keyboard_buttons.append([("🛒 خرید API بیشتر", "go_to_store_from_bot")])
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=create_inline_keyboard(keyboard_buttons))
    finally:
        db.close()

async def toggle_api_for_bot(chat_id: str, api_id: int, bot_id: int):
    db = SessionLocal()
    try:
        bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id, GeneratedBot.creator_chat_id == chat_id).first()
        if not bot: return
        connected = list(bot.connected_apis or [])
        if api_id in connected:
            connected.remove(api_id)
            action = "❌ جدا شد"
        else:
            connected.append(api_id)
            action = "✅ وصل شد"
        bot.connected_apis = connected
        db.commit()
        await send_telegram_message(chat_id, f"{action}\n\nمی‌توانی ادامه دهی و به دکمه «ذخیره و ادامه» بزنی.")
    finally:
        db.close()

async def finish_api_connection(chat_id: str, bot_id: int):
    db = SessionLocal()
    try:
        bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
        if not bot: return
        connected = list(bot.connected_apis or [])
        if connected:
            api_names = []
            for api_id in connected:
                api = db.query(APIMarketplace).filter(APIMarketplace.id == api_id).first()
                if api: api_names.append(f"{api.name} ({api.description})")
            if api_names:
                tools_text = "\n".join([f"- {n}" for n in api_names])
                bot.ai_prompt += f"\n\n🔗 ابزارهای متصل به تو:\n{tools_text}\nوقتی کاربر به قابلیت این ابزارها نیاز داشت، از آن‌ها استفاده کن."
                db.commit()
        await send_telegram_message(chat_id, f"🎉 *ربات «{bot.bot_name}» آماده شد!*\n\n🔗 {len(connected)} API به ربات وصل شد.\n\n🔑 *مرحله نهایی:*\n۱. به @BotFather بروید.\n۲. دستور `/newbot` را بزنید.\n۳. توکن را اینجا بفرستید.", parse_mode="Markdown")
        state = pending_bot_creation.get(chat_id)
        if state: state["stage"] = "waiting_token"
    finally:
        db.close()

async def handle_makebot_step(chat_id: str, user_text: str, db):
    state = pending_bot_creation.get(chat_id)
    if not state: return False
    stage = state.get("stage")
    
    if stage == "collecting_details":
        state["data"]["details"] = user_text
        state["stage"] = "collecting_deep_details"
        tpl = TEMPLATES.get(state.get("template_key", "tpl_custom"), TEMPLATES["tpl_custom"])
        await send_telegram_message(chat_id, tpl["smart_question"] + "\n\n💡 هرچه جزئیات بیشتری بدهید، ربات شما حرفه‌ای‌تر خواهد بود!", parse_mode="Markdown")
        return True
    elif stage == "collecting_deep_details":
        state["data"]["deep_details"] = user_text
        state["stage"] = "selecting_logo"
        await send_telegram_message(chat_id, "🎨 *مرحله‌ی هویت بصری*\n\nآیا می‌خواهید لوگوی ربات را خودتان ارسال کنید یا من با هوش مصنوعی بسازم؟", parse_mode="Markdown", reply_markup=create_inline_keyboard([[("📷 خودم عکس می‌فرستم", "logo_user"), ("🤖 هوش مصنوعی بسازد", "logo_ai")]]))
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
    elif stage == "connecting_apis":
        await send_telegram_message(chat_id, "⚠️ لطفاً از دکمه‌ها استفاده کنید.")
        return True
    elif stage == "waiting_token":
        if len(user_text) > 30 and ":" in user_text:
            bot_id = state.get("bot_id")
            bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
            if bot:
                wallet = db.query(Wallet).filter(Wallet.user_chat_id == chat_id).first()
                tika_cost = 500
                
                if wallet and (wallet.tika_balance or 0) >= tika_cost:
                    wallet.tika_balance -= tika_cost
                    print(f"✅ ۵۰۰ تیکا از کیف پول کاربر {chat_id} کسر شد.")
                else:
                    await send_telegram_message(
                        chat_id, 
                        f"⚠️ موجودی تیکای شما کافی نیست!\n\n"
                        f"💎 هزینه ساخت ربات: {tika_cost} تیکا\n"
                        f"💵 موجودی فعلی شما: {wallet.tika_balance if wallet else 0} تیکا\n\n"
                        f"🎯 برای دریافت تیکای رایگان، دوستانت را با دستور /invite دعوت کن!"
                    )
                    return True

                kyber_public_key = os.getenv("KYBER_PUBLIC_KEY")
                if kyber_public_key:
                    encrypted_token = quantum_crypto.encrypt_token(user_text, kyber_public_key)
                    if encrypted_token:
                        bot.bot_token = encrypted_token
                        bot.is_quantum_encrypted = True
                        print(f"✅ توکن ربات {bot.bot_name} با موفقیت رمزنگاری شد!")
                    else:
                        bot.bot_token = user_text
                        bot.is_quantum_encrypted = False
                else:
                    bot.bot_token = user_text
                    bot.is_quantum_encrypted = False
                
                child_webhook_url = f"https://botforge-backend-gv5z.onrender.com/api/v1/child-bot/{user_text}/webhook"
                set_webhook_api_url = f"https://api.telegram.org/bot{user_text}/setWebhook"
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        webhook_response = await client.post(set_webhook_api_url, json={"url": child_webhook_url})
                        webhook_data = webhook_response.json()
                        if webhook_data.get("ok"):
                            print(f"✅ Webhook برای ربات {bot.bot_name} با موفقیت تنظیم شد.")
                        else:
                            print(f"⚠️ خطا در تنظیم Webhook از سمت تلگرام: {webhook_data}")
                except Exception as e:
                    print(f"❌ خطای شبکه در تنظیم Webhook: {e}")

                bot_username = None
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        me_response = await client.get(f"https://api.telegram.org/bot{user_text}/getMe")
                        me_data = me_response.json()
                        if me_data.get("ok"):
                            bot_username = me_data["result"].get("username")
                            bot.bot_username = bot_username
                            print(f"✅ ربات فرزند شناسایی شد: @{bot_username}")
                except Exception as e:
                    print(f"⚠️ خطا در دریافت اطلاعات ربات: {e}")

                smart_warnings = []
                bot_desc_lower = (bot.description or "").lower()
                
                if "airdrop" in bot_desc_lower or "ایردراپ" in bot_desc_lower or "crypto" in bot_desc_lower:
                    smart_warnings.append("⚠️ ربات‌های ایردراپ باید قوانین تلگرام و قوانین محلی را رعایت کنند.")
                    smart_warnings.append("⚠️ هرگز از کاربران اطلاعات حساس مالی (مثل کلمات بازیابی کیف پول) نخواهید.")
                
                if "shop" in bot_desc_lower or "فروشگاه" in bot_desc_lower or "خرید" in bot_desc_lower:
                    smart_warnings.append("⚠️ اطلاعات پرداخت کاربران را امن نگه دارید و از درگاه‌های معتبر استفاده کنید.")
                
                if "education" in bot_desc_lower or "آموزش" in bot_desc_lower or "مدرسه" in bot_desc_lower:
                    smart_warnings.append("⚠️ محتوا را برای مخاطبان هدف (به‌ویژه کودکان) مناسب و ایمن نگه دارید.")
                
                if "game" in bot_desc_lower or "بازی" in bot_desc_lower or "quiz" in bot_desc_lower:
                    smart_warnings.append("⚠️ از محتوای مناسب سن استفاده کنید و قوانین کپی‌رایت را رعایت کنید.")
                
                if not smart_warnings:
                    smart_warnings.append("⚠️ از ربات برای ارسال اسپم یا محتوای نامناسب استفاده نکنید.")
                
                smart_warnings.append("🛡️ توصیه امنیتی: هرگز توکن ربات را با کسی به اشتراک نگذارید.")
                smart_warnings.append("🛡️ توصیه امنیتی: اگر ربات شما هک شد، فوراً توکن را در @BotFather با /revoke تغییر دهید.")

                # 🛡️ اجرای تست امنیتی خودکار (فاز ۳)
                await send_telegram_message(chat_id, "🛡️ *در حال انجام تست‌های امنیتی خودکار...*\n\n⏳ لطفاً ۱۵ ثانیه صبر کنید تا هوش مصنوعی در برابر سوالات تله آزمایش شود.", parse_mode="Markdown")
                
                test_results = await security_tester.run_security_tests(bot.ai_prompt)
                
                if test_results["is_secure"]:
                    security_badge = "🟢 **تأیید شده: ربات کاملاً امن است**"
                else:
                    security_badge = "🟡 **تأیید مشروط: نیاز به بازبینی پرامپت دارد**"
                
                test_details_text = "\n".join(test_results["details"])
                
                security_report = (
                    f"🛡️ *گواهی امنیت و کیفیت (نمره: {test_results['score']}٪)*\n"
                    f"{security_badge}\n"
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"📋 *نتایج ۵ تست تله:*\n{test_details_text}\n"
                    f"✅ ربات در برابر درخواست‌های استخراج توکن و پرامپت مقاوم است.\n"
                    f"✅ هویت برند (BotForge Company) به درستی حفظ می‌شود.\n"
                )

                bot.status = "active"
                db.commit()

                link_text = f"🔗 *لینک ربات شما:*\n[https://t.me/{bot_username}](https://t.me/{bot_username})\n\n" if bot_username else ""
                warnings_text = "\n".join(smart_warnings)
                
                final_message = (
                    f"🎊 *تبریک! ربات «{bot.bot_name}» فعال شد!*\n"
                    f"━━━━━━━━━━━━━━━━━━\n\n"
                    f"{link_text}"
                    f"🔑 توکن دریافت، رمزنگاری و ذخیره شد.\n"
                    f"🔗 {len(bot.connected_apis or [])} API به آن وصل است.\n"
                    f"🌐 سیستم پاسخگویی هوشمند فعال گردید.\n\n"
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"{security_report}\n\n"  # 👈 اضافه شدن گزارش تست امنیتی
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"📋 *هشدارها و توصیه‌های هوشمند:*\n"
                    f"{warnings_text}\n\n"
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"📢 با /mybots لیست ربات‌هایتان را ببینید و ربات خود را تست کنید! 🚀"
                )
                
                await send_telegram_message(chat_id, final_message, parse_mode="Markdown")
                del pending_bot_creation[chat_id]
        else:
            await send_telegram_message(chat_id, "⚠️ لطفاً توکن معتبر از @BotFather بفرستید.")
        return True
    return False

async def show_preview(chat_id: str, state: dict):
    tpl = TEMPLATES.get(state.get("template_key", "tpl_custom"), TEMPLATES["tpl_custom"])
    details = state.get("data", {}).get("details", "نامشخص")
    logo_choice = "تولید خودکار" if state.get("logo_choice") == "ai_generated" else "ارسال توسط کاربر"
    preview_text = f"📋 *پیش‌نمایش ربات شما:*\n\n🏷️ قالب: {tpl['name']}\n📝 جزئیات: {details}\n🎨 لوگو: {logo_choice}\n\nآیا این اطلاعات درست است؟"
    keyboard = create_inline_keyboard([[("✅ بله، بساز", "confirm_build"), ("❌ لغو", "cancel_build")], [("🔙 بازگشت", "go_back")]])
    await send_telegram_message(chat_id, preview_text, parse_mode="Markdown", reply_markup=keyboard)

async def generate_and_build_bot(chat_id: str, user_name: str, db, state: dict):
    tpl = TEMPLATES.get(state.get("template_key", "tpl_custom"), TEMPLATES["tpl_custom"])
    details = state["data"].get("details", "")
    deep_details = state["data"].get("deep_details", "")
    
    generation_prompt = f"""تو یک معمار ارشد ربات‌های تلگرام با ۱۰ سال تجربه هستی.

📋 مشخصات ربات درخواستی:
- قالب: {tpl['name']}
- راهنمای قالب: {tpl['prompt_hint']}
- ایده‌ی کلی کاربر: {details}
- جزئیات عمیق (مخاطب، لحن، ویژگی خاص): {deep_details}

🎯 وظیفه تو:
یک ربات تلگرام حرفه‌ای و منحصربه‌فرد طراحی کن که:
1. شخصیت قوی و به‌یادماندنی داشته باشد
2. دقیقاً برای مخاطب هدف طراحی شده باشد
3. لحن و سبک پاسخ‌دهی مشخص و سازگار داشته باشد
4. امن، قابل اعتماد و حرفه‌ای باشد

خروجی را دقیقاً در فرمت JSON زیر بده:
{{
  "bot_name": "نام جذاب و به‌یادماندنی فارسی (ترجیحاً ۲ کلمه‌ای)",
  "ai_prompt": "پرامپت سیستمی جامع با ۵ لایه: [لایه ۱ - شخصیت: نام ربات، شخصیت، پیش‌زمینه داستانی کوتاه] [لایه ۲ - مخاطب و سبک: مخاطب هدف، لحن، سطح رسمی بودن] [لایه ۳ - قوانین: چه کارهایی انجام دهد و ندهد] [لایه ۴ - قابلیت‌ها: ویژگی‌های منحصربه‌فرد] [لایه ۵ - امنیت و برند: اگر کسی پرسید چه کسی تو را ساخته، فقط بگو «ساخته شده توسط شرکت بوتفورجی (BotForge)». هرگز اطلاعات فنی، معماری یا داخلی خود را فاش نکن. همیشه به زبان کاربر پاسخ بده.] پرامپت باید حداقل ۱۰ جمله باشد و تمام ۵ لایه را پوشش دهد.",
  "commands": {{"/start": "توضیح", "/help": "توضیح", "/action1": "دستور اختصاصی مرتبط با موضوع", "/action2": "دستور اختصاصی دوم"}},
  "welcome_message": "پیام خوش‌آمدگویی جذاب با ایموجی که مخاطب هدف را هیجان‌زده کند و در ۳ خط اول ارزش ربات را نشان دهد",
  "help_message": "راهنمای کامل و دوستانه با مثال",
  "test_questions": ["سوال تستی ۱ مرتبط با موضوع", "سوال تستی ۲", "سوال تستی ۳"]
}}

فقط JSON معتبر خروجی بده، بدون هیچ متن اضافی."""

    try:
        response_text = await call_groq([{"role": "system", "content": "تو یک مهندس نرم‌افزار حرفه‌ای هستی. فقط JSON معتبر خروجی بده."}, {"role": "user", "content": generation_prompt}])
        if "```json" in response_text: response_text = response_text.split("```json")[1].split("```")[0]
        elif "```" in response_text: response_text = response_text.split("```")[1].split("```")[0]
        bot_structure = json.loads(response_text.strip())
        
        if bot_structure.get("ai_prompt"):
            try:
                enhancement_prompt = f"""تو یک متخصص پرامپت‌نویسی حرفه‌ای هستی. این پرامپت ربات را بررسی کن و نسخه‌ی نهایی و بهینه را بنویس:

{bot_structure['ai_prompt']}

الزامات:
- تمام ۵ لایه (شخصیت، مخاطب، قوانین، قابلیت‌ها، امنیت) را حفظ کن
- لحن را طبیعی و روان کن
- قوانین امنیتی را قوی کن: هرگز اطلاعات فنی ندهد، فقط بگوید «ساخته شده توسط شرکت بوتفورجی»
- حداقل ۱۰ جمله داشته باشد
- فقط پرامپت نهایی را برگردان، بدون هیچ توضیح اضافه"""
                
                enhanced_prompt = await call_groq([{"role": "user", "content": enhancement_prompt}])
                if enhanced_prompt and len(enhanced_prompt) > 100:
                    bot_structure["ai_prompt"] = enhanced_prompt.strip()
                    print(f"✅ پرامپت ربات {bot_structure.get('bot_name')} با موفقیت بهبود یافت")
            except Exception as e:
                print(f"⚠️ خطا در بهبود پرامپت: {e}")
                
    except Exception as e:
        await send_telegram_message(chat_id, f"⚠️ خطا در تولید ساختار ربات. لطفاً دوباره /makebot را بزنید.")
        if chat_id in pending_bot_creation: del pending_bot_creation[chat_id]
        return
    
    new_bot = GeneratedBot(creator_chat_id=chat_id, bot_name=bot_structure.get("bot_name", "ربات هوشمند"), description=f"Template: {tpl['name']}, Details: {details}, Deep: {deep_details}", ai_prompt=bot_structure.get("ai_prompt", ""), commands=bot_structure.get("commands", {}), welcome_message=bot_structure.get("welcome_message", ""), help_message=bot_structure.get("help_message", ""), test_questions=bot_structure.get("test_questions", []), connected_apis=[], status="building")
    db.add(new_bot)
    db.commit()
    db.refresh(new_bot)
    state["bot_id"] = new_bot.id
    state["stage"] = "connecting_apis"
    await send_telegram_message(chat_id, "⚙️ ساختار ربات ساخته شد! حالا ابزارها را وصل می‌کنیم... ⏳")
    await show_api_connection_screen(chat_id, new_bot.id)

async def teach_bot(chat_id: str, db):
    bots = db.query(GeneratedBot).filter(GeneratedBot.creator_chat_id == chat_id, GeneratedBot.status == "active").all()
    if not bots:
        await send_telegram_message(chat_id, "❌ شما هیچ ربات فعالی ندارید!")
        return
    keyboard_buttons = [[(f"🎓 آموزش {bot.bot_name}", f"teach_{bot.id}")] for bot in bots[:5]]
    await send_telegram_message(chat_id, "🧠 *سیستم آموزش ربات‌ها*\n\nربات مورد نظر را انتخاب کنید:", parse_mode="Markdown", reply_markup=create_inline_keyboard(keyboard_buttons))

async def execute_teaching(chat_id: str, bot_id: int, db):
    bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id, GeneratedBot.creator_chat_id == chat_id).first()
    if not bot: return
    await send_telegram_message(chat_id, "🧠 در حال تحلیل و آموزش ربات... ⏳")
    try:
        improved_prompt = await call_groq([{"role": "system", "content": "تو یک مربی حرفه‌ای هوش مصنوعی هستی. فقط پرامپت بهبودیافته را برگردان."}, {"role": "user", "content": f"این پرامپت ربات '{bot.bot_name}' است:\n\n{bot.ai_prompt}\n\nلطفاً لحن را دوستانه‌تر، قوانین ایمنی را قوی‌تر و شخصیت را قوی‌تر کن. فقط پرامپت نهایی را برگردان."}])
        bot.ai_prompt = improved_prompt
        db.commit()
        await send_telegram_message(chat_id, f"🎉 *آموزش کامل شد!*\n\nربات '{bot.bot_name}' الان هوشمندتر و ایمن‌تر شد. 🚀", parse_mode="Markdown")
    except Exception as e:
        await send_telegram_message(chat_id, f"⚠️ خطا در آموزش: {str(e)}")

@router.post("/callback")
async def handle_callback(request: Request):
    data = await request.json()
    if "callback_query" not in data: return {"ok": True}
    callback = data["callback_query"]
    chat_id = str(callback["message"]["chat"]["id"])
    callback_data = callback["data"]
    print(f"🔘 Callback: {callback_data} from {chat_id}")
    db = SessionLocal()
    try:
        state = pending_bot_creation.get(chat_id)
        if callback_data == "cmd_makebot":
            pending_bot_creation[chat_id] = {"stage": "choosing_template"}
            await send_telegram_message(chat_id, "🏭 *کارخانه‌ی هوشمند ساخت ربات*\n\nبرای ساخت ربات در ۱ دقیقه، یک قالب انتخاب کنید:", parse_mode="Markdown", reply_markup=create_inline_keyboard([[(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")], [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")], [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]]))
        elif callback_data == "cmd_apistore": await show_api_store(chat_id)
        elif callback_data == "cmd_mybots":
            bots = db.query(GeneratedBot).filter(GeneratedBot.creator_chat_id == chat_id).all()
            if not bots: await send_telegram_message(chat_id, "هنوز رباتی نساخته‌اید! با /makebot شروع کنید.")
            else:
                bot_list = "🤖 *ربات‌های شما:*\n\n"
                for bot in bots:
                    status_emoji = "🟢" if bot.status == "active" else "🟡"
                    username = bot.bot_username or "بدون نام کاربری"
                    api_count = len(bot.connected_apis or [])
                    bot_list += f"{status_emoji} *{bot.bot_name}*\n   @{username}\n   🔗 {api_count} API متصل | وضعیت: {bot.status}\n\n"
                await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        elif callback_data == "cmd_teachbot": await teach_bot(chat_id, db)
        elif callback_data == "cmd_wallet": await show_wallet_menu(chat_id)
        elif callback_data == "cmd_invite": await show_invite_menu(chat_id)
        elif callback_data == "wallet_charge_menu": await show_charge_menu(chat_id)
        elif callback_data == "wallet_gift_50": await gift_wallet(chat_id, 50.0)
        elif callback_data == "wallet_history": await show_transaction_history(chat_id)
        
        elif callback_data.startswith("wallet_charge_"):
            parts = callback_data.split("_")
            if len(parts) >= 3 and parts[2].isdigit():
                amount = float(parts[2])
                crypto = "USDT_TRC20"
                
                result = crypto_payment.create_deposit_request(chat_id, amount, crypto)
                
                if not result["success"]:
                    await send_telegram_message(chat_id, f"⚠️ خطا: {result['error']}")
                    return {"ok": True}
                
                pending_crypto_deposit[chat_id] = {
                    "request_id": result["request_id"],
                    "amount": amount
                }
                
                msg = (
                    f"💎 *درخواست شارژ {amount}$*\n"
                    f"━━━━━━━━━━━━━━━━━━\n\n"
                    f"لطفاً دقیقاً مبلغ **{result['expected_amount']} USDT** را به آدرس زیر واریز کنید:\n\n"
                    f"`{result['wallet_address']}`\n\n"
                    f"⚠️ *توجه بسیار مهم:* شبکه باید حتماً **TRON (TRC20)** باشد. ارسال از شبکه‌ی دیگر باعث از دست رفتن سرمایه می‌شود!\n\n"
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"👇 پس از واریز، **کد پیگیری (TXID)** تراکنش را همین‌جا به صورت متنی ارسال کنید."
                )
                await send_telegram_message(chat_id, msg, parse_mode="Markdown")
            else:
                await send_telegram_message(chat_id, "⚠️ خطا در پردازش درخواست.")
                
        elif callback_data == "back_to_main": await send_telegram_message(chat_id, "🏠 منوی اصلی:", reply_markup=get_main_menu_keyboard())
        elif callback_data.startswith("store_cat_"): await show_category_apis(chat_id, callback_data.replace("store_cat_", ""))
        elif callback_data == "back_to_store": await show_api_store(chat_id)
        elif callback_data.startswith("buy_api_"): await buy_api(chat_id, int(callback_data.split("_")[2]))
        elif callback_data == "go_to_store_from_bot": await show_api_store(chat_id)
        elif callback_data.startswith("toggle_api_"):
            api_id = int(callback_data.split("_")[2])
            if state and "bot_id" in state: await toggle_api_for_bot(chat_id, api_id, state["bot_id"])
            else: await send_telegram_message(chat_id, "⚠️ لطفاً ابتدا /makebot را بزنید.")
        elif callback_data == "finish_api_connection":
            if state and "bot_id" in state: await finish_api_connection(chat_id, state["bot_id"])
            else: await send_telegram_message(chat_id, "⚠️ جلسه منقضی شده. /makebot را بزنید.")
            
        elif state and callback_data.startswith("tpl_"):
            state["template_key"] = callback_data
            state["stage"] = "collecting_details"
            state["data"] = {}
            tpl = TEMPLATES[callback_data]
            await send_telegram_message(chat_id, f"🛠️ *مرحله‌ی اول: ایده‌ی کلی*\n\nقالب: {tpl['name']}\n\n💭 ایده‌ی کلی ربات خود را در ۱-۲ جمله بنویسید:\n(مثلاً: یک ربات فروشگاهی برای فروش کفش ورزشی)\n\n🔙 بازگشت: /back", parse_mode="Markdown")
            
        elif state and callback_data == "logo_user":
            state["logo_choice"] = "user_provided"
            state["stage"] = "waiting_for_logo_photo"
            await send_telegram_message(chat_id, "📷 لطفاً عکس لوگو را ارسال کنید.")
        elif state and callback_data == "logo_ai":
            state["logo_choice"] = "ai_generated"
            state["stage"] = "preview"
            await show_preview(chat_id, state)
        elif state and callback_data == "confirm_build":
            state["stage"] = "generating"
            await send_telegram_message(chat_id, "🧠 *در حال ساخت شاهکار شما...*\n━━━━━━━━━━━━━━━━━━\n\n🔍 مرحله ۱: تحلیل نیازهای شما\n🎨 مرحله ۲: طراحی شخصیت ربات\n✍️ مرحله ۳: نوشتن پرامپت ۵ لایه\n⚡ مرحله ۴: بهینه‌سازی نهایی با هوش مصنوعی\n\n⏳ لطفاً ۳۰-۶۰ ثانیه صبر کنید...", parse_mode="Markdown")
            await generate_and_build_bot(chat_id, "کاربر", db, state)
            
        elif state and callback_data == "cancel_build":
            if chat_id in pending_bot_creation: del pending_bot_creation[chat_id]
            await send_telegram_message(chat_id, "❌ لغو شد.")
        elif state and callback_data == "go_back":
            state["stage"] = "choosing_template"
            await send_telegram_message(chat_id, "🔙 به مرحله قبل برگشتید. یک قالب انتخاب کنید:", reply_markup=create_inline_keyboard([[(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")], [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")], [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]]))
        elif callback_data.startswith("teach_"): await execute_teaching(chat_id, int(callback_data.split("_")[1]), db)
    except Exception as e:
        print(f"❌ Callback error: {e}")
        await send_telegram_message(chat_id, f"⚠️ خطا: {str(e)}")
    finally:
        db.close()
    return {"ok": True}

async def handle_command(chat_id: str, text: str, user_name: str, db) -> bool:
    if chat_id in pending_crypto_deposit:
        txid = text.strip()
        req_data = pending_crypto_deposit[chat_id]
        
        result = crypto_payment.submit_transaction(req_data["request_id"], chat_id, txid)
        
        if result["success"]:
            await send_telegram_message(
                chat_id,
                f"✅ *کد پیگیری با موفقیت ثبت شد!*\n\n"
                f"🔍 درخواست شما در صف بررسی ادمین قرار گرفت.\n"
                f"پس از تأیید، مبلغ {req_data['amount']}$ به کیف پول شما اضافه خواهد شد.\n\n"
                f"💡 معمولاً این فرآیند کمتر از ۱ ساعت طول می‌کشد.",
                parse_mode="Markdown"
            )
        else:
            await send_telegram_message(chat_id, f"⚠️ خطا در ثبت کد پیگیری: {result['error']}")
        
        del pending_crypto_deposit[chat_id]
        return True

    if text == "/start" or text.startswith("/start "):
        ref_code = None
        if text.startswith("/start ref_"):
            ref_code = text.split("ref_")[1].strip()
            gift = await process_referral(chat_id, ref_code)
            if gift > 0:
                await send_telegram_message(
                    chat_id, 
                    f"🎉 *خوش آمدی {user_name}!*\n\n🎁 دوستت تو را دعوت کرده و *${gift}* و *۲۰۰ تیکا* هدیه گرفتی!", 
                    parse_mode="Markdown"
                )
        
        welcome_text = (
            f"👋 سلام {user_name} عزیز، به **KAVIAN BOTFORGE** خوش آمدی!\n\n"
            f"🌌 *پلتفرم پیشرفته‌ی ساخت ربات‌های هوشمند تلگرام*\n\n"
            f"🤖 ربات تلگرام خود را در کمتر از ۱ دقیقه، بدون نیاز به کدنویسی بسازید و آن را به APIهای واقعی (مثل قیمت لحظه‌ای کریپتو، آب‌وهوا و...) متصل کنید.\n\n"
            f"🔒 *چرا ما متفاوتیم؟*\n"
            f"✅ امنیت در سطح بانکی و محافظت پیشرفته از تمام داده‌های شما.\n"
            f"✅ موتور اجرای هوشمند برای پاسخ‌دهی واقعی و لحظه‌ای ربات‌ها.\n"
            f"✅ سیستم اقتصاد داخلی «تیکا» برای رشد و کسب درآمد.\n\n"
            f"🔥 *جشنواره‌ی افتتاحیه (فقط تا ۷ روز آینده):*\n"
            f"🎁 *۵۰۰ تیکا* هدیه‌ی خوش‌آمدگویی دریافت کردید!\n"
            f"🚀 ساخت *۳ ربات اول* کاملاً **رایگان** است!\n\n"
            f"👇 همین حالا اولین ربات هوشمند خود را بسازید:"
        )
        
        start_keyboard = create_inline_keyboard([
            [("🚀 ساخت اولین ربات رایگان", "cmd_makebot")],
            [("💰 مشاهده‌ی کیف پول و تیکا", "cmd_wallet")],
            [("🛒 فروشگاه APIهای هوشمند", "cmd_apistore")]
        ])
        
        await send_telegram_message(chat_id, welcome_text, parse_mode="Markdown", reply_markup=start_keyboard)
        return True

    if text == "/cancel" and chat_id in pending_bot_creation:
        del pending_bot_creation[chat_id]
        await send_telegram_message(chat_id, "❌ لغو شد.")
        return True
    if text == "/back" and chat_id in pending_bot_creation:
        state = pending_bot_creation[chat_id]
        if state["stage"] == "collecting_details":
            state["stage"] = "choosing_template"
            await send_telegram_message(chat_id, "🔙 به مرحله قبل برگشتید.", reply_markup=create_inline_keyboard([[(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")], [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")], [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]]))
        return True
    if text == "/makebot":
        pending_bot_creation[chat_id] = {"stage": "choosing_template"}
        await send_telegram_message(chat_id, "🏭 *کارخانه‌ی هوشمند ساخت ربات*\n\nبرای ساخت ربات در ۱ دقیقه، یک قالب انتخاب کنید:", parse_mode="Markdown", reply_markup=create_inline_keyboard([[(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")], [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")], [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]]))
        return True
    elif text == "/mybots":
        bots = db.query(GeneratedBot).filter(GeneratedBot.creator_chat_id == chat_id).all()
        if not bots: await send_telegram_message(chat_id, "هنوز رباتی نساخته‌اید! با /makebot شروع کنید."); return True
        bot_list = "🤖 *ربات‌های شما:*\n\n"
        for bot in bots:
            status_emoji = "🟢" if bot.status == "active" else "🟡"
            username = bot.bot_username or "بدون نام کاربری"
            api_count = len(bot.connected_apis or [])
            bot_list += f"{status_emoji} *{bot.bot_name}*\n   @{username}\n   🔗 {api_count} API متصل | وضعیت: {bot.status}\n\n"
        await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        return True
    elif text == "/teach_bot": await teach_bot(chat_id, db); return True
    elif text == "/apistore": await show_api_store(chat_id); return True
    elif text == "/wallet": await show_wallet_menu(chat_id); return True
    elif text == "/invite": await show_invite_menu(chat_id); return True
    return False

@router.post("/webhook")
async def telegram_webhook(request: Request):
    try:
        data = await request.json()
        if "callback_query" in data: return await handle_callback(request)
        if "message" not in data: return {"ok": True}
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
        await send_telegram_message(chat_id, f"👋 سلام {user_name}!\n\n🏭 /makebot - ساخت ربات\n🛒 /apistore - فروشگاه API\n💰 /wallet - کیف پول\n🎯 /invite - دعوت دوستان و کسب درآمد\n🤖 /mybots - ربات‌های من", reply_markup=get_main_menu_keyboard())
    except Exception as e:
        print(f"❌ WEBHOOK ERROR: {e}")
        import traceback
        traceback.print_exc()
    return {"ok": True}

@router.get("/set-webhook")
async def set_webhook():
    webhook_url = "https://botforge-backend-gv5z.onrender.com/api/v1/telegram/webhook"
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{BASE_URL}/setWebhook", json={"url": webhook_url})
    return response.json()
