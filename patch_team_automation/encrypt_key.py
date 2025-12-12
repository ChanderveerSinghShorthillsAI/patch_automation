import base64
import hashlib
import json
import os
from typing import List, Optional
from dotenv import load_dotenv

load_dotenv()

# Using cryptography library for secure encryption
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


# Fixed salt - you can change this to your own value
# This doesn't need to be secret, just consistent
SALT = b"awacs_automation_v2_salt_2025"

api_keys = [
    os.getenv('GOOGLE_API_KEY1'),
    os.getenv('GOOGLE_API_KEY2'),
    os.getenv('GOOGLE_API_KEY3'),
    os.getenv('GOOGLE_API_KEY4'),
    os.getenv('GOOGLE_API_KEY5'),
]

passphrase = os.getenv("PASSPHRASE")

def derive_key_from_passphrase(passphrase: str) -> bytes:
    """
    Derive a Fernet-compatible key from a human-readable passphrase.
    
    Args:
        passphrase: A secret passphrase known to both parties
        
    Returns:
        bytes: A 32-byte key suitable for Fernet encryption
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=SALT,
        iterations=480000,  # High iteration count for security
    )
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode()))
    return key



def encrypt_api_key(api_key: str, passphrase: str) -> str:
    """
    Encrypt an API key using a passphrase.
    
    Args:
        api_key: The plain text API key to encrypt
        passphrase: The secret passphrase for encryption
        
    Returns:
        str: The encrypted API key (base64 encoded)
    """
    key = derive_key_from_passphrase(passphrase)
    fernet = Fernet(key)
    encrypted = fernet.encrypt(api_key.encode())
    return encrypted.decode()

def encrypt_multiple_keys(api_keys: List[str], passphrase: str) -> List[str]:
    """
    Encrypt multiple API keys.
    
    Args:
        api_keys: List of plain text API keys
        passphrase: The secret passphrase for encryption
        
    Returns:
        List[str]: List of encrypted API keys
    """
    return [encrypt_api_key(key, passphrase) for key in api_keys]

def decrypt_api_key(encrypted_key: str, passphrase: str) -> str:
    """
    Decrypt an encrypted API key using a passphrase.
    
    Args:
        encrypted_key: The encrypted API key (base64 encoded)
        passphrase: The secret passphrase used for encryption
        
    Returns:
        str: The decrypted plain text API key
        
    Raises:
        Exception: If decryption fails (wrong passphrase)
    """
    key = derive_key_from_passphrase(passphrase)
    fernet = Fernet(key)
    decrypted = fernet.decrypt(encrypted_key.encode())
    return decrypted.decode()

def decrypt_multiple_keys(encrypted_keys: List[str], passphrase: str) -> List[str]:
    """
    Decrypt multiple encrypted API keys.
    
    Args:
        encrypted_keys: List of encrypted API keys
        passphrase: The secret passphrase used for encryption
        
    Returns:
        List[str]: List of decrypted plain text API keys
    """
    return [decrypt_api_key(key, passphrase) for key in encrypted_keys]

def main():
    encrypted_keys = encrypt_multiple_keys(api_keys,os.getenv("PASSPHRASE"))
    for i, enc_key in enumerate(encrypted_keys, 1):
    	  print(f"Key {i}: {enc_key}")
if __name__ == "__main__":
    main()