r"""
compute_metrics_csv.py

Reads `emotion_comparison_coco_results.csv`, computes:
- Binary (crying) metrics for Local and AWS: accuracy, precision, recall, f1
- Multiclass accuracy (ground_truth_label == top emotion) for Local and AWS

Outputs:
- `emotion_comparison_coco_metrics_summary.csv` (in repo)
- Copies that file to `C:\Users\hp\Downloads\emotion_comparison_coco_metrics_summary.csv`

Usage:
  python tools\compute_metrics_csv.py
"""

import csv
from pathlib import Path
import shutil

ROOT = Path(r"c:\Users\hp\OneDrive\Desktop\x44_backend\snapkid-backend")
SRC = ROOT / "emotion_comparison_coco_results.csv"
OUT = ROOT / "emotion_comparison_coco_metrics_summary.csv"
OUT_COPY = Path(r"C:\Users\hp\Downloads\emotion_comparison_coco_metrics_summary.csv")

if not SRC.exists():
    print(f"Source CSV not found: {SRC}")
    raise SystemExit(1)

rows = []
with SRC.open('r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for r in reader:
        rows.append(r)

N = len(rows)

# Helper to interpret booleans
def as_bool(v):
    if v is None:
        return False
    s = str(v).strip().lower()
    return s in ('1','true','yes','y','t')

# Binary (crying) confusion counts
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

def metrics_from_counts(TP, FP, TN, FN):
    acc = (TP + TN) / (TP + TN + FP + FN) if (TP + TN + FP + FN)>0 else 0.0
    precision = TP / (TP + FP) if (TP + FP)>0 else 0.0
    recall = TP / (TP + FN) if (TP + FN)>0 else 0.0
    f1 = 2*precision*recall/(precision+recall) if (precision+recall)>0 else 0.0
    return acc, precision, recall, f1

local_acc, local_prec, local_rec, local_f1 = metrics_from_counts(local_TP, local_FP, local_TN, local_FN)
aws_acc, aws_prec, aws_rec, aws_f1 = metrics_from_counts(aws_TP, aws_FP, aws_TN, aws_FN)

# Multiclass accuracy
local_multi_correct = 0
aws_multi_correct = 0
for r in rows:
    gt = (r.get('ground_truth_label') or '').strip().lower()
    local_pred = (r.get('local_top_emotion') or '').strip().lower()
    aws_pred = (r.get('aws_top_emotion') or '').strip().lower()
    if gt == local_pred and gt != '':
        local_multi_correct += 1
    if gt == aws_pred and gt != '':
        aws_multi_correct += 1

local_multiclass_acc = local_multi_correct / N if N>0 else 0.0
aws_multiclass_acc = aws_multi_correct / N if N>0 else 0.0

# Write metrics CSV
with OUT.open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(['metric','local','aws'])
    writer.writerow(['total_images', N, N])
    writer.writerow(['binary_TP', local_TP, aws_TP])
    writer.writerow(['binary_FP', local_FP, aws_FP])
    writer.writerow(['binary_TN', local_TN, aws_TN])
    writer.writerow(['binary_FN', local_FN, aws_FN])
    writer.writerow(['binary_accuracy', f"{local_acc:.4f}", f"{aws_acc:.4f}"])
    writer.writerow(['binary_precision', f"{local_prec:.4f}", f"{aws_prec:.4f}"])
    writer.writerow(['binary_recall', f"{local_rec:.4f}", f"{aws_rec:.4f}"])
    writer.writerow(['binary_f1', f"{local_f1:.4f}", f"{aws_f1:.4f}"])
    writer.writerow(['multiclass_accuracy', f"{local_multiclass_acc:.4f}", f"{aws_multiclass_acc:.4f}"])

# Copy to Downloads
shutil.copy2(OUT, OUT_COPY)
print(f"Metrics written to: {OUT}")
print(f"Metrics copied to: {OUT_COPY}")
