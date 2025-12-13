import asyncio
import os
import time
from typing import Callable, Dict, List, Optional

import pandas as pd
from google.genai import types

from Scrapper import Scrapper
from image_agent.agent import APP_NAME, classify_dually_with_hybrid, classify_images, session_service
from find_dually import detect_dually_batch, CV_HIGH_CONFIDENCE_THRESHOLD

# Free-tier limits per project per minute for gemini-2.5-flash
MAX_REQUESTS_PER_MINUTE = 10
MIN_INTERVAL_SECONDS = 60.0 / MAX_REQUESTS_PER_MINUTE  # 6 seconds per request minimum
MAX_RETRIES = 5
RETRY_BACKOFF_BASE = 2.0  # exponential backoff multiplier

# Gemini 2.5 Flash Pricing (Paid Tier, per 1M tokens in USD)
INPUT_PRICE_PER_MILLION = 0.30  # $0.30 per 1M input tokens (text/image/video)
OUTPUT_PRICE_PER_MILLION = 2.50  # $2.50 per 1M output tokens (including thinking tokens)


def run_scraper(excel_file: str = "listings.xlsx", progress_callback: Optional[Callable] = None) -> str:
    """
    Execute the Selenium-based scraper and persist the intermediate Excel file.
    
    Args:
        excel_file: Path to input Excel file with listing IDs
        progress_callback: Optional callback function to report progress for each listing
                          Signature: callback(listing_id, status, categories, images, ad_status)

    Returns the path to the generated spreadsheet.
    """
    print(f"\n{'='*60}\n🚀 STARTING SCRAPING PROCESS\n{'='*60}")
    scrape_start_time = time.time()
    
    Scrapper(excel_file, progress_callback=progress_callback)
    
    total_scrape_time = time.time() - scrape_start_time
    print(f"\n{'='*60}\n✅ SCRAPING COMPLETED\n⏱️  Total scraping time: {total_scrape_time:.2f} seconds ({total_scrape_time/60:.2f} minutes)\n{'='*60}\n")
    
    return "output_with_categories.xlsx"


