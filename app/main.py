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

router = APIRouter()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "qwen/qwen3.8-27b"

# 👇 نام کاربری ربات خودت را اینجا بنویس (برای ساخت لینک ارجاع)
BOT_USERNAME = os.getenv("BOT_USERNAME", "BotForgeKavian_bot")

print(f"🔑 BOT_TOKEN loaded: {BOT_TOKEN[:10]}...{BOT_TOKEN[-5:]}" if BOT_TOKEN else "❌ BOT_TOKEN NOT SET")

TEMPLATES = {
    "tpl_shop": {"type": "shop", "name": "🛍️ فروشگاه آنلاین", "prompt_hint": "یک ربات فروشگاهی حرفه‌ای که محصولات را معرفی می‌کند و سفارش می‌گیرد."},
    "tpl_quiz": {"type": "game", "name": "🎮 بازی کوییز", "prompt_hint": "یک ربات بازی تعاملی با سوالات چندگزینه‌ای و امتیازدهی."},
    "tpl_airdrop": {"type": "airdrop", "name": "💰 ایردراپ کریپتو", "prompt_hint": "ربات مدیریت ایردراپ، بررسی عضویت در کانال و توزیع پاداش."},
    "tpl_school": {"type": "education", "name": "📚 دستیار آموزشی", "prompt_hint": "ربات آموزشی دلسوز که به سوالات درسی پاسخ می‌دهد و آزمون می‌گیرد."},
    "tpl_custom": {"type": "custom", "name": "⚙️ کاملاً سفارشی", "prompt_hint": "یک ربات کاملاً سفارشی بر اساس توضیحات دقیق کاربر."}
}

pending_bot_creation = {}


# ==========================================
# 🔧 توابع پایه
# ==========================================
async def send_telegram_message(chat_id: str, text: str, parse_mode: str = None, reply_markup: dict = None):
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


def generate_referral_code() -> str:
    """ساخت کد ارجاع یکتا ۶ کاراکتری"""
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))


def get_main_menu_keyboard():
    """کیبورد اصلی منو"""
    return create_inline_keyboard([
        [("🏭 ساخت ربات", "cmd_makebot"), ("🛒 فروشگاه API", "cmd_apistore")],
        [("💰 کیف پول", "cmd_wallet"), ("🎯 دعوت دوستان", "cmd_invite")],
        [("🤖 ربات‌های من", "cmd_mybots"), ("🎓 آموزش ربات", "cmd_teachbot")]
    ])


# ==========================================
# 💰 توابع کیف پول + سیستم ارجاع
# ==========================================
def get_or_create_wallet(db, user_chat_id: str) -> Wallet:
    """گرفتن کیف پول کاربر یا ساخت کیف پول جدید با کد ارجاع"""
    wallet = db.query(Wallet).filter(Wallet.user_chat_id == user_chat_id).first()
    if not wallet:
        # ساخت کد ارجاع یکتا
        ref_code = generate_referral_code()
        while db.query(Wallet).filter(Wallet.referral_code == ref_code).first():
            ref_code = generate_referral_code()
        
        wallet = Wallet(
            user_chat_id=user_chat_id, 
            balance_usd=0.0,
            referral_code=ref_code
        )
        db.add(wallet)
        db.commit()
        db.refresh(wallet)
    return wallet


