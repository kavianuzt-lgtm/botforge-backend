import os
from datetime import datetime
from sqlalchemy.orm import Session
from .database import SessionLocal
from .models import Wallet, WalletTransaction, CryptoDepositRequest

# 📌 آدرس‌های کیف پول و تنظیمات ادمین (از Environment Variables خوانده می‌شود)
WALLET_USDT_TRC20 = os.getenv("CRYPTO_WALLET_USDT_TRC20", "آدرس_پیش‌فرض_USDT")
WALLET_TON = os.getenv("CRYPTO_WALLET_TON", "آدرس_پیش‌فرض_TON")

# نرخ تبدیل تقریبی (می‌تواند بعداً به API واقعی متصل شود)
CRYPTO_RATES = {
    "USDT_TRC20": 1.0,   # 1 USDT = 1 دلار
    "TON": 5.5,          # 1 TON ≈ 5.5 دلار (مثال)
}

MIN_DEPOSIT_USD = 5.0  # حداقل مبلغ شارژ


def create_deposit_request(user_chat_id: str, amount_usd: float, crypto: str = "USDT_TRC20") -> dict:
    """ساخت درخواست شارژ جدید برای کاربر"""
    if amount_usd < MIN_DEPOSIT_USD:
        return {"success": False, "error": f"حداقل مبلغ شارژ {MIN_DEPOSIT_USD} دلار است."}
    
    if crypto == "USDT_TRC20" and "آدرس_پیش‌فرض" in WALLET_USDT_TRC20:
        return {"success": False, "error": "آدرس کیف پول USDT توسط ادمین تنظیم نشده است."}
    
    wallet_address = WALLET_USDT_TRC20 if crypto == "USDT_TRC20" else WALLET_TON
    rate = CRYPTO_RATES.get(crypto, 1.0)
    expected_amount = round(amount_usd / rate, 6)
    
    db = SessionLocal()
    try:
        request = CryptoDepositRequest(
            user_chat_id=user_chat_id,
            amount_usd=amount_usd,
            crypto_currency=crypto,
            wallet_address=wallet_address,
            expected_amount=expected_amount,
            status="pending"
        )
        db.add(request)
        db.commit()
        db.refresh(request)
        
        return {
            "success": True,
            "request_id": request.id,
            "wallet_address": wallet_address,
            "expected_amount": expected_amount,
            "crypto": crypto,
            "amount_usd": amount_usd
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


def submit_transaction(request_id: int, user_chat_id: str, transaction_id: str) -> dict:
    """کاربر کد پیگیری (TXID) تراکنش را ارسال می‌کند"""
    db = SessionLocal()
    try:
        request = db.query(CryptoDepositRequest).filter(
            CryptoDepositRequest.id == request_id,
            CryptoDepositRequest.user_chat_id == user_chat_id
        ).first()
        
        if not request:
            return {"success": False, "error": "درخواست شارژ یافت نشد."}
        
        if request.status != "pending":
            return {"success": False, "error": f"وضعیت این درخواست قبلاً به {request.status} تغییر کرده است."}
        
        request.transaction_id = transaction_id
        request.status = "submitted"
        request.submitted_at = datetime.utcnow()
        db.commit()
        
        return {
            "success": True,
            "message": "✅ کد پیگیری ثبت شد. درخواست شما در صف بررسی ادمین قرار گرفت.",
            "request_id": request_id
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


def approve_deposit(request_id: int, admin_chat_id: str) -> dict:
    """ادمین درخواست را تأیید می‌کند و موجودی کاربر به‌طور خودکار افزایش می‌یابد"""
    db = SessionLocal()
    try:
        request = db.query(CryptoDepositRequest).filter(CryptoDepositRequest.id == request_id).first()
        if not request:
            return {"success": False, "error": "درخواست یافت نشد."}
        
        if request.status not in ["pending", "submitted"]:
            return {"success": False, "error": f"وضعیت فعلی درخواست: {request.status}"}
        
        # ۱. به‌روزرسانی وضعیت درخواست
        request.status = "approved"
        request.approved_at = datetime.utcnow()
        request.approved_by = admin_chat_id
        
        # ۲. پیدا کردن یا ساختن کیف پول کاربر
        wallet = db.query(Wallet).filter(Wallet.user_chat_id == request.user_chat_id).first()
        if not wallet:
            wallet = Wallet(user_chat_id=request.user_chat_id, balance_usd=0.0)
            db.add(wallet)
            db.flush()
        
        # ۳. افزایش موجودی
        new_balance = wallet.balance_usd + request.amount_usd
        wallet.balance_usd = new_balance
        wallet.total_charged += request.amount_usd
        
        # ۴. ثبت تراکنش در تاریخچه
        transaction = WalletTransaction(
            user_chat_id=request.user_chat_id,
            type="charge",
            amount=request.amount_usd,
            balance_after=new_balance,
            description=f"شارژ کیف پول با {request.crypto_currency} (TX: {request.transaction_id or 'N/A'})",
            payment_gateway="crypto_manual",
            payment_ref=request.transaction_id,
            status="completed"
        )
        db.add(transaction)
        db.commit()
        
        return {
            "success": True,
            "message": f"✅ شارژ {request.amount_usd}$ با موفقیت تأیید و به حساب کاربر اضافه شد.",
            "user_chat_id": request.user_chat_id,
            "new_balance": new_balance
        }
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


def reject_deposit(request_id: int, admin_chat_id: str, reason: str = "بدون دلیل") -> dict:
    """ادمین درخواست را رد می‌کند"""
    db = SessionLocal()
    try:
        request = db.query(CryptoDepositRequest).filter(CryptoDepositRequest.id == request_id).first()
        if not request:
            return {"success": False, "error": "درخواست یافت نشد."}
        
        request.status = "rejected"
        db.commit()
        return {"success": True, "message": "درخواست شارژ رد شد."}
    except Exception as e:
        db.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db.close()


def get_pending_requests() -> list:
    """دریافت لیست درخواست‌های در انتظار تأیید (برای پنل ادمین)"""
    db = SessionLocal()
    try:
        requests = db.query(CryptoDepositRequest).filter(
            CryptoDepositRequest.status.in_(["pending", "submitted"])
        ).order_by(CryptoDepositRequest.created_at.desc()).limit(50).all()
        
        return [
            {
                "id": r.id,
                "user_chat_id": r.user_chat_id,
                "amount_usd": r.amount_usd,
                "crypto": r.crypto_currency,
                "expected_amount": r.expected_amount,
                "transaction_id": r.transaction_id,
                "status": r.status,
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "N/A"
            }
            for r in requests
        ]
    finally:
        db.close()
