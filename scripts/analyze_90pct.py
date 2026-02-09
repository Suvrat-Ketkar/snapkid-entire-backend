
import json
import csv

# Load old results (with 70% threshold)
with open('results/hybrid_results_70pct.json', 'w') as f:
    # First, let's check what we have
    pass

# Actually, let's just analyze the current hybrid_results.json
with open('results/hybrid_results.json', 'r') as f:
    current_data = json.load(f)

# Calculate statistics
total_images = len(current_data)
total_matched_students = sum(len(r.get('ai_metadata', {}).get('matched_students', [])) for r in current_data)
avg_matches_per_image = total_matched_students / total_images if total_images > 0 else 0

# Count images by match count
match_distribution = {}
for r in current_data:
    count = len(r.get('ai_metadata', {}).get('matched_students', []))
    match_distribution[count] = match_distribution.get(count, 0) + 1

print(f"=== HYBRID_LOCAL Results (90% Threshold) ===")
print(f"Total Images: {total_images}")
print(f"Total Student Matches: {total_matched_students}")
print(f"Average Matches per Image: {avg_matches_per_image:.2f}")
print(f"\nMatch Distribution:")
for count in sorted(match_distribution.keys()):
    print(f"  {count} matches: {match_distribution[count]} images")

# Export new CSV with different name
csv_file = 'results/benchmark_comparison_90pct.csv'

with open(csv_file, 'w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    
    # Header
    writer.writerow([
        'Image',
        'Status',
        'Processing_Time_Sec',
        'Faces_Detected',
        'Is_Blurred',
        'Blur_Score_Avg',
        'Crying_Detected',
        'Matched_Students_Count'
    ])
    
    # Data rows
    for r in current_data:
        meta = r.get('ai_metadata', {})
        blur_scores = meta.get('local_blur_scores', [])
        blur_avg = round(sum(blur_scores) / len(blur_scores), 2) if blur_scores else 'N/A'
        
        writer.writerow([
            r.get('image'),
            r.get('status'),
            round(r.get('processing_time_seconds', 0), 2),
            r.get('faces_detected'),
            r.get('is_blurred'),
            blur_avg,
            r.get('crying_detected'),
            len(meta.get('matched_students', []))
        ])

print(f"\nCSV exported to {csv_file}")
