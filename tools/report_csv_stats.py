import csv
import shutil
from pathlib import Path

src = Path(r"c:\Users\hp\OneDrive\Desktop\x44_backend\snapkid-backend\emotion_comparison_coco_results.csv")
dest = Path(r"c:\Users\hp\Downloads\emotion_comparison_coco_results.csv")

if not src.exists():
    print(f"Source CSV not found: {src}")
    raise SystemExit(1)

shutil.copy2(src, dest)
print(f"CSV copied to: {dest}\n")

with src.open('r', encoding='utf-8') as f:
    reader = list(csv.DictReader(f))

total = len(reader)
gtCry = sum(1 for r in reader if r.get('is_crying_ground_truth','').lower()=='true')
localCry = sum(1 for r in reader if r.get('local_crying','').lower()=='true')
awsCry = sum(1 for r in reader if r.get('aws_crying','').lower()=='true')
agreement = sum(1 for r in reader if r.get('agreement','').lower()=='true')

print(f"Total images: {total}")
print(f"Ground truth crying: {gtCry}")
print(f"Local detected crying: {localCry}")
print(f"AWS detected crying: {awsCry}")
print(f"Pipeline agreement (count): {agreement}")
print()
print("First 10 rows:")
print("Image,ground_truth_label,local_top_emotion,local_confidence,local_crying,aws_top_emotion,aws_confidence,aws_crying,agreement")
for r in reader[:10]:
    image = Path(r.get('image_path','')).name
    print(f"{image},{r.get('ground_truth_label')},{r.get('local_top_emotion')},{r.get('local_confidence')},{r.get('local_crying')},{r.get('aws_top_emotion')},{r.get('aws_confidence')},{r.get('aws_crying')},{r.get('agreement')}")

print(f"\nCopied CSV is at: {dest}")
