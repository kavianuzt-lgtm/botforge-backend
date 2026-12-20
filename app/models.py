from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON, ForeignKey
from sqlalchemy.sql import func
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
    
    # تست و وضعیت
    test_questions = Column(JSON)
    test_result = Column(Text)
    status = Column(String, default="building")
    
    # اشتراک و آپدیت
    subscription_status = Column(String, default="free")
    next_update_at = Column(DateTime(timezone=True), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# 🧠 جدول جدید: حافظه مکالمه برای ربات‌های فرزند
class ChildBotMemory(Base):
    __tablename__ = "child_bot_memories"
    
    id = Column(Integer, primary_key=True, index=True)
    bot_id = Column(Integer, index=True)           # شناسه ربات فرزند
    chat_id = Column(String, index=True)           # شناسه چت کاربر
    role = Column(String)                          # user یا assistant
    content = Column(Text)                         # محتوای پیام
    created_at = Column(DateTime(timezone=True), server_default=func.now())
