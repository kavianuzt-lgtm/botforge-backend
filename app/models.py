from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON, ForeignKey, Float
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .database import Base


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(String, unique=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    is_active = Column(Boolean, default=True)
    plan = Column(String, default="free")
    wallet_balance = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Bot(Base):
    __tablename__ = "bots"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    bot_name = Column(String)
    bot_type = Column(String)
    telegram_username = Column(String, unique=True)
    encrypted_token = Column(Text)
    config = Column(JSON)
    status = Column(String, default="inactive")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Payment(Base):
    __tablename__ = "payments"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    amount = Column(Integer)
    currency = Column(String, default="USD")
    gateway = Column(String)
    status = Column(String, default="pending")
    reference_id = Column(String, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String, index=True)
    role = Column(String)
    content = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String, index=True)
    plan = Column(String, default="free")
    search_quota = Column(Integer, default=3)
    vision_quota = Column(Integer, default=3)
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# 🤖 جدول ربات‌های تولید شده توسط هوش مصنوعی
class GeneratedBot(Base):
    __tablename__ = "generated_bots"
    
    id = Column(Integer, primary_key=True, index=True)
    creator_chat_id = Column(String, index=True)
    
    # مشخصات ربات
    bot_name = Column(String)
    description = Column(Text)
    
    # 🔑 توکن و اتصال تلگرام
    bot_token = Column(String, nullable=True)
    bot_username = Column(String, nullable=True)
    webhook_url = Column(String, nullable=True)
    is_connected = Column(Boolean, default=False)
    
    # مغز ربات (تولید شده توسط هوش مصنوعی)
    ai_prompt = Column(Text)
    commands = Column(JSON)
    welcome_message = Column(Text)
    help_message = Column(Text)
    
    # 🔗 APIهای متصل به ربات
    connected_apis = Column(JSON, default=list)
    
    # تست و وضعیت
    test_questions = Column(JSON)
    test_result = Column(Text)
    status = Column(String, default="building")
    
    # اشتراک و آپدیت
    subscription_status = Column(String, default="free")
    next_update_at = Column(DateTime(timezone=True), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# 🧠 حافظه مکالمه برای ربات‌های فرزند
class ChildBotMemory(Base):
    __tablename__ = "child_bot_memories"
    
    id = Column(Integer, primary_key=True, index=True)
    bot_id = Column(Integer, index=True)
    chat_id = Column(String, index=True)
    role = Column(String)
    content = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ==========================================
# 🌍 API Marketplace
# ==========================================

class APIMarketplace(Base):
    """جدول لیست APIهای موجود در مارکت‌پلیس"""
    __tablename__ = "api_marketplace"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    category = Column(String(50), nullable=False)
    provider = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    price_monthly = Column(Float, nullable=False)
    endpoint_url = Column(String(500), nullable=True)
    auth_type = Column(String(20), nullable=True)
    fair_use_limit = Column(Integer, default=1000)
    icon = Column(String(10), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    subscriptions = relationship("UserAPISubscription", back_populates="api")


class UserAPISubscription(Base):
    """جدول اشتراک کاربران به APIها"""
    __tablename__ = "user_api_subscriptions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_chat_id = Column(String(100), nullable=False, index=True)
    api_id = Column(Integer, ForeignKey("api_marketplace.id"), nullable=False)
    bot_id = Column(Integer, ForeignKey("generated_bots.id"), nullable=True)
    status = Column(String(20), default="active")
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    api = relationship("APIMarketplace", back_populates="subscriptions")


class APIUsageLog(Base):
    """جدول لاگ استفاده از APIها"""
    __tablename__ = "api_usage_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    subscription_id = Column(Integer, ForeignKey("user_api_subscriptions.id"), nullable=False)
    bot_id = Column(Integer, ForeignKey("generated_bots.id"), nullable=False)
    request_count = Column(Integer, default=1)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())


# ==========================================
# 💰 سیستم پرداخت و کیف پول + ارجاع
# ==========================================

class Wallet(Base):
    """کیف پول کاربر - موجودی به دلار + سیستم ارجاع"""
    __tablename__ = "wallets"
    
    id = Column(Integer, primary_key=True, index=True)
    user_chat_id = Column(String(100), nullable=False, unique=True, index=True)
    balance_usd = Column(Float, default=0.0)       # موجودی فعلی
    total_charged = Column(Float, default=0.0)     # کل شارژ شده
    total_spent = Column(Float, default=0.0)       # کل خرج شده
    
    # 🎯 سیستم ارجاع
    referral_code = Column(String(20), unique=True, nullable=True)
    referred_by = Column(String(20), nullable=True)
    total_referrals = Column(Integer, default=0)
    total_referral_earnings = Column(Float, default=0.0)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class WalletTransaction(Base):
    """تراکنش‌های کیف پول"""
    __tablename__ = "wallet_transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_chat_id = Column(String(100), nullable=False, index=True)
    type = Column(String(20), nullable=False)      # charge / purchase / gift / welcome / referral / refund
    amount = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    description = Column(Text, nullable=True)
    payment_gateway = Column(String(50), nullable=True)  # nowpayments / crypto_manual / free
    payment_ref = Column(String(100), nullable=True)
    status = Column(String(20), default="completed")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Order(Base):
    """سفارش خرید"""
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True, index=True)
    user_chat_id = Column(String(100), nullable=False, index=True)
    order_type = Column(String(30), nullable=False)
    item_id = Column(Integer, nullable=True)
    item_name = Column(String(100), nullable=True)
    amount = Column(Float, nullable=False)
    currency = Column(String(10), default="USD")
    payment_method = Column(String(30), nullable=True)
    payment_status = Column(String(20), default="pending")
    payment_ref = Column(String(100), nullable=True)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ==========================================
# 💎 سیستم پرداخت کریپتو (جدید!)
# ==========================================

class CryptoDepositRequest(Base):
    """درخواست شارژ کیف پول با کریپتو (USDT, TON, ...)"""
    __tablename__ = "crypto_deposit_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    user_chat_id = Column(String(100), nullable=False, index=True)
    amount_usd = Column(Float, nullable=False)           # مبلغ درخواستی به دلار
    crypto_currency = Column(String(20), default="USDT_TRC20")  # نوع ارز
    wallet_address = Column(String(200), nullable=False)  # آدرس کیف پول مقصد
    expected_amount = Column(Float, nullable=False)      # مبلغ مورد انتظار به کریپتو
    transaction_id = Column(String(200), nullable=True)  # TXID که کاربر ارسال می‌کند
    status = Column(String(20), default="pending")       # pending / submitted / approved / rejected
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    approved_by = Column(String(100), nullable=True)     # chat_id ادمین تأییدکننده
    created_at = Column(DateTime(timezone=True), server_default=func.now())
