
import json
import csv
import os

def load_results(path):
    if not os.path.exists(path):
        return []
    with open(path, 'r') as f:
        return json.load(f)

def main():
    rek_data = load_results('results/rekognition_results.json')
    hybrid_data = load_results('results/hybrid_results.json')
    
    # Create dictionaries keyed by image name
    rek_dict = {r['image']: r for r in rek_data}
    hybrid_dict = {r['image']: r for r in hybrid_data}
    
    # Get all unique image names
    all_images = sorted(set(list(rek_dict.keys()) + list(hybrid_dict.keys())))
    
    # Prepare CSV
    csv_file = 'results/benchmark_comparison.csv'
    
    with open(csv_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Header
        writer.writerow([
            'Image',
            'Rek_Status',
            'Rek_Processing_Time_Sec',
            'Rek_Faces_Detected',
            'Rek_Is_Blurred',
            'Rek_Crying_Detected',
            'Hybrid_Status',
            'Hybrid_Processing_Time_Sec',
            'Hybrid_Faces_Detected',
            'Hybrid_Is_Blurred',
            'Hybrid_Blur_Score',
            'Hybrid_Crying_Detected',
            'Hybrid_Matched_Students_Count'
        ])
        
        # Data rows
        for img in all_images:
            rek = rek_dict.get(img, {})
            hyb = hybrid_dict.get(img, {})
            
            # Extract Hybrid blur score (first face)
            hyb_meta = hyb.get('ai_metadata', {})
            hyb_blur_scores = hyb_meta.get('local_blur_scores', [])
            hyb_blur_score_avg = round(sum(hyb_blur_scores) / len(hyb_blur_scores), 2) if hyb_blur_scores else 'N/A'
            
            hyb_matched = len(hyb_meta.get('matched_students', []))
            
            writer.writerow([
                img,
                rek.get('status', 'N/A'),
                round(rek.get('processing_time_seconds', 0), 2) if rek else 'N/A',
                rek.get('faces_detected', 'N/A'),
                rek.get('is_blurred', 'N/A'),
                rek.get('crying_detected', 'N/A'),
                hyb.get('status', 'N/A'),
                round(hyb.get('processing_time_seconds', 0), 2) if hyb else 'N/A',
                hyb.get('faces_detected', 'N/A'),
                hyb.get('is_blurred', 'N/A'),
                hyb_blur_score_avg,
                hyb.get('crying_detected', 'N/A'),
                hyb_matched if hyb else 'N/A'
            ])
    
    print(f"CSV exported to {csv_file}")

if __name__ == "__main__":
    main()
