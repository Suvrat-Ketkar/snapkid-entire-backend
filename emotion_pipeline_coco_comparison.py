"""
Emotion Detection Pipeline Comparison - COCO Format
Compares Local (HSEmotion) vs AWS Rekognition on COCO labeled data
Focus: Crying detection for kindergarten safety

Features:
- Read COCO format annotations
- Load images from paths
- Run both emotion pipelines
- Compare vs ground truth
- Output CSV results
"""

import os
import json
import csv
import logging
import time
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, asdict
import numpy as np
import cv2
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import local services
try:
    from app.services.local_ml.local_emotion_detector import LocalEmotionDetector
    from app.services.local_ml.local_face_detector import LocalFaceDetector
    from app.core.settings import settings
    HAS_LOCAL_SERVICES = True
except ImportError:
    HAS_LOCAL_SERVICES = False
    logger.warning("Local services not available. Will use standalone models.")

try:
    import boto3
    HAS_AWS = True
except ImportError:
    HAS_AWS = False
    logger.warning("AWS not configured.")


# ============================================================================
# DATA CLASSES
# ============================================================================

@dataclass
class EmotionDetection:
    """Single emotion result."""
    emotion_type: str
    confidence: float


@dataclass
class ImageAnalysis:
    """Analysis for one image from COCO dataset."""
    image_id: int
    image_path: str
    ground_truth_label: str  # From COCO: "crying", "kids", etc.
    bbox: List[float]  # Bounding box from COCO
    
    # Local pipeline results
    local_emotions: List[Dict[str, Any]]
    local_top_emotion: str
    local_confidence: float
    local_processing_time: float
    
    # AWS pipeline results
    aws_emotions: List[Dict[str, Any]]
    aws_top_emotion: str
    aws_confidence: float
    aws_processing_time: float
    
    # Analysis
    is_crying_ground_truth: bool
    local_detected_crying: bool
    aws_detected_crying: bool
    
    local_correct: bool  # Matches ground truth
    aws_correct: bool
    agreement: bool  # Local and AWS agree
    
    timestamp: str


# ============================================================================
# COCO DATA LOADER
# ============================================================================

class COCOLoader:
    """Load and parse COCO format annotations."""
    
    def __init__(self, annotations_path: str, images_dir: str):
        """
        Initialize COCO loader.
        
        Args:
            annotations_path: Path to COCO JSON file
            images_dir: Directory containing images
        """
        self.annotations_path = Path(annotations_path)
        self.images_dir = Path(images_dir)
        self.data = None
        self.categories = {}
        self.images_map = {}
        
        self._load()
    
    def _load(self):
        """Load COCO JSON file."""
        if not self.annotations_path.exists():
            raise FileNotFoundError(f"Annotations file not found: {self.annotations_path}")
        
        with open(self.annotations_path, 'r') as f:
            self.data = json.load(f)
        
        logger.info(f"✓ Loaded COCO annotations from: {self.annotations_path}")
        
        # Build category map
        for cat in self.data.get('categories', []):
            self.categories[cat['id']] = cat['name']
        
        logger.info(f"✓ Categories: {self.categories}")
        
        # Build images map
        for img in self.data.get('images', []):
            self.images_map[img['id']] = img
        
        logger.info(f"✓ Loaded {len(self.images_map)} images")
    
    def get_annotations_for_image(self, image_id: int) -> List[Dict]:
        """Get all annotations for an image."""
        annotations = []
        for ann in self.data.get('annotations', []):
            if ann['image_id'] == image_id:
                annotations.append(ann)
        return annotations
    
    def get_image_path(self, image_id: int) -> Path:
        """Get full path to image file."""
        if image_id not in self.images_map:
            raise ValueError(f"Image ID {image_id} not found")
        
        filename = self.images_map[image_id]['file_name']
        full_path = self.images_dir / filename
        
        if not full_path.exists():
            # Try alternative name from 'extra' field
            if 'extra' in self.images_map[image_id]:
                alt_path = self.images_dir / self.images_map[image_id]['extra']['name']
                if alt_path.exists():
                    return alt_path
            
            raise FileNotFoundError(f"Image not found: {full_path}")
        
        return full_path
    
    def get_category_name(self, category_id: int) -> str:
        """Get category name from ID."""
        return self.categories.get(category_id, f"unknown_{category_id}")
    
    def get_all_image_data(self) -> List[Tuple[int, str, List[Dict]]]:
        """Get all images with their annotations.
        
        Returns:
            List of (image_id, image_path, annotations)
        """
        result = []
        for image_id in sorted(self.images_map.keys()):
            try:
                image_path = self.get_image_path(image_id)
                annotations = self.get_annotations_for_image(image_id)
                result.append((image_id, str(image_path), annotations))
            except Exception as e:
                logger.warning(f"Skipping image {image_id}: {e}")
        
        return result


