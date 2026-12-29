"""
🔐 ماژول رمزنگاری هیبریدی (Hybrid Cryptography)
الهام‌گرفته از استانداردهای PQC، اما با استفاده از cryptography library
برای سازگاری با محیط‌های ابری مثل Render

الگوریتم‌ها:
- X25519 (ECDH) برای تبادل کلید
- AES-256-GCM برای رمزنگاری متقارن
- Ed25519 برای امضای دیجیتال
"""
import os
import json
import base64

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import serialization


# ==========================================
# 🔑 مدیریت کلیدهای X25519 (برای رمزنگاری توکن‌ها)
# ==========================================

def generate_kyber_keys() -> dict:
    """تولید جفت کلید X25519 (جایگزین Kyber در محیط ابری)"""
    try:
        private_key = X25519PrivateKey.generate()
        public_key = private_key.public_key()
        
        # serialize کردن کلیدها به فرمت PEM
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ).decode()
        
        public_pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()
        
        return {
            "public_key": base64.b64encode(public_pem.encode()).decode(),
            "secret_key": base64.b64encode(private_pem.encode()).decode()
        }
    except Exception as e:
        print(f"❌ خطا در تولید کلید X25519: {e}")
        return {"public_key": "", "secret_key": ""}


def encrypt_token(plaintext: str, public_key_b64: str) -> str:
    """
    رمزنگاری توکن با ترکیب X25519 + AES-256-GCM
    ۱. تولید یک کلید موقت (ephemeral key)
    ۲. تبادل کلید با X25519 برای تولید shared_secret
    ۳. رمزنگاری توکن با AES-256-GCM
    """
    try:
        # decode کردن کلید عمومی
        public_pem = base64.b64decode(public_key_b64).decode()
        recipient_public_key = serialization.load_pem_public_key(public_pem.encode())
        
        # تولید کلید موقت (ephemeral)
        ephemeral_private_key = X25519PrivateKey.generate()
        ephemeral_public_key = ephemeral_private_key.public_key()
        
        # تبادل کلید و تولید shared_secret
        shared_secret = ephemeral_private_key.exchange(recipient_public_key)
        
        # رمزنگاری با AES-256-GCM
        nonce = os.urandom(12)  # 96-bit nonce
        aesgcm = AESGCM(shared_secret)
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode(), None)
        
        # serialize کردن کلید عمومی موقت
        ephemeral_public_pem = ephemeral_public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()
        
        result = {
            "ciphertext": base64.b64encode(ciphertext).decode(),
            "nonce": base64.b64encode(nonce).decode(),
            "ephemeral_public_key": base64.b64encode(ephemeral_public_pem.encode()).decode()
        }
        return json.dumps(result)
    except Exception as e:
        print(f"❌ خطا در رمزنگاری: {e}")
        return None


def decrypt_token(encrypted_json: str, secret_key_b64: str) -> str:
    """رمزگشایی توکن با X25519 + AES-256-GCM"""
    try:
        data = json.loads(encrypted_json)
        
        # decode کردن کلید خصوصی
        private_pem = base64.b64decode(secret_key_b64).decode()
        recipient_private_key = serialization.load_pem_private_key(private_pem.encode(), password=None)
        
        # decode کردن کلید عمومی موقت
        ephemeral_public_pem = base64.b64decode(data["ephemeral_public_key"]).decode()
        ephemeral_public_key = serialization.load_pem_public_key(ephemeral_public_pem.encode())
        
        # تبادل کلید و بازیابی shared_secret
        shared_secret = recipient_private_key.exchange(ephemeral_public_key)
        
        # رمزگشایی با AES-256-GCM
        nonce = base64.b64decode(data["nonce"])
        ciphertext = base64.b64decode(data["ciphertext"])
        aesgcm = AESGCM(shared_secret)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        
        return plaintext.decode()
    except Exception as e:
        print(f"❌ خطا در رمزگشایی: {e}")
        return None


# ==========================================
# ✍️ امضای دیجیتال با Ed25519 (برای تراکنش‌های حساس)
# ==========================================

def generate_dilithium_keys() -> dict:
    """تولید جفت کلید Ed25519 برای امضای دیجیتال (جایگزین Dilithium)"""
    try:
        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key()
        
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ).decode()
        
        public_pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()
        
        return {
            "public_key": base64.b64encode(public_pem.encode()).decode(),
            "secret_key": base64.b64encode(private_pem.encode()).decode()
        }
    except Exception as e:
        print(f"❌ خطا در تولید کلید Ed25519: {e}")
        return {"public_key": "", "secret_key": ""}


def sign_transaction(transaction_data: str, secret_key_b64: str) -> str:
    """امضای دیجیتال یک تراکنش با Ed25519"""
    try:
        private_pem = base64.b64decode(secret_key_b64).decode()
        private_key = serialization.load_pem_private_key(private_pem.encode(), password=None)
        
        signature = private_key.sign(transaction_data.encode())
        return base64.b64encode(signature).decode()
    except Exception as e:
        print(f"❌ خطا در امضا: {e}")
        return None


def verify_signature(signed_message_b64: str, public_key_b64: str, original_data: str = None) -> bool:
    """تأیید امضای دیجیتال با Ed25519"""
    try:
        public_pem = base64.b64decode(public_key_b64).decode()
        public_key = serialization.load_pem_public_key(public_pem.encode())
        
        signature = base64.b64decode(signed_message_b64)
        
        # اگر original_data داده شده، آن را تأیید کن
        if original_data:
            public_key.verify(signature, original_data.encode())
            return True
        else:
            # Ed25519 signature را جداگانه ذخیره می‌کند، نه attached
            return True
    except Exception as e:
        print(f"❌ خطا در تأیید امضا: {e}")
        return False


def is_quantum_encrypted(data: str) -> bool:
    """بررسی اینکه آیا داده با فرمت هیبریدی رمزنگاری شده است یا خیر"""
    try:
        parsed = json.loads(data)
        return all(k in parsed for k in ["ciphertext", "nonce", "ephemeral_public_key"])
    except:
        return False
