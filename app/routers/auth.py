from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..security import get_password_hash, verify_password, create_access_token
from pydantic import BaseModel
from typing import Optional

router = APIRouter()


class UserRegister(BaseModel):
    telegram_id: str
    username: Optional[str] = None
    email: Optional[str] = None
    password: str


class UserLogin(BaseModel):
    telegram_id: str
    password: str


@router.post("/register")
async def register(user: UserRegister, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.telegram_id == user.telegram_id).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="این کاربر قبلاً ثبت‌نام کرده")
    
    new_user = User(
        telegram_id=user.telegram_id,
        username=user.username,
        email=user.email,
        hashed_password=get_password_hash(user.password)
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return {"message": "ثبت‌نام موفق", "user_id": new_user.id}


@router.post("/login")
async def login(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.telegram_id == user.telegram_id).first()
    
    if not db_user or not verify_password(user.password, db_user.hashed_password):
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است")
    
    access_token = create_access_token(data={"sub": db_user.telegram_id})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": db_user.id
    }