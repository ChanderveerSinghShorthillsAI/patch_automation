import asyncio
import json
import os
import queue
from typing import Dict, List, Optional
from dotenv import load_dotenv
load_dotenv()

import pandas as pd
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from services import annotate_listings_with_progress, run_scraper
from crypto_utils import decrypt_api_key


app = FastAPI(title="AWACS Automation API", version="1.0.0")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for serving images
IMAGES_DIR = "downloaded_images"
# Ensure the directory exists before mounting
os.makedirs(IMAGES_DIR, exist_ok=True)
app.mount("/images", StaticFiles(directory=IMAGES_DIR), name="images")

# Global progress tracking for annotations
annotation_progress: Dict[str, dict] = {}
progress_listeners: List[queue.Queue] = []

# Global progress tracking for scraping
scraping_progress: Dict[str, dict] = {}
scraping_listeners: List[queue.Queue] = []

def broadcast_progress(listing_id: str, status: str, annotation: str = "", confidence_score: int = 0):
    """Broadcast annotation progress to all listeners."""
    annotation_progress[listing_id] = {
        "status": status,
        "annotation": annotation,
        "confidence_score": confidence_score
    }
    message = json.dumps({
        "listing_id": listing_id,
        "status": status,
        "annotation": annotation,
        "confidence_score": confidence_score
    })
    for q in progress_listeners:
        try:
            q.put_nowait(message)
        except:
            pass

def broadcast_scraping_progress(listing_id: str, status: str, categories: List[str] = None, images: List[str] = None, ad_status: str = ""):
    """Broadcast scraping progress to all listeners."""
    scraping_progress[listing_id] = {
        "status": status,
        "categories": categories or [],
        "images": images or [],
        "ad_status": ad_status
    }
    message = json.dumps({
        "type": "scraping",
        "listing_id": listing_id,
        "status": status,
        "categories": categories or [],
        "images": images or [],
        "ad_status": ad_status
    })
    for q in scraping_listeners:
        try:
            q.put_nowait(message)
        except:
            pass

# Environment variable names for encrypted API keys
ENCRYPTED_API_KEY_VARS: List[str] = [
    "ENCRYPTED_API_KEY1",
    "ENCRYPTED_API_KEY2",
    "ENCRYPTED_API_KEY3",
    "ENCRYPTED_API_KEY4",
    "ENCRYPTED_API_KEY5",
]


def _load_default_api_keys() -> List[str]:
    """
    Load and decrypt API keys from environment variables.
    
    Reads encrypted keys from ENCRYPTED_API_KEY1-5 env vars,
    decrypts them using the ENCRYPTION_PASSPHRASE env var,
    and returns the plain text API keys.
    """
    passphrase = os.getenv("ENCRYPTION_PASSPHRASE")
    
    if not passphrase:
        raise ValueError(
            "ENCRYPTION_PASSPHRASE environment variable is not set. "
            "Please set it in your .env file."
        )
    
    decrypted_keys: List[str] = []
    
    for env_name in ENCRYPTED_API_KEY_VARS:
        encrypted_key = os.getenv(env_name)
        if encrypted_key:
            try:
                decrypted_key = decrypt_api_key(encrypted_key.strip(), passphrase)
                if decrypted_key not in decrypted_keys:
                    decrypted_keys.append(decrypted_key)
                print(f"🔐 Decrypted {env_name} successfully")
            except Exception as e:
                print(f"⚠️ Failed to decrypt {env_name}: {e}")
    
    if decrypted_keys:
        print(f"✅ Loaded {len(decrypted_keys)} API key(s)")
    
    return decrypted_keys


class ScrapeRequest(BaseModel):
    input_excel: str = "listings.xlsx"


class ScrapeResponse(BaseModel):
    message: str
    output_file: str


class AnnotateRequest(BaseModel):
    input_excel: str = "output_with_categories.xlsx"
    output_excel: str = "final_output.xlsx"
    images_dir: str = "downloaded_images"
    delay_between_requests: float = 10.0
    api_keys: Optional[List[str]] = None


class AnnotationError(BaseModel):
    listing_id: str
    error: str


