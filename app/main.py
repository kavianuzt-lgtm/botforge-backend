from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
import asyncio
import os
from .config import settings
from .routers import auth, bots, payments, telegram, child_bots, api_marketplace, child_bot_webhook
from .database import Base, engine, SessionLocal
from . import models
from . import crypto_payment
from .scheduler import start_scheduler

app = FastAPI(
    title=settings.APP_NAME,
    description="API برای ساخت ربات تلگرام با هوش مصنوعی",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# 🌐 ثبت Routerها
# ==========================================
app.include_router(auth.router, prefix="/api/v1/auth", tags=["احراز هویت"])
app.include_router(bots.router, prefix="/api/v1/bots", tags=["ربات‌ها"])
app.include_router(payments.router, prefix="/api/v1/payments", tags=["پرداخت"])
app.include_router(telegram.router, prefix="/api/v1/telegram", tags=["تلگرام"])
app.include_router(child_bots.router, prefix="/api/v1/child", tags=["ربات‌های فرزند"])
app.include_router(api_marketplace.router, prefix="/api/v1", tags=["API Marketplace"])
app.include_router(child_bot_webhook.router, prefix="/api/v1", tags=["Child Bot Webhook"])  # 👈 Router جدید


# ==========================================
# 🌱 تابع Seed
# ==========================================
def seed_apis_data():
    from .models import APIMarketplace
    apis_data = [
        {"name": "GPT-4o", "category": "AI", "provider": "OpenAI", "description": "چت هوشمند پیشرفته", "price_monthly": 15.0, "icon": "🧠", "fair_use_limit": 1000},
        {"name": "GPT-4o-mini", "category": "AI", "provider": "OpenAI", "description": "چت هوشمند ارزان", "price_monthly": 8.0, "icon": "🤖", "fair_use_limit": 2000},
        {"name": "DALL-E 3", "category": "AI", "provider": "OpenAI", "description": "تولید تصویر", "price_monthly": 18.0, "icon": "🎨", "fair_use_limit": 500},
        {"name": "Stripe", "category": "Finance", "provider": "Stripe", "description": "پرداخت جهانی", "price_monthly": 20.0, "icon": "💳", "fair_use_limit": 500},
        {"name": "CoinGecko", "category": "Finance", "provider": "CoinGecko", "description": "قیمت کریپتو", "price_monthly": 5.0, "icon": "📊", "fair_use_limit": 5000},
        {"name": "Telegram Bot API", "category": "Social", "provider": "Telegram", "description": "پیام ربات", "price_monthly": 2.0, "icon": "✈️", "fair_use_limit": 10000},
        {"name": "OpenWeatherMap", "category": "Data", "provider": "OpenWeather", "description": "آب و هوا", "price_monthly": 2.0, "icon": "🌤️", "fair_use_limit": 10000},
        {"name": "GitHub API", "category": "Dev", "provider": "GitHub", "description": "مدیریت کد", "price_monthly": 5.0, "icon": "💻", "fair_use_limit": 5000},
    ]
    db = SessionLocal()
    try:
        existing = db.query(APIMarketplace).count()
        if existing > 0:
            return f"Database already has {existing} APIs"
        for api_data in apis_data:
            api = APIMarketplace(**api_data)
            db.add(api)
        db.commit()
        return f"✅ Successfully added {len(apis_data)} APIs!"
    except Exception as e:
        db.rollback()
        return f"❌ Error: {str(e)}"
    finally:
        db.close()


@app.on_event("startup")
async def startup_event():
    try:
        Base.metadata.create_all(bind=engine)
        result = seed_apis_data()
        print(f"🌱 Auto-seed result: {result}")
    except Exception as e:
        print(f"❌ Auto-seed error: {e}")
    asyncio.create_task(start_scheduler())


@app.get("/setup-db")
async def setup_database():
    Base.metadata.create_all(bind=engine)
    return {"message": "جدول‌ها با موفقیت ساخته شدند ✅"}


@app.get("/reset-generated-bots")
async def reset_generated_bots_table():
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS generated_bots CASCADE"))
            conn.commit()
        Base.metadata.create_all(bind=engine)
        return {"message": "جدول generated_bots با موفقیت بازسازی شد ✅"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/reset-wallets")
async def reset_wallets_table():
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS wallet_transactions CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS orders CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS wallets CASCADE"))
            conn.commit()
        Base.metadata.create_all(bind=engine)
        return {"message": "جدول‌های کیف پول با موفقیت بازسازی شدند ✅"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/reset-crypto-deposits")
async def reset_crypto_deposits_table():
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS crypto_deposit_requests CASCADE"))
            conn.commit()
        Base.metadata.create_all(bind=engine)
        return {"message": "جدول crypto_deposit_requests با موفقیت بازسازی شد ✅"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/seed-apis")
async def seed_apis():
    result = seed_apis_data()
    return {"message": result, "status": "success"}


# ==========================================
# 💎 Endpointهای مدیریت پرداخت کریپتو (فقط ادمین)
# ==========================================

@app.get("/admin/crypto/pending")
async def admin_pending_deposits(admin_key: str = ""):
    """نمایش درخواست‌های شارژ در انتظار تأیید"""
    if admin_key != os.getenv("ADMIN_SECRET_KEY", "kavian_genesis_2026"):
        return {"error": "Unauthorized: کلید ادمین اشتباه است."}
    requests = crypto_payment.get_pending_requests()
    return {"total": len(requests), "requests": requests}


@app.get("/admin/crypto/approve/{request_id}")
async def admin_approve_deposit(request_id: int, admin_key: str = ""):
    """تأیید درخواست شارژ و افزایش موجودی کاربر (از طریق مرورگر)"""
    if admin_key != os.getenv("ADMIN_SECRET_KEY", "kavian_genesis_2026"):
        return {"error": "Unauthorized"}
    result = crypto_payment.approve_deposit(request_id, "admin_system")
    return result


@app.get("/admin/crypto/reject/{request_id}")
async def admin_reject_deposit(request_id: int, admin_key: str = "", reason: str = ""):
    """رد درخواست شارژ (از طریق مرورگر)"""
    if admin_key != os.getenv("ADMIN_SECRET_KEY", "kavian_genesis_2026"):
        return {"error": "Unauthorized"}
    result = crypto_payment.reject_deposit(request_id, "admin_system", reason)
    return result


# ==========================================
# 🔐 Endpoint تولید کلیدهای پساکوانتومی (فقط یک بار اجرا شود)
# ==========================================

@app.get("/generate-quantum-keys")
async def generate_quantum_keys(admin_key: str = ""):
    """تولید کلیدهای پساکوانتومی Kyber و Dilithium"""
    if admin_key != os.getenv("ADMIN_SECRET_KEY", "kavian_genesis_2026"):
        return {"error": "Unauthorized: کلید ادمین اشتباه است."}
    
    try:
        from .quantum_crypto import generate_kyber_keys, generate_dilithium_keys
        
        return {
            "message": "✅ کلیدها با موفقیت تولید شدند. این مقادیر را در Environment Variables Render کپی کنید و سپس این endpoint را حذف یا غیرفعال کنید.",
            "kyber": generate_kyber_keys(),
            "dilithium": generate_dilithium_keys()
        }
    except Exception as e:
        return {"error": f"خطا در تولید کلیدها: {str(e)}"}


# ==========================================
# 🏠 Endpointهای اصلی
# ==========================================

@app.get("/")
async def root():
    return {"message": "KAVIAN BOTFORGE API", "version": "1.0.0", "status": "running"}


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
