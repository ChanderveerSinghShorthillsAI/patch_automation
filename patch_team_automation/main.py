from dotenv import load_dotenv
load_dotenv()

import asyncio
import os
from typing import List

from services import annotate_listings, run_scraper
from crypto_utils import decrypt_api_key


# Environment variable names for encrypted API keys
ENCRYPTED_API_KEY_VARS: List[str] = [
    "ENCRYPTED_API_KEY1",
    "ENCRYPTED_API_KEY2",
    "ENCRYPTED_API_KEY3",
    "ENCRYPTED_API_KEY4",
    "ENCRYPTED_API_KEY5",
]


def load_api_keys() -> List[str]:
    """
    Load and decrypt API keys from environment variables.
    
    Reads encrypted keys from ENCRYPTED_API_KEY1-5 env vars,
    decrypts them using the ENCRYPTION_PASSPHRASE env var,
    and returns the plain text API keys.
    
    Returns:
        List[str]: List of decrypted API keys
    """
    passphrase = os.getenv("ENCRYPTION_PASSPHRASE")
    
    if not passphrase:
        raise ValueError(
            "ENCRYPTION_PASSPHRASE environment variable is not set. "
            "Please set it in your .env file."
        )
    
    decrypted_keys = []
    
    for env_name in ENCRYPTED_API_KEY_VARS:
        encrypted_key = os.getenv(env_name)
        if encrypted_key:
            try:
                decrypted_key = decrypt_api_key(encrypted_key.strip(), passphrase)
                decrypted_keys.append(decrypted_key)
                print(f"🔐 Decrypted {env_name} successfully")
            except Exception as e:
                print(f"⚠️ Failed to decrypt {env_name}: {e}")
    
    if not decrypted_keys:
        raise ValueError(
            "No API keys found or decryption failed. "
            "Make sure ENCRYPTED_API_KEY1-5 are set in your .env file."
        )
    
    print(f"✅ Loaded {len(decrypted_keys)} API key(s)")
    return decrypted_keys


async def main():
    # Step 1: Scrape images and categories
    print("=" * 60)
    print("STEP 1: Scraping images and categories from listings...")
    print("=" * 60)
    scrape_output = run_scraper("listings.xlsx")
    
    # Step 2: Load the output Excel file with categories
    print("\n" + "=" * 60)
    print("STEP 2: Loading scraped data and processing images...")
    print("=" * 60)
    
    # Load API keys (encrypted or from environment)
    raw_keys = load_api_keys()

    unique_keys: List[str] = []
    for key in raw_keys:
        if key and key not in unique_keys:
            unique_keys.append(key)

    if unique_keys:
        os.environ["GOOGLE_API_KEY"] = unique_keys[0]
    else:
        raise ValueError(
            "No API keys available after decryption."
        )

    worker_count = 5

    if worker_count <= 0:
        raise ValueError("WORKER_COUNT must be greater than zero.")

    if len(unique_keys) < worker_count:
        raise ValueError(
            f"Requested {worker_count} workers but only {len(unique_keys)} unique API keys are available."
        )

    results = await annotate_listings(
        input_excel=scrape_output,
        output_excel="final_output_with_classifications.xlsx",
        images_dir="downloaded_images",
        worker_count=worker_count,
        api_keys=unique_keys,
    )

    # Step 6: Save final results
    print("\n" + "=" * 60)
    print("STEP 3: Saving final results...")
    print("=" * 60)
    print(f"✅ Final results saved to: {results['output_file']}")
    print(f"📊 Listings processed: {results['processed_count']}")
    if results["missing_images"]:
        print(f"⚠️ Listings without images: {len(results['missing_images'])}")
    if results["errors"]:
        print(f"❌ Listings with errors: {len(results['errors'])}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())