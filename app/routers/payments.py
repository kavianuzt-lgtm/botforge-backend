from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Payment, User
from pydantic import BaseModel

router = APIRouter()


class PaymentCreate(BaseModel):
    amount: int
    currency: str = "USD"
    gateway: str = "zarinpal"


@router.post("/create")
async def create_payment(payment: PaymentCreate, user_id: int = 1, db: Session = Depends(get_db)):
    new_payment = Payment(
        user_id=user_id,
        amount=payment.amount,
        currency=payment.currency,
        gateway=payment.gateway,
        status="pending"
    )
    
    db.add(new_payment)
    db.commit()
    db.refresh(new_payment)
    
    return {
        "payment_id": new_payment.id,
        "status": "pending",
        "message": "در انتظار پرداخت"
    }


@router.get("/history")
async def payment_history(user_id: int = 1, db: Session = Depends(get_db)):
    payments = db.query(Payment).filter(Payment.user_id == user_id).all()
    return payments