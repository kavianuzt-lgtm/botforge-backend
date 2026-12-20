from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .routers import auth, bots, payments, telegram, child_bots
from .database import Base, engine
from . import models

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

app.include_router(auth.router, prefix="/api/v1/auth", tags=["احراز هویت"])
app.include_router(bots.router, prefix="/api/v1/bots", tags=["ربات‌ها"])
app.include_router(payments.router, prefix="/api/v1/payments", tags=["پرداخت"])
app.include_router(telegram.router, prefix="/api/v1/telegram", tags=["تلگرام"])
app.include_router(child_bots.router, prefix="/api/v1/child", tags=["ربات‌های فرزند"])


@app.get("/setup-db")
async def setup_database():
    """فقط یک بار صدا بزن تا جدول‌ها ساخته شوند"""
    Base.metadata.create_all(bind=engine)
    return {"message": "جدول‌ها با موفقیت ساخته شدند ✅"}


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
    
