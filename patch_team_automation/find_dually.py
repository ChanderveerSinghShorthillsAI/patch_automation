import cv2
import numpy as np
from PIL import Image

def is_dually(image_path, debug=False):
    """
    Simple heuristic CV check for dual rear tires.
    Returns True if visual evidence of dual wheels is detected.
    """

    # Load image and convert to grayscale
    image = cv2.imread(image_path)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Crop to rear wheel area (assumes lower third of image)
    # h, w = gray.shape
    # rear_crop = gray[int(h*0.5):, :]

    # Apply Canny edge detection
    edges = cv2.Canny(gray, threshold1=50, threshold2=150)

    # Find contours in the cropped image
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    tire_count = 0
    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        aspect_ratio = cw / (ch + 1e-5)

        # Heuristic: tires are roughly circular/oval and a reasonable size
        if 0.7 < aspect_ratio < 1.4 and 20 < cw < 150 and 20 < ch < 150:
            tire_count += 1

    if debug:
        print(f"Tire-like contours detected: {tire_count}")

    # If 2 or more circular contours are found in rear area, assume dually
    return tire_count >= 2
