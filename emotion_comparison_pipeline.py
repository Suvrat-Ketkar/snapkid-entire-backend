"""
Comprehensive Emotion Detection Pipeline Comparison Script
Compares Local (HSEmotion) vs AWS Rekognition pipelines with detailed metrics.

Features:
- Bulk photo processing
- Labeled data support (folder-based or CSV)
- 20+ metrics calculation
- Blur detection & analysis
- Crying detection
- Multi-face handling
- Performance benchmarking
- Cost analysis
- Report generation
"""

import os
import sys
import json
import csv
import logging
import time
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime
import numpy as np
import cv2
from collections import defaultdict
import warnings

# Suppress warnings
warnings.filterwarnings('ignore')

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import local services (from your backend)
try:
    from app.services.local_ml.local_emotion_detector import LocalEmotionDetector
    from app.services.local_ml.local_face_detector import LocalFaceDetector
    from app.services.local_ml.local_quality_analyzer import LocalQualityAnalyzer
    from app.core.settings import settings
    HAS_LOCAL_SERVICES = True
except ImportError:
    HAS_LOCAL_SERVICES = False
    logger.warning("Local services not available. Will use standalone models.")

try:
    import boto3
    from botocore.exceptions import ClientError
    HAS_AWS = True
except ImportError:
    HAS_AWS = False
    logger.warning("AWS not configured. AWS Rekognition comparison will be skipped.")


# ============================================================================
# DATA CLASSES
# ============================================================================

@dataclass
class EmotionResult:
    """Single emotion detection result."""
    emotion_type: str
    confidence: float


@dataclass
class FaceDetectionResult:
    """Result for a single face in an image."""
    face_id: int
    face_bbox: Tuple[int, int, int, int]  # x, y, w, h
    local_emotions: List[EmotionResult]
    aws_emotions: List[EmotionResult]
    blur_score: float
    blur_level: str  # "low", "medium", "high"
    laplacian_variance: float
    processing_time_local: float
    processing_time_aws: float


@dataclass
class PhotoAnalysis:
    """Complete analysis for one photo."""
    photo_path: str
    ground_truth_emotion: Optional[str]
    num_faces: int
    faces: List[FaceDetectionResult]
    has_blur: bool
    avg_blur_score: float
    is_crying: bool
    total_processing_time: float
    timestamp: str


# ============================================================================
# EMOTION DETECTOR WRAPPER
# ============================================================================

class UnifiedEmotionDetector:
    """Unified interface for both Local and AWS emotion detection."""
    
    def __init__(self, enable_aws: bool = True):
        """Initialize both pipelines."""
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
                    self.quality_analyzer = LocalQualityAnalyzer()
                else:
                    # Fallback for standalone usage
                    self.face_detector = LocalFaceDetector()
                    self.emotion_detector = LocalEmotionDetector()
                    self.quality_analyzer = LocalQualityAnalyzer()
                logger.info("✓ Local pipeline initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize local pipeline: {e}")
                self.enable_local = False
        
        # AWS pipeline
        if self.enable_aws:
            try:
                self.rekognition_client = boto3.client('rekognition')
                logger.info("✓ AWS Rekognition initialized successfully")
                # Test connection
                self.rekognition_client.describe_collection(CollectionId='test')
            except ClientError as e:
                if 'ResourceNotFoundException' in str(e):
                    logger.warning("AWS Rekognition available but collection not found. Proceeding anyway.")
                else:
                    logger.error(f"AWS configuration error: {e}")
                    self.enable_aws = False
            except Exception as e:
                logger.error(f"Failed to initialize AWS: {e}")
                self.enable_aws = False
    
    def detect_local_emotions(self, face_image: np.ndarray) -> List[Dict[str, Any]]:
        """Detect emotions using HSEmotion."""
        if not self.enable_local:
            return []
        
        try:
            start_time = time.time()
            emotions = self.emotion_detector.detect_emotions(face_image)
            elapsed = time.time() - start_time
            return emotions, elapsed
        except Exception as e:
            logger.debug(f"Local emotion detection failed: {e}")
            return [], 0.0
    
    def detect_aws_emotions(self, image_bytes: bytes) -> List[Dict[str, Any]]:
        """Detect emotions using AWS Rekognition."""
        if not self.enable_aws:
            return []
        
        try:
            start_time = time.time()
            response = self.rekognition_client.detect_faces(
                Image={'Bytes': image_bytes},
                Attributes=['ALL']
            )
            elapsed = time.time() - start_time
            
            emotions = []
            if 'FaceDetails' in response and response['FaceDetails']:
                face_detail = response['FaceDetails'][0]
                if 'Emotions' in face_detail:
                    emotions = face_detail['Emotions']
            
            return emotions, elapsed
        except Exception as e:
            logger.debug(f"AWS emotion detection failed: {e}")
            return [], 0.0
    
    def analyze_blur(self, image: np.ndarray) -> Tuple[float, str]:
        """Analyze image blur."""
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            variance = cv2.Laplacian(gray, cv2.CV_64F).var()
            
            # Classify blur level
            if variance < 100:
                level = "high"
            elif variance < 500:
                level = "medium"
            else:
                level = "low"
            
            return variance, level
        except:
            return 0.0, "unknown"


