from typing import List, Optional
import os

import cv2
from google.adk.agents import Agent
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService, Session
from google.genai import types
from google.genai.types import Content, Part
from google import genai

from find_dually import is_dually


try:
    from dotenv import load_dotenv 
    load_dotenv()
except Exception:
    pass

root_agent = Agent(
    name = "image_agent",
    model = "gemini-2.5-flash",
    description = "An agent that processes images",
    instruction = f"""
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
    - Respond with **only the category names**, in one line, **no reasoning**.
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
    - Return only the categories in **one line per vehicle**.
    - Don't add the thought in the response.
    - **IMPORTANT: Carefully examine ALL images for dual rear wheels (Dually) before responding.**
    - Always include a numeric confidence score (0–100%) after your answer, no exceptions.
    """
    )

# --- Setup Runner and Session ---
APP_NAME = "image_agent_app"
DEFAULT_USER_ID = "user_default"
DEFAULT_SESSION_ID = "session_default"

# Initialize session service
session_service = InMemorySessionService()

# Initialize runner
runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=session_service)


def parse_classification_and_confidence(response: str) -> tuple:
    """
    Parse the classification and confidence score from the agent response.
    Expected format: "Category1, Category2 85%" or "Category1, Category2 (85%)"
    
    Returns:
        tuple: (classification_str, confidence_score as int 0-100)
    """
    import re
    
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
    
    # Apply penalty for "dually" classifications as they tend to be less reliable
    if 'dually' in classification.lower():
        confidence = max(0, confidence - 10)  # Reduce by 10%, ensure not below 0
    
    return classification, confidence


async def classify_images(image_parts: List[Part], user_id: Optional[str] = None, session_id: Optional[str] = None, listing_id: int = None) -> dict:
    """
    Classify vehicle images using the image agent.
    
    Args:
        image_parts: List of Part objects containing image data
        user_id: Optional user identifier for session management
        session_id: Optional session identifier for maintaining conversation context
        
    Returns:
        dict: Contains 'classification', 'confidence_score', 'input_tokens', 'output_tokens'
    """
    # Use default IDs if not provided
    user_id = user_id or DEFAULT_USER_ID
    session_id = session_id or DEFAULT_SESSION_ID
    
    # Ensure session exists (get_session may return None; create if missing)
    session = await session_service.get_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
    if session is None:
        session = await session_service.create_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
    
    # Create content with image parts
    content = types.Content(role='user', parts=image_parts)
    
    # Run the agent
    events = runner.run_async(user_id=user_id, session_id=session_id, new_message=content)
    
    # Process events and extract final response + token usage
    final_answer = ""
    input_tokens = 0
    output_tokens = 0
    
    async for event in events:
        # Try to get usage metadata from event if available
        if hasattr(event, 'usage_metadata') and event.usage_metadata:
            input_tokens += getattr(event.usage_metadata, 'prompt_token_count', 0) or 0
            output_tokens += getattr(event.usage_metadata, 'candidates_token_count', 0) or 0
        if event.is_final_response() and event.content:
            final_answer = event.content.parts[0].text.strip()
    
    # Parse classification and confidence
    classification, confidence_score = parse_classification_and_confidence(final_answer)
    
    print(f"[classify_images] Classification: {classification}, Confidence: {confidence_score}%, Tokens: in={input_tokens}, out={output_tokens}")
    
    return {
        "classification": classification,
        "confidence_score": confidence_score,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }


async def classify_images_with_text(text: str, image_parts: Optional[List[Part]] = None, user_id: Optional[str] = None, session_id: Optional[str] = None, listing_id: int = None) -> dict:
    """
    Classify vehicle images with additional text prompt.
    
    Args:
        text: Text prompt or query
        image_parts: Optional list of Part objects containing image data
        user_id: Optional user identifier for session management
        session_id: Optional session identifier for maintaining conversation context
        
    Returns:
        dict: Contains 'classification', 'confidence_score', 'input_tokens', 'output_tokens'
    """
    # Use default IDs if not provided
    user_id = user_id or DEFAULT_USER_ID
    session_id = session_id or DEFAULT_SESSION_ID
    
    # Ensure session exists (get_session may return None; create if missing)
    session = await session_service.get_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
    if session is None:
        session = await session_service.create_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
    
    # Create parts list with text and optional images
    parts = [types.Part(text=text)]
    if image_parts:
        parts.extend(image_parts)
    
    # Create content
    content = types.Content(role='user', parts=parts)
    
    # Run the agent
    events = runner.run_async(user_id=user_id, session_id=session_id, new_message=content)
    
    # Process events and extract final response + token usage
    final_answer = ""
    input_tokens = 0
    output_tokens = 0
    
    async for event in events:
        # Try to get usage metadata from event if available
        if hasattr(event, 'usage_metadata') and event.usage_metadata:
            input_tokens += getattr(event.usage_metadata, 'prompt_token_count', 0) or 0
            output_tokens += getattr(event.usage_metadata, 'candidates_token_count', 0) or 0
        if event.is_final_response() and event.content:
            final_answer = event.content.parts[0].text.strip()
    
    # Parse classification and confidence
    classification, confidence_score = parse_classification_and_confidence(final_answer)
    
    print(f"[classify_images_with_text] Classification: {classification}, Confidence: {confidence_score}%, Tokens: in={input_tokens}, out={output_tokens}")
    
    return {
        "classification": classification,
        "confidence_score": confidence_score,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }

async def classify_dually_with_hybrid(
    image_path: str,
    main_classification: str,
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> dict:
    """
    Use CV to check Dually, then feed to LLM.
    main_classification: category detected by main agent
    
    Returns:
        dict: Contains 'classification', 'input_tokens', 'output_tokens', 'total_tokens'
    """

    # Step 1: CV check using your OpenCV model
    dually_cv = is_dually(image_path, debug=False)

    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(f"Failed to read image from {image_path}")

    # Step 2: Prepare LLM prompt based on CV result
    if dually_cv:
        dually_text = (
            "The truck has confirmed dual rear wheels based on CV evidence. "
            "Mark this vehicle as 'Dually'."
        )
    else:
        dually_text = (
            "No clear evidence of dual rear wheels was detected by CV. "
            "Leave blank for 'Dually'."
        )

    # Step 3: Send both text + image to LLM for visual verification
    from google.genai.types import Part, Blob
    with open(image_path, "rb") as f:
        image_bytes = f.read()

    image_part = Part(inline_data=Blob(mime_type="image/jpeg", data=image_bytes))

    result = await classify_images_with_text(
        text=f"{main_classification}\n{dually_text}\n\nNow verify visually and confirm only if Dually is visible.",
        image_parts=[image_part],
        user_id=user_id,
        session_id=session_id,
    )

    # Result is now a dict with classification and token info
    result["classification"] = result["classification"].strip()
    return result




async def create_new_session(user_id: str, session_id: str) -> Session:
    """
    Create a new session for a user.
    
    Args:
        user_id: User identifier
        session_id: Session identifier
        
    Returns:
        Session: The created session object
    """
    return await session_service.create_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)