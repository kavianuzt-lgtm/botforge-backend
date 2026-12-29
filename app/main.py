from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
import asyncio
from .config import settings
from .routers import auth, bots, payments, telegram, child_bots, api_marketplace
from .database import Base, engine, SessionLocal
from . import models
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


# ==========================================
# 🌱 تابع Seed (برای استفاده در startup و endpoint)
# ==========================================
def seed_apis_data():
    """پر کردن دیتابیس با ۳۰ API برتر"""
    from .models import APIMarketplace
    
    apis_data = [
        {"name": "GPT-4o", "category": "AI", "provider": "OpenAI", "description": "چت هوشمند پیشرفته", "price_monthly": 15.0, "icon": "🧠", "fair_use_limit": 1000},
        {"name": "GPT-4o-mini", "category": "AI", "provider": "OpenAI", "description": "چت هوشمند ارزان", "price_monthly": 8.0, "icon": "🤖", "fair_use_limit": 2000},
        {"name": "DALL-E 3", "category": "AI", "provider": "OpenAI", "description": "تولید تصویر", "price_monthly": 18.0, "icon": "🎨", "fair_use_limit": 500},
        {"name": "Whisper", "category": "AI", "provider": "OpenAI", "description": "صدا به متن", "price_monthly": 12.0, "icon": "🎙️", "fair_use_limit": 1000},
        {"name": "Claude 3.5 Sonnet", "category": "AI", "provider": "Anthropic", "description": "چت پیشرفته", "price_monthly": 15.0, "icon": "🧠", "fair_use_limit": 1000},
        {"name": "Gemini 1.5 Pro", "category": "AI", "provider": "Google", "description": "چت چندوجهی", "price_monthly": 15.0, "icon": "🔮", "fair_use_limit": 1000},
        {"name": "Midjourney API", "category": "AI", "provider": "Midjourney", "description": "تصویر هنری", "price_monthly": 20.0, "icon": "🖌️", "fair_use_limit": 300},
        {"name": "ElevenLabs TTS", "category": "AI", "provider": "ElevenLabs", "description": "صدای طبیعی", "price_monthly": 15.0, "icon": "🔊", "fair_use_limit": 500},
        {"name": "Stripe", "category": "Finance", "provider": "Stripe", "description": "پرداخت جهانی", "price_monthly": 20.0, "icon": "💳", "fair_use_limit": 500},
        {"name": "CoinGecko", "category": "Finance", "provider": "CoinGecko", "description": "قیمت کریپتو", "price_monthly": 5.0, "icon": "📊", "fair_use_limit": 5000},
        {"name": "ExchangeRate API", "category": "Finance", "provider": "ExchangeRate", "description": "نرخ ارز", "price_monthly": 3.0, "icon": "💱", "fair_use_limit": 10000},
        {"name": "Alpha Vantage", "category": "Finance", "provider": "Alpha Vantage", "description": "سهام", "price_monthly": 10.0, "icon": "📈", "fair_use_limit": 2000},
        {"name": "Twitter/X API", "category": "Social", "provider": "X", "description": "توییت و جستجو", "price_monthly": 10.0, "icon": "🐦", "fair_use_limit": 2000},
        {"name": "Instagram Graph", "category": "Social", "provider": "Meta", "description": "پست و استوری", "price_monthly": 10.0, "icon": "📷", "fair_use_limit": 2000},
        {"name": "Telegram Bot API", "category": "Social", "provider": "Telegram", "description": "پیام ربات", "price_monthly": 2.0, "icon": "✈️", "fair_use_limit": 10000},
        {"name": "WhatsApp Business", "category": "Social", "provider": "Meta", "description": "پیام واتساپ", "price_monthly": 10.0, "icon": "📱", "fair_use_limit": 2000},
        {"name": "SendGrid", "category": "Social", "provider": "SendGrid", "description": "ارسال ایمیل", "price_monthly": 8.0, "icon": "📧", "fair_use_limit": 3000},
        {"name": "Google Maps", "category": "Data", "provider": "Google", "description": "نقشه و مکان", "price_monthly": 8.0, "icon": "🗺️", "fair_use_limit": 3000},
        {"name": "OpenWeatherMap", "category": "Data", "provider": "OpenWeather", "description": "آب و هوا", "price_monthly": 2.0, "icon": "🌤️", "fair_use_limit": 10000},
        {"name": "NewsAPI", "category": "Data", "provider": "NewsAPI", "description": "اخبار جهانی", "price_monthly": 3.0, "icon": "📰", "fair_use_limit": 8000},
        {"name": "Wikipedia API", "category": "Data", "provider": "Wiki", "description": "دانشنامه", "price_monthly": 2.0, "icon": "📚", "fair_use_limit": 10000},
        {"name": "NASA API", "category": "Data", "provider": "NASA", "description": "فضا و ستاره", "price_monthly": 3.0, "icon": "🚀", "fair_use_limit": 8000},
        {"name": "IMDb API", "category": "Data", "provider": "IMDb", "description": "فیلم و سریال", "price_monthly": 5.0, "icon": "🎬", "fair_use_limit": 5000},
        {"name": "GitHub API", "category": "Dev", "provider": "GitHub", "description": "مدیریت کد", "price_monthly": 5.0, "icon": "💻", "fair_use_limit": 5000},
        {"name": "Cloudinary", "category": "Dev", "provider": "Cloudinary", "description": "مدیریت تصویر", "price_monthly": 8.0, "icon": "🖼️", "fair_use_limit": 3000},
        {"name": "PDF.co", "category": "Dev", "provider": "PDF.co", "description": "ساخت PDF", "price_monthly": 10.0, "icon": "📄", "fair_use_limit": 2000},
        {"name": "QR Code API", "category": "Dev", "provider": "QR Code", "description": "ساخت QR", "price_monthly": 2.0, "icon": "📱", "fair_use_limit": 10000},
        {"name": "Translation API", "category": "Dev", "provider": "Google", "description": "ترجمه", "price_monthly": 8.0, "icon": "🌐", "fair_use_limit": 3000},
        {"name": "Notion API", "category": "Business", "provider": "Notion", "description": "مدیریت پروژه", "price_monthly": 8.0, "icon": "📝", "fair_use_limit": 3000},
        {"name": "Google Sheets", "category": "Business", "provider": "Google", "description": "دیتابیس ساده", "price_monthly": 5.0, "icon": "📊", "fair_use_limit": 5000},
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
    """شروع scheduler و seed خودکار در هنگام راه‌اندازی سرور"""
    try:
        Base.metadata.create_all(bind=engine)
        result = seed_apis_data()
        print(f"🌱 Auto-seed result: {result}")
    except Exception as e:
        print(f"❌ Auto-seed error: {e}")
    
    asyncio.create_task(start_scheduler())


@app.get("/setup-db")
async def setup_database():
    """فقط یک بار صدا بزن تا جدول‌ها ساخته شوند"""
    Base.metadata.create_all(bind=engine)
    return {"message": "جدول‌ها با موفقیت ساخته شدند ✅"}


@app.get("/reset-generated-bots")
async def reset_generated_bots_table():
    """حذف و بازسازی جدول generated_bots برای رفع خطای ستون‌های جدید"""
    try:
        with engine.connect() as conn:
            conn.execute(text("DROP TABLE IF EXISTS generated_bots CASCADE"))
            conn.commit()
        
        Base.metadata.create_all(bind=engine)
        
        return {"message": "جدول generated_bots با موفقیت حذف و دوباره ساخته شد ✅"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/reset-wallets")
async def reset_wallets_table():
    """حذف و بازسازی جدول‌های کیف پول برای اضافه شدن فیلدهای ارجاع"""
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


@app.get("/seed-apis")
async def seed_apis():
    """پر کردن دستی دیتابیس با ۳۰ API برتر"""
    result = seed_apis_data()
    return {"message": result, "status": "success"}


@app.get("/")
async def root():
    return {
        "message": "KAVIAN BOTFORGE API",
        "version": "1.0.0",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}