async def show_wallet_menu(chat_id: str):
    """نمایش منوی اصلی کیف پول"""
    db = SessionLocal()
    try:
        wallet = get_or_create_wallet(db, chat_id)
        
        text = "💰 *کیف پول شما*\n━━━━━━━━━━━━━━━━━━\n\n"
        text += f"💵 موجودی فعلی: *${wallet.balance_usd:.2f}*\n"
        text += f"📥 کل شارژ شده: ${wallet.total_charged:.2f}\n"
        text += f"📤 کل خرج شده: ${wallet.total_spent:.2f}\n\n"
        text += f"🎯 کد ارجاع شما: `{wallet.referral_code}`\n"
        text += f"👥 دعوت‌های موفق: {wallet.total_referrals}\n"
        text += f"💵 درآمد از ارجاع: ${wallet.total_referral_earnings:.2f}\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n"
        text += "👇 یک گزینه را انتخاب کن:"
        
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
    """نمایش منوی شارژ کیف پول"""
    text = "💳 *شارژ کیف پول*\n━━━━━━━━━━━━━━━━━━\n\n"
    text += "مبلغ مورد نظر را انتخاب کن:\n\n"
    text += "🎁 *هدیه رایگان* (فقط برای تست):\n"
    text += "یک بار می‌توانی $50 هدیه بگیری! 🎉\n\n"
    text += "━━━━━━━━━━━━━━━━━━\n"
    text += "🔒 در آینده: پرداخت با کریپتو (USDT, TON, BTC)\n"
    
    keyboard = create_inline_keyboard([
        [("🎁 دریافت $50 هدیه (تست)", "wallet_gift_50")],
        [("💎 شارژ $10 (به زودی)", "wallet_charge_10")],
        [("💎 شارژ $25 (به زودی)", "wallet_charge_25")],
        [("💎 شارژ $50 (به زودی)", "wallet_charge_50")],
        [("💎 شارژ $100 (به زودی)", "wallet_charge_100")],
        [("🔙 بازگشت", "cmd_wallet")]
    ])
    
    await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)


async def gift_wallet(chat_id: str, amount: float):
    """شارژ رایگان کیف پول (برای تست)"""
    db = SessionLocal()
    try:
        wallet = get_or_create_wallet(db, chat_id)
        
        existing_gift = db.query(WalletTransaction).filter(
            WalletTransaction.user_chat_id == chat_id,
            WalletTransaction.type == "gift"
        ).first()
        
        if existing_gift:
            await send_telegram_message(
                chat_id,
                "⚠️ شما قبلاً هدیه‌ی تستی خود را دریافت کرده‌اید!\n\n"
                "💡 با /invite دوستان خود را دعوت کن و برای هر کدام $5 جایزه بگیر!",
                parse_mode="Markdown"
            )
            return
        
        new_balance = wallet.balance_usd + amount
        transaction = WalletTransaction(
            user_chat_id=chat_id,
            type="gift",
            amount=amount,
            balance_after=new_balance,
            description="🎁 هدیه تستی (یک بار مصرف)",
            payment_gateway="free",
            status="completed"
        )
        db.add(transaction)
        
        wallet.balance_usd = new_balance
        wallet.total_charged += amount
        db.commit()
        
        await send_telegram_message(
            chat_id,
            f"🎉 *هدیه دریافت شد!*\n━━━━━━━━━━━━━━━━━━\n\n"
            f"🎁 مبلغ: *${amount:.2f}*\n"
            f"💵 موجودی جدید: *${new_balance:.2f}*\n\n"
            f"💡 با /invite دوستان را دعوت کن و بیشتر جایزه بگیر!",
            parse_mode="Markdown"
        )
    except Exception as e:
        db.rollback()
        await send_telegram_message(chat_id, f"⚠️ خطا: {str(e)}")
    finally:
        db.close()


async def show_transaction_history(chat_id: str):
    """نمایش تاریخچه تراکنش‌های کیف پول"""
    db = SessionLocal()
    try:
        transactions = db.query(WalletTransaction).filter(
            WalletTransaction.user_chat_id == chat_id
        ).order_by(WalletTransaction.created_at.desc()).limit(10).all()
        
        if not transactions:
            text = "📜 *تاریخچه تراکنش‌ها*\n\nهنوز تراکنشی ندارید!"
            keyboard = create_inline_keyboard([[("🔙 بازگشت", "cmd_wallet")]])
            await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
            return
        
        text = "📜 *۱۰ تراکنش آخر شما*\n━━━━━━━━━━━━━━━━━━\n\n"
        
        type_emojis = {
            "charge": "📥",
            "gift": "🎁",
            "welcome": "🎉",
            "referral": "🎯",
            "purchase": "📤",
            "refund": "↩️"
        }
        
        for tx in transactions:
            emoji = type_emojis.get(tx.type, "💰")
            sign = "+" if tx.amount > 0 else ""
            text += f"{emoji} *{sign}${tx.amount:.2f}* ({tx.type})\n"
            text += f"   {tx.description or '—'}\n"
            text += f"   💵 موجودی بعد: ${tx.balance_after:.2f}\n\n"
        
        keyboard = create_inline_keyboard([[("🔙 بازگشت", "cmd_wallet")]])
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()