class AnnotateResponse(BaseModel):
    message: str
    output_file: str
    processed_count: int
    missing_images: List[str]
    errors: List[AnnotationError]


class QADecision(BaseModel):
    listing_id: str
    accepted: bool


class QAExportRequest(BaseModel):
    decisions: List[QADecision]


@app.post("/upload")
async def upload_excel(file: UploadFile = File(...)):
    """
    Upload an Excel file containing listing IDs.
    Saves the file as 'listings.xlsx' in the backend directory.
    Clears all previous session data (output files, progress, images).
    """
    global annotation_progress
    
    try:
        if not file.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Only Excel files (.xlsx, .xls) are allowed")
        
        # Clear previous session data
        print("[Upload] Clearing previous session data...")
        
        # 1. Delete old output files
        files_to_delete = [
            "output_with_categories.xlsx",
            "final_output.xlsx",
            "output_with_QA.xlsx"
        ]
        for old_file in files_to_delete:
            if os.path.exists(old_file):
                os.remove(old_file)
                print(f"[Upload] Deleted {old_file}")
        
        # 2. Clear in-memory annotation progress
        annotation_progress = {}
        print("[Upload] Cleared annotation progress")
        
        # 3. Clear downloaded images folder
        import shutil
        if os.path.exists(IMAGES_DIR):
            shutil.rmtree(IMAGES_DIR)
            os.makedirs(IMAGES_DIR, exist_ok=True)
            print(f"[Upload] Cleared {IMAGES_DIR} folder")
        
        # Save the new file
        file_path = "listings.xlsx"
        contents = await file.read()
        
        with open(file_path, "wb") as f:
            f.write(contents)
        
        print(f"[Upload] File '{file.filename}' uploaded successfully as 'listings.xlsx'")
        return {
            "message": "File uploaded successfully. Previous session data cleared.",
            "filename": file.filename,
            "saved_as": file_path,
            "cleared": True
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def get_listing_images(listing_id: str) -> List[str]:
    """Get list of image URLs for a listing."""
    listing_folder = os.path.join(IMAGES_DIR, listing_id)
    if not os.path.exists(listing_folder):
        return []
    
    images = []
    for f in sorted(os.listdir(listing_folder)):
        if f.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
            images.append(f"/images/{listing_id}/{f}")
    return images


@app.get("/listings/data")
async def get_listings_data():
    """
    Get listings data for the table view.
    Returns listing IDs with their scraped categories, images, and confidence scores.
    Sorted by confidence score in descending order.
    """
    try:
        # Prefer final_output.xlsx if available (has annotations), else use output_with_categories.xlsx
        if os.path.exists("final_output.xlsx"):
            df = pd.read_excel("final_output.xlsx")
        elif os.path.exists("output_with_categories.xlsx"):
            df = pd.read_excel("output_with_categories.xlsx")
        else:
            return {"listings": [], "message": "No scraped data available yet"}
        
        listings = []
        
        for idx, row in df.iterrows():
            listing_id = str(row.get("Listing_id", "")).strip()
            if not listing_id:
                continue
            
            # Get scraped categories
            categories = []
            for col in ["Primary Category", "Add'l Category 1", "Add'l Category 2"]:
                val = str(row.get(col, "")).strip()
                if val and val.lower() != "nan":
                    categories.append(val)
            
            scraped_output = ", ".join(categories) if categories else "No categories"
            
            # Get existing annotation if available (combine from split columns for frontend display)
            annotation_parts = []
            for col in ["Agent_Classification", "Agent_Classification_1", "Agent_Classification_2"]:
                val = str(row.get(col, "")).strip()
                if val and val.lower() != "nan":
                    annotation_parts.append(val)
            annotation = ", ".join(annotation_parts) if annotation_parts else ""
            
            # Get confidence score from dataframe
            confidence_from_df = row.get("Confidence_Score", 0)
            try:
                confidence_from_df = int(confidence_from_df) if pd.notna(confidence_from_df) else 0
            except (ValueError, TypeError):
                confidence_from_df = 0
            
            # Check progress tracking for live updates
            progress_info = annotation_progress.get(listing_id, {})
            status = progress_info.get("status", "pending")
            live_annotation = progress_info.get("annotation", annotation)
            live_confidence = progress_info.get("confidence_score", confidence_from_df)
            
            # Get images for this listing
            images = get_listing_images(listing_id)
            
            listings.append({
                "listing_id": listing_id,
                "scraped_categories": scraped_output,
                "annotation": live_annotation,
                "confidence_score": live_confidence,
                "status": status if status != "pending" else ("completed" if annotation else "pending"),
                "images": images
            })
        
        # Sort by confidence score ascending (lowest first for easier QA review)
        listings.sort(key=lambda x: x.get("confidence_score", 0), reverse=False)
        
        return {"listings": listings}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/listings/{listing_id}/images")
async def get_images_for_listing(listing_id: str):
    """Get all images for a specific listing."""
    images = get_listing_images(listing_id)
    return {"listing_id": listing_id, "images": images}


@app.get("/listings/progress")
async def stream_annotation_progress():
    """
    SSE endpoint to stream annotation progress updates.
    """
    async def event_generator():
        q = queue.Queue()
        progress_listeners.append(q)
        try:
            while True:
                try:
                    message = q.get(timeout=0.5)
                    yield f"data: {message}\n\n"
                except queue.Empty:
                    yield f": heartbeat\n\n"
                await asyncio.sleep(0.1)
        finally:
            progress_listeners.remove(q)
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@app.get("/scraping/progress")
async def stream_scraping_progress():
    """
    SSE endpoint to stream scraping progress updates in real-time.
    """
    async def event_generator():
        q = queue.Queue()
        scraping_listeners.append(q)
        try:
            while True:
                try:
                    message = q.get(timeout=0.5)
                    yield f"data: {message}\n\n"
                except queue.Empty:
                    yield f": heartbeat\n\n"
                await asyncio.sleep(0.1)
        finally:
            scraping_listeners.remove(q)
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@app.post("/qa/export")
async def export_qa_results(request: QAExportRequest):
    """
    Export QA results to output_with_QA.xlsx.
    Only accepted listings will have their Agent_Classification filled in.
    """
    try:
        if not os.path.exists("final_output.xlsx"):
            raise HTTPException(status_code=400, detail="final_output.xlsx not found. Run annotation first.")
        
        df = pd.read_excel("final_output.xlsx")
        
        # Create a mapping of listing_id to acceptance status
        decisions_map = {d.listing_id: d.accepted for d in request.decisions}
        
        # Add QA columns
        if "QA_Status" not in df.columns:
            df["QA_Status"] = ""
        if "QA_Classification" not in df.columns:
            df["QA_Classification"] = ""
        if "QA_Classification_1" not in df.columns:
            df["QA_Classification_1"] = ""
        if "QA_Classification_2" not in df.columns:
            df["QA_Classification_2"] = ""
        
        for idx, row in df.iterrows():
            listing_id = str(row.get("Listing_id", "")).strip()
            if listing_id in decisions_map:
                if decisions_map[listing_id]:
                    # Accepted - copy the annotations from split columns
                    df.at[idx, "QA_Status"] = "Accepted"
                    df.at[idx, "QA_Classification"] = row.get("Agent_Classification", "")
                    df.at[idx, "QA_Classification_1"] = row.get("Agent_Classification_1", "")
                    df.at[idx, "QA_Classification_2"] = row.get("Agent_Classification_2", "")
                else:
                    # Rejected - leave classification blank
                    df.at[idx, "QA_Status"] = "Rejected"
                    df.at[idx, "QA_Classification"] = ""
                    df.at[idx, "QA_Classification_1"] = ""
                    df.at[idx, "QA_Classification_2"] = ""
        
        output_file = "output_with_QA.xlsx"
        df.to_excel(output_file, index=False)
        
        print(f"[QA] Exported QA results to {output_file}")
        return {
            "message": "QA results exported successfully",
            "output_file": output_file,
            "accepted_count": sum(1 for d in request.decisions if d.accepted),
            "rejected_count": sum(1 for d in request.decisions if not d.accepted)
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/download/{filename}")
async def download_file(filename: str):
    """
    Download a generated Excel file.
    """
    allowed_files = [
        "listings.xlsx",
        "output_with_categories.xlsx", 
        "final_output.xlsx",
        "final_output_with_classifications.xlsx",
        "output_with_QA.xlsx"
    ]
    
    if filename not in allowed_files:
        raise HTTPException(status_code=400, detail="File not allowed for download")
    
    if not os.path.exists(filename):
        raise HTTPException(status_code=404, detail=f"File '{filename}' not found")
    
    return FileResponse(
        path=filename,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.get("/files/status")
async def check_files_status():
    """
    Check which output files are available for download.
    """
    files = {
        "listings.xlsx": os.path.exists("listings.xlsx"),
        "output_with_categories.xlsx": os.path.exists("output_with_categories.xlsx"),
        "final_output.xlsx": os.path.exists("final_output.xlsx"),
        "output_with_QA.xlsx": os.path.exists("output_with_QA.xlsx"),
    }
    return files


@app.post("/scrape", response_model=ScrapeResponse)
async def trigger_scrape(request: ScrapeRequest) -> ScrapeResponse:
    """
    Kick off the Selenium scraper and return the generated spreadsheet path.
    Streams progress updates in real-time via SSE endpoint /scraping/progress.
    """
    global scraping_progress
    
    try:
        print("[Scraper] Starting scraping process...")
        # Clear previous scraping progress
        scraping_progress = {}
        
        output_file = await run_in_threadpool(
            run_scraper, 
            request.input_excel,
            broadcast_scraping_progress
        )
        print(f"[Scraper] Scraping completed! Output saved to: {output_file}")
        return ScrapeResponse(
            message="Scraping completed successfully.", output_file=output_file
        )
    except Exception as exc:
        print(f"[Scraper] Error: {str(exc)}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/annotate", response_model=AnnotateResponse)
async def trigger_annotation(request: AnnotateRequest) -> AnnotateResponse:
    """
    Execute the image classification workflow and return summary details.
    """
    global annotation_progress
    
    try:
        print("[Annotator] Starting annotation process...")
        
        # Clear previous progress
        annotation_progress = {}
        
        candidate_keys = request.api_keys or _load_default_api_keys()
        unique_keys: List[str] = []
        for key in candidate_keys:
            if key and key not in unique_keys:
                unique_keys.append(key)

        if unique_keys:
            os.environ["GOOGLE_API_KEY"] = unique_keys[0]
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "No API keys available. Make sure ENCRYPTED_API_KEY1-5 and "
                    "ENCRYPTION_PASSPHRASE are set in your .env file."
                ),
            )

        worker_count = 5

        if len(unique_keys) < worker_count:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Requested {worker_count} workers but only "
                    f"{len(unique_keys)} unique API keys are available."
                ),
            )

        print(f"[Annotator] Using {worker_count} workers with {len(unique_keys)} API keys")
        
        results = await annotate_listings_with_progress(
            input_excel=request.input_excel,
            output_excel=request.output_excel,
            images_dir=request.images_dir,
            delay_between_requests=request.delay_between_requests,
            worker_count=worker_count,
            api_keys=unique_keys,
            progress_callback=broadcast_progress,
        )

        errors = [
            AnnotationError(**payload) for payload in results.get("errors", [])
        ]

        print(f"[Annotator] Annotation completed! Processed {results.get('processed_count', 0)} listings")
        
        return AnnotateResponse(
            message="Annotation completed successfully.",
            output_file=results.get("output_file", request.output_excel),
            processed_count=results.get("processed_count", 0),
            missing_images=results.get("missing_images", []),
            errors=errors,
        )
    except Exception as exc:
        print(f"[Annotator] Error: {str(exc)}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/reset-progress")
async def reset_progress():
    """Reset annotation progress tracking."""
    global annotation_progress
    annotation_progress = {}
    return {"message": "Progress reset"}


@app.get("/health")
async def healthcheck() -> dict:
    """
    Lightweight health check endpoint.
    """
    return {"status": "ok"}
