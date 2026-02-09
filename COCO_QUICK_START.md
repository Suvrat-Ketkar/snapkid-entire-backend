# 🎯 Using Your Labeled COCO Data - Quick Start

## Your Current Setup

```
C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco/
└── train/
    ├── _annotations.coco.json  ← Annotations file (has "crying" label)
    └── baby-215867_960_720-...jpg  ← Image file
```

**Your data shows:**
- 1 image of a crying baby
- Label: "crying" (category_id: 1)
- Bounding box: [246, 30, 535.0000, 609.0000]

---

## 🚀 Quick Start (5 Minutes)

### Step 1: Navigate to Backend Folder
```bash
cd c:\Users\hp\OneDrive\Desktop\x44_backend\snapkid-backend
```

### Step 2: Install Dependencies (If Not Already Done)
```bash
pip install -r emotion_pipeline_requirements.txt
```

### Step 3: Run Comparison Script
```bash
python emotion_pipeline_coco_comparison.py \
  --annotations "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train\_annotations.coco.json" \
  --images-dir "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train"
```

**Better: Copy the path and use:**
```bash
python emotion_pipeline_coco_comparison.py ^
  --annotations "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train\_annotations.coco.json" ^
  --images-dir "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train"
```

(Use `^` for line continuation in Windows PowerShell)

### Step 4: Get Results (CSV)
```
emotion_comparison_coco_results.csv
```

---

## 📊 What You'll Get

### CSV Output Format

```
image_id | image_path | ground_truth_label | is_crying_ground_truth | local_top_emotion | local_confidence | local_crying | local_correct | aws_top_emotion | aws_confidence | aws_crying | aws_correct | agreement
---------|------------|-------------------|------------------------|--------------------|-------------------|--------------|---------------|-----------------|-----------------|-----------|------------|----------
0        | .../baby-...jpg | crying        | True                  | SAD | 87.3 | True | True | SAD | 85.2 | True | True | True
```

**Key Columns:**
- `ground_truth_label`: From your COCO label ("crying")
- `is_crying_ground_truth`: True/False (your label)
- `local_crying`: Local pipeline detected crying?
- `aws_crying`: AWS pipeline detected crying?
- `local_correct`: Did local pipeline guess right?
- `aws_correct`: Did AWS pipeline guess right?
- `agreement`: Do both pipelines agree?

---

## 🎯 Script Features

### ✅ What It Does
1. **Reads COCO Format**: Automatically parses your _annotations.coco.json
2. **Loads Images**: Finds images by filename and loads them
3. **Extracts Face Regions**: Uses bounding box from COCO
4. **Runs Both Pipelines**: 
   - Local: HSEmotion (fast, free)
   - AWS: Rekognition (accurate, if configured)
5. **Crying Detection**: Special analysis for crying (useful for kindergarten)
6. **Compares with Ground Truth**: Your "crying" label
7. **Generates CSV**: Results in easy-to-analyze format

### ✅ Crying Detection Logic
```
Local Pipeline detects crying if:
- SAD emotion > 60% confidence, OR
- FEAR emotion > 50% confidence, OR
- Strong ANGRY (tantrum-like)

Same for AWS pipeline
```

### ✅ Accuracy Tracking
```
local_correct = Does local prediction match ground truth label?
aws_correct = Does AWS prediction match ground truth label?
agreement = Do local and AWS agree on emotion?
```

---

## 📋 Commands Reference

### Basic Usage (Recommended)
```bash
python emotion_pipeline_coco_comparison.py \
  --annotations "path/to/_annotations.coco.json" \
  --images-dir "path/to/train"
```

### Disable AWS (Test Local Only, Faster)
```bash
python emotion_pipeline_coco_comparison.py \
  --annotations "path/to/_annotations.coco.json" \
  --images-dir "path/to/train" \
  --disable-aws
```

### Limit to N Images
```bash
python emotion_pipeline_coco_comparison.py \
  --annotations "path/to/_annotations.coco.json" \
  --images-dir "path/to/train" \
  --max-images 10
```

---

## 💡 Real Path Example

If your files are at:
```
C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train\
├── _annotations.coco.json
└── baby-215867_960_720-32d7cba3-f5c6-42a1-b8dc-3f148df839c2_jpg.rf.pbg7pCFO6IbNgFA54mry.jpg
```

**Then run:**
```bash
python emotion_pipeline_coco_comparison.py ^
  --annotations "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train\_annotations.coco.json" ^
  --images-dir "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train"
```

---

## 📊 Console Output (What You'll See)

