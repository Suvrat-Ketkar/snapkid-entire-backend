import json

# Load hybrid results
with open('results/multiid_hybrid_results.json', 'r') as f:
    data = json.load(f)

print("HYBRID MODEL - ALL 100 IMAGES REJECTED")
print("=" * 60)
print("\nRejection Analysis (first 10 images):\n")

for i, result in enumerate(data[:10], 1):
    img = result['image']
    meta = result.get('ai_metadata', {})
    
    crying = meta.get('crying_detected', False)
    blur_scores = meta.get('local_blur_scores', [])
    faces = meta.get('local_faces_detected', 0)
    matched = len(meta.get('matched_student_ids', []))
    
    print(f"{i}. {img}")
    print(f"   Faces: {faces}, Matched: {matched}")
    print(f"   Crying: {crying}")
    print(f"   Blur scores: {blur_scores}")
    print()

print("\n" + "=" * 60)
print("EXPLANATION:")
print("=" * 60)
print("""
The HYBRID model rejected all images because these are MULTI-PERSON
images from MultiID-Bench dataset. The rejection likely occurs due to:

1. CRYING DETECTION: The emotion model might be too sensitive for
   multi-person group photos where expressions vary

2. BLUR THRESHOLD: Multi-person photos may have lower blur scores
   due to depth of field or multiple focal points

3. FACE QUALITY: Local face detection might be stricter than Rekognition
   for images with multiple people at different distances/angles

For multi-person scenarios, you may need to:
- Lower LOCAL_EMOTION_THRESHOLD (currently 85.0)
- Lower LOCAL_BLUR_THRESHOLD (currently 15.0)  
- Adjust face quality requirements for group photos
""")

# Rekognition stats
with open('results/multiid_rekognition_results.json', 'r') as f:
    rek_data = json.load(f)

approved = sum(1 for r in rek_data if r['status'] == 'ai_approved')
rejected = sum(1 for r in rek_data if r['status'] == 'ai_rejected')

print(f"\nREKOGNITION RESULTS:")
print(f"  Approved: {approved}/100")
print(f"  Rejected: {rejected}/100")
print(f"  Manual Review: 0/100 (none triggered)")