# ==========================================
# 🎯 سیستم ارجاع دوستان (Referral)
# ==========================================
async def show_invite_menu(chat_id: str):
    """نمایش منوی دعوت دوستان"""
    db = SessionLocal()
    try:
        wallet = get_or_create_wallet(db, chat_id)
        
        invite_link = f"https://t.me/{BOT_USERNAME}?start=ref_{wallet.referral_code}"
        
        text = "🎯 *دعوت دوستان و کسب درآمد!*\n━━━━━━━━━━━━━━━━━━\n\n"
        text += "🔗 *لینک اختصاصی شما:*\n"
        text += f"`{invite_link}`\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n\n"
        text += "💎 *چطور کار می‌کند؟*\n"
        text += "۱. لینک را برای دوستانت بفرست 📤\n"
        text += "۲. آن‌ها با لینک تو وارد ربات می‌شوند 🚪\n"
        text += "۳. آن‌ها $15 هدیه می‌گیرند (به جای $10) 🎁\n"
        text += "۴. تو هم $5 جایزه می‌گیری! 💰\n\n"
        text += "━━━━━━━━━━━━━━━━━━\n\n"
        text += f"📊 *آمار شما:*\n"
        text += f"👥 تعداد دعوت‌های موفق: {wallet.total_referrals}\n"
        text += f"💵 درآمد از ارجاع: ${wallet.total_referral_earnings:.2f}\n\n"
        text += "🏆 هرچه بیشتر دعوت کنی، بیشتر درآمد داری!"
        
        keyboard = create_inline_keyboard([
            [("💰 کیف پول من", "cmd_wallet")],
            [("🔙 بازگشت به منو", "back_to_main")]
        ])
        
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()


async def process_referral(chat_id: str, ref_code: str) -> float:
    """پردازش کد ارجاع وقتی کاربر جدید با لینک وارد می‌شود"""
    db = SessionLocal()
    try:
        referrer = db.query(Wallet).filter(Wallet.referral_code == ref_code).first()
        
        if not referrer:
            return 0
        
        if referrer.user_chat_id == chat_id:
            return 0
        
        wallet = get_or_create_wallet(db, chat_id)
        
        if wallet.referred_by:
            return 0
        
        # 🎁 هدیه ویژه کاربر ارجاع‌شده: $15
        welcome_amount = 15.0
        new_balance = wallet.balance_usd + welcome_amount
        
        transaction = WalletTransaction(
            user_chat_id=chat_id,
            type="welcome",
            amount=welcome_amount,
            balance_after=new_balance,
            description=f"🎁 هدیه خوش‌آمدگویی ویژه (ارجاع توسط {ref_code})",
            payment_gateway="free",
            status="completed"
        )
        db.add(transaction)
        
        wallet.balance_usd = new_balance
        wallet.total_charged += welcome_amount
        wallet.referred_by = ref_code
        
        # 💰 جایزه $5 برای کسی که دعوت کرده
        referrer_new_balance = referrer.balance_usd + 5.0
        referrer_transaction = WalletTransaction(
            user_chat_id=referrer.user_chat_id,
            type="referral",
            amount=5.0,
            balance_after=referrer_new_balance,
            description="💰 جایزه ارجاع کاربر جدید",
            payment_gateway="free",
            status="completed"
        )
        db.add(referrer_transaction)
        
        referrer.balance_usd = referrer_new_balance
        referrer.total_charged += 5.0
        referrer.total_referrals += 1
        referrer.total_referral_earnings += 5.0
        
        db.commit()
        
        # اطلاع به کسی که دعوت کرده
        try:
            await send_telegram_message(
                referrer.user_chat_id,
                f"🎉 *تبریک!*\n━━━━━━━━━━━━━━━━━━\n\n"
                f"👥 یک دوست با لینک تو وارد ربات شد!\n"
                f"💰 $5 به کیف پولت اضافه شد!\n\n"
                f"💵 موجودی جدید: *${referrer_new_balance:.2f}*\n"
                f"👥 کل دعوت‌های موفق: {referrer.total_referrals}",
                parse_mode="Markdown"
            )
        except Exception:
            pass
        
        return welcome_amount
    except Exception as e:
        db.rollback()
        print(f"❌ Referral error: {e}")
        return 0
    finally:
        db.close()


