
import json
import csv

# Load the benchmark results
with open('results/multiid_rekognition_results.json', 'r') as f:
    results = json.load(f)

# Create CSV
output_file = 'results/multiid_rekognition_results.csv'

with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
    writer = csv.writer(csvfile)
    
    # Header
    writer.writerow([
        'Image',
        'Status',
        'Processing Time (s)',
        'Faces Detected',
        'Students Matched',
        'Student IDs',
        'Success'
    ])
    
    # Data rows
    for result in results:
        image = result.get('image', 'N/A')
        status = result.get('status', 'N/A')
        processing_time = result.get('processing_time_seconds', 0)
        
        # Extract AI metadata
        ai_meta = result.get('ai_metadata', {})
        faces_detected = ai_meta.get('faces_detected', 0)
        student_ids = ai_meta.get('matched_student_ids', [])
        students_matched = len(student_ids) if student_ids else 0
        
        success = result.get('success', False)
        
        # Join student IDs
        student_ids_str = ', '.join([str(sid) for sid in student_ids]) if student_ids else ''
        
        writer.writerow([
            image,
            status,
            f"{processing_time:.2f}",
            faces_detected,
            students_matched,
            student_ids_str,
            success
        ])

print(f"CSV generated: {output_file}")
print(f"Total images processed: {len(results)}")
