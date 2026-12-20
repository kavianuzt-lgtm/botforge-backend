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


# ✅ کلاس برای ذخیره تاریخچه مکالمات
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String, index=True)   # شناسه چت تلگرام
    role = Column(String)                  # 'user' یا 'assistant'
    content = Column(Text)                 # متن پیام
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ✅ کلاس جدید برای مدیریت اشتراک‌ها (سیستم پرداخت)
class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String, index=True)          # شناسه چت تلگرام
    plan = Column(String, default="free")         # free / premium / vip
    search_quota = Column(Integer, default=3)     # تعداد جستجوی مجاز در روز
    vision_quota = Column(Integer, default=3)     # تعداد تحلیل عکس در روز
    expires_at = Column(DateTime(timezone=True))  # زمان انقضای اشتراک
    created_at = Column(DateTime(timezone=True), server_default=func.now())