# ==========================================
# 🛒 فروشگاه API (API Store)
# ==========================================
async def show_api_store(chat_id: str):
    db = SessionLocal()
    try:
        apis = db.query(APIMarketplace).filter(APIMarketplace.is_active == True).all()
        
        if not apis:
            await send_telegram_message(chat_id, "⚠️ فروشگاه در حال به‌روزرسانی است!")
            return
        
        wallet = get_or_create_wallet(db, chat_id)
        
        categories = {
            "AI": "🧠 هوش مصنوعی",
            "Finance": "💰 مالی",
            "Social": "📱 شبکه‌های اجتماعی",
            "Data": "🌍 داده",
            "Dev": "🛠️ توسعه",
            "Business": "🏢 کسب‌وکار"
        }
        
        store_text = f"🛒 *فروشگاه جهانی API*\n"
        store_text += f"💵 موجودی شما: *${wallet.balance_usd:.2f}*\n\n"
        store_text += "━━━━━━━━━━━━━━━━━━\n\n"
        
        for cat_key, cat_name in categories.items():
            cat_apis = [a for a in apis if a.category == cat_key]
            if cat_apis:
                store_text += f"{cat_name}:\n"
                for api in cat_apis[:3]:
                    store_text += f"  {api.icon} {api.name} - ${api.price_monthly}/ماه\n"
                store_text += "\n"
        
        store_text += "━━━━━━━━━━━━━━━━━━\n"
        store_text += "👇 دسته مورد نظر را انتخاب کن:"
        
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
        if category == "ALL":
            apis = db.query(APIMarketplace).limit(10).all()
        else:
            apis = db.query(APIMarketplace).filter(APIMarketplace.category == category).all()
        
        if not apis:
            await send_telegram_message(chat_id, "⚠️ API در این دسته یافت نشد!")
            return
        
        text = f"📦 *APIهای موجود:*\n━━━━━━━━━━━━━━━━━━\n\n"
        for api in apis:
            text += f"{api.icon} *{api.name}*\n"
            text += f"   {api.description}\n"
            text += f"   💵 ${api.price_monthly}/ماه | 🎯 {api.fair_use_limit} درخواست\n\n"
        
        text += "━━━━━━━━━━━━━━━━━━\n👇 برای خرید با کیف پول، روی دکمه بزن:"
        
        keyboard = create_inline_keyboard([
            [(f"💳 خرید {api.name} (${api.price_monthly})", f"buy_api_{api.id}")] for api in apis[:5]
        ] + [
            [("💰 شارژ کیف پول", "wallet_charge_menu")],
            [("🔙 بازگشت به فروشگاه", "back_to_store")]
        ])
        
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()


