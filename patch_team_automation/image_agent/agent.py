"""
Truck Classification using Google Gemini 2.5 Segmentation-Based Image Understanding

This module uses the advanced image understanding capabilities of Gemini 2.5 with
segmentation-based analysis for more accurate truck classification.
"""

from typing import List, Optional, Dict, Any
import os
import re
import json
import base64
import io

from google import genai
from google.genai import types
from PIL import Image

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass


# Classification prompt - same as original agentic AI approach with minor tweaks for JSON output
CLASSIFICATION_PROMPT = """
You are an expert vehicle image classifier with a focus on trucks. Your task is to classify images **strictly** into the following categories: 

1. Flatbed Truck
2. Flatbed Truck, Dually
3. Flatbed Truck, Hauler
4. Flatbed Truck, Hauler, Dually
5. Pickup Truck
6. Pickup Truck, Dually
7. Mechanics Truck
8. Mechanics Truck, Dually
9. Utility Truck - Service Truck
10. Utility Truck - Service Truck, Dually
11. Flatbed Dump, Landscape Truck, Dually
12. Dump Truck, Dually
13. Flatbed Dump, Dually
14. Contractor Truck, Dually
15. Flatbed Truck, Stake Bed, Dually
16. Cab Chassis
17. Cab Chassis, Dually
18. Stepvan
19. Stepvan, Dually
20. Selfloader, Dually
21. Bucket Truck - Boom Truck, Dually
22. Cabover Truck - COE
23. Box Truck - Straight Truck, Dually
24. Box Truck - Straight Truck, Moving Van, Dually
25. Refrigerated Truck, Dually
26. Refrigerated Truck, Cutaway Cube Van, Dually
27. Box Truck - Straight Truck, Cutaway Cube Van, Dually
28. Box Truck - Straight Truck, Cutaway Cube Van, Moving Van
29. Utility Truck - Service Truck, Cutaway Cube Van, Dually
30. Van
31. Van, Cargo Van
32. Van, Cargo Van, Cutaway Cube Van
33. Van, Passanger Van
34. Rollback - Tow Truck, Dually
35. Landscape Truck, Dually 
36. Conventional Day Cab
37. Conventional Day Cab, Cab Chassis
38. Conventional Day Cab, Cab Chassis, Dually

---

Strict Rules for classification:
- Only assign a category if the image clearly matches the definition below.
- If the image does not match any category, **do not guess**—leave it blank.
- Multiple applicable categories should be separated by commas, **never use "and"**.
- If you are given **more than one image at once**, consider them as **different angles of the same vehicle**. Analyze all the images together and give a **single combined classification** that includes all applicable categories in one response.
- Strict rule: Only assign categories that are **visually confirmed** in the images.
- Do not invent categories beyond the ones defined above.
- Do not give two same category for one vehicle.
- Do not merge or modify categories; always choose directly from the list above without creating new variations.
- If a truck has a boom arm with a bucket, it must always be classified as Bucket Truck – Boom Truck, even if it also has service compartments.
- If a Cabover Truck - COE is present, always include **Cabover Truck - COE** as the primary category before adding any other applicable categories.
- Maximum of 3 categories may be assigned per vehicle. If more than 3 categories apply, exclude "Dually" first.
- Strict rule: Only classify a truck as Conventional Day Cab if it has a large hooded cab with no sleeper compartment and a visible cab chassis frame at the back; without the exposed chassis frame, it cannot be marked as Conventional Day Cab.
- **Do not merge, alter, or create categories outside of the list provided. Always choose strictly from the given list. Make sure the cab of the conventional day cab looks big and bulk as compare to pickup truck and if it is then only mark it as conventional day cab and one more thing to note that conventional day cab cannot be marked as other trucks except cab chassis.**
- **Do not merge, alter, or create categories outside of the list provided. Always choose strictly from the given list.**
- **Exclusion rule:** If a truck is classified as **Mechanics Truck** or **Bucket Truck – Boom Truck** or **Contractor Truck** or **Flatbed Truck**, never add **Utility Truck – Service Truck**, even if tool compartments are visible.
- For **Contractor Truck**, all three features must be present: side toolboxes, stakebed or dropside walls, and a ladder rack. If the ladder rack is missing, or the stakebed section is missing, or both are missing, it must **not** be classified as Contractor Truck.
- If a truck is classified as **Box Truck – Straight Truck**, it cannot also be classified as **Refrigerated Truck**. Likewise, if it is classified as **Refrigerated Truck**, it cannot also be classified as **Box Truck – Straight Truck**. These two categories are mutually exclusive.
- Strict rule: You must choose categories only from the list provided above (1–38). Do not merge, modify, or invent new categories. If the vehicle does not match any category exactly, leave the result blank.
- If a truck qualifies as a Flatbed Truck, it cannot be Utility Truck – Service Truck, even if toolboxes are attached.
- The left/right sides are much shorter than the rear gate → dump trucks never have this mismatch.
- The side panels are fold-down → dump trucks' walls are rigid and fixed.
- The cargo bed is shallow compared to a dump truck's deep box.
- It has dual rear wheels → so it's correctly "Flatbed Dump, Landscape Truck, Dually."
- If side panels = equal height + taller than tire top → Dump Truck.
- Strict rule: If the height of the dump body (side walls) is about half or less than the height of the cab/head of the truck, classify it as Flatbed Dump, Landscape Truck. These bodies are shallow, open, and not fully enclosed and the size of rear tyres are always equal to the size of front tyres.
- Strict rule: If the height of the dump body (side walls) is equal to or greater than the height of the cab/head of the truck, classify it as a Dump Truck. These bodies are deep, tall, and fully enclosed on all sides except the rear gate and the size of rear tyres are aways bigger than the size of front tyres.

---

## CRITICAL: DUALLY DETECTION (Dual Rear Wheels) - HIGH ACCURACY REQUIRED

**You MUST carefully examine ALL provided images to detect if the truck has DUAL REAR WHEELS (Dually). This is a critical classification that requires high accuracy.**

### How to Identify Dually - Look for these visual indicators:

1. **DOUBLE TIRES on rear axle**: TWO tires mounted side-by-side on each side of the rear axle (4 rear tires total instead of 2). This is the definitive indicator.
2. **WIDER rear fenders/wheel wells**: The rear fenders bulge outward significantly more than front fenders to accommodate the extra tire width.
3. **VISIBLE GAP between dual tires**: You can often see a gap, seam, or shadow between the inner and outer rear tires.
4. **REAR AXLE WIDTH**: The rear axle is noticeably wider than the front axle when comparing widths.
5. **FENDER FLARES**: Extended or bulging rear fender flares that stick out wider than the cab body.
6. **SHADOW PATTERNS**: Shadows showing two distinct circular tire profiles at the rear wheel area.
7. **TIRE SIDEWALL VISIBILITY**: You may see the sidewall of the outer tire clearly visible behind/beside the inner tire.
8. **DOUBLE WHEEL NUTS/LUG PATTERN**: Two sets of wheel nuts visible on the rear wheels.

### Dually Detection from Different Angles:
- **REAR VIEW**: Look for 4 tires visible (2 on each side) instead of 2. This is the clearest view.
- **SIDE VIEW**: Look for wider rear fenders, dual tire profile visible at rear wheels, rear fender extending beyond cab width.
- **3/4 REAR VIEW**: Excellent angle - clearly shows if there are two tires per side at rear.
- **FRONT VIEW**: Compare front wheel well width to rear - dually trucks have noticeably wider rear section.

### When to Add "Dually":
- ADD "Dually" if you see **clear evidence** of dual rear wheels in **ANY** of the provided images.
- Dual wheels are common on medium and heavy-duty trucks (Class 3-8).
- Very common on: Flatbed Trucks, Dump Trucks, Service/Utility Trucks, Box Trucks, Tow Trucks, Mechanics Trucks.
- Check ALL provided images - dually may only be visible from certain angles.

### When NOT to Add "Dually":
- Only single rear wheels are visible (standard SRW - Single Rear Wheel configuration).
- Rear wheels are not visible in any of the provided images - do not guess.
- The truck clearly has narrow rear fenders matching the front (indicates single wheels).

---

Category definitions:
- Flatbed Truck: A truck with a completely flat, open cargo area (no fixed sides). Even if side-mounted toolboxes are attached along the bed, it is still classified as a Flatbed Truck as long as the cargo area itself remains flat and open without enclosed compartments.
- Hauler: Any truck that has a Gooseneck hitch for attaching a Gooseneck Trailer.  While there are many different types of trucks that can have a Gooseneck hitch, they are seen most frequently on Flatbed Trucks.  Oftentimes the ball hitch is recessed into the bed with a trap door over it so that the entire bed can still be a true flatbed when the hitch isn't in use. If there is any square cutout even any scratches looks in the bed in center, it still counts as Hauler.
- Pickup Truck: A Pickup Truck is a standard light-duty truck with a fully attached factory bed that includes side walls, a tailgate, and covered wheel arches. The rear frame is not visible, and the body appears fully finished from the cab to the tailgate. The cargo area is smooth and continuous with the cab and does not show any open chassis or exposed frame rails.
- Mechanics Truck: A service body with a crane, which can be used to hoist heavy car parts into the bed.  They also often have a flat deck extending out from the rear bumper.
- Utility Truck - Service Truck: A truck with numerous built-in enclosed compartments integrated into the bed structure itself. The toolboxes in a Utility Truck are permanent and form the main body of the truck, not just add-ons. If there is no open flatbed platform and the bed is primarily made up of compartment storage, it is always a Utility Truck – Service Truck.
- Dump Truck: A Dump Truck always has a deep, enclosed cargo box where all four sides (left, right, front, and rear) are tall, rigid, and equal in height. The all sides are fixed, not foldable or removable . The entire box tilts to unload, but only the rear gate opens. This design forms a full container for carrying bulk material like gravel, sand, or debris.
- Flatbed Dump: A flatbed truck with a tilting bed for unloading. Also the bed is flat and open with short, fold-down, or removable sides (often called stake sides), designed for hauling equipment or light, bulky material (like brush/landscaping waste). The side walls are visibly low (usually at or below the tire height).
- Contractor Truck: Also called a Mason Body or Concrete Body. A service body that has side toolboxes plus a rear stakebed or dropside walls, and a ladder rack that extends over the cab. The defining feature is the combination of toolboxes, stakebed walls, and ladder rack. If the stakebed section or the ladder rack is missing (either one or both), it should not be classified as Contractor Truck.
- Flatbed Truck – Stakebed: A flatbed truck with tall, removable stake sides made of wood or metal. It has an open flat platform with stake walls only, and no built-in side toolboxes. Even if the stake walls are tall like a cage, it is still Stakebed if no toolboxes are present.
- Cab Chassis: A Cab Chassis (or Chassis Cab) is a truck with no bed or cargo box attached, exposing the rear chassis frame, suspension, or fuel tank behind the cab. The open frame is meant for installing custom bodies (like service beds, flatbeds, or box bodies). It looks visibly unfinished behind the cab.
- Stepvan: A tall, box-shaped delivery van with a sliding door and a low step up into the driver's seat. Commonly used by FedEx, UPS, and Amazon for deliveries.
- Selfloader: The modern version of a Wrecker Tow Truck wherein mechanical claws extend under the car and grab the two tires.  It is a very fast and convenient method to hoist the car that doesn't require the tow truck driver to climb underneath the tow-vehicle.
- Bucket Truck - Boom Truck: A truck with a hydraulic boom arm and a bucket on the end for lifting workers to high places. It may have service-body compartments, but the presence of the boom and bucket always makes it a Bucket Truck – Boom Truck, not a Utility Truck.
- Cabover Truck - COE: Short for Cab Over Engine, the driver sits above the engine compartment. No sleeping compartment.
- Conventional Day Cab: A tractor-style truck with a large hood in front of the driver, bigger than a pickup truck's hood, and no sleeper compartment behind the cab. The cab sits behind the engine (not above it, like a Cabover) and the truck is designed for pulling trailers, usually featuring a bare chassis frame or a visible hitch instead of a cargo body.
- Box Truck - Straight Truck: A truck with a large, rectangular cargo area for shipping.
- Moving Van: A van specifically designed for moving personal belongings from one residence to another.  The defining feature of a Moving Van is the presence of either a slide out ramp or liftgate on the back end.
- Refrigerated Truck: Also referred to as "Reefer Trucks," these trucks are refrigerated for the transportation of perishable goods.  The refrigerator unit can usually be seen above the cab.
- Cutaway Cube Van: A cargo van/box truck with a door that goes from the cargo area into the cab.
- Van: A catchall category that can encompass just about any style of van.
- Cargo Van: A van with no seats in the back allowing it to be loaded with supplies.
- Passanger Van: A van completely full of seating rows to transport as many passengers as possible.
- Rollback - Tow Truck: A flatbed-style tow truck where the entire body inclines and slides back to pull the damaged vehicle up onto the bed.  No part of the car being towed is in contact with the road while transporting.
- Landscape Truck: A Landscape Truck is designed specifically for hauling landscaping equipment, debris, and materials. It usually has a flatbed or shallow dump-style body with tall mesh or solid side panels. The side panels are often openable or removable, and the rear has a ramp or liftgate for easy loading of mowers, tools, or debris. Unlike a Dump Truck, the cargo box is not deep and fully enclosed—it is more open and versatile. Unlike a plain Flatbed Dump, the tall mesh/solid sides plus rear ramp are the key features that make it a Landscape Truck.

---

Task:
You will now be given **new images**. Assign the correct category strictly according to the rules above.
- Consider multiple images per request as **different angles of the same vehicle**.
- Return **all applicable categories in a single response**, comma-separated.
- Only assign categories if they match exactly. 
- Do not add reasoning, do not add extra text, do not guess.
- **IMPORTANT: Carefully examine ALL images for dual rear wheels (Dually) before responding.**

**OUTPUT FORMAT:** Respond with a JSON object containing:
- "classification": The category/categories from the list (comma-separated if multiple), or empty string if no match
- "confidence": Confidence score 0-100
- "dually_detected": true/false based on your dually analysis

Example response:
```json
{
  "classification": "Flatbed Truck, Hauler, Dually",
  "confidence": 92,
  "dually_detected": true
}
```

Now analyze the provided images:
"""


