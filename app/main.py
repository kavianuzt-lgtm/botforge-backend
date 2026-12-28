from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
import asyncio
from .config import settings
from .routers import auth, bots, payments, telegram, child_bots, api_marketplace
from .database import Base, engine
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


@app.on_event("startup")
async def startup_event():
    """شروع scheduler در هنگام راه‌اندازی سرور"""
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