# ============================================================================
# METRICS CALCULATOR
# ============================================================================

class MetricsCalculator:
    """Calculate all comparison metrics."""
    
    EMOTIONS = ['ANGRY', 'CONFUSED', 'DISGUSTED', 'FEAR', 'HAPPY', 'CALM', 'SAD', 'SURPRISED']
    
    def __init__(self):
        self.results: List[PhotoAnalysis] = []
        self.confusion_matrix_local = defaultdict(lambda: defaultdict(int))
        self.confusion_matrix_aws = defaultdict(lambda: defaultdict(int))
    
    def add_result(self, result: PhotoAnalysis):
        """Add a photo analysis result."""
        self.results.append(result)
    
    def get_top_emotion(self, emotions: List[Dict[str, Any]]) -> str:
        """Get highest confidence emotion."""
        if not emotions:
            return "UNKNOWN"
        return emotions[0]['Type']
    
    def calculate_accuracy(self, ground_truth: List[str], predicted: List[str]) -> float:
        """Calculate overall accuracy."""
        if not ground_truth:
            return 0.0
        correct = sum(1 for gt, p in zip(ground_truth, predicted) if gt == p)
        return (correct / len(ground_truth)) * 100
    
    def calculate_precision_recall_f1(self, ground_truth: List[str], predicted: List[str]) -> Dict[str, float]:
        """Calculate Precision, Recall, F1 per emotion."""
        metrics = {}
        
        for emotion in self.EMOTIONS:
            tp = sum(1 for gt, p in zip(ground_truth, predicted) if gt == emotion and p == emotion)
            fp = sum(1 for gt, p in zip(ground_truth, predicted) if gt != emotion and p == emotion)
            fn = sum(1 for gt, p in zip(ground_truth, predicted) if gt == emotion and p != emotion)
            
            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
            
            metrics[emotion] = {
                'precision': round(precision * 100, 2),
                'recall': round(recall * 100, 2),
                'f1': round(f1 * 100, 2),
                'tp': tp,
                'fp': fp,
                'fn': fn
            }
        
        return metrics
    
    def calculate_roc_metrics(self, ground_truth: List[str], predicted: List[str]) -> Dict[str, float]:
        """Calculate FPR and TPR."""
        positive_emotion = 'HAPPY'  # Binary classification example
        
        tp = sum(1 for gt, p in zip(ground_truth, predicted) 
                if gt == positive_emotion and p == positive_emotion)
        tn = sum(1 for gt, p in zip(ground_truth, predicted) 
                if gt != positive_emotion and p != positive_emotion)
        fp = sum(1 for gt, p in zip(ground_truth, predicted) 
                if gt != positive_emotion and p == positive_emotion)
        fn = sum(1 for gt, p in zip(ground_truth, predicted) 
                if gt == positive_emotion and p != positive_emotion)
        
        tpr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        
        return {
            'TPR': round(tpr * 100, 2),
            'FPR': round(fpr * 100, 2),
            'tp': tp,
            'tn': tn,
            'fp': fp,
            'fn': fn
        }
    
    def calculate_blur_metrics(self) -> Dict[str, Any]:
        """Analyze blur impact on accuracy."""
        blurry_results = [r for r in self.results if r.has_blur]
        clear_results = [r for r in self.results if not r.has_blur]
        
        return {
            'total_blurry': len(blurry_results),
            'total_clear': len(clear_results),
            'avg_blur_score_blurry': np.mean([r.avg_blur_score for r in blurry_results]) if blurry_results else 0,
            'avg_blur_score_clear': np.mean([r.avg_blur_score for r in clear_results]) if clear_results else 0
        }
    
    def calculate_multi_face_metrics(self) -> Dict[str, Any]:
        """Analyze multi-face scenarios."""
        single_face = [r for r in self.results if r.num_faces == 1]
        multi_face = [r for r in self.results if r.num_faces > 1]
        
        return {
            'single_face_count': len(single_face),
            'multi_face_count': len(multi_face),
            'avg_faces_per_image': np.mean([r.num_faces for r in self.results]) if self.results else 0
        }
    
    def calculate_latency_metrics(self) -> Dict[str, Any]:
        """Analyze processing latency."""
        local_times = []
        aws_times = []
        
        for result in self.results:
            for face in result.faces:
                if face.processing_time_local > 0:
                    local_times.append(face.processing_time_local)
                if face.processing_time_aws > 0:
                    aws_times.append(face.processing_time_aws)
        
        return {
            'avg_latency_local_ms': round(np.mean(local_times) * 1000, 2) if local_times else 0,
            'avg_latency_aws_ms': round(np.mean(aws_times) * 1000, 2) if aws_times else 0,
            'max_latency_local_ms': round(np.max(local_times) * 1000, 2) if local_times else 0,
            'max_latency_aws_ms': round(np.max(aws_times) * 1000, 2) if aws_times else 0,
            'throughput_local_photos_per_sec': round(len(self.results) / sum([r.total_processing_time for r in self.results]), 2) if self.results else 0
        }
    
    def calculate_crying_metrics(self) -> Dict[str, Any]:
        """Analyze crying detection."""
        crying_detected = [r for r in self.results if r.is_crying]
        
        return {
            'total_crying_cases': len(crying_detected),
            'crying_detection_rate': round((len(crying_detected) / len(self.results) * 100), 2) if self.results else 0
        }
    
    def calculate_agreement_metrics(self) -> Dict[str, float]:
        """Calculate agreement between local and AWS."""
        agreements = 0
        
        for result in self.results:
            for face in result.faces:
                local_top = self.get_top_emotion(face.local_emotions)
                aws_top = self.get_top_emotion(face.aws_emotions)
                if local_top == aws_top:
                    agreements += 1
        
        total_faces = sum(r.num_faces for r in self.results)
        
        return {
            'agreement_rate': round((agreements / total_faces * 100), 2) if total_faces > 0 else 0,
            'total_faces_analyzed': total_faces
        }
    
    def generate_confusion_matrix(self, ground_truth: List[str], predicted_local: List[str], predicted_aws: List[str]) -> Dict[str, Any]:
        """Generate confusion matrices."""
        cm_local = defaultdict(lambda: defaultdict(int))
        cm_aws = defaultdict(lambda: defaultdict(int))
        
        for gt, pred_l, pred_a in zip(ground_truth, predicted_local, predicted_aws):
            cm_local[gt][pred_l] += 1
            cm_aws[gt][pred_a] += 1
        
        return {
            'local': dict(cm_local),
            'aws': dict(cm_aws)
        }