async def buy_api(chat_id: str, api_id: int):
    """خرید اشتراک API با کسر از کیف پول"""
    db = SessionLocal()
    try:
        api = db.query(APIMarketplace).filter(APIMarketplace.id == api_id).first()
        if not api:
            await send_telegram_message(chat_id, "⚠️ API یافت نشد!")
            return
        
        wallet = get_or_create_wallet(db, chat_id)
        
        existing = db.query(UserAPISubscription).filter(
            UserAPISubscription.user_chat_id == chat_id,
            UserAPISubscription.api_id == api_id,
            UserAPISubscription.status == "active"
        ).first()
        
        if existing:
            await send_telegram_message(
                chat_id,
                f"✅ شما قبلاً اشتراک *{api.name}* را دارید!\n"
                f"📅 تاریخ انقضا: {existing.expires_at.strftime('%Y-%m-%d') if existing.expires_at else '—'}",
                parse_mode="Markdown"
            )
            return
        
        if wallet.balance_usd < api.price_monthly:
            shortage = api.price_monthly - wallet.balance_usd
            await send_telegram_message(
                chat_id,
                f"⚠️ *موجودی کافی نیست!*\n━━━━━━━━━━━━━━━━━━\n\n"
                f"💵 موجودی شما: ${wallet.balance_usd:.2f}\n"
                f"💰 قیمت {api.name}: ${api.price_monthly:.2f}\n"
                f"📊 کسری: ${shortage:.2f}\n\n"
                f"👇 لطفاً کیف پول خود را شارژ کنید:",
                parse_mode="Markdown",
                reply_markup=create_inline_keyboard([
                    [("💳 شارژ کیف پول", "wallet_charge_menu")],
                    [("🔙 بازگشت", "back_to_store")]
                ])
            )
            return
        
        new_balance = wallet.balance_usd - api.price_monthly
        transaction = WalletTransaction(
            user_chat_id=chat_id,
            type="purchase",
            amount=-api.price_monthly,
            balance_after=new_balance,
            description=f"خرید اشتراک {api.name} (۳۰ روزه)",
            payment_gateway="wallet",
            status="completed"
        )
        db.add(transaction)
        
        wallet.balance_usd = new_balance
        wallet.total_spent += api.price_monthly
        
        new_sub = UserAPISubscription(
            user_chat_id=chat_id,
            api_id=api_id,
            status="active",
            expires_at=datetime.utcnow() + timedelta(days=30)
        )
        db.add(new_sub)
        
        order = Order(
            user_chat_id=chat_id,
            order_type="api_subscription",
            item_id=api.id,
            item_name=api.name,
            amount=api.price_monthly,
            payment_method="wallet",
            payment_status="paid",
            paid_at=datetime.utcnow()
        )
        db.add(order)
        
        db.commit()
        
        await send_telegram_message(
            chat_id,
            f"🎉 *خرید موفق!*\n━━━━━━━━━━━━━━━━━━\n\n"
            f"{api.icon} *{api.name}*\n"
            f"💵 قیمت: ${api.price_monthly:.2f}\n"
            f"📅 انقضا: ۳۰ روز دیگر\n"
            f"🎯 سهمیه: {api.fair_use_limit} درخواست\n\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"💰 از کیف پول کسر شد\n"
            f"💵 موجودی جدید: *${new_balance:.2f}*\n\n"
            f"✅ برای اتصال به ربات، /mybots را بزنید.",
            parse_mode="Markdown"
        )
    except Exception as e:
        db.rollback()
        await send_telegram_message(chat_id, f"⚠️ خطا در خرید: {str(e)}")
    finally:
        db.close()


