
import json
import csv

# Load both benchmark results
with open('results/multiid_rekognition_results.json', 'r') as f:
    rek_results = json.load(f)

with open('results/multiid_hybrid_results.json', 'r') as f:
    hybrid_results = json.load(f)

# Create dictionaries keyed by image name
rek_dict = {r['image']: r for r in rek_results}
hybrid_dict = {r['image']: r for r in hybrid_results}

# Get all unique image names
all_images = sorted(set(list(rek_dict.keys()) + list(hybrid_dict.keys())))

# Create combined CSV
output_file = 'results/multiid_comparison.csv'

with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
    writer = csv.writer(csvfile)
    
    # Header
    writer.writerow([
        'Image',
        'Rek_Status',
        'Rek_Time(s)',
        'Rek_Faces',
        'Rek_Matched',
        'Hybrid_Status',
        'Hybrid_Time(s)',
        'Hybrid_Faces',
        'Hybrid_Matched',
        'Hybrid_Blur_Scores',
        'Hybrid_Crying',
        'Match_Agreement'
    ])
    
    # Data rows
    for img in all_images:
        rek = rek_dict.get(img, {})
        hyb = hybrid_dict.get(img, {})
        
        # Rekognition data
        rek_status = rek.get('status', 'N/A')
        rek_time = rek.get('processing_time_seconds', 0)
        rek_meta = rek.get('ai_metadata', {})
        rek_faces = rek_meta.get('faces_detected', 0)
        rek_matched_ids = rek_meta.get('matched_student_ids', [])
        rek_matched = len(rek_matched_ids) if rek_matched_ids else 0
        
        # Hybrid data
        hyb_status = hyb.get('status', 'N/A')
        hyb_time = hyb.get('processing_time_seconds', 0)
        hyb_meta = hyb.get('ai_metadata', {})
        hyb_faces = hyb_meta.get('local_faces_detected', 0)
        hyb_matched_ids = hyb_meta.get('matched_student_ids', [])
        hyb_matched = len(hyb_matched_ids) if hyb_matched_ids else 0
        hyb_blur_scores = hyb_meta.get('local_blur_scores', [])
        hyb_crying = hyb_meta.get('crying_detected', False)
        
        # Format blur scores
        blur_str = ', '.join([f"{s:.1f}" for s in hyb_blur_scores]) if hyb_blur_scores else 'N/A'
        
        # Check if matches agree
        match_agreement = 'Yes' if rek_matched == hyb_matched else 'No'
        
        writer.writerow([
            img,
            rek_status,
            f"{rek_time:.2f}",
            rek_faces,
            rek_matched,
            hyb_status,
            f"{hyb_time:.2f}",
            hyb_faces,
            hyb_matched,
            blur_str,
            hyb_crying,
            match_agreement
        ])

print(f"CSV generated: {output_file}")
print(f"Total images: {len(all_images)}")

# Generate quick statistics
rek_avg_time = sum(r.get('processing_time_seconds', 0) for r in rek_results) / len(rek_results)
hyb_avg_time = sum(r.get('processing_time_seconds', 0) for r in hybrid_results) / len(hybrid_results)

print(f"\nAverage processing time:")
print(f"  Rekognition: {rek_avg_time:.2f}s")
print(f"  Hybrid: {hyb_avg_time:.2f}s")

# Match agreement count
agreements = sum(1 for img in all_images if len(rek_dict.get(img, {}).get('ai_metadata', {}).get('matched_student_ids', [])) == len(hybrid_dict.get(img, {}).get('ai_metadata', {}).get('matched_student_ids', [])))
print(f"\nMatch agreement: {agreements}/{len(all_images)} ({agreements/len(all_images)*100:.1f}%)")