# App constants for session management compatibility
APP_NAME = "image_agent_app"
DEFAULT_USER_ID = "user_default"
DEFAULT_SESSION_ID = "session_default"


class SegmentationClassifier:
    """
    Truck classifier using Gemini 2.5's segmentation-based image understanding.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """Initialize the classifier with Google GenAI client."""
        self._api_key = api_key
        self._client = None
        self.model = "gemini-2.5-flash"
    
    def _get_client(self, api_key: Optional[str] = None) -> genai.Client:
        """Get or create a client with the specified API key."""
        # Use provided api_key, or fall back to instance key, or environment
        key_to_use = api_key or self._api_key
        
        if key_to_use:
            # Always create a new client with the specified key to ensure correct key is used
            return genai.Client(api_key=key_to_use)
        else:
            # Use environment variable - create new client each time to pick up env changes
            return genai.Client()
    
    def _prepare_image(self, image_path: str, max_size: int = 1024) -> Image.Image:
        """Load and resize image for optimal processing."""
        im = Image.open(image_path)
        im.thumbnail([max_size, max_size], Image.Resampling.LANCZOS)
        return im
    
    @staticmethod
    def _parse_json_response(response_text: str) -> Dict[str, Any]:
        """Parse JSON response from the model, handling markdown fencing."""
        text = response_text.strip()
        
        # Remove markdown code fences if present
        if "```json" in text:
            lines = text.splitlines()
            for i, line in enumerate(lines):
                if line.strip() == "```json":
                    text = "\n".join(lines[i+1:])
                    if "```" in text:
                        text = text.split("```")[0]
                    break
        elif "```" in text:
            # Handle case where just ``` is used without json tag
            lines = text.splitlines()
            start_idx = None
            for i, line in enumerate(lines):
                if line.strip() == "```" and start_idx is None:
                    start_idx = i + 1
                elif line.strip() == "```" and start_idx is not None:
                    text = "\n".join(lines[start_idx:i])
                    break
        
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            # Fallback: try to extract JSON object from text
            match = re.search(r'\{[^{}]*"classification"[^{}]*\}', text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            
            # Return raw text as classification if JSON parsing fails
            return {
                "analysis": "Could not parse structured response",
                "classification": text.split('\n')[0].strip() if text else "",
                "confidence": 50,
                "dually_detected": False
            }
    
    def classify_from_paths(self, image_paths: List[str], listing_id: Optional[int] = None, api_key: Optional[str] = None) -> Dict[str, Any]:
        """
        Classify truck images from file paths using segmentation-based analysis.
        
        Args:
            image_paths: List of paths to truck images
            listing_id: Optional listing identifier for logging
            api_key: Optional API key to use for this request
            
        Returns:
            Dict with 'classification', 'confidence_score', 'analysis', 'input_tokens', 'output_tokens'
        """
        if not image_paths:
            return {
                "classification": "",
                "confidence_score": 0,
                "analysis": "No images provided",
                "input_tokens": 0,
                "output_tokens": 0,
            }
        
        # Prepare images - load as PIL Images for direct passing to SDK
        images = []
        for path in image_paths:
            try:
                im = self._prepare_image(path)
                images.append(im)
            except Exception as e:
                print(f"[Classifier] Failed to load image {path}: {e}")
                continue
        
        if not images:
            return {
                "classification": "",
                "confidence_score": 0,
                "analysis": "Failed to load any images",
                "input_tokens": 0,
                "output_tokens": 0,
            }
        
        # Build content with prompt and images
        contents = [CLASSIFICATION_PROMPT] + images
        
        # Configure for optimal segmentation-based analysis
        # Setting thinking_budget to 0 as recommended for object detection/segmentation tasks
        config = types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_budget=0),
            response_mime_type="application/json",
        )
        
        try:
            # Get client with the appropriate API key
            client = self._get_client(api_key)
            
            response = client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
            
            # Extract token usage
            input_tokens = 0
            output_tokens = 0
            if hasattr(response, 'usage_metadata') and response.usage_metadata:
                input_tokens = getattr(response.usage_metadata, 'prompt_token_count', 0) or 0
                output_tokens = getattr(response.usage_metadata, 'candidates_token_count', 0) or 0
            
            # Parse response
            result = self._parse_json_response(response.text)
            
            classification = result.get("classification", "").strip()
            confidence = result.get("confidence", 50)
            analysis = result.get("analysis", "")
            dually_detected = result.get("dually_detected", False)
            
            # Validate confidence range
            confidence = min(100, max(0, int(confidence)))
            
            print(f"[Classifier] Listing {listing_id}: {classification} "
                  f"(Confidence: {confidence}%, Dually: {dually_detected})")
            
            return {
                "classification": classification,
                "confidence_score": confidence,
                "analysis": analysis,
                "dually_detected": dually_detected,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            }
            
        except Exception as e:
            error_str = str(e)
            # Re-raise rate limit errors so the retry logic can handle them
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                print(f"[Classifier] Rate limit error for listing {listing_id}, will retry: {e}")
                raise  # Re-raise for retry logic
            
            print(f"[Classifier] Error classifying listing {listing_id}: {e}")
            return {
                "classification": "",
                "confidence_score": 0,
                "analysis": f"Error: {str(e)}",
                "input_tokens": 0,
                "output_tokens": 0,
            }
    
    def classify_from_bytes(self, image_data_list: List[bytes], listing_id: Optional[int] = None, api_key: Optional[str] = None) -> Dict[str, Any]:
        """
        Classify truck images from bytes using segmentation-based analysis.
        
        Args:
            image_data_list: List of image bytes
            listing_id: Optional listing identifier for logging
            api_key: Optional API key to use for this request
            
        Returns:
            Dict with 'classification', 'confidence_score', 'analysis', 'input_tokens', 'output_tokens'
        """
        if not image_data_list:
            return {
                "classification": "",
                "confidence_score": 0,
                "analysis": "No images provided",
                "input_tokens": 0,
                "output_tokens": 0,
            }
        
        # Convert bytes to PIL Images
        images = []
        for data in image_data_list:
            try:
                im = Image.open(io.BytesIO(data))
                im.thumbnail([1024, 1024], Image.Resampling.LANCZOS)
                images.append(im)
            except Exception as e:
                print(f"[Classifier] Failed to load image from bytes: {e}")
                continue
        
        if not images:
            return {
                "classification": "",
                "confidence_score": 0,
                "analysis": "Failed to load any images",
                "input_tokens": 0,
                "output_tokens": 0,
            }
        
        # Build content with prompt and images
        contents = [CLASSIFICATION_PROMPT] + images
        
        # Configure for optimal segmentation-based analysis
        config = types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_budget=0),
            response_mime_type="application/json",
        )
        
        try:
            # Get client with the appropriate API key
            client = self._get_client(api_key)
            
            response = client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
            
            # Extract token usage
            input_tokens = 0
            output_tokens = 0
            if hasattr(response, 'usage_metadata') and response.usage_metadata:
                input_tokens = getattr(response.usage_metadata, 'prompt_token_count', 0) or 0
                output_tokens = getattr(response.usage_metadata, 'candidates_token_count', 0) or 0
            
            # Parse response
            result = self._parse_json_response(response.text)
            
            classification = result.get("classification", "").strip()
            confidence = result.get("confidence", 50)
            analysis = result.get("analysis", "")
            dually_detected = result.get("dually_detected", False)
            
            # Validate confidence range
            confidence = min(100, max(0, int(confidence)))
            
            print(f"[Classifier] Listing {listing_id}: {classification} "
                  f"(Confidence: {confidence}%, Dually: {dually_detected})")
            
            return {
                "classification": classification,
                "confidence_score": confidence,
                "analysis": analysis,
                "dually_detected": dually_detected,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            }
            
        except Exception as e:
            error_str = str(e)
            # Re-raise rate limit errors so the retry logic can handle them
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                print(f"[Classifier] Rate limit error for listing {listing_id}, will retry: {e}")
                raise  # Re-raise for retry logic
            
            print(f"[Classifier] Error classifying listing {listing_id}: {e}")
            return {
                "classification": "",
                "confidence_score": 0,
                "analysis": f"Error: {str(e)}",
                "input_tokens": 0,
                "output_tokens": 0,
            }


# Simple in-memory session service for compatibility
class SimpleSessionService:
    """Simple session service for compatibility with existing code."""
    
    def __init__(self):
        self.sessions: Dict[str, Dict] = {}
    
    async def get_session(self, app_name: str, user_id: str, session_id: str):
        key = f"{app_name}:{user_id}:{session_id}"
        return self.sessions.get(key)
    
    async def create_session(self, app_name: str, user_id: str, session_id: str):
        key = f"{app_name}:{user_id}:{session_id}"
        session = {"app_name": app_name, "user_id": user_id, "session_id": session_id}
        self.sessions[key] = session
        return session
    
    async def delete_session(self, app_name: str, user_id: str, session_id: str):
        key = f"{app_name}:{user_id}:{session_id}"
        if key in self.sessions:
            del self.sessions[key]


# Initialize session service for compatibility
session_service = SimpleSessionService()

# Global classifier instance (lazy initialization)
_classifier: Optional[SegmentationClassifier] = None


def get_classifier() -> SegmentationClassifier:
    """Get or create the global classifier instance."""
    global _classifier
    if _classifier is None:
        _classifier = SegmentationClassifier()
    return _classifier


def parse_classification_and_confidence(response: str) -> tuple:
    """
    Parse the classification and confidence score from the agent response.
    Maintained for backwards compatibility.
    
    Returns:
        tuple: (classification_str, confidence_score as int 0-100)
    """
    if not response:
        return "", 0
    
    # Try to find confidence score pattern (e.g., "85%", "(85%)", "Confidence: 85%")
    confidence_patterns = [
        r'(\d{1,3})\s*%',  # "85%" or "85 %"
        r'\((\d{1,3})%\)',  # "(85%)"
        r'confidence[:\s]+(\d{1,3})',  # "Confidence: 85"
    ]
    
    confidence = 0
    for pattern in confidence_patterns:
        match = re.search(pattern, response, re.IGNORECASE)
        if match:
            confidence = int(match.group(1))
            confidence = min(100, max(0, confidence))  # Clamp to 0-100
            break
    
    # Remove confidence score from classification
    classification = re.sub(r'\s*\(?\d{1,3}\s*%\)?', '', response).strip()
    classification = re.sub(r'\s*confidence[:\s]+\d{1,3}', '', classification, flags=re.IGNORECASE).strip()
    classification = classification.rstrip(',').strip()
    
    return classification, confidence


async def classify_images(
    image_parts: List[types.Part],
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    listing_id: int = None
) -> dict:
    """
    Classify vehicle images using segmentation-based image understanding.
    
    This function maintains the same interface as the previous ADK-based implementation
    but uses Gemini 2.5's advanced segmentation capabilities for better accuracy.
    
    Args:
        image_parts: List of Part objects containing image data
        user_id: Optional user identifier (for compatibility)
        session_id: Optional session identifier (for compatibility)
        listing_id: Optional listing ID for logging
        
    Returns:
        dict: Contains 'classification', 'confidence_score', 'input_tokens', 'output_tokens'
    """
    import asyncio
    
    # Extract image bytes from Parts
    image_data_list = []
    for part in image_parts:
        if hasattr(part, 'inline_data') and part.inline_data:
            image_data_list.append(part.inline_data.data)
    
    if not image_data_list:
        return {
            "classification": "",
            "confidence_score": 0,
            "input_tokens": 0,
            "output_tokens": 0,
        }
    
    # Use the segmentation classifier
    classifier = get_classifier()
    
    # Run the synchronous classification in a thread executor to avoid blocking the event loop
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.get_event_loop()
    
    result = await loop.run_in_executor(
        None,  # Use default executor
        lambda: classifier.classify_from_bytes(image_data_list, listing_id=listing_id)
    )
    
    print(f"[classify_images] Classification: {result['classification']}, "
          f"Confidence: {result['confidence_score']}%, "
          f"Tokens: in={result['input_tokens']}, out={result['output_tokens']}")
    
    return {
        "classification": result["classification"],
        "confidence_score": result["confidence_score"],
        "input_tokens": result["input_tokens"],
        "output_tokens": result["output_tokens"],
    }


async def classify_images_with_text(
    text: str,
    image_parts: Optional[List[types.Part]] = None,
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    listing_id: int = None
) -> dict:
    """
    Classify vehicle images with additional text context.
    
    Args:
        text: Additional text/context for classification
        image_parts: Optional list of Part objects containing image data
        user_id: Optional user identifier (for compatibility)
        session_id: Optional session identifier (for compatibility)
        listing_id: Optional listing ID for logging
        
    Returns:
        dict: Contains 'classification', 'confidence_score', 'input_tokens', 'output_tokens'
    """
    # For additional text context, we append it to the prompt
    # But for now, we'll just use the standard classification
    # The segmentation prompt already covers comprehensive analysis
    
    if image_parts:
        return await classify_images(
            image_parts=image_parts,
            user_id=user_id,
            session_id=session_id,
            listing_id=listing_id
        )
    
    return {
        "classification": "",
        "confidence_score": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }


async def classify_images_from_paths(
    image_paths: List[str],
    listing_id: Optional[int] = None,
    api_key: Optional[str] = None
) -> dict:
    """
    Classify vehicle images directly from file paths.
    
    This is a more direct approach that avoids the Part conversion overhead.
    
    Args:
        image_paths: List of paths to image files
        listing_id: Optional listing ID for logging
        api_key: Optional API key to use for this request
        
    Returns:
        dict: Contains 'classification', 'confidence_score', 'analysis', 'input_tokens', 'output_tokens'
    """
    import asyncio
    
    classifier = get_classifier()
    
    # Run the synchronous classification in a thread executor to avoid blocking the event loop
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.get_event_loop()
    
    result = await loop.run_in_executor(
        None,  # Use default executor
        lambda: classifier.classify_from_paths(image_paths, listing_id=listing_id, api_key=api_key)
    )
    return result


async def create_new_session(user_id: str, session_id: str):
    """
    Create a new session for a user.
    Maintained for compatibility.
    
    Args:
        user_id: User identifier
        session_id: Session identifier
        
    Returns:
        The created session object
    """
    return await session_service.create_session(
        app_name=APP_NAME, user_id=user_id, session_id=session_id
    )


# Export for compatibility with services.py
__all__ = [
    'APP_NAME',
    'session_service',
    'classify_images',
    'classify_images_with_text',
    'classify_images_from_paths',
    'parse_classification_and_confidence',
    'create_new_session',
    'SegmentationClassifier',
    'get_classifier',
]