# ==========================================
# 🔗 اتصال API به ربات فرزند
# ==========================================
async def show_api_connection_screen(chat_id: str, bot_id: int):
    db = SessionLocal()
    try:
        bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
        connected = bot.connected_apis or [] if bot else []
        
        subscriptions = db.query(UserAPISubscription).filter(
            UserAPISubscription.user_chat_id == chat_id,
            UserAPISubscription.status == "active"
        ).all()
        
        if not subscriptions:
            keyboard = create_inline_keyboard([
                [("🛒 خرید API از فروشگاه", "go_to_store_from_bot")],
                [("⏭️ بدون API ادامه بده", "finish_api_connection")]
            ])
            await send_telegram_message(
                chat_id,
                "🔗 *اتصال API به ربات*\n\n"
                "شما هنوز API خریداری نکرده‌اید!\n"
                "💰 ابتدا کیف پول خود را شارژ کنید و API بخرید.",
                parse_mode="Markdown",
                reply_markup=keyboard
            )
            return
        
        text = "🔗 *اتصال API به ربات*\n━━━━━━━━━━━━━━━━━━\n\n"
        text += "روی هر دکمه بزن تا آن را به ربات وصل یا جدا کنی:\n\n"
        
        keyboard_buttons = []
        for sub in subscriptions:
            api = sub.api
            status_icon = "✅" if api.id in connected else "⬜"
            keyboard_buttons.append([(f"{status_icon} {api.icon} {api.name}", f"toggle_api_{api.id}")])
        
        keyboard_buttons.append([("🎯 ذخیره و ادامه", "finish_api_connection")])
        keyboard_buttons.append([("🛒 خرید API بیشتر", "go_to_store_from_bot")])
        
        keyboard = create_inline_keyboard(keyboard_buttons)
        await send_telegram_message(chat_id, text, parse_mode="Markdown", reply_markup=keyboard)
    finally:
        db.close()


