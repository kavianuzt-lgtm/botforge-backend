from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    APP_NAME: str = "KAVIAN BOTFORGE"
    APP_ENV: str = "development"
    
    DATABASE_URL: str = "postgresql+psycopg2://botforge:pass@localhost:5432/kavian_botforge"
    
    FERNET_KEY: str = "REPLACE_WITH_FERNET_KEY"
    JWT_SECRET_KEY: str = "REPLACE_WITH_SECRET_KEY"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.0-flash"
    
    TELEGRAM_API_BASE_URL: str = "https://api.telegram.org"
    
    ZARINPAL_MERCHANT_ID: str = "00000000-0000-0000-0000-000000000000"
    ZARINPAL_SANDBOX: bool = True
    ZARINPAL_CALLBACK_URL: str = "http://localhost:8000/api/v1/payments/zarinpal/callback"
    
    STRIPE_SECRET_KEY: Optional[str] = None
    
    class Config:
        env_file = ".env"

settings = Settings()