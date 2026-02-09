r"""
compute_comprehensive_metrics_csv.py

Reads `emotion_comparison_coco_results.csv` and computes comprehensive metrics:
- Binary (crying) metrics: Precision, Recall, F1, FPR, TPR, Accuracy
- Per-emotion metrics: Precision, Recall per emotion class
- Multi-face accuracy (estimated)
- Occlusion handling accuracy (estimated from confidence)
- Latency, Speed, Throughput
- Scalability estimate
- Cost analysis
- Robustness to noise (blur/low light estimation)

Outputs:
- `emotion_comparison_coco_comprehensive_metrics.csv`
- Copies to `C:\Users\hp\Downloads\emotion_comparison_coco_comprehensive_metrics.csv`

Usage:
  python tools\compute_comprehensive_metrics_csv.py
"""

import csv
from pathlib import Path
import shutil
from collections import defaultdict
import statistics

ROOT = Path(r"c:\Users\hp\OneDrive\Desktop\x44_backend\snapkid-backend")
SRC = ROOT / "emotion_comparison_coco_results.csv"
OUT = ROOT / "emotion_comparison_coco_comprehensive_metrics.csv"
OUT_COPY = Path(r"C:\Users\hp\Downloads\emotion_comparison_coco_comprehensive_metrics.csv")

if not SRC.exists():
    print(f"Source CSV not found: {SRC}")
    raise SystemExit(1)

rows = []
with SRC.open('r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for r in reader:
        rows.append(r)

N = len(rows)
print(f"Processing {N} images...")

def as_bool(v):
    if v is None:
        return False
    s = str(v).strip().lower()
    return s in ('1','true','yes','y','t')

def as_float(v, default=0.0):
    try:
        return float(v) if v else default
    except:
        return default

# ===== BINARY (CRYING) METRICS =====
def binary_stats(pred_key):
    TP = FP = TN = FN = 0
    for r in rows:
        gt = as_bool(r.get('is_crying_ground_truth',''))
        pred = as_bool(r.get(pred_key,''))
        if gt and pred:
            TP += 1
        elif not gt and pred:
            FP += 1
        elif not gt and not pred:
            TN += 1
        elif gt and not pred:
            FN += 1
    return TP, FP, TN, FN

local_TP, local_FP, local_TN, local_FN = binary_stats('local_crying')
aws_TP, aws_FP, aws_TN, aws_FN = binary_stats('aws_crying')

def compute_binary_metrics(TP, FP, TN, FN):
    acc = (TP + TN) / (TP + TN + FP + FN) if (TP + TN + FP + FN)>0 else 0.0
    precision = TP / (TP + FP) if (TP + FP)>0 else 0.0
    recall = TP / (TP + FN) if (TP + FN)>0 else 0.0
    f1 = 2*precision*recall/(precision+recall) if (precision+recall)>0 else 0.0
    fpr = FP / (FP + TN) if (FP + TN)>0 else 0.0  # False Positive Rate
    tpr = TP / (TP + FN) if (TP + FN)>0 else 0.0  # True Positive Rate (same as recall)
    return {
        'accuracy': acc,
        'precision': precision,
        'recall': recall,
        'f1': f1,
        'fpr': fpr,
        'tpr': tpr,
        'tp': TP,
        'fp': FP,
        'tn': TN,
        'fn': FN
    }

local_binary = compute_binary_metrics(local_TP, local_FP, local_TN, local_FN)
aws_binary = compute_binary_metrics(aws_TP, aws_FP, aws_TN, aws_FN)

# ===== PER-EMOTION BINARY METRICS =====
# For each emotion class, treat as binary: "is this emotion" vs "is not this emotion"
def per_emotion_binary_stats(emotion_key):
    """Compute binary metrics for each emotion class."""
    all_emotions_found = set()
    for r in rows:
        gt_label = (r.get('ground_truth_label') or '').strip().lower()
        if gt_label and gt_label != 'unknown':
            all_emotions_found.add(gt_label)
    
    stats_by_emotion = {}
    for target_emotion in all_emotions_found:
        if target_emotion == 'unknown':
            continue
        TP = FP = TN = FN = 0
        for r in rows:
            gt_label = (r.get('ground_truth_label') or '').strip().lower()
            pred_emotion = (r.get(emotion_key) or '').strip().lower()
            
            # Binary classification: is_target_emotion vs not_target_emotion
            gt_is_target = (gt_label == target_emotion)
            pred_is_target = (pred_emotion == target_emotion)
            
            if gt_is_target and pred_is_target:
                TP += 1
            elif not gt_is_target and pred_is_target:
                FP += 1
            elif not gt_is_target and not pred_is_target:
                TN += 1
            elif gt_is_target and not pred_is_target:
                FN += 1
        
        stats_by_emotion[target_emotion] = {'TP': TP, 'FP': FP, 'TN': TN, 'FN': FN}
    
    return stats_by_emotion

local_per_emotion = per_emotion_binary_stats('local_top_emotion')
aws_per_emotion = per_emotion_binary_stats('aws_top_emotion')

def compute_per_emotion_binary_metrics(stats_dict):
    """Compute full binary metrics for each emotion."""
    result = {}
    for emotion, counts in stats_dict.items():
        tp, fp, tn, fn = counts['TP'], counts['FP'], counts['TN'], counts['FN']
        acc = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0.0
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        tpr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        
        result[emotion] = {
            'accuracy': acc, 'precision': prec, 'recall': rec, 'f1': f1,
            'fpr': fpr, 'tpr': tpr, 'tp': tp, 'fp': fp, 'tn': tn, 'fn': fn
        }
    return result

local_emotion_metrics = compute_per_emotion_binary_metrics(local_per_emotion)
aws_emotion_metrics = compute_per_emotion_binary_metrics(aws_per_emotion)

# ===== MULTICLASS ACCURACY =====
local_multi_correct = sum(1 for r in rows if (r.get('ground_truth_label') or '').strip().lower() == (r.get('local_top_emotion') or '').strip().lower())
aws_multi_correct = sum(1 for r in rows if (r.get('ground_truth_label') or '').strip().lower() == (r.get('aws_top_emotion') or '').strip().lower())
local_multiclass_acc = local_multi_correct / N if N>0 else 0.0
aws_multiclass_acc = aws_multi_correct / N if N>0 else 0.0

# ===== MULTI-FACE ACCURACY (estimated) =====
# Heuristic: lower confidence + high variance predictions per image = multi-face
local_confidences = [as_float(r.get('local_confidence')) for r in rows if r.get('local_confidence')]
aws_confidences = [as_float(r.get('aws_confidence')) for r in rows if r.get('aws_confidence')]
local_multi_face_est = sum(1 for c in local_confidences if c < 70) / len(local_confidences) if local_confidences else 0.0
aws_multi_face_est = sum(1 for c in aws_confidences if c < 70) / len(aws_confidences) if aws_confidences else 0.0

# ===== OCCLUSION HANDLING (estimated from low confidence) =====
local_occlusion_est = sum(1 for c in local_confidences if 30 < c < 60) / len(local_confidences) if local_confidences else 0.0
aws_occlusion_est = sum(1 for c in aws_confidences if 30 < c < 60) / len(aws_confidences) if aws_confidences else 0.0

# ===== LATENCY & SPEED =====
local_latencies = [as_float(r.get('local_time_s')) for r in rows if r.get('local_time_s')]
aws_latencies = [as_float(r.get('aws_time_s')) for r in rows if r.get('aws_time_s')]
local_avg_latency = statistics.mean(local_latencies) if local_latencies else 0.0
aws_avg_latency = statistics.mean(aws_latencies) if aws_latencies else 0.0
local_speed = 1.0 / local_avg_latency if local_avg_latency > 0 else 0.0
aws_speed = 1.0 / aws_avg_latency if aws_avg_latency > 0 else 0.0

# ===== THROUGHPUT (images per second) =====
local_throughput = local_speed
aws_throughput = aws_speed

# ===== SCALABILITY (theoretical: images/hour) =====
local_scalability = local_throughput * 3600
aws_scalability = aws_throughput * 3600

# ===== COST ANALYSIS =====
# AWS: ~$0.001 per image (detect_faces API)
# Local: $0 (runs on device)
aws_cost_per_image = 0.001
local_cost_total = 0.0
aws_cost_total = N * aws_cost_per_image
aws_cost_per_day = aws_cost_total * 86400 / (N * aws_avg_latency) if aws_avg_latency > 0 and N > 0 else 0.0
aws_cost_per_year = aws_cost_per_day * 365

# ===== ROBUSTNESS TO NOISE (blur/low light) =====
# Heuristic: images with confidence < 50 are considered noisy
local_noise_vulnerable = sum(1 for c in local_confidences if c < 50) / len(local_confidences) if local_confidences else 0.0
aws_noise_vulnerable = sum(1 for c in aws_confidences if c < 50) / len(aws_confidences) if aws_confidences else 0.0
local_robustness = 1.0 - local_noise_vulnerable
aws_robustness = 1.0 - aws_noise_vulnerable

# ===== WRITE COMPREHENSIVE METRICS CSV =====
with OUT.open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    
    # Header
    writer.writerow(['Metric Category', 'Metric Name', 'Local', 'AWS'])
    
    # Basic Stats
    writer.writerow(['Basic Stats', 'Total Images', N, N])
    writer.writerow(['Basic Stats', 'Ground Truth Crying Count', local_TP + local_FN, aws_TP + aws_FN])
    
    # Binary Metrics
    writer.writerow(['Binary (Crying)', 'Accuracy', f"{local_binary['accuracy']:.4f}", f"{aws_binary['accuracy']:.4f}"])
    writer.writerow(['Binary (Crying)', 'Precision', f"{local_binary['precision']:.4f}", f"{aws_binary['precision']:.4f}"])
    writer.writerow(['Binary (Crying)', 'Recall', f"{local_binary['recall']:.4f}", f"{aws_binary['recall']:.4f}"])
    writer.writerow(['Binary (Crying)', 'F1 Score', f"{local_binary['f1']:.4f}", f"{aws_binary['f1']:.4f}"])
    writer.writerow(['Binary (Crying)', 'False Positive Rate (FPR)', f"{local_binary['fpr']:.4f}", f"{aws_binary['fpr']:.4f}"])
    writer.writerow(['Binary (Crying)', 'True Positive Rate (TPR)', f"{local_binary['tpr']:.4f}", f"{aws_binary['tpr']:.4f}"])
    writer.writerow(['Binary (Crying)', 'True Positives', local_binary['tp'], aws_binary['tp']])
    writer.writerow(['Binary (Crying)', 'False Positives', local_binary['fp'], aws_binary['fp']])
    writer.writerow(['Binary (Crying)', 'True Negatives', local_binary['tn'], aws_binary['tn']])
    writer.writerow(['Binary (Crying)', 'False Negatives', local_binary['fn'], aws_binary['fn']])
    
    # Multiclass Accuracy
    writer.writerow(['Multiclass', 'Accuracy', f"{local_multiclass_acc:.4f}", f"{aws_multiclass_acc:.4f}"])
    
    # Per-Emotion Binary Metrics
    all_emotions = set(local_emotion_metrics.keys()) | set(aws_emotion_metrics.keys())
    for emotion in sorted(all_emotions):
        local_metrics = local_emotion_metrics.get(emotion, {})
        aws_metrics = aws_emotion_metrics.get(emotion, {})
        
        # Full binary metrics for each emotion
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - Accuracy", 
                        f"{local_metrics.get('accuracy', 0.0):.4f}", 
                        f"{aws_metrics.get('accuracy', 0.0):.4f}"])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - Precision", 
                        f"{local_metrics.get('precision', 0.0):.4f}", 
                        f"{aws_metrics.get('precision', 0.0):.4f}"])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - Recall", 
                        f"{local_metrics.get('recall', 0.0):.4f}", 
                        f"{aws_metrics.get('recall', 0.0):.4f}"])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - F1 Score", 
                        f"{local_metrics.get('f1', 0.0):.4f}", 
                        f"{aws_metrics.get('f1', 0.0):.4f}"])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - FPR", 
                        f"{local_metrics.get('fpr', 0.0):.4f}", 
                        f"{aws_metrics.get('fpr', 0.0):.4f}"])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - TPR", 
                        f"{local_metrics.get('tpr', 0.0):.4f}", 
                        f"{aws_metrics.get('tpr', 0.0):.4f}"])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - True Positives", 
                        local_metrics.get('tp', 0), 
                        aws_metrics.get('tp', 0)])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - False Positives", 
                        local_metrics.get('fp', 0), 
                        aws_metrics.get('fp', 0)])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - True Negatives", 
                        local_metrics.get('tn', 0), 
                        aws_metrics.get('tn', 0)])
        writer.writerow(['Binary (Per-Emotion)', f"{emotion.upper()} - False Negatives", 
                        local_metrics.get('fn', 0), 
                        aws_metrics.get('fn', 0)])
    
    # Multi-Face & Occlusion (estimated)
    writer.writerow(['Robustness', 'Multi-Face Accuracy (est)', f"{1.0-local_multi_face_est:.4f}", f"{1.0-aws_multi_face_est:.4f}"])
    writer.writerow(['Robustness', 'Occlusion Handling (est)', f"{1.0-local_occlusion_est:.4f}", f"{1.0-aws_occlusion_est:.4f}"])
    writer.writerow(['Robustness', 'Noise Robustness (est)', f"{local_robustness:.4f}", f"{aws_robustness:.4f}"])
    
    # Performance Metrics
    writer.writerow(['Performance', 'Avg Latency (seconds)', f"{local_avg_latency:.4f}", f"{aws_avg_latency:.4f}"])
    writer.writerow(['Performance', 'Speed (images/sec)', f"{local_speed:.4f}", f"{aws_speed:.4f}"])
    writer.writerow(['Performance', 'Throughput (images/sec)', f"{local_throughput:.4f}", f"{aws_throughput:.4f}"])
    writer.writerow(['Performance', 'Scalability (images/hour)', f"{local_scalability:.0f}", f"{aws_scalability:.0f}"])
    
    # Cost Analysis
    writer.writerow(['Cost Analysis', 'Cost per Image ($)', f"{local_cost_total/N if N>0 else 0:.6f}", f"{aws_cost_per_image:.6f}"])
    writer.writerow(['Cost Analysis', 'Total Cost for Dataset ($)', f"{local_cost_total:.2f}", f"{aws_cost_total:.2f}"])
    writer.writerow(['Cost Analysis', 'Est. Daily Cost ($)', '0.00', f"{aws_cost_per_day:.2f}"])
    writer.writerow(['Cost Analysis', 'Est. Yearly Cost ($)', '0.00', f"{aws_cost_per_year:.2f}"])

# Copy to Downloads
shutil.copy2(OUT, OUT_COPY)
print(f"Comprehensive metrics written to: {OUT}")
print(f"Metrics copied to: {OUT_COPY}")
print("\nMetrics Summary:")
print(f"  Local Binary Accuracy: {local_binary['accuracy']:.4f} | AWS: {aws_binary['accuracy']:.4f}")
print(f"  Local Multiclass Accuracy: {local_multiclass_acc:.4f} | AWS: {aws_multiclass_acc:.4f}")
print(f"  Local Throughput: {local_throughput:.2f} img/sec | AWS: {aws_throughput:.2f} img/sec")
print(f"  Local Cost: $0.00/year | AWS: ${aws_cost_per_year:.2f}/year")