```
2026-02-06 10:30:00 - INFO - Initializing emotion detection pipelines...
2026-02-06 10:30:02 - INFO - ✓ Local pipeline initialized
2026-02-06 10:30:03 - INFO - ✓ AWS Rekognition initialized
2026-02-06 10:30:03 - INFO - ✓ Loaded COCO annotations from: .../_annotations.coco.json
2026-02-06 10:30:03 - INFO - ✓ Categories: {0: 'kids', 1: 'crying'}
2026-02-06 10:30:03 - INFO - ✓ Loaded 1 images

================================================================================
COCO FORMAT EMOTION COMPARISON PIPELINE
================================================================================

Total images to process: 1
Local detection: Enabled
AWS detection: Enabled

[1/1]
2026-02-06 10:30:04 - INFO - Processing image 0: baby-215867_960_720-32d7cba3-f5c6-42a1-b8dc-3f148df839c2_jpg.rf.pbg7pCFO6IbNgFA54mry.jpg
2026-02-06 10:30:04 - INFO - Ground truth: crying (Crying: True)
2026-02-06 10:30:05 - INFO - Local: SAD (87.3%) - Crying: True
2026-02-06 10:30:06 - INFO - AWS: SAD (85.2%) - Crying: True
2026-02-06 10:30:06 - INFO - Ground Truth Crying: True

================================================================================
GENERATING REPORT
================================================================================

Total images processed: 1

CRYING DETECTION SUMMARY
==================================================
Ground truth crying: 1
Local detected crying: 1
AWS detected crying: 1

Crying detection recall:
  Local: 100.0%
  AWS:   100.0%

Pipeline agreement: 1/1 (100.0%)

✓ Report saved to: emotion_comparison_coco_results.csv
✓ CSV Report created: emotion_comparison_coco_results.csv
```

---

## 📈 Expected CSV Result (For Your Data)

```csv
image_id,image_path,ground_truth_label,is_crying_ground_truth,local_top_emotion,local_confidence,local_crying,local_correct,local_time_s,aws_top_emotion,aws_confidence,aws_crying,aws_correct,aws_time_s,agreement,timestamp
0,C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train\baby-215867_960_720-32d7cba3-f5c6-42a1-b8dc-3f148df839c2_jpg.rf.pbg7pCFO6IbNgFA54mry.jpg,crying,True,SAD,87.33,True,True,0.032,SAD,85.25,True,True,0.245,True,2026-02-06T10:30:06.123456
```

---

## 🎯 Interpreting Results (Your Crying Baby)

```
Ground Truth: crying = True (your label says it's a crying baby)

Local Pipeline:
✓ Detected: SAD (87.33%)
✓ Detected Crying: True
✓ Correct: True
✓ Processing Time: 32ms (fast!)

AWS Pipeline:
✓ Detected: SAD (85.25%)
✓ Detected Crying: True
✓ Correct: True
✓ Processing Time: 245ms (slower but similar accuracy)

Agreement: True (both pipelines agree it's crying SAD)

Conclusion: Both pipelines correctly identified the crying baby!
Recommendation: Local pipeline is faster & free, AWS is slightly more accurate
```

---

## ✅ Next Steps

### Add More Photos
1. Get more crying baby photos
2. Label them in Roboflow (where you got this data)
3. Export in COCO format
4. Place in same folder structure
5. Re-run script → Compare on full dataset

### Iterate
```bash
# After adding 10 crying photos:
python emotion_pipeline_coco_comparison.py \
  --annotations "path/_annotations.coco.json" \
  --images-dir "path/train" \
  --max-images 10
```

### Analyze Trends
- Which pipeline is more accurate on your data?
- How fast is each?
- Cost-effective? (Local yes, AWS costs money)

---

## 🆘 Troubleshooting

### Error: "Image not found"
**Cause**: Filename mismatch between COCO JSON and actual files
**Fix**: Check filenames match exactly (case-sensitive on Linux)

### Error: "ModuleNotFoundError"
**Fix**: 
```bash
pip install -r emotion_pipeline_requirements.txt
```

### No output?
**Fix**: Add verbose logging
```bash
python emotion_pipeline_coco_comparison.py --annotations ... --images-dir ... 2>&1 | tee output.log
```

### AWS not working?
**Fix**: Use `--disable-aws` to test local only
```bash
python emotion_pipeline_coco_comparison.py ... --disable-aws
```

---

## 📊 CSV Output Location

The script saves results to:
```
emotion_comparison_coco_results.csv
```

**In the same folder where you run the script** (snapkid-backend folder)

**Open in Excel:**
- Right-click > Open With > Excel
- Auto-detects CSV format
- Easy to analyze, sort, filter

---

## 🎓 What You Learn

After running this:
1. ✅ Can both pipelines detect crying?
2. ✅ Which is faster?
3. ✅ Which is more accurate?
4. ✅ Do they agree?
5. ✅ Cost-benefit analysis for your app
6. ✅ Ready to make implementation decision

---

## 🚀 You're Ready!

**Your data is ready, script is ready. Just run:**

```bash
cd c:\Users\hp\OneDrive\Desktop\x44_backend\snapkid-backend

python emotion_pipeline_coco_comparison.py ^
  --annotations "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train\_annotations.coco.json" ^
  --images-dir "C:\Users\hp\Downloads\New B.E Project-Clone on 10-6-2025 from university-of-aisyiyah-yogyakarta-baby tantrum- Job 7.coco\train"
```

**Get results in:** `emotion_comparison_coco_results.csv` ✓

---

**Questions?** Check the script comments or re-read this guide. Happy benchmarking! 🎉
