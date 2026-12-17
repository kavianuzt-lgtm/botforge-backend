# 🤖 KAVIAN BOTFORGE

پلتفرم هوشمند ساخت ربات تلگرام با استفاده از هوش مصنوعی (Gemini AI).

## 🚀 ویژگی‌ها
- ساخت ربات با دستور متنی ساده (تحلیل شده توسط AI)
- پیش‌نمایش زنده ربات قبل از انتشار
- سیستم احراز هویت امن (JWT)
- پشتیبانی از پرداخت‌های ریالی (زرین‌پال) و دلاری (Stripe)
- معماری ماژولار با FastAPI و PostgreSQL

## 🛠️ نصب و اجرا (Local)

1. کلون کردن پروژه:
   git clone https://github.com/your-username/botforge-backend.git
   cd botforge-backend

2. کپی کردن فایل تنظیمات:
   cp .env.example .env

3. اجرای پروژه با Docker:
   docker-compose up --build

4. دسترسی به API:
   - آدرس اصلی: http://localhost:8000
   - مستندات Swagger: http://localhost:8000/docs

## 📂 ساختار پروژه
botforge-backend/
├── app/
│   ├── routers/      # مسیرهای API (auth, bots, payments)
│   ├── services/     # منطق کسب‌وکار (AI, Telegram, Runner)
│   ├── models.py     # مدل‌های دیتابیس
│   ├── database.py   # اتصال به دیتابیس
│   ├── security.py   # توابع امنیتی و JWT
│   └── main.py       # نقطه ورود برنامه
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md

## 🌟 توسعه‌دهنده
ساخته شده با ❤️ توسط کاویان (KAVIAN GENESIS)