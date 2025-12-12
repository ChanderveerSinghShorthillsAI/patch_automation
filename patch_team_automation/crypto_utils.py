"""
Encryption/Decryption utilities for API keys.

This module provides functions to encrypt API keys so they can be safely shared
without exposing the actual key values. 

Usage:
    1. On YOUR machine - Encrypt the keys:
       python crypto_utils.py encrypt --key "your-api-key" --passphrase "secret123"
       
    2. Share the encrypted keys with the other person (e.g., in encrypted_keys.json)
    
    3. On THEIR machine - Set the passphrase as environment variable:
       set ENCRYPTION_PASSPHRASE=secret123  (Windows)
       export ENCRYPTION_PASSPHRASE=secret123  (Linux/Mac)
       
    4. The app will automatically decrypt the keys at runtime
"""

import base64
import hashlib
import json
import os
from typing import List, Optional

# Using cryptography library for secure encryption
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


# Fixed salt - you can change this to your own value
# This doesn't need to be secret, just consistent
SALT = b"awacs_automation_v2_salt_2025"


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


def save_encrypted_keys(encrypted_keys: List[str], filepath: str = "encrypted_keys.json"):
    """
    Save encrypted keys to a JSON file.
    
    Args:
        encrypted_keys: List of encrypted API keys
        filepath: Path to save the JSON file
    """
    with open(filepath, "w") as f:
        json.dump({"encrypted_keys": encrypted_keys}, f, indent=2)
    print(f"✅ Encrypted keys saved to: {filepath}")


def load_encrypted_keys(filepath: str = "encrypted_keys.json") -> List[str]:
    """
    Load encrypted keys from a JSON file.
    
    Args:
        filepath: Path to the JSON file
        
    Returns:
        List[str]: List of encrypted API keys
    """
    with open(filepath, "r") as f:
        data = json.load(f)
    return data.get("encrypted_keys", [])


def get_decrypted_api_keys(
    encrypted_keys_file: str = "encrypted_keys.json",
    passphrase: Optional[str] = None
) -> List[str]:
    """
    Load and decrypt API keys from file.
    
    This is the main function to use in your application.
    
    Args:
        encrypted_keys_file: Path to the encrypted keys JSON file
        passphrase: The passphrase (if None, reads from ENCRYPTION_PASSPHRASE env var)
        
    Returns:
        List[str]: List of decrypted API keys
        
    Raises:
        ValueError: If no passphrase is provided and ENCRYPTION_PASSPHRASE is not set
    """
    if passphrase is None:
        passphrase = os.getenv("ENCRYPTION_PASSPHRASE")
        
    if not passphrase:
        raise ValueError(
            "No passphrase provided. Set the ENCRYPTION_PASSPHRASE environment variable "
            "or pass the passphrase directly."
        )
    
    encrypted_keys = load_encrypted_keys(encrypted_keys_file)
    return decrypt_multiple_keys(encrypted_keys, passphrase)


# CLI interface for encrypting keys
# if __name__ == "__main__":
#     import argparse
    
#     parser = argparse.ArgumentParser(description="Encrypt/Decrypt API keys")
#     subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
#     # Encrypt command
#     encrypt_parser = subparsers.add_parser("encrypt", help="Encrypt API keys")
#     encrypt_parser.add_argument(
#         "--keys", "-k",
#         nargs="+",
#         help="API keys to encrypt (space-separated)"
#     )
#     encrypt_parser.add_argument(
#         "--passphrase", "-p",
#         required=True,
#         help="Passphrase for encryption"
#     )
#     encrypt_parser.add_argument(
#         "--output", "-o",
#         default="encrypted_keys.json",
#         help="Output file path (default: encrypted_keys.json)"
#     )
    
#     # Decrypt command (for testing)
#     decrypt_parser = subparsers.add_parser("decrypt", help="Decrypt and verify API keys")
#     decrypt_parser.add_argument(
#         "--input", "-i",
#         default="encrypted_keys.json",
#         help="Input file with encrypted keys (default: encrypted_keys.json)"
#     )
#     decrypt_parser.add_argument(
#         "--passphrase", "-p",
#         required=True,
#         help="Passphrase for decryption"
#     )
    
#     # Interactive encrypt command
#     interactive_parser = subparsers.add_parser("interactive", help="Interactively encrypt keys")
#     interactive_parser.add_argument(
#         "--output", "-o",
#         default="encrypted_keys.json",
#         help="Output file path (default: encrypted_keys.json)"
#     )
    
#     args = parser.parse_args()
    
#     if args.command == "encrypt":
#         if not args.keys:
#             print("❌ No keys provided. Use --keys flag to specify API keys.")
#             exit(1)
        
#         encrypted = encrypt_multiple_keys(args.keys, args.passphrase)
#         save_encrypted_keys(encrypted, args.output)
        
#         print(f"\n📋 Encrypted {len(encrypted)} key(s):")
#         for i, enc_key in enumerate(encrypted, 1):
#             print(f"   Key {i}: {enc_key[:50]}...")
            
#     elif args.command == "decrypt":
#         try:
#             decrypted = get_decrypted_api_keys(args.input, args.passphrase)
#             print(f"\n✅ Successfully decrypted {len(decrypted)} key(s):")
#             for i, key in enumerate(decrypted, 1):
#                 # Show only first and last 4 characters for security
#                 masked = key[:4] + "*" * (len(key) - 8) + key[-4:] if len(key) > 8 else "****"
#                 print(f"   Key {i}: {masked}")
#         except Exception as e:
#             print(f"❌ Decryption failed: {e}")
            
#     elif args.command == "interactive":
#         print("\n🔐 Interactive API Key Encryption")
#         print("=" * 40)
        
#         passphrase = input("Enter passphrase: ").strip()
#         if not passphrase:
#             print("❌ Passphrase cannot be empty")
#             exit(1)
            
#         confirm_passphrase = input("Confirm passphrase: ").strip()
#         if passphrase != confirm_passphrase:
#             print("❌ Passphrases do not match")
#             exit(1)
        
#         keys = []
#         print("\nEnter API keys (press Enter with empty input to finish):")
#         while True:
#             key = input(f"API Key {len(keys) + 1}: ").strip()
#             if not key:
#                 break
#             keys.append(key)
        
#         if not keys:
#             print("❌ No keys entered")
#             exit(1)
            
#         encrypted = encrypt_multiple_keys(keys, passphrase)
#         save_encrypted_keys(encrypted, args.output)
        
#         print(f"\n✅ Encrypted {len(encrypted)} key(s) and saved to {args.output}")
#         print("\n📋 Instructions for the other person:")
#         print("   1. Copy the encrypted_keys.json file to their machine")
#         print("   2. Set environment variable: ENCRYPTION_PASSPHRASE=<your-passphrase>")
#         print("   3. Run the application normally")
        
#     else:
#         parser.print_help()