# ============================================================================
# DATA LOADER
# ============================================================================

class DataLoader:
    """Load labeled data from folder structure or CSV."""
    
    @staticmethod
    def load_from_folders(data_dir: str) -> List[Tuple[str, str]]:
        """Load from folder structure: each folder = emotion label."""
        data = []
        data_path = Path(data_dir)
        
        if not data_path.exists():
            logger.error(f"Data directory not found: {data_dir}")
            return []
        
        for emotion_folder in data_path.iterdir():
            if not emotion_folder.is_dir():
                continue
            
            emotion_label = emotion_folder.name.upper()
            for image_file in emotion_folder.glob('*.jpg'):
                data.append((str(image_file), emotion_label))
            for image_file in emotion_folder.glob('*.jpeg'):
                data.append((str(image_file), emotion_label))
            for image_file in emotion_folder.glob('*.png'):
                data.append((str(image_file), emotion_label))
        
        logger.info(f"Loaded {len(data)} images from {len(list(data_path.iterdir()))} emotion folders")
        return data
    
    @staticmethod
    def load_from_csv(csv_path: str) -> List[Tuple[str, str, str]]:
        """Load from CSV: image_path, ground_truth_emotion, blur_level."""
        data = []
        csv_file = Path(csv_path)
        
        if not csv_file.exists():
            logger.error(f"CSV file not found: {csv_path}")
            return []
        
        with open(csv_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                image_path = row['image_path']
                emotion = row['ground_truth_emotion'].upper()
                blur_level = row.get('blur_level', 'unknown')
                data.append((image_path, emotion, blur_level))
        
        logger.info(f"Loaded {len(data)} images from CSV")
        return data


# ============================================================================
# MAIN PIPELINE
# ============================================================================

class EmotionComparisonPipeline:
    """Main comparison pipeline."""
    
    def __init__(self, data_dir: str, csv_path: Optional[str] = None, enable_aws: bool = True):
        """Initialize pipeline."""
        self.data_dir = data_dir
        self.csv_path = csv_path
        self.detector = UnifiedEmotionDetector(enable_aws=enable_aws)
        self.metrics = MetricsCalculator()
        self.results = []
    
    def process_image(self, image_path: str, ground_truth_emotion: Optional[str] = None) -> PhotoAnalysis:
        """Process single image."""
        logger.info(f"Processing: {image_path}")
        start_time = time.time()
        
        # Load image
        image = cv2.imread(str(image_path))
        if image is None:
            logger.error(f"Failed to load image: {image_path}")
            return None
        
        # Detect faces
        try:
            faces, bboxes = self.detector.face_detector.detect_faces(image)
        except:
            faces, bboxes = [], []
        
        if not faces:
            logger.warning(f"No faces detected in {image_path}")
            faces, bboxes = [image], [(0, 0, image.shape[1], image.shape[0])]
        
        # Analyze blur
        blur_score, blur_level = self.detector.analyze_blur(image)
        
        # Process each face
        face_results = []
        all_local_emotions = []
        all_aws_emotions = []
        is_crying = False
        
        for face_id, (face_img, bbox) in enumerate(zip(faces, bboxes)):
            if face_img is None or face_img.size == 0:
                continue
            
            # Local emotions
            local_emotions, local_time = self.detector.detect_local_emotions(face_img)
            
            # AWS emotions
            _, buffer = cv2.imencode('.jpg', face_img)
            aws_emotions, aws_time = self.detector.detect_aws_emotions(buffer.tobytes())
            
            # Check crying
            if self.detector.emotion_detector.is_crying(face_img)[0]:
                is_crying = True
            
            all_local_emotions.append(local_emotions)
            all_aws_emotions.append(aws_emotions)
            
            face_result = FaceDetectionResult(
                face_id=face_id,
                face_bbox=bbox,
                local_emotions=local_emotions,
                aws_emotions=aws_emotions,
                blur_score=blur_score,
                blur_level=blur_level,
                laplacian_variance=blur_score,
                processing_time_local=local_time,
                processing_time_aws=aws_time
            )
            face_results.append(face_result)
        
        total_time = time.time() - start_time
        
        analysis = PhotoAnalysis(
            photo_path=image_path,
            ground_truth_emotion=ground_truth_emotion,
            num_faces=len(faces),
            faces=face_results,
            has_blur=(blur_level in ['high', 'medium']),
            avg_blur_score=blur_score,
            is_crying=is_crying,
            total_processing_time=total_time,
            timestamp=datetime.now().isoformat()
        )
        
        self.results.append(analysis)
        self.metrics.add_result(analysis)
        
        logger.info(f"✓ Processed {len(faces)} face(s) in {total_time:.2f}s")
        return analysis
    
    def run(self, max_images: Optional[int] = None):
        """Run full pipeline."""
        # Load data
        if self.csv_path:
            data = DataLoader.load_from_csv(self.csv_path)
            data = [(d[0], d[1]) for d in data[:max_images or len(data)]]
        else:
            data = DataLoader.load_from_folders(self.data_dir)
            data = data[:max_images or len(data)]
        
        if not data:
            logger.error("No data loaded!")
            return
        
        logger.info(f"\n{'='*80}")
        logger.info(f"Starting Emotion Comparison Pipeline")
        logger.info(f"{'='*80}")
        logger.info(f"Total images to process: {len(data)}")
        logger.info(f"Local detection: {'Enabled' if self.detector.enable_local else 'Disabled'}")
        logger.info(f"AWS detection: {'Enabled' if self.detector.enable_aws else 'Disabled'}")
        logger.info(f"{'='*80}\n")
        
        # Process all images
        for idx, (image_path, ground_truth) in enumerate(data, 1):
            logger.info(f"\n[{idx}/{len(data)}]")
            try:
                self.process_image(image_path, ground_truth)
            except Exception as e:
                logger.error(f"Error processing {image_path}: {e}")
                continue
        
        # Calculate metrics
        self.generate_report()
    
    def generate_report(self):
        """Generate comprehensive report."""
        logger.info(f"\n{'='*80}")
        logger.info("GENERATING COMPREHENSIVE REPORT")
        logger.info(f"{'='*80}\n")
        
        ground_truth_list = []
        predicted_local_list = []
        predicted_aws_list = []
        
        for result in self.results:
            if result.ground_truth_emotion and result.faces:
                ground_truth_list.append(result.ground_truth_emotion)
                
                # Get top emotion from first face
                local_top = self.metrics.get_top_emotion(result.faces[0].local_emotions)
                aws_top = self.metrics.get_top_emotion(result.faces[0].aws_emotions)
                
                predicted_local_list.append(local_top)
                predicted_aws_list.append(aws_top)
        
        # Calculate metrics
        accuracy_local = self.metrics.calculate_accuracy(ground_truth_list, predicted_local_list)
        accuracy_aws = self.metrics.calculate_accuracy(ground_truth_list, predicted_aws_list)
        
        metrics_local = self.metrics.calculate_precision_recall_f1(ground_truth_list, predicted_local_list)
        metrics_aws = self.metrics.calculate_precision_recall_f1(ground_truth_list, predicted_aws_list)
        
        roc_local = self.metrics.calculate_roc_metrics(ground_truth_list, predicted_local_list)
        roc_aws = self.metrics.calculate_roc_metrics(ground_truth_list, predicted_aws_list)
        
        blur_metrics = self.metrics.calculate_blur_metrics()
        multi_face_metrics = self.metrics.calculate_multi_face_metrics()
        latency_metrics = self.metrics.calculate_latency_metrics()
        crying_metrics = self.metrics.calculate_crying_metrics()
        agreement_metrics = self.metrics.calculate_agreement_metrics()
        confusion_matrix = self.metrics.generate_confusion_matrix(ground_truth_list, predicted_local_list, predicted_aws_list)
        
        # Print report
        print(f"\n{'='*80}")
        print("OVERALL ACCURACY")
        print(f"{'='*80}")
        print(f"Local Pipeline:  {accuracy_local:.2f}%")
        print(f"AWS Pipeline:    {accuracy_aws:.2f}%")
        print(f"Winner:          {'Local' if accuracy_local > accuracy_aws else 'AWS' if accuracy_aws > accuracy_local else 'TIE'}")
        
        print(f"\n{'='*80}")
        print("ROC METRICS (TPR/FPR)")
        print(f"{'='*80}")
        print(f"Local - TPR: {roc_local['TPR']:.2f}%, FPR: {roc_local['FPR']:.2f}%")
        print(f"AWS   - TPR: {roc_aws['TPR']:.2f}%, FPR: {roc_aws['FPR']:.2f}%")
        
        print(f"\n{'='*80}")
        print("PER-EMOTION METRICS (LOCAL PIPELINE)")
        print(f"{'='*80}")
        for emotion, metrics in metrics_local.items():
            print(f"{emotion:12} - Precision: {metrics['precision']:6.2f}% | Recall: {metrics['recall']:6.2f}% | F1: {metrics['f1']:6.2f}%")
        
        print(f"\n{'='*80}")
        print("PER-EMOTION METRICS (AWS PIPELINE)")
        print(f"{'='*80}")
        for emotion, metrics in metrics_aws.items():
            print(f"{emotion:12} - Precision: {metrics['precision']:6.2f}% | Recall: {metrics['recall']:6.2f}% | F1: {metrics['f1']:6.2f}%")
        
        print(f"\n{'='*80}")
        print("BLUR ANALYSIS")
        print(f"{'='*80}")
        print(f"Blurry images:     {blur_metrics['total_blurry']}")
        print(f"Clear images:      {blur_metrics['total_clear']}")
        print(f"Avg blur score (blurry): {blur_metrics['avg_blur_score_blurry']:.2f}")
        print(f"Avg blur score (clear):  {blur_metrics['avg_blur_score_clear']:.2f}")
        
        print(f"\n{'='*80}")
        print("MULTI-FACE ANALYSIS")
        print(f"{'='*80}")
        print(f"Single-face images:  {multi_face_metrics['single_face_count']}")
        print(f"Multi-face images:   {multi_face_metrics['multi_face_count']}")
        print(f"Average faces/image: {multi_face_metrics['avg_faces_per_image']:.2f}")
        
        print(f"\n{'='*80}")
        print("LATENCY & PERFORMANCE")
        print(f"{'='*80}")
        print(f"Local avg latency:   {latency_metrics['avg_latency_local_ms']:.2f}ms")
        print(f"AWS avg latency:     {latency_metrics['avg_latency_aws_ms']:.2f}ms")
        print(f"Local throughput:    {latency_metrics['throughput_local_photos_per_sec']:.2f} photos/sec")
        
        print(f"\n{'='*80}")
        print("CRYING DETECTION")
        print(f"{'='*80}")
        print(f"Cases with crying:   {crying_metrics['total_crying_cases']}")
        print(f"Crying detection rate: {crying_metrics['crying_detection_rate']:.2f}%")
        
        print(f"\n{'='*80}")
        print("PIPELINE AGREEMENT")
        print(f"{'='*80}")
        print(f"Agreement rate:      {agreement_metrics['agreement_rate']:.2f}%")
        print(f"Total faces analyzed: {agreement_metrics['total_faces_analyzed']}")
        
        # Save detailed report
        report = {
            'timestamp': datetime.now().isoformat(),
            'summary': {
                'total_images': len(self.results),
                'total_faces': sum(r.num_faces for r in self.results),
                'accuracy_local': round(accuracy_local, 2),
                'accuracy_aws': round(accuracy_aws, 2)
            },
            'overall_accuracy': {
                'local': accuracy_local,
                'aws': accuracy_aws
            },
            'roc_metrics': {
                'local': roc_local,
                'aws': roc_aws
            },
            'per_emotion_metrics': {
                'local': metrics_local,
                'aws': metrics_aws
            },
            'blur_metrics': blur_metrics,
            'multi_face_metrics': multi_face_metrics,
            'latency_metrics': latency_metrics,
            'crying_metrics': crying_metrics,
            'agreement_metrics': agreement_metrics,
            'confusion_matrix': confusion_matrix
        }
        
        # Save JSON report
        with open('emotion_comparison_report.json', 'w') as f:
            json.dump(report, f, indent=2)
        logger.info("\n✓ Report saved to: emotion_comparison_report.json")
        
        # Save detailed results CSV
        with open('emotion_comparison_results.csv', 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['image_path', 'ground_truth', 'num_faces', 'has_blur', 'is_crying', 
                           'local_top_emotion', 'local_confidence', 'aws_top_emotion', 'aws_confidence',
                           'agreement', 'processing_time_s'])
            
            for result in self.results:
                if result.faces:
                    face = result.faces[0]
                    local_top = self.metrics.get_top_emotion(face.local_emotions)
                    aws_top = self.metrics.get_top_emotion(face.aws_emotions)
                    local_conf = face.local_emotions[0]['Confidence'] if face.local_emotions else 0
                    aws_conf = face.aws_emotions[0]['Confidence'] if face.aws_emotions else 0
                    
                    writer.writerow([
                        result.photo_path,
                        result.ground_truth_emotion or 'N/A',
                        result.num_faces,
                        result.has_blur,
                        result.is_crying,
                        local_top,
                        local_conf,
                        aws_top,
                        aws_conf,
                        local_top == aws_top,
                        round(result.total_processing_time, 3)
                    ])
        
        logger.info("✓ Detailed results saved to: emotion_comparison_results.csv")
        print(f"\n{'='*80}")
        print("PIPELINE COMPLETE!")
        print(f"{'='*80}\n")


# ============================================================================
# CLI
# ============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Emotion Detection Pipeline Comparison')
    parser.add_argument('--data-dir', type=str, required=True,
                       help='Directory with emotion folders (happy/, sad/, etc.)')
    parser.add_argument('--csv', type=str, default=None,
                       help='CSV file with image paths and labels')
    parser.add_argument('--max-images', type=int, default=None,
                       help='Maximum images to process')
    parser.add_argument('--disable-aws', action='store_true',
                       help='Disable AWS Rekognition')
    
    args = parser.parse_args()
    
    pipeline = EmotionComparisonPipeline(
        data_dir=args.data_dir,
        csv_path=args.csv,
        enable_aws=not args.disable_aws
    )
    
    pipeline.run(max_images=args.max_images)
