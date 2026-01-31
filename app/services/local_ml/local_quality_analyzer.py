"""Local image quality analysis using OpenCV.

Provides blur detection and quality metrics compatible with Rekognition format.
"""

import logging
from typing import Dict, Any
import numpy as np
import cv2

logger = logging.getLogger(__name__)


class LocalQualityAnalyzer:
    """
    Image quality analysis using classical CV techniques.
    
    Provides blur detection via Laplacian variance and brightness analysis.
    Output format matches AWS Rekognition Quality format.
    
    Example output:
    {
        'Sharpness': 85.5,   # 0-100, higher = sharper
        'Brightness': 70.0   # 0-100
    }
    """
    
    def __init__(self, blur_threshold: float = 100.0):
        """
        Initialize the quality analyzer.
        
        Args:
            blur_threshold: Laplacian variance threshold.
                - Below this: considered blurry
                - 100 is a reasonable default for face images
        """
        self.blur_threshold = blur_threshold
    
    def analyze_quality(self, image: np.ndarray) -> Dict[str, Any]:
        """
        Analyze image quality.
        
        Args:
            image: BGR numpy array (face crop or full image)
            
        Returns:
            Quality metrics in Rekognition-compatible format
        """
        if image is None or image.size == 0:
            return {'Sharpness': 0.0, 'Brightness': 0.0}
        
        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Calculate sharpness using Laplacian variance
        sharpness = self._calculate_sharpness(gray)
        
        # Calculate brightness
        brightness = self._calculate_brightness(gray)
        
        return {
            'Sharpness': sharpness,
            'Brightness': brightness
        }
    
    def _calculate_sharpness(self, gray: np.ndarray) -> float:
        """
        Calculate sharpness score using Laplacian variance.
        
        The Laplacian operator computes the second derivative of the image.
        Sharp images have high variance (lots of edges), blurry images have low variance.
        
        Returns:
            Sharpness score (0-100)
        """
        # Compute Laplacian
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        variance = laplacian.var()
        
        # Normalize to 0-100 scale
        # Typical range: 0-500+ for sharp images
        # We cap at variance=500 -> 100 sharpness
        sharpness = min(100.0, (variance / 500.0) * 100.0)
        
        return round(sharpness, 2)
    
    def _calculate_brightness(self, gray: np.ndarray) -> float:
        """
        Calculate brightness score.
        
        Returns:
            Brightness score (0-100)
        """
        # Mean pixel value (0-255) -> normalize to 0-100
        mean_brightness = np.mean(gray)
        brightness = (mean_brightness / 255.0) * 100.0
        
        return round(brightness, 2)
    
    def is_blurred(self, image: np.ndarray, threshold: float = None) -> tuple[bool, float]:
        """
        Check if image is blurred.
        
        Args:
            image: BGR numpy array
            threshold: Custom threshold (uses instance default if None)
            
        Returns:
            Tuple of (is_blurred, sharpness_score)
        """
        if threshold is None:
            threshold = self.blur_threshold
        
        quality = self.analyze_quality(image)
        sharpness = quality['Sharpness']
        
        # Convert threshold from Laplacian variance to normalized score
        # Default threshold=100 variance -> 20 on our 0-100 scale
        normalized_threshold = (threshold / 500.0) * 100.0
        
        is_blur = sharpness < normalized_threshold
        
        logger.debug(f"Blur check: sharpness={sharpness:.1f}, threshold={normalized_threshold:.1f}, blurred={is_blur}")
        
        return is_blur, sharpness