async def toggle_api_for_bot(chat_id: str, api_id: int, bot_id: int):
    db = SessionLocal()
    try:
        bot = db.query(GeneratedBot).filter(
            GeneratedBot.id == bot_id,
            GeneratedBot.creator_chat_id == chat_id
        ).first()
        
        if not bot:
            await send_telegram_message(chat_id, "⚠️ ربات یافت نشد!")
            return
        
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
        if not bot:
            return
        
        connected = list(bot.connected_apis or [])
        
        if connected:
            api_names = []
            for api_id in connected:
                api = db.query(APIMarketplace).filter(APIMarketplace.id == api_id).first()
                if api:
                    api_names.append(f"{api.name} ({api.description})")
            
            if api_names:
                tools_text = "\n".join([f"- {n}" for n in api_names])
                bot.ai_prompt += f"\n\n🔗 ابزارهای متصل به تو:\n{tools_text}\nوقتی کاربر به قابلیت این ابزارها نیاز داشت، از آن‌ها استفاده کن."
                db.commit()
        
        await send_telegram_message(
            chat_id,
            f"🎉 *ربات «{bot.bot_name}» آماده شد!*\n\n"
            f"🔗 {len(connected)} API به ربات وصل شد.\n\n"
            f"🔑 *مرحله نهایی:*\n"
            f"۱. به @BotFather بروید.\n"
            f"۲. دستور `/newbot` را بزنید.\n"
            f"۳. توکن را اینجا بفرستید.",
            parse_mode="Markdown"
        )
        
        state = pending_bot_creation.get(chat_id)
        if state:
            state["stage"] = "waiting_token"
    finally:
        db.close()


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
    elif stage == "connecting_apis":
        await send_telegram_message(chat_id, "⚠️ لطفاً از دکمه‌ها استفاده کنید.")
        return True
    elif stage == "waiting_token":
        if len(user_text) > 40 and ":" in user_text:
            bot_id = state.get("bot_id")
            bot = db.query(GeneratedBot).filter(GeneratedBot.id == bot_id).first()
            if bot:
                bot.bot_token = user_text
                bot.status = "active"
                db.commit()
                await send_telegram_message(
                    chat_id,
                    f"🎊 *تبریک! ربات «{bot.bot_name}» فعال شد!*\n━━━━━━━━━━━━━━━━━━\n\n"
                    f"🔑 توکن دریافت و ذخیره شد.\n"
                    f"🤖 ربات شما آماده‌ی استفاده است!\n"
                    f"🔗 {len(bot.connected_apis or [])} API به آن وصل است.\n\n"
                    f"📢 با /mybots لیست ربات‌هایتان را ببینید.",
                    parse_mode="Markdown"
                )
                del pending_bot_creation[chat_id]
        else:
            await send_telegram_message(chat_id, "⚠️ لطفاً توکن معتبر از @BotFather بفرستید.")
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
        connected_apis=[],
        status="building"
    )
    db.add(new_bot)
    db.commit()
    db.refresh(new_bot)
    state["bot_id"] = new_bot.id
    state["stage"] = "connecting_apis"
    
    await send_telegram_message(chat_id, "⚙️ ساختار ربات ساخته شد! حالا ابزارها را وصل می‌کنیم... ⏳")
    await show_api_connection_screen(chat_id, new_bot.id)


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
        
        # 🏠 دکمه‌های منوی اصلی
        if callback_data == "cmd_makebot":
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
        
        elif callback_data == "cmd_apistore":
            await show_api_store(chat_id)
        
        elif callback_data == "cmd_mybots":
            bots = db.query(GeneratedBot).filter(GeneratedBot.creator_chat_id == chat_id).all()
            if not bots:
                await send_telegram_message(chat_id, "هنوز رباتی نساخته‌اید! با /makebot شروع کنید.")
            else:
                bot_list = "🤖 *ربات‌های شما:*\n\n"
                for bot in bots:
                    status_emoji = "🟢" if bot.status == "active" else "🟡"
                    username = bot.bot_username or "بدون نام کاربری"
                    api_count = len(bot.connected_apis or [])
                    bot_list += f"{status_emoji} *{bot.bot_name}*\n   @{username}\n   🔗 {api_count} API متصل | وضعیت: {bot.status}\n\n"
                await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        
        elif callback_data == "cmd_teachbot":
            await teach_bot(chat_id, db)
        
        # 💰 کیف پول
        elif callback_data == "cmd_wallet":
            await show_wallet_menu(chat_id)
        
        elif callback_data == "cmd_invite":
            await show_invite_menu(chat_id)
        
        elif callback_data == "wallet_charge_menu":
            await show_charge_menu(chat_id)
        
        elif callback_data == "wallet_gift_50":
            await gift_wallet(chat_id, 50.0)
        
        elif callback_data == "wallet_history":
            await show_transaction_history(chat_id)
        
        elif callback_data.startswith("wallet_charge_"):
            await send_telegram_message(
                chat_id,
                "🔒 *به زودی!*\n\nسیستم پرداخت کریپتویی در حال راه‌اندازی است.\n\n"
                "فعلاً از هدیه‌ی رایگان $50 استفاده کنید! 🎁",
                parse_mode="Markdown"
            )
        
        elif callback_data == "back_to_main":
            await send_telegram_message(chat_id, "🏠 منوی اصلی:", reply_markup=get_main_menu_keyboard())
        
        # 🛒 فروشگاه API
        elif callback_data.startswith("store_cat_"):
            category = callback_data.replace("store_cat_", "")
            await show_category_apis(chat_id, category)
        
        elif callback_data == "back_to_store":
            await show_api_store(chat_id)
        
        elif callback_data.startswith("buy_api_"):
            api_id = int(callback_data.split("_")[2])
            await buy_api(chat_id, api_id)
        
        elif callback_data == "go_to_store_from_bot":
            await show_api_store(chat_id)
        
        # 🔗 اتصال API به ربات
        elif callback_data.startswith("toggle_api_"):
            api_id = int(callback_data.split("_")[2])
            if state and "bot_id" in state:
                await toggle_api_for_bot(chat_id, api_id, state["bot_id"])
            else:
                await send_telegram_message(chat_id, "⚠️ لطفاً ابتدا /makebot را بزنید.")
        
        elif callback_data == "finish_api_connection":
            if state and "bot_id" in state:
                await finish_api_connection(chat_id, state["bot_id"])
            else:
                await send_telegram_message(chat_id, "⚠️ جلسه منقضی شده. /makebot را بزنید.")
        
        # 🏭 مراحل ساخت ربات
        elif state and callback_data.startswith("tpl_"):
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
            await send_telegram_message(chat_id, "⚙️ در حال تولید ساختار ربات توسط هوش مصنوعی... ⏳")
            await generate_and_build_bot(chat_id, "کاربر", db, state)
        
        elif state and callback_data == "cancel_build":
            if chat_id in pending_bot_creation:
                del pending_bot_creation[chat_id]
            await send_telegram_message(chat_id, "❌ لغو شد.")
        
        elif state and callback_data == "go_back":
            state["stage"] = "choosing_template"
            keyboard = create_inline_keyboard([
                [(TEMPLATES["tpl_shop"]["name"], "tpl_shop"), (TEMPLATES["tpl_quiz"]["name"], "tpl_quiz")],
                [(TEMPLATES["tpl_airdrop"]["name"], "tpl_airdrop"), (TEMPLATES["tpl_school"]["name"], "tpl_school")],
                [(TEMPLATES["tpl_custom"]["name"], "tpl_custom")]
            ])
            await send_telegram_message(chat_id, "🔙 به مرحله قبل برگشتید. یک قالب انتخاب کنید:", reply_markup=keyboard)
        
        elif callback_data.startswith("teach_"):
            bot_id = int(callback_data.split("_")[1])
            await execute_teaching(chat_id, bot_id, db)
        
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
    # 🎯 پردازش لینک ارجاع در /start
    if text.startswith("/start ref_"):
        ref_code = text.split("ref_")[1].strip()
        gift = await process_referral(chat_id, ref_code)
        
        if gift > 0:
            await send_telegram_message(
                chat_id,
                f"🎉 *خوش آمدی {user_name}!*\n━━━━━━━━━━━━━━━━━━\n\n"
                f"🎁 دوستت تو را دعوت کرده و *${gift}* هدیه گرفتی!\n"
                f"(به جای $10 معمولی، $15 گرفتی! 🌟)\n\n"
                f"👇 حالا چه کار می‌خواهی بکنی؟",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard()
            )
        else:
            await send_telegram_message(
                chat_id,
                f"👋 سلام {user_name}!\n\n⚠️ کد ارجاع نامعتبر بود، ولی خوش آمدی!",
                parse_mode="Markdown",
                reply_markup=get_main_menu_keyboard()
            )
        return True
    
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
            await send_telegram_message(chat_id, "🔙 به مرحله قبل برگشتید.", reply_markup=keyboard)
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
            username = bot.bot_username or "بدون نام کاربری"
            api_count = len(bot.connected_apis or [])
            bot_list += f"{status_emoji} *{bot.bot_name}*\n   @{username}\n   🔗 {api_count} API متصل | وضعیت: {bot.status}\n\n"
        await send_telegram_message(chat_id, bot_list, parse_mode="Markdown")
        return True
    
    elif text == "/teach_bot":
        await teach_bot(chat_id, db)
        return True
    
    elif text == "/apistore":
        await show_api_store(chat_id)
        return True
    
    elif text == "/wallet":
        await show_wallet_menu(chat_id)
        return True
    
    elif text == "/invite":
        await show_invite_menu(chat_id)
        return True
    
    return False


# ==========================================
# 🌐 Webhook اصلی
# ==========================================
@router.post("/webhook")
async def telegram_webhook(request: Request):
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
        
        # منوی اصلی با دکمه دعوت دوستان
        keyboard = get_main_menu_keyboard()
        await send_telegram_message(
            chat_id,
            f"👋 سلام {user_name}!\n\n"
            f"🏭 /makebot - ساخت ربات\n"
            f"🛒 /apistore - فروشگاه API\n"
            f"💰 /wallet - کیف پول\n"
            f"🎯 /invite - دعوت دوستان و کسب درآمد\n"
            f"🤖 /mybots - ربات‌های من",
            reply_markup=keyboard
        )
        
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