# ============================================================================
# EMOTION DETECTOR WRAPPER
# ============================================================================

class UnifiedEmotionDetector:
    """Wrapper for both Local and AWS emotion detection."""
    
    def __init__(self, enable_aws: bool = True):
        """Initialize pipelines."""
        self.enable_aws = enable_aws and HAS_AWS
        self.enable_local = True
        
        logger.info("Initializing emotion detection pipelines...")
        
        # Local pipeline
        if self.enable_local:
            try:
                if HAS_LOCAL_SERVICES:
                    self.face_detector = LocalFaceDetector(
                        model_name=getattr(settings, 'LOCAL_FACE_DETECTION_MODEL', 'det_10g.onnx'),
                        det_size=getattr(settings, 'LOCAL_FACE_DETECTION_SIZE', 640)
                    )
                    self.emotion_detector = LocalEmotionDetector(
                        model_name=getattr(settings, 'LOCAL_HSEMOTION_MODEL', 'enet_b0_8_best_afew')
                    )
                else:
                    self.face_detector = LocalFaceDetector()
                    self.emotion_detector = LocalEmotionDetector()
                logger.info("✓ Local pipeline initialized")
            except Exception as e:
                logger.error(f"Failed to initialize local pipeline: {e}")
                self.enable_local = False
        
        # AWS pipeline
        if self.enable_aws:
            try:
                aws_region = os.getenv('AWS_REGION', 'us-east-1')
                self.rekognition_client = boto3.client('rekognition', region_name=aws_region)
                logger.info(f"✓ AWS Rekognition initialized (region: {aws_region})")
            except Exception as e:
                logger.error(f"Failed to initialize AWS: {e}")
                self.enable_aws = False
    
    def detect_local_emotions(self, face_image: np.ndarray) -> Tuple[List[Dict], float]:
        """Detect emotions using HSEmotion."""
        if not self.enable_local:
            return [], 0.0
        
        try:
            start_time = time.time()
            emotions = self.emotion_detector.detect_emotions(face_image)
            elapsed = time.time() - start_time
            return emotions, elapsed
        except Exception as e:
            logger.debug(f"Local emotion detection failed: {e}")
            return [], 0.0
    
    def detect_aws_emotions(self, image_bytes: bytes) -> Tuple[List[Dict], float]:
        """Detect emotions using AWS Rekognition."""
        if not self.enable_aws:
            return [], 0.0
        
        try:
            start_time = time.time()
            response = self.rekognition_client.detect_faces(
                Image={'Bytes': image_bytes},
                Attributes=['ALL']
            )
            elapsed = time.time() - start_time
            
            logger.debug(f"AWS Response: {json.dumps(response, default=str, indent=2)}")
            
            emotions = []
            if 'FaceDetails' in response and response['FaceDetails']:
                face_detail = response['FaceDetails'][0]
                logger.debug(f"Face detail: {json.dumps(face_detail, default=str, indent=2)}")
                if 'Emotions' in face_detail:
                    emotions = face_detail['Emotions']
            else:
                logger.warning(f"No faces detected in image. Response: {response}")
            
            return emotions, elapsed
        except Exception as e:
            logger.error(f"AWS emotion detection failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return [], 0.0


# ============================================================================
# CRYING DETECTION
# ============================================================================

class CryingDetector:
    """Analyze if emotion results indicate crying."""
    
    # Crying indicators (emotion types + threshold)
    CRYING_EMOTIONS = {
        'SAD': 0.60,      # Sadness above 60% = crying
        'FEAR': 0.50,     # Fear above 50% = distress
        'ANGRY': 0.70,    # Strong anger could be tantrum
    }
    
    @staticmethod
    def is_crying(emotions: List[Dict[str, Any]]) -> bool:
        """
        Determine if emotions indicate crying.
        
        Args:
            emotions: List of emotion dicts with 'Type' and 'Confidence'
        
        Returns:
            True if likely crying
        """
        if not emotions:
            return False
        
        for emotion in emotions:
            emotion_type = emotion.get('Type', '').upper()
            confidence = emotion.get('Confidence', 0)
            
            # Check against crying thresholds
            for cry_emotion, threshold in CryingDetector.CRYING_EMOTIONS.items():
                if emotion_type == cry_emotion and confidence >= threshold:
                    return True
        
        return False
    
    @staticmethod
    def crying_confidence(emotions: List[Dict[str, Any]]) -> float:
        """Calculate confidence that child is crying (0-100)."""
        if not emotions:
            return 0.0
        
        crying_score = 0.0
        
        # Check SAD (highest weight)
        for emotion in emotions:
            if emotion.get('Type') == 'SAD':
                crying_score = max(crying_score, emotion.get('Confidence', 0) * 1.2)
        
        # Check FEAR (medium weight)
        for emotion in emotions:
            if emotion.get('Type') == 'FEAR':
                crying_score = max(crying_score, emotion.get('Confidence', 0) * 1.0)
        
        return min(crying_score, 100.0)


# ============================================================================
# MAIN COMPARISON PIPELINE
# ============================================================================

class COCOComparisonPipeline:
    """Main pipeline for COCO format comparison."""
    
    def __init__(self, annotations_path: str, images_dir: str, enable_aws: bool = True):
        """Initialize pipeline."""
        self.loader = COCOLoader(annotations_path, images_dir)
        self.detector = UnifiedEmotionDetector(enable_aws=enable_aws)
        self.results: List[ImageAnalysis] = []
    
    def process_image(self, image_id: int, image_path: str, annotations: List[Dict]) -> Optional[ImageAnalysis]:
        """Process single image."""
        logger.info(f"\nProcessing image {image_id}: {Path(image_path).name}")
        
        # Load image
        image = cv2.imread(str(image_path))
        if image is None:
            logger.error(f"Failed to load image: {image_path}")
            return None
        
        # Get ground truth label
        ground_truth_label = "unknown"
        bbox = [0, 0, image.shape[1], image.shape[0]]
        is_crying_gt = False
        
        if annotations:
            ann = annotations[0]  # Take first annotation
            bbox = ann.get('bbox', bbox)
            category_id = ann.get('category_id', 0)
            ground_truth_label = self.loader.get_category_name(category_id)
            is_crying_gt = (ground_truth_label.lower() == 'crying')
        
        logger.info(f"Ground truth: {ground_truth_label} (Crying: {is_crying_gt})")
        
        # Extract face region from bounding box
        x, y, w, h = [int(float(v)) for v in bbox[:4]]
        if x < 0 or y < 0 or x + w > image.shape[1] or y + h > image.shape[0]:
            logger.warning("Bounding box out of image bounds, using full image")
            face_image = image
        else:
            face_image = image[y:y+h, x:x+w]
        
        if face_image.size == 0:
            logger.error("Invalid face region")
            return None
        
        # Local emotions
        local_emotions, local_time = self.detector.detect_local_emotions(face_image)
        local_top = local_emotions[0]['Type'] if local_emotions else "UNKNOWN"
        local_conf = local_emotions[0]['Confidence'] if local_emotions else 0.0
        
        # AWS emotions
        _, buffer = cv2.imencode('.jpg', face_image)
        aws_emotions, aws_time = self.detector.detect_aws_emotions(buffer.tobytes())
        aws_top = aws_emotions[0]['Type'] if aws_emotions else "UNKNOWN"
        aws_conf = aws_emotions[0]['Confidence'] if aws_emotions else 0.0
        
        # Crying detection
        local_crying = CryingDetector.is_crying(local_emotions)
        aws_crying = CryingDetector.is_crying(aws_emotions)
        
        logger.info(f"Local: {local_top} ({local_conf:.1f}%) - Crying: {local_crying}")
        logger.info(f"AWS:   {aws_top} ({aws_conf:.1f}%) - Crying: {aws_crying}")
        logger.info(f"Ground Truth Crying: {is_crying_gt}")
        
        # Check correctness
        local_correct = (local_top == ground_truth_label.upper()) if ground_truth_label != "unknown" else False
        aws_correct = (aws_top == ground_truth_label.upper()) if ground_truth_label != "unknown" else False
        agreement = (local_top == aws_top)
        
        analysis = ImageAnalysis(
            image_id=image_id,
            image_path=image_path,
            ground_truth_label=ground_truth_label,
            bbox=bbox,
            
            local_emotions=local_emotions,
            local_top_emotion=local_top,
            local_confidence=round(local_conf, 2),
            local_processing_time=round(local_time, 3),
            
            aws_emotions=aws_emotions,
            aws_top_emotion=aws_top,
            aws_confidence=round(aws_conf, 2),
            aws_processing_time=round(aws_time, 3),
            
            is_crying_ground_truth=is_crying_gt,
            local_detected_crying=local_crying,
            aws_detected_crying=aws_crying,
            
            local_correct=local_correct,
            aws_correct=aws_correct,
            agreement=agreement,
            
            timestamp=datetime.now().isoformat()
        )
        
        self.results.append(analysis)
        return analysis
    
    def run(self, max_images: Optional[int] = None):
        """Run full pipeline."""
        logger.info(f"\n{'='*80}")
        logger.info("COCO FORMAT EMOTION COMPARISON PIPELINE")
        logger.info(f"{'='*80}\n")
        
        # Get all images
        image_data = self.loader.get_all_image_data()
        
        if max_images:
            image_data = image_data[:max_images]
        
        logger.info(f"Total images to process: {len(image_data)}")
        logger.info(f"Local detection: {'Enabled' if self.detector.enable_local else 'Disabled'}")
        logger.info(f"AWS detection: {'Enabled' if self.detector.enable_aws else 'Disabled'}\n")
        
        # Process all images
        for idx, (image_id, image_path, annotations) in enumerate(image_data, 1):
            logger.info(f"\n[{idx}/{len(image_data)}]")
            try:
                self.process_image(image_id, image_path, annotations)
            except Exception as e:
                logger.error(f"Error processing image {image_id}: {e}")
        
        # Generate report
        self.generate_report()
    
    def generate_report(self):
        """Generate CSV report."""
        logger.info(f"\n{'='*80}")
        logger.info("GENERATING REPORT")
        logger.info(f"{'='*80}\n")
        
        if not self.results:
            logger.warning("No results to report")
            return
        
        # Console summary
        print(f"\nTotal images processed: {len(self.results)}")
        
        # Crying detection summary
        crying_gt = sum(1 for r in self.results if r.is_crying_ground_truth)
        local_crying = sum(1 for r in self.results if r.local_detected_crying)
        aws_crying = sum(1 for r in self.results if r.aws_detected_crying)
        
        print(f"\nCRYING DETECTION SUMMARY")
        print(f"{'='*50}")
        print(f"Ground truth crying: {crying_gt}")
        print(f"Local detected crying: {local_crying}")
        print(f"AWS detected crying: {aws_crying}")
        
        # Accuracy on crying
        if crying_gt > 0:
            local_crying_recall = sum(1 for r in self.results if r.is_crying_ground_truth and r.local_detected_crying) / crying_gt * 100
            aws_crying_recall = sum(1 for r in self.results if r.is_crying_ground_truth and r.aws_detected_crying) / crying_gt * 100
            print(f"\nCrying detection recall:")
            print(f"  Local: {local_crying_recall:.1f}%")
            print(f"  AWS:   {aws_crying_recall:.1f}%")
        
        # Agreement
        agreement = sum(1 for r in self.results if r.agreement)
        print(f"\nPipeline agreement: {agreement}/{len(self.results)} ({agreement/len(self.results)*100:.1f}%)")
        
        # Save CSV
        csv_path = "emotion_comparison_coco_results.csv"
        with open(csv_path, 'w', newline='') as f:
            writer = csv.writer(f)
            
            # Header
            writer.writerow([
                'image_id',
                'image_path',
                'ground_truth_label',
                'is_crying_ground_truth',
                'local_top_emotion',
                'local_confidence',
                'local_crying',
                'local_correct',
                'local_time_s',
                'aws_top_emotion',
                'aws_confidence',
                'aws_crying',
                'aws_correct',
                'aws_time_s',
                'agreement',
                'timestamp'
            ])
            
            # Data rows
            for result in self.results:
                writer.writerow([
                    result.image_id,
                    result.image_path,
                    result.ground_truth_label,
                    result.is_crying_ground_truth,
                    result.local_top_emotion,
                    result.local_confidence,
                    result.local_detected_crying,
                    result.local_correct,
                    result.local_processing_time,
                    result.aws_top_emotion,
                    result.aws_confidence,
                    result.aws_detected_crying,
                    result.aws_correct,
                    result.aws_processing_time,
                    result.agreement,
                    result.timestamp
                ])
        
        logger.info(f"✓ Report saved to: {csv_path}")
        print(f"\n✓ CSV Report created: {csv_path}")


# ============================================================================
# CLI
# ============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Emotion Detection Pipeline Comparison on COCO Format Data'
    )
    parser.add_argument('--annotations', type=str, required=True,
                       help='Path to COCO annotations JSON file')
    parser.add_argument('--images-dir', type=str, required=True,
                       help='Directory containing images')
    parser.add_argument('--max-images', type=int, default=None,
                       help='Maximum images to process')
    parser.add_argument('--disable-aws', action='store_true',
                       help='Disable AWS Rekognition')
    
    args = parser.parse_args()
    
    pipeline = COCOComparisonPipeline(
        annotations_path=args.annotations,
        images_dir=args.images_dir,
        enable_aws=not args.disable_aws
    )
    
    pipeline.run(max_images=args.max_images)
