import cv2
import numpy as np
from typing import Tuple

# Confidence threshold for trusting CV detection without LLM verification
CV_HIGH_CONFIDENCE_THRESHOLD = 0.85


def is_dually(image_path: str, debug: bool = False) -> Tuple[bool, float]:
    """
    Enhanced CV-based detection for dual rear wheels (Dually) with confidence scoring.
    
    Uses multiple detection methods for high accuracy:
    1. Circular/elliptical contour detection for tire shapes
    2. Rear region analysis (lower-right portion of image)
    3. Width analysis comparing rear vs front of vehicle
    4. Edge density analysis in wheel areas
    
    Args:
        image_path: Path to the image file
        debug: If True, prints debug information
        
    Returns:
        Tuple[bool, float]: (is_dually, confidence_score)
            - is_dually: True if dual rear wheels detected
            - confidence_score: 0.0 to 1.0 indicating detection confidence
    """
    try:
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            if debug:
                print(f"Failed to load image: {image_path}")
            return False, 0.0
        
        h, w = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Initialize confidence components
        confidence_scores = []
        detection_signals = []
        
        # =====================================================================
        # METHOD 1: Analyze rear wheel region for dual tire patterns
        # =====================================================================
        # Focus on lower-right quadrant where rear wheels typically appear
        rear_region_x_start = int(w * 0.5)
        rear_region_y_start = int(h * 0.4)
        rear_region = gray[rear_region_y_start:, rear_region_x_start:]
        
        if rear_region.size > 0:
            # Apply adaptive thresholding for better edge detection
            blurred = cv2.GaussianBlur(rear_region, (5, 5), 0)
            edges = cv2.Canny(blurred, threshold1=30, threshold2=100)
            
            # Find contours
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Look for circular/elliptical shapes (tires)
            tire_candidates = []
            for cnt in contours:
                if len(cnt) >= 5:  # Need at least 5 points for ellipse fitting
                    area = cv2.contourArea(cnt)
                    if area < 100:  # Skip very small contours
                        continue
                    
                    # Fit ellipse and check circularity
                    try:
                        ellipse = cv2.fitEllipse(cnt)
                        (cx, cy), (ma, MA), angle = ellipse
                        
                        # Check aspect ratio (tires are roughly circular when viewed from side)
                        if MA > 0:
                            aspect_ratio = ma / MA
                            # Tires typically have aspect ratio between 0.6 and 1.0
                            if 0.5 < aspect_ratio < 1.2:
                                # Check size is reasonable for a tire
                                if 15 < ma < 200 and 15 < MA < 200:
                                    tire_candidates.append({
                                        'center': (cx, cy),
                                        'axes': (ma, MA),
                                        'area': area,
                                        'aspect': aspect_ratio
                                    })
                    except:
                        pass
            
            # Dually detection: look for paired tires (2 tires close together)
            paired_tires = 0
            for i, t1 in enumerate(tire_candidates):
                for t2 in tire_candidates[i+1:]:
                    # Check if two tires are horizontally close (dual configuration)
                    dx = abs(t1['center'][0] - t2['center'][0])
                    dy = abs(t1['center'][1] - t2['center'][1])
                    avg_size = (t1['axes'][1] + t2['axes'][1]) / 2
                    
                    # Dual tires are typically close horizontally, same vertical level
                    if dx < avg_size * 1.5 and dy < avg_size * 0.5:
                        # Similar sizes indicate paired tires
                        size_ratio = min(t1['axes'][1], t2['axes'][1]) / max(t1['axes'][1], t2['axes'][1])
                        if size_ratio > 0.7:
                            paired_tires += 1
            
            if paired_tires > 0:
                detection_signals.append(True)
                confidence_scores.append(min(0.7 + (paired_tires * 0.1), 0.95))
            else:
                detection_signals.append(False)
                confidence_scores.append(0.3)
            
            if debug:
                print(f"Method 1 - Tire candidates: {len(tire_candidates)}, Paired: {paired_tires}")
        
        # =====================================================================
        # METHOD 2: Hough Circle Detection for wheels
        # =====================================================================
        # Focus on lower half of image
        lower_half = gray[int(h * 0.4):, :]
        lower_blurred = cv2.GaussianBlur(lower_half, (9, 9), 2)
        
        circles = cv2.HoughCircles(
            lower_blurred,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=20,
            param1=50,
            param2=30,
            minRadius=10,
            maxRadius=100
        )
        
        if circles is not None:
            circles = np.uint16(np.around(circles))
            wheel_circles = circles[0]
            
            # Look for circles in the right half (rear of truck in side view)
            rear_circles = [c for c in wheel_circles if c[0] > lower_blurred.shape[1] * 0.4]
            
            # Check for multiple circles close together (dual wheels)
            close_pairs = 0
            for i, c1 in enumerate(rear_circles):
                for c2 in rear_circles[i+1:]:
                    dist = np.sqrt((c1[0] - c2[0])**2 + (c1[1] - c2[1])**2)
                    avg_radius = (c1[2] + c2[2]) / 2
                    # Dual wheels are typically within 1.5x radius of each other
                    if dist < avg_radius * 2.5 and abs(c1[1] - c2[1]) < avg_radius * 0.8:
                        close_pairs += 1
            
            if close_pairs > 0:
                detection_signals.append(True)
                confidence_scores.append(min(0.75 + (close_pairs * 0.1), 0.95))
            else:
                detection_signals.append(False)
                confidence_scores.append(0.25)
            
            if debug:
                print(f"Method 2 - Circles found: {len(wheel_circles)}, Rear: {len(rear_circles)}, Close pairs: {close_pairs}")
        else:
            detection_signals.append(False)
            confidence_scores.append(0.2)
        
        # =====================================================================
        # METHOD 3: Edge density analysis in rear wheel area
        # =====================================================================
        # Higher edge density in rear wheel area can indicate dual wheels
        rear_wheel_region = gray[int(h * 0.5):int(h * 0.9), int(w * 0.6):int(w * 0.95)]
        front_wheel_region = gray[int(h * 0.5):int(h * 0.9), int(w * 0.1):int(w * 0.4)]
        
        if rear_wheel_region.size > 0 and front_wheel_region.size > 0:
            rear_edges = cv2.Canny(rear_wheel_region, 50, 150)
            front_edges = cv2.Canny(front_wheel_region, 50, 150)
            
            rear_density = np.sum(rear_edges > 0) / rear_edges.size
            front_density = np.sum(front_edges > 0) / front_edges.size
            
            # Dual wheels typically have higher edge density due to more tire edges
            density_ratio = rear_density / (front_density + 1e-6)
            
            if density_ratio > 1.3:
                detection_signals.append(True)
                confidence_scores.append(min(0.5 + (density_ratio - 1.3) * 0.3, 0.8))
            else:
                detection_signals.append(False)
                confidence_scores.append(0.3)
            
            if debug:
                print(f"Method 3 - Rear density: {rear_density:.4f}, Front: {front_density:.4f}, Ratio: {density_ratio:.2f}")
        
        # =====================================================================
        # METHOD 4: Width analysis - rear fenders wider for dually
        # =====================================================================
        # Analyze vertical edges to detect wider rear section
        edges_full = cv2.Canny(gray, 50, 150)
        
        # Get average horizontal position of edges in upper vs lower portions
        upper_third = edges_full[int(h * 0.2):int(h * 0.4), :]
        lower_third = edges_full[int(h * 0.6):int(h * 0.85), :]
        
        # Find rightmost edges (rear of truck)
        upper_right_edges = np.where(upper_third > 0)[1]
        lower_right_edges = np.where(lower_third > 0)[1]
        
        if len(upper_right_edges) > 10 and len(lower_right_edges) > 10:
            upper_max = np.percentile(upper_right_edges, 95)
            lower_max = np.percentile(lower_right_edges, 95)
            
            # Dually trucks have wider rear fenders
            width_diff = lower_max - upper_max
            width_ratio = width_diff / w
            
            if width_ratio > 0.03:  # Rear is noticeably wider
                detection_signals.append(True)
                confidence_scores.append(min(0.6 + width_ratio * 2, 0.85))
            else:
                detection_signals.append(False)
                confidence_scores.append(0.35)
            
            if debug:
                print(f"Method 4 - Width diff: {width_diff:.1f}px, Ratio: {width_ratio:.3f}")
        
        # =====================================================================
        # FINAL DECISION: Combine all signals
        # =====================================================================
        if not detection_signals:
            return False, 0.0
        
        # Count positive signals
        positive_signals = sum(detection_signals)
        total_signals = len(detection_signals)
        
        # Weighted average of confidence scores
        avg_confidence = np.mean(confidence_scores)
        
        # Boost confidence if multiple methods agree
        if positive_signals >= 3:
            # Strong agreement - high confidence
            final_confidence = min(avg_confidence * 1.2, 0.98)
            is_dually_detected = True
        elif positive_signals >= 2:
            # Moderate agreement
            final_confidence = avg_confidence
            is_dually_detected = True
        elif positive_signals == 1 and max(confidence_scores) > 0.7:
            # Single strong signal
            final_confidence = max(confidence_scores) * 0.85
            is_dually_detected = True
        else:
            # No strong signals
            final_confidence = 1.0 - avg_confidence  # Confidence it's NOT dually
            is_dually_detected = False
        
        if debug:
            print(f"Final - Signals: {positive_signals}/{total_signals}, "
                  f"Avg conf: {avg_confidence:.2f}, Final: {final_confidence:.2f}, "
                  f"Is Dually: {is_dually_detected}")
        
        return is_dually_detected, round(final_confidence, 3)
        
    except Exception as e:
        if debug:
            print(f"Error in dually detection: {e}")
        return False, 0.0


def detect_dually_batch(image_paths: list, debug: bool = False) -> Tuple[bool, float]:
    """
    Analyze multiple images of the same vehicle to detect dually.
    Combines results from all images for higher accuracy.
    
    Args:
        image_paths: List of paths to images of the same vehicle
        debug: If True, prints debug information
        
    Returns:
        Tuple[bool, float]: (is_dually, confidence_score)
    """
    if not image_paths:
        return False, 0.0
    
    results = []
    for path in image_paths:
        is_dually_result, confidence = is_dually(path, debug=debug)
        results.append((is_dually_result, confidence))
        
        if debug:
            print(f"  Image {path}: dually={is_dually_result}, conf={confidence:.2f}")
    
    # If ANY image has high-confidence dually detection, consider it dually
    positive_results = [(r, c) for r, c in results if r]
    negative_results = [(r, c) for r, c in results if not r]
    
    if positive_results:
        max_positive_conf = max(c for _, c in positive_results)
        avg_positive_conf = np.mean([c for _, c in positive_results])
        
        # Strong positive signal
        if max_positive_conf >= CV_HIGH_CONFIDENCE_THRESHOLD:
            return True, max_positive_conf
        
        # Multiple positive signals
        if len(positive_results) >= 2:
            return True, min(avg_positive_conf * 1.1, 0.95)
        
        # Single positive but not high confidence - uncertain
        return True, avg_positive_conf
    else:
        # No positive signals
        max_negative_conf = max(c for _, c in negative_results) if negative_results else 0.5
        return False, max_negative_conf


# Convenience function for backwards compatibility
def is_dually_simple(image_path: str, debug: bool = False) -> bool:
    """
    Simple boolean interface for backwards compatibility.
    Returns True if dually is detected with reasonable confidence.
    """
    is_dually_result, confidence = is_dually(image_path, debug=debug)
    return is_dually_result and confidence >= 0.5
