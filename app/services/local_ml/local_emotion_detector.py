"""Local emotion detection using HSEmotion.

Provides facial emotion recognition compatible with Rekognition format.
"""

import logging
from typing import List, Dict, Any, Tuple
import numpy as np
import cv2

logger = logging.getLogger(__name__)

# Lazy import to avoid loading heavy models at startup
_emotion_recognizer = None


def _get_emotion_recognizer(model_name: str = "enet_b0_8_best_afew"):
    """Lazy-load the emotion recognizer (singleton pattern)."""
    global _emotion_recognizer
    
    if _emotion_recognizer is None:
        try:
            from hsemotion_onnx.facial_emotions import HSEmotionRecognizer
            logger.info(f"Loading HSEmotion model: {model_name}")
            _emotion_recognizer = HSEmotionRecognizer(model_name=model_name)
            logger.info("HSEmotion model loaded successfully")
        except ImportError:
            logger.error("hsemotion-onnx not installed. Run: pip install hsemotion-onnx")
            raise
        except Exception as e:
            logger.error(f"Failed to load HSEmotion model: {e}")
            raise
    
    return _emotion_recognizer


class LocalEmotionDetector:
    """
    Emotion detection using HSEmotion (AffectNet-trained) model.
    
    Detects 8 emotions: Anger, Contempt, Disgust, Fear, Happiness, Neutral, Sadness, Surprise.
    Output format matches AWS Rekognition Emotions format.
    
    Example output:
    [
        {'Type': 'HAPPY', 'Confidence': 89.5},
        {'Type': 'SAD', 'Confidence': 5.2},
        {'Type': 'FEAR', 'Confidence': 2.1},
        ...
    ]
    """
    
    # Map HSEmotion labels to Rekognition emotion types
    EMOTION_MAP = {
        'Anger': 'ANGRY',
        'Contempt': 'CONFUSED',  # Closest Rekognition equivalent
        'Disgust': 'DISGUSTED',
        'Fear': 'FEAR',
        'Happiness': 'HAPPY',
        'Neutral': 'CALM',
        'Sadness': 'SAD',
        'Surprise': 'SURPRISED'
    }
    
    # HSEmotion emotion labels in order (from model output)
    EMOTION_LABELS = ['Anger', 'Contempt', 'Disgust', 'Fear', 
                      'Happiness', 'Neutral', 'Sadness', 'Surprise']
    
    def __init__(self, model_name: str = "enet_b0_8_best_afew", 
                 crying_threshold: float = 50.0):
        """
        Initialize the emotion detector.
        
        Args:
            model_name: HSEmotion model name. Options:
                - "enet_b0_8_best_afew": Lightweight, good accuracy (recommended)
                - "enet_b2_8": Larger, more accurate
            crying_threshold: Confidence threshold (%) for detecting crying
                (SAD or FEAR emotions above this threshold = crying)
        """
        self.model_name = model_name
        self.crying_threshold = crying_threshold
        self._recognizer = None
    
    def _ensure_loaded(self):
        """Ensure model is loaded (lazy initialization)."""
        if self._recognizer is None:
            self._recognizer = _get_emotion_recognizer(self.model_name)
    
    def detect_emotions(self, face_image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Detect emotions from a cropped face image.
        
        Args:
            face_image: BGR numpy array of cropped face
            
        Returns:
            List of emotions in Rekognition-compatible format
        """
        if face_image is None or face_image.size == 0:
            return []
        
        self._ensure_loaded()
        
        try:
            # HSEmotion expects RGB, not BGR
            face_rgb = cv2.cvtColor(face_image, cv2.COLOR_BGR2RGB)
            
            # Get emotion predictions
            emotion_label, scores = self._recognizer.predict_emotions(
                face_rgb, logits=False
            )
            
            # Convert scores to list if needed
            if isinstance(scores, np.ndarray):
                scores = scores.flatten().tolist()
            
            # Build Rekognition-compatible format
            emotions = []
            for label, score in zip(self.EMOTION_LABELS, scores):
                rekognition_type = self.EMOTION_MAP.get(label, label.upper())
                emotions.append({
                    'Type': rekognition_type,
                    'Confidence': round(float(score * 100), 2)  # Convert to 0-100
                })
            
            # Sort by confidence (highest first)
            emotions.sort(key=lambda x: x['Confidence'], reverse=True)
            
            logger.debug(f"Top emotion: {emotions[0] if emotions else 'none'}")
            return emotions
            
        except Exception as e:
            logger.error(f"Emotion detection failed: {e}")
            return []
    
    def is_crying(self, face_image: np.ndarray, 
                  threshold: float = None) -> Tuple[bool, List[Dict[str, Any]]]:
        """
        Check if the face shows signs of crying (SAD or FEAR).
        
        Args:
            face_image: BGR numpy array of cropped face
            threshold: Custom confidence threshold (uses instance default if None)
            
        Returns:
            Tuple of (is_crying, emotions_list)
        """
        if threshold is None:
            threshold = self.crying_threshold
        
        emotions = self.detect_emotions(face_image)
        
        if not emotions:
            return False, emotions
        
        # Check for SAD or FEAR above threshold
        emotions_dict = {e['Type']: e['Confidence'] for e in emotions}
        sad_conf = emotions_dict.get('SAD', 0)
        fear_conf = emotions_dict.get('FEAR', 0)
        
        is_crying = sad_conf > threshold or fear_conf > threshold
        
        if is_crying:
            logger.debug(f"Crying detected: SAD={sad_conf:.1f}%, FEAR={fear_conf:.1f}%")
        
        return is_crying, emotions
    
    def get_dominant_emotion(self, face_image: np.ndarray) -> Tuple[str, float]:
        """
        Get the dominant emotion from a face.
        
        Args:
            face_image: BGR numpy array of cropped face
            
        Returns:
            Tuple of (emotion_type, confidence)
        """
        emotions = self.detect_emotions(face_image)
        
        if not emotions:
            return 'CALM', 0.0
        
        top_emotion = emotions[0]
        return top_emotion['Type'], top_emotion['Confidence']
