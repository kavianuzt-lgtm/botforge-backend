from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from ..database import get_db
from ..models import Bot
from pydantic import BaseModel

router = APIRouter()


class BotCreate(BaseModel):
    bot_name: str
    bot_type: str
    config: dict


class BotResponse(BaseModel):
    id: int
    bot_name: str
    bot_type: str
    status: str
    
    class Config:
        from_attributes = True


@router.post("/", response_model=BotResponse)
async def create_bot(bot: BotCreate, user_id: int = 1, db: Session = Depends(get_db)):
    new_bot = Bot(
        user_id=user_id,
        bot_name=bot.bot_name,
        bot_type=bot.bot_type,
        config=bot.config,
        status="inactive"
    )
    
    db.add(new_bot)
    db.commit()
    db.refresh(new_bot)
    
    return new_bot


@router.get("/", response_model=List[BotResponse])
async def get_bots(user_id: int = 1, db: Session = Depends(get_db)):
    bots = db.query(Bot).filter(Bot.user_id == user_id).all()
    return bots


@router.get("/{bot_id}", response_model=BotResponse)
async def get_bot(bot_id: int, db: Session = Depends(get_db)):
    bot = db.query(Bot).filter(Bot.id == bot_id).first()
    if not bot:
        raise HTTPException(status_code=404, detail="ربات پیدا نشد")
    return bot