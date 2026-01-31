"""Local face detection using SCRFD (InsightFace 0.7.x).

Provides Rekognition-compatible output format for seamless integration.
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
import cv2

logger = logging.getLogger(__name__)

# Lazy import to avoid loading heavy models at startup
_face_analyzer = None


def _get_face_analyzer(model_name: str = "buffalo_sc", det_size: int = 640):
    """Lazy-load the InsightFace analyzer (singleton pattern)."""
    global _face_analyzer
    
    if _face_analyzer is not None:
        return _face_analyzer
        
    try:
        from insightface.app import FaceAnalysis
        
        logger.info(f"Loading InsightFace model: {model_name} (det_size={det_size})")
        
        # InsightFace 0.7.x API
        _face_analyzer = FaceAnalysis(
            name=model_name, 
            providers=['CPUExecutionProvider'],
            allowed_modules=['detection']  # Only load detection (faster, less memory)
        )
        _face_analyzer.prepare(ctx_id=-1, det_size=(det_size, det_size))
        
        logger.info(f"InsightFace model '{model_name}' loaded successfully")
        return _face_analyzer
        
    except ImportError:
        logger.error("InsightFace not installed. Run: pip install insightface onnxruntime")
        raise
    except Exception as e:
        logger.error(f"Failed to load InsightFace model: {e}")
        raise


class LocalFaceDetector:
    """
    Face detection using SCRFD model via InsightFace 0.7.x.
    
    Output format matches AWS Rekognition detect_faces() for compatibility.
    
    Example output:
    [
        {
            'BoundingBox': {'Left': 0.1, 'Top': 0.2, 'Width': 0.3, 'Height': 0.4},
            'Confidence': 99.5,
            'Landmarks': [{'Type': 'eyeLeft', 'X': 0.15, 'Y': 0.25}, ...],
        }
    ]
    """
    
    def __init__(self, model_name: str = "buffalo_sc", det_size: int = 640):
        """
        Initialize the face detector.
        
        Args:
            model_name: InsightFace model name. Options:
                - "buffalo_sc": Lightweight SCRFD (recommended for CPU)
                - "buffalo_s": Small model
                - "buffalo_m": Medium model  
                - "buffalo_l": Large, most accurate
            det_size: Detection size (320, 480, 640, 800). Larger = more accurate but slower.
        """
        self.model_name = model_name
        self.det_size = det_size
        self._analyzer = None
    
    def _ensure_loaded(self):
        """Ensure model is loaded (lazy initialization)."""
        if self._analyzer is None:
            self._analyzer = _get_face_analyzer(self.model_name, self.det_size)
    
    def detect_faces_from_bytes(self, image_bytes: bytes) -> Tuple[List[Dict[str, Any]], np.ndarray]:
        """
        Detect faces from image bytes.
        
        Args:
            image_bytes: Raw image bytes (JPEG/PNG)
            
        Returns:
            Tuple of:
                - List of face details in Rekognition-compatible format
                - Original image as numpy array (for cropping)
        """
        # Decode image
        nparr = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if image is None:
            logger.error("Failed to decode image")
            return [], None
        
        return self.detect_faces(image), image
    
    def detect_faces(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Detect faces in an image.
        
        Args:
            image: BGR numpy array (OpenCV format)
            
        Returns:
            List of face details in Rekognition-compatible format
        """
        self._ensure_loaded()
        
        height, width = image.shape[:2]
        
        try:
            # Run detection
            faces = self._analyzer.get(image)
        except Exception as e:
            logger.error(f"Face detection failed: {e}")
            return []
        
        face_details = []
        for face in faces:
            # Get bounding box [x1, y1, x2, y2]
            bbox = face.bbox.astype(int)
            x1, y1, x2, y2 = bbox[:4]
            
            # Clamp values to image bounds
            x1 = max(0, min(x1, width))
            y1 = max(0, min(y1, height))
            x2 = max(0, min(x2, width))
            y2 = max(0, min(y2, height))
            
            # Convert to Rekognition format (normalized 0-1)
            bounding_box = {
                'Left': x1 / width,
                'Top': y1 / height,
                'Width': (x2 - x1) / width,
                'Height': (y2 - y1) / height
            }
            
            # Get confidence score (det_score is 0-1, convert to 0-100)
            confidence = float(face.det_score * 100)
            
            # Get landmarks (5 keypoints: left_eye, right_eye, nose, left_mouth, right_mouth)
            landmarks = []
            if face.kps is not None and len(face.kps) >= 5:
                landmark_types = ['eyeLeft', 'eyeRight', 'nose', 'mouthLeft', 'mouthRight']
                for i, (lx, ly) in enumerate(face.kps[:5]):
                    landmarks.append({
                        'Type': landmark_types[i],
                        'X': float(lx / width),
                        'Y': float(ly / height)
                    })
            
            face_detail = {
                'BoundingBox': bounding_box,
                'Confidence': confidence,
                'Landmarks': landmarks,
                # Store raw bbox for cropping (internal use, not part of Rekognition format)
                '_raw_bbox': (x1, y1, x2, y2)
            }
            
            face_details.append(face_detail)
        
        logger.debug(f"Detected {len(face_details)} faces")
        return face_details
    
    def crop_face(self, image: np.ndarray, face_detail: Dict[str, Any], 
                  margin_percent: float = 0.1) -> Optional[np.ndarray]:
        """
        Crop a face from the image using face detail.
        
        Args:
            image: Original BGR image
            face_detail: Face detail dict from detect_faces()
            margin_percent: Add margin around face (0.1 = 10%)
            
        Returns:
            Cropped face image or None if invalid
        """
        height, width = image.shape[:2]
        
        # Use raw bbox if available (more precise)
        if '_raw_bbox' in face_detail:
            x1, y1, x2, y2 = face_detail['_raw_bbox']
        else:
            # Convert from normalized bounding box
            bbox = face_detail['BoundingBox']
            x1 = int(bbox['Left'] * width)
            y1 = int(bbox['Top'] * height)
            x2 = int((bbox['Left'] + bbox['Width']) * width)
            y2 = int((bbox['Top'] + bbox['Height']) * height)
        
        # Add margin
        face_width = x2 - x1
        face_height = y2 - y1
        margin_w = int(face_width * margin_percent)
        margin_h = int(face_height * margin_percent)
        
        x1 = max(0, x1 - margin_w)
        y1 = max(0, y1 - margin_h)
        x2 = min(width, x2 + margin_w)
        y2 = min(height, y2 + margin_h)
        
        if x2 <= x1 or y2 <= y1:
            return None
        
        return image[y1:y2, x1:x2].copy()