async def annotate_listings(
    input_excel: str = "output_with_categories.xlsx",
    output_excel: str = "final_output_with_classifications.xlsx",
    images_dir: str = "downloaded_images",
    delay_between_requests: float = 10.0,
    worker_count: int = 5,
    api_keys: Optional[List[str]] = None,
) -> Dict[str, object]:
    """
    Drive the image classification workflow and persist an annotated Excel file.

    Returns basic stats capturing the outcome of the run.
    """
    if worker_count <= 0:
        raise ValueError("worker_count must be greater than 0.")

    if api_keys is None:
        env_keys = os.getenv("WORKER_API_KEYS", "")
        if env_keys:
            api_keys = [key.strip() for key in env_keys.split(",") if key.strip()]

    candidate_keys = [key for key in (api_keys or []) if key]
    if len(candidate_keys) < worker_count:
        raise ValueError(
            f"Provide at least {worker_count} API keys so each worker has a dedicated key."
        )

    workers_api_keys = candidate_keys[:worker_count]

    df = pd.read_excel(input_excel)

    if "Agent_Classification" not in df.columns:
        df["Agent_Classification"] = ""
    if "Status" not in df.columns:
        df["Status"] = ""
    # Token usage and cost columns
    if "Input_Tokens" not in df.columns:
        df["Input_Tokens"] = 0
    if "Output_Tokens" not in df.columns:
        df["Output_Tokens"] = 0
    if "Total_Tokens" not in df.columns:
        df["Total_Tokens"] = 0
    if "Cost_USD" not in df.columns:
        df["Cost_USD"] = 0.0

    processed_total = 0
    missing_images: List[str] = []
    errors: List[Dict[str, str]] = []
    df_lock = asyncio.Lock()
    stats_lock = asyncio.Lock()

    # Per-key rate limiter: tracks last request time per API key
    key_last_request: Dict[str, float] = {}
    key_locks: Dict[str, asyncio.Lock] = {key: asyncio.Lock() for key in workers_api_keys}
    session_lock = asyncio.Lock()

    worker_indices: List[List[int]] = [
        list(range(worker_id, len(df), worker_count)) for worker_id in range(worker_count)
    ]

    async def rate_limited_call(api_key: str, coro_factory, job_id: int, listing_id: str):
        """Execute coro with per-key rate limiting and exponential backoff retry.
        
        coro_factory should be a callable (lambda) that returns a fresh coroutine each time.
        """
        key_lock = key_locks[api_key]

        for attempt in range(MAX_RETRIES):
            async with key_lock:
                # Enforce minimum interval since last request for this key
                now = time.time()
                last = key_last_request.get(api_key, 0.0)
                wait_time = max(0.0, MIN_INTERVAL_SECONDS - (now - last))
                if wait_time > 0:
                    print(f"[Worker {job_id}] {api_key[:8]}... waiting {wait_time:.2f}s for rate limit")
                    await asyncio.sleep(wait_time)

                # Set API key before request
                async with session_lock:
                    os.environ["GOOGLE_API_KEY"] = api_key

                request_time = time.time()
                key_last_request[api_key] = request_time
                delta = request_time - last if last else 0
                print(
                    f"[Worker {job_id}] {api_key[:8]}... requesting listing {listing_id} "
                    f"at {request_time:.2f}s (Δ {delta:.2f}s) attempt {attempt + 1}"
                )

            try:
                # Create a fresh coroutine for each attempt
                result = await coro_factory()
                return result
            except Exception as exc:
                exc_str = str(exc)
                if "429" in exc_str or "RESOURCE_EXHAUSTED" in exc_str:
                    # Parse retry delay from error if available
                    retry_delay = (RETRY_BACKOFF_BASE ** attempt) * MIN_INTERVAL_SECONDS
                    if "retryDelay" in exc_str:
                        try:
                            import re
                            match = re.search(r"retryDelay.*?(\d+)", exc_str)
                            if match:
                                retry_delay = max(retry_delay, float(match.group(1)))
                        except Exception:
                            pass
                    print(
                        f"[Worker {job_id}] {api_key[:8]}... rate limited on listing {listing_id}, "
                        f"retrying in {retry_delay:.1f}s (attempt {attempt + 1}/{MAX_RETRIES})"
                    )
                    await asyncio.sleep(retry_delay)
                else:
                    raise
        # If all retries exhausted, raise the last exception
        raise Exception(f"Rate limit retries exhausted for listing {listing_id}")

    async def worker(
        *,
        job_id: int,
        indices: List[int],
        api_key: str,
    ) -> None:
        nonlocal processed_total, missing_images, errors

        local_processed = 0
        local_missing: List[str] = []
        local_errors: List[Dict[str, str]] = []
        user_id = f"worker_user_{job_id}"

        for idx in indices:
            listing_id = str(df.at[idx, "Listing_id"]).strip()
            if not listing_id:
                continue

            print(f"[Worker {job_id}] processing listing {listing_id}")

            listing_folder = os.path.join(images_dir, listing_id)

            if not os.path.exists(listing_folder):
                local_missing.append(listing_id)
                continue

            image_files = sorted(
                f
                for f in os.listdir(listing_folder)
                if f.lower().endswith((".jpg", ".jpeg", ".png"))
            )

            if not image_files:
                local_missing.append(listing_id)
                continue

            image_paths = [os.path.join(listing_folder, name) for name in image_files]
            image_parts = []
            for image_path in image_paths:
                with open(image_path, "rb") as f:
                    image_bytes = f.read()
                image_parts.append(
                    types.Part(
                        inline_data=types.Blob(
                            mime_type="image/jpeg",
                            data=image_bytes,
                        )
                    )
                )

            try:
                # Initial delay between listings
                if delay_between_requests:
                    await asyncio.sleep(delay_between_requests)

                session_id = f"{user_id}_{listing_id}"

                existing_session = await session_service.get_session(
                    app_name=APP_NAME, user_id=user_id, session_id=session_id
                )
                if existing_session is not None:
                    await session_service.delete_session(
                        app_name=APP_NAME, user_id=user_id, session_id=session_id
                    )
                await session_service.create_session(
                    app_name=APP_NAME, user_id=user_id, session_id=session_id
                )

                # Rate-limited classification call
                classify_result = await rate_limited_call(
                    api_key,
                    lambda: classify_images(
                        image_parts=image_parts,
                        user_id=user_id,
                        session_id=session_id,
                        listing_id=listing_id,
                    ),
                    job_id,
                    listing_id,
                )
                
                # Extract classification and token usage
                classification = classify_result.get("classification", "")
                total_input_tokens = classify_result.get("input_tokens", 0)
                total_output_tokens = classify_result.get("output_tokens", 0)

                # ============================================================
                # CV-FIRST DUALLY DETECTION (Solution 2)
                # Use OpenCV for dually detection, only call LLM if uncertain
                # ============================================================
                is_dually_detected = False
                dually_detection_method = "none"
                
                # Step 1: Run CV detection on all images
                cv_is_dually, cv_confidence = detect_dually_batch(image_paths, debug=False)
                print(f"[Worker {job_id}] CV Dually Detection for {listing_id}: "
                      f"is_dually={cv_is_dually}, confidence={cv_confidence:.2f}")
                
                if cv_is_dually and cv_confidence >= CV_HIGH_CONFIDENCE_THRESHOLD:
                    # HIGH CONFIDENCE CV DETECTION - Trust CV, skip LLM
                    is_dually_detected = True
                    dually_detection_method = "cv_high_conf"
                    print(f"[Worker {job_id}] ✅ Dually detected via CV (high confidence: {cv_confidence:.2f}) - Skipping LLM")
                
                elif not cv_is_dually and cv_confidence >= CV_HIGH_CONFIDENCE_THRESHOLD:
                    # HIGH CONFIDENCE NO DUALLY - Trust CV, skip LLM
                    is_dually_detected = False
                    dually_detection_method = "cv_high_conf_negative"
                    print(f"[Worker {job_id}] ✅ No dually detected via CV (high confidence: {cv_confidence:.2f}) - Skipping LLM")
                
                else:
                    # LOW CONFIDENCE - Fall back to LLM verification
                    dually_detection_method = "llm_fallback"
                    print(f"[Worker {job_id}] ⚠️ CV confidence low ({cv_confidence:.2f}) - Using LLM fallback")
                    
                    for image_path in image_paths:
                        current_image_path = image_path
                        dually_result = await rate_limited_call(
                            api_key,
                            lambda img=current_image_path: classify_dually_with_hybrid(
                                image_path=img,
                                main_classification=classification,
                                user_id=user_id,
                                session_id=f"{session_id}_dually",
                            ),
                            job_id,
                            f"{listing_id}_dually",
                        )
                        
                        # Accumulate token usage from dually checks
                        dually_classification = dually_result.get("classification", "")
                        total_input_tokens += dually_result.get("input_tokens", 0)
                        total_output_tokens += dually_result.get("output_tokens", 0)

                        if "Dually" in dually_classification:
                            is_dually_detected = True
                            break

                # Add Dually to classification if detected
                if is_dually_detected and "Dually" not in classification:
                    classification = f"{classification}, Dually".strip(", ")
                    print(f"[Worker {job_id}] Added 'Dually' to classification via {dually_detection_method}")
                
                # Calculate total tokens and cost
                total_tokens = total_input_tokens + total_output_tokens
                cost_usd = (
                    (total_input_tokens / 1_000_000) * INPUT_PRICE_PER_MILLION +
                    (total_output_tokens / 1_000_000) * OUTPUT_PRICE_PER_MILLION
                )
                print("cost for every annotation: ", cost_usd)

                async with df_lock:
                    df.at[idx, "Agent_Classification"] = classification
                    df.at[idx, "Input_Tokens"] = total_input_tokens
                    df.at[idx, "Output_Tokens"] = total_output_tokens
                    df.at[idx, "Total_Tokens"] = total_tokens
                    df.at[idx, "Cost_USD"] = round(cost_usd, 6)

                    current_status = df.at[idx, "Status"] if "Status" in df.columns else ""
                    if current_status != "Inactive Ad":
                        scraped_categories = []
                        for col in [
                            "Primary Category",
                            "Add'l Category 1",
                            "Add'l Category 2",
                        ]:
                            val = (
                                str(df.at[idx, col]).strip() if col in df.columns else ""
                            )
                            if val and val.lower() != "nan":
                                scraped_categories.append(val)

                        agent_categories = [
                            part.strip()
                            for part in str(classification).split(",")
                            if part.strip()
                        ]

                        scraped_norm = {c.lower() for c in scraped_categories}
                        agent_norm = {c.lower() for c in agent_categories}

                        if scraped_norm == agent_norm:
                            df.at[idx, "Status"] = "No Change"
                        elif classification == "":
                            df.at[idx, "Status"] = "No Images Present"
                        else:
                            df.at[idx, "Status"] = "Update Required"

                await session_service.delete_session(
                    app_name=APP_NAME, user_id=user_id, session_id=session_id
                )
                await session_service.delete_session(
                    app_name=APP_NAME,
                    user_id=user_id,
                    session_id=f"{session_id}_dually",
                )

                local_processed += 1

            except Exception as exc:
                async with df_lock:
                    df.at[idx, "Agent_Classification"] = "ERROR"
                local_errors.append({"listing_id": listing_id, "error": str(exc)})

        async with stats_lock:
            processed_total += local_processed
            missing_images.extend(local_missing)
            errors.extend(local_errors)

    worker_tasks = []
    for worker_id, indices in enumerate(worker_indices):
        if not indices:
            continue
        task_api_key = workers_api_keys[worker_id]
        worker_tasks.append(
            asyncio.create_task(
                worker(
                    job_id=worker_id,
                    indices=indices,
                    api_key=task_api_key,
                )
            )
        )

    if worker_tasks:
        await asyncio.gather(*worker_tasks)

    df.to_excel(output_excel, index=False)

    return {
        "output_file": output_excel,
        "processed_count": processed_total,
        "missing_images": missing_images,
        "errors": errors,
    }


