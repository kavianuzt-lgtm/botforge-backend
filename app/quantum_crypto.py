"""
🔐 ماژول رمزنگاری پساکوانتومی (Post-Quantum Cryptography)
استاندارد NIST: CRYSTALS-Kyber (تبادل کلید) + CRYSTALS-Dilithium (امضای دیجیتال)
"""
import os
import json
import base64

try:
    from pqcrypto.kem.kyber512 import generate_keypair as kyber_keygen, encapsulate, decapsulate
    from pqcrypto.sign.dilithium2 import generate_keypair as dilithium_keygen, sign as dilithium_sign, open as dilithium_verify
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.backends import default_backend
    PQ_AVAILABLE = True
except ImportError as e:
    print(f"⚠️ هشدار: کتابخانه‌های PQC بارگذاری نشدند (حالت توسعه): {e}")
    PQ_AVAILABLE = False


# ==========================================
# 🔑 مدیریت کلیدهای Kyber (برای رمزنگاری توکن‌ها)
# ==========================================

def generate_kyber_keys() -> dict:
    """تولید جفت کلید Kyber512 (استاندارد NIST)"""
    if not PQ_AVAILABLE:
        return {"public_key": "mock_kyber_pub", "secret_key": "mock_kyber_sec"}
    public_key, secret_key = kyber_keygen()
    return {
        "public_key": base64.b64encode(public_key).decode(),
        "secret_key": base64.b64encode(secret_key).decode()
    }


def encrypt_token(plaintext: str, public_key_b64: str) -> str:
    """
    رمزنگاری توکن با ترکیب Kyber512 + AES-GCM
    ۱. Kyber برای تولید shared_secret امن
    ۲. AES-GCM برای رمزنگاری سریع و امن خودِ توکن
    """
    if not PQ_AVAILABLE:
        return json.dumps({"ciphertext": base64.b64encode(plaintext.encode()).decode(), "mock": True})
    
    try:
        public_key = base64.b64decode(public_key_b64)
        kem_ciphertext, shared_secret = encapsulate(public_key)
        
        # استفاده از ۳۲ بایت اول shared_secret به عنوان کلید AES-256
        aes_key = shared_secret[:32]
        iv = os.urandom(12)  # 96-bit IV استاندارد برای GCM
        
        cipher = Cipher(algorithms.AES(aes_key), modes.GCM(iv), backend=default_backend())
        encryptor = cipher.encryptor()
        encrypted_data = encryptor.update(plaintext.encode()) + encryptor.finalize()
        
        result = {
            "ciphertext": base64.b64encode(encrypted_data).decode(),
            "iv": base64.b64encode(iv).decode(),
            "tag": base64.b64encode(encryptor.tag).decode(),
            "kem_ciphertext": base64.b64encode(kem_ciphertext).decode()
        }
        return json.dumps(result)
    except Exception as e:
        print(f"❌ خطای رمزنگاری کوانتومی: {e}")
        return None


def decrypt_token(encrypted_json: str, secret_key_b64: str) -> str:
    """رمزگشایی توکن با Kyber512 + AES-GCM"""
    if not PQ_AVAILABLE:
        data = json.loads(encrypted_json)
        if data.get("mock"):
            return base64.b64decode(data["ciphertext"]).decode()
        return encrypted_json

    try:
        data = json.loads(encrypted_json)
        secret_key = base64.b64decode(secret_key_b64)
        kem_ciphertext = base64.b64decode(data["kem_ciphertext"])
        
        # بازیابی shared_secret با کلید خصوصی Kyber
        shared_secret = decapsulate(kem_ciphertext, secret_key)
        aes_key = shared_secret[:32]
        
        iv = base64.b64decode(data["iv"])
        tag = base64.b64decode(data["tag"])
        ciphertext = base64.b64decode(data["ciphertext"])
        
        cipher = Cipher(algorithms.AES(aes_key), modes.GCM(iv, tag), backend=default_backend())
        decryptor = cipher.decryptor()
        plaintext = decryptor.update(ciphertext) + decryptor.finalize()
        return plaintext.decode()
    except Exception as e:
        print(f"❌ خطای رمزگشایی کوانتومی: {e}")
        return None


# ==========================================
# ✍️ امضای دیجیتال با Dilithium2 (برای تراکنش‌های حساس)
# ==========================================

def generate_dilithium_keys() -> dict:
    """تولید جفت کلید Dilithium2 برای امضای دیجیتال"""
    if not PQ_AVAILABLE:
        return {"public_key": "mock_dil_pub", "secret_key": "mock_dil_sec"}
    public_key, secret_key = dilithium_keygen()
    return {
        "public_key": base64.b64encode(public_key).decode(),
        "secret_key": base64.b64encode(secret_key).decode()
    }


def sign_transaction(transaction_data: str, secret_key_b64: str) -> str:
    """امضای دیجیتال یک تراکنش با Dilithium2"""
    if not PQ_AVAILABLE:
        return base64.b64encode(transaction_data.encode()).decode()
    try:
        secret_key = base64.b64decode(secret_key_b64)
        signed_message = dilithium_sign(transaction_data.encode(), secret_key)
        return base64.b64encode(signed_message).decode()
    except Exception as e:
        print(f"❌ خطای امضای کوانتومی: {e}")
        return None


def verify_signature(signed_message_b64: str, public_key_b64: str) -> str:
    """تأیید امضای دیجیتال و بازیابی پیام اصلی"""
    if not PQ_AVAILABLE:
        return base64.b64decode(signed_message_b64).decode()
    try:
        signed_message = base64.b64decode(signed_message_b64)
        public_key = base64.b64decode(public_key_b64)
        original_message = dilithium_verify(signed_message, public_key)
        return original_message.decode()
    except Exception as e:
        print(f"❌ خطای تأیید امضای کوانتومی: {e}")
        return None


def is_quantum_encrypted(data: str) -> bool:
    """بررسی اینکه آیا داده با فرمت Kyber رمزنگاری شده است یا خیر"""
    try:
        parsed = json.loads(data)
        return all(k in parsed for k in ["ciphertext", "iv", "tag", "kem_ciphertext"])
    except:
        return False