async def annotate_listings_with_progress(
    input_excel: str = "output_with_categories.xlsx",
    output_excel: str = "final_output_with_classifications.xlsx",
    images_dir: str = "downloaded_images",
    delay_between_requests: float = 10.0,
    worker_count: int = 5,
    api_keys: Optional[List[str]] = None,
    progress_callback: Optional[Callable[[str, str, str, int], None]] = None,
) -> Dict[str, object]:
    """
    Drive the image classification workflow with progress updates.
    
    progress_callback(listing_id, status, annotation, confidence_score) is called when:
    - A listing starts processing: status="processing", annotation="", confidence=0
    - A listing completes: status="completed", annotation=<result>, confidence=<score>
    - A listing has an error: status="error", annotation=<error message>, confidence=0
    """
    if worker_count <= 0:
        raise ValueError("worker_count must be greater than 0.")

    if api_keys is None:
        env_keys = os.getenv("WORKER_API_KEYS", "")
        if env_keys:
            api_keys = [key.strip() for key in env_keys.split(",") if key.strip()]

    candidate_keys = [key for key in (api_keys or []) if key]
    if len(candidate_keys) < worker_count:
        raise ValueError(
            f"Provide at least {worker_count} API keys so each worker has a dedicated key."
        )

    workers_api_keys = candidate_keys[:worker_count]

    # Start timing for total annotation process
    print(f"\n{'='*60}\n🚀 STARTING ANNOTATION PROCESS\n{'='*60}")
    annotation_start_time = time.time()

    df = pd.read_excel(input_excel)

    if "Agent_Classification" not in df.columns:
        df["Agent_Classification"] = ""
    if "Agent_Classification_1" not in df.columns:
        df["Agent_Classification_1"] = ""
    if "Agent_Classification_2" not in df.columns:
        df["Agent_Classification_2"] = ""
    if "Confidence_Score" not in df.columns:
        df["Confidence_Score"] = 0
    if "Cost_Cents" not in df.columns:
        df["Cost_Cents"] = 0.0
    if "Status" not in df.columns:
        df["Status"] = ""

    processed_total = 0
    missing_images: List[str] = []
    errors: List[Dict[str, str]] = []
    df_lock = asyncio.Lock()
    stats_lock = asyncio.Lock()

    key_last_request: Dict[str, float] = {}
    key_locks: Dict[str, asyncio.Lock] = {key: asyncio.Lock() for key in workers_api_keys}
    session_lock = asyncio.Lock()

    worker_indices: List[List[int]] = [
        list(range(worker_id, len(df), worker_count)) for worker_id in range(worker_count)
    ]

    async def rate_limited_call(api_key: str, coro_factory, job_id: int, listing_id: str):
        key_lock = key_locks[api_key]

        for attempt in range(MAX_RETRIES):
            async with key_lock:
                now = time.time()
                last = key_last_request.get(api_key, 0.0)
                wait_time = max(0.0, MIN_INTERVAL_SECONDS - (now - last))
                if wait_time > 0:
                    print(f"[Worker {job_id}] {api_key[:8]}... waiting {wait_time:.2f}s for rate limit")
                    await asyncio.sleep(wait_time)

                async with session_lock:
                    os.environ["GOOGLE_API_KEY"] = api_key

                request_time = time.time()
                key_last_request[api_key] = request_time
                delta = request_time - last if last else 0
                print(
                    f"[Worker {job_id}] {api_key[:8]}... requesting listing {listing_id} "
                    f"at {request_time:.2f}s (Δ {delta:.2f}s) attempt {attempt + 1}"
                )

            try:
                result = await coro_factory()
                return result
            except Exception as exc:
                exc_str = str(exc)
                if "429" in exc_str or "RESOURCE_EXHAUSTED" in exc_str:
                    retry_delay = (RETRY_BACKOFF_BASE ** attempt) * MIN_INTERVAL_SECONDS
                    if "retryDelay" in exc_str:
                        try:
                            import re
                            match = re.search(r"retryDelay.*?(\d+)", exc_str)
                            if match:
                                retry_delay = max(retry_delay, float(match.group(1)))
                        except Exception:
                            pass
                    print(
                        f"[Worker {job_id}] {api_key[:8]}... rate limited on listing {listing_id}, "
                        f"retrying in {retry_delay:.1f}s (attempt {attempt + 1}/{MAX_RETRIES})"
                    )
                    await asyncio.sleep(retry_delay)
                else:
                    raise
        raise Exception(f"Rate limit retries exhausted for listing {listing_id}")

    async def worker(
        *,
        job_id: int,
        indices: List[int],
        api_key: str,
    ) -> None:
        nonlocal processed_total, missing_images, errors

        local_processed = 0
        local_missing: List[str] = []
        local_errors: List[Dict[str, str]] = []
        user_id = f"worker_user_{job_id}"

        for idx in indices:
            listing_id = str(df.at[idx, "Listing_id"]).strip()
            if not listing_id:
                continue

            # Start timing for this listing
            listing_start_time = time.time()
            print(f"[Worker {job_id}] processing listing {listing_id}")
            
            # Notify: processing started
            if progress_callback:
                progress_callback(listing_id, "processing", "", 0)

            listing_folder = os.path.join(images_dir, listing_id)

            if not os.path.exists(listing_folder):
                local_missing.append(listing_id)
                if progress_callback:
                    progress_callback(listing_id, "skipped", "No images folder", 0)
                continue

            image_files = sorted(
                f
                for f in os.listdir(listing_folder)
                if f.lower().endswith((".jpg", ".jpeg", ".png"))
            )

            if not image_files:
                local_missing.append(listing_id)
                if progress_callback:
                    progress_callback(listing_id, "skipped", "No images found", 0)
                continue

            image_paths = [os.path.join(listing_folder, name) for name in image_files]
            image_parts = []
            for image_path in image_paths:
                with open(image_path, "rb") as f:
                    image_bytes = f.read()
                image_parts.append(
                    types.Part(
                        inline_data=types.Blob(
                            mime_type="image/jpeg",
                            data=image_bytes,
                        )
                    )
                )

            try:
                if delay_between_requests:
                    await asyncio.sleep(delay_between_requests)

                session_id = f"{user_id}_{listing_id}"

                existing_session = await session_service.get_session(
                    app_name=APP_NAME, user_id=user_id, session_id=session_id
                )
                if existing_session is not None:
                    await session_service.delete_session(
                        app_name=APP_NAME, user_id=user_id, session_id=session_id
                    )
                await session_service.create_session(
                    app_name=APP_NAME, user_id=user_id, session_id=session_id
                )

                # Time classification call
                classify_start = time.time()
                classify_result = await rate_limited_call(
                    api_key,
                    lambda: classify_images(
                        image_parts=image_parts,
                        user_id=user_id,
                        session_id=session_id,
                        listing_id=listing_id,
                    ),
                    job_id,
                    listing_id,
                )
                
                classification = classify_result.get("classification", "")
                confidence_score = classify_result.get("confidence_score", 0)
                classify_time = time.time() - classify_start
                print(f"⏱️  [Worker {job_id}] Classification for {listing_id} took {classify_time:.2f} seconds")
                
                # Track total tokens for cost calculation
                total_input_tokens = classify_result.get("input_tokens", 0)
                total_output_tokens = classify_result.get("output_tokens", 0)

                # ============================================================
                # CV-FIRST DUALLY DETECTION (Solution 2)
                # Use OpenCV for dually detection, only call LLM if uncertain
                # ============================================================
                dually_start = time.time()
                is_dually_detected = False
                dually_detection_method = "none"
                llm_calls_saved = 0
                
                # Step 1: Run CV detection on all images (fast, free)
                cv_is_dually, cv_confidence = detect_dually_batch(image_paths, debug=False)
                print(f"[Worker {job_id}] 🔍 CV Dually Detection for {listing_id}: "
                      f"is_dually={cv_is_dually}, confidence={cv_confidence:.2f}")
                
                if cv_is_dually and cv_confidence >= CV_HIGH_CONFIDENCE_THRESHOLD:
                    # HIGH CONFIDENCE CV DETECTION - Trust CV, skip LLM entirely
                    is_dually_detected = True
                    dually_detection_method = "cv_high_conf"
                    llm_calls_saved = len(image_paths)
                    print(f"[Worker {job_id}] ✅ Dually detected via CV (conf: {cv_confidence:.2f}) "
                          f"- Saved {llm_calls_saved} LLM call(s)!")
                
                elif not cv_is_dually and cv_confidence >= CV_HIGH_CONFIDENCE_THRESHOLD:
                    # HIGH CONFIDENCE NO DUALLY - Trust CV, skip LLM entirely
                    is_dually_detected = False
                    dually_detection_method = "cv_high_conf_negative"
                    llm_calls_saved = len(image_paths)
                    print(f"[Worker {job_id}] ✅ No dually via CV (conf: {cv_confidence:.2f}) "
                          f"- Saved {llm_calls_saved} LLM call(s)!")
                
                else:
                    # LOW CONFIDENCE - Fall back to LLM verification
                    dually_detection_method = "llm_fallback"
                    print(f"[Worker {job_id}] ⚠️ CV confidence low ({cv_confidence:.2f}) - Using LLM fallback")
                    
                    for image_path in image_paths:
                        current_image_path = image_path
                        dually_result = await rate_limited_call(
                            api_key,
                            lambda img=current_image_path: classify_dually_with_hybrid(
                                image_path=img,
                                main_classification=classification,
                                user_id=user_id,
                                session_id=f"{session_id}_dually",
                            ),
                            job_id,
                            f"{listing_id}_dually",
                        )
                        
                        dually_classification = dually_result.get("classification", "")
                        
                        # Accumulate token usage from dually checks
                        total_input_tokens += dually_result.get("input_tokens", 0)
                        total_output_tokens += dually_result.get("output_tokens", 0)

                        if "Dually" in dually_classification:
                            is_dually_detected = True
                            break

                # Add Dually to classification if detected
                if is_dually_detected and "Dually" not in classification:
                    classification = f"{classification}, Dually".strip(", ")
                
                dually_time = time.time() - dually_start
                print(f"⏱️  [Worker {job_id}] Dually detection for {listing_id} took {dually_time:.2f}s "
                      f"(method: {dually_detection_method})")
                
                # Calculate cost in cents
                cost_usd = (
                    (total_input_tokens / 1_000_000) * INPUT_PRICE_PER_MILLION +
                    (total_output_tokens / 1_000_000) * OUTPUT_PRICE_PER_MILLION
                )
                cost_cents = cost_usd * 100  # Convert to cents
                
                print(f"[Worker {job_id}] Listing {listing_id}: {classification} (Confidence: {confidence_score}%, Cost: {cost_cents:.4f} cents)")

                async with df_lock:
                    # Split classification into separate columns for Excel output
                    agent_categories = [
                        part.strip()
                        for part in str(classification).split(",")
                        if part.strip()
                    ]
                    
                    # First category goes to Agent_Classification
                    df.at[idx, "Agent_Classification"] = agent_categories[0] if len(agent_categories) > 0 else ""
                    # Second category goes to Agent_Classification_1
                    df.at[idx, "Agent_Classification_1"] = agent_categories[1] if len(agent_categories) > 1 else ""
                    # Third category goes to Agent_Classification_2
                    df.at[idx, "Agent_Classification_2"] = agent_categories[2] if len(agent_categories) > 2 else ""
                    
                    df.at[idx, "Confidence_Score"] = confidence_score
                    df.at[idx, "Cost_Cents"] = round(cost_cents, 4)

                    current_status = df.at[idx, "Status"] if "Status" in df.columns else ""
                    if current_status != "Inactive Ad":
                        scraped_categories = []
                        for col in [
                            "Primary Category",
                            "Add'l Category 1",
                            "Add'l Category 2",
                        ]:
                            val = (
                                str(df.at[idx, col]).strip() if col in df.columns else ""
                            )
                            if val and val.lower() != "nan":
                                scraped_categories.append(val)

                        # agent_categories already defined above from splitting classification
                        scraped_norm = {c.lower() for c in scraped_categories}
                        agent_norm = {c.lower() for c in agent_categories}

                        if scraped_norm == agent_norm:
                            df.at[idx, "Status"] = "No Change"
                        elif classification == "":
                            df.at[idx, "Status"] = "No Images Present"
                        else:
                            df.at[idx, "Status"] = "Update Required"

                await session_service.delete_session(
                    app_name=APP_NAME, user_id=user_id, session_id=session_id
                )
                await session_service.delete_session(
                    app_name=APP_NAME,
                    user_id=user_id,
                    session_id=f"{session_id}_dually",
                )

                local_processed += 1
                
                # Log total time for this listing
                listing_time = time.time() - listing_start_time
                print(f"✅ [Worker {job_id}] Total time for listing {listing_id}: {listing_time:.2f} seconds")
                
                # Notify: completed with classification and confidence
                # Keep comma-separated format for frontend display
                if progress_callback:
                    progress_callback(listing_id, "completed", classification, confidence_score)

            except Exception as exc:
                async with df_lock:
                    df.at[idx, "Agent_Classification"] = "ERROR"
                    df.at[idx, "Agent_Classification_1"] = ""
                    df.at[idx, "Agent_Classification_2"] = ""
                    df.at[idx, "Confidence_Score"] = 0
                    df.at[idx, "Cost_Cents"] = 0.0
                local_errors.append({"listing_id": listing_id, "error": str(exc)})
                
                # Notify: error
                if progress_callback:
                    progress_callback(listing_id, "error", str(exc)[:100], 0)

        async with stats_lock:
            processed_total += local_processed
            missing_images.extend(local_missing)
            errors.extend(local_errors)

    worker_tasks = []
    for worker_id, indices in enumerate(worker_indices):
        if not indices:
            continue
        task_api_key = workers_api_keys[worker_id]
        worker_tasks.append(
            asyncio.create_task(
                worker(
                    job_id=worker_id,
                    indices=indices,
                    api_key=task_api_key,
                )
            )
        )

    if worker_tasks:
        await asyncio.gather(*worker_tasks)

    # Log total annotation time
    total_annotation_time = time.time() - annotation_start_time
    print(f"\n{'='*60}\n✅ ANNOTATION COMPLETED\n⏱️  Total annotation time: {total_annotation_time:.2f} seconds ({total_annotation_time/60:.2f} minutes)\n{'='*60}\n")

    df.to_excel(output_excel, index=False)

    return {
        "output_file": output_excel,
        "processed_count": processed_total,
        "missing_images": missing_images,
        "errors": errors,
    }

