"""
Sample script to quickly test the emotion comparison pipeline.
Run this first to verify everything is working.
"""

import sys
from pathlib import Path

def test_local_imports():
    """Test if local ML packages are available."""
    print("Testing local ML imports...")
    
    try:
        import cv2
        print("✓ OpenCV available")
    except ImportError:
        print("✗ OpenCV not found. Install: pip install opencv-python")
        return False
    
    try:
        import numpy as np
        print("✓ NumPy available")
    except ImportError:
        print("✗ NumPy not found. Install: pip install numpy")
        return False
    
    try:
        import hsemotion_onnx
        print("✓ HSEmotion available")
    except ImportError:
        print("⚠ HSEmotion not found. Install: pip install hsemotion-onnx")
        print("  (Optional: only needed for local emotion detection)")
        return True  # Not critical
    
    try:
        import insightface
        print("✓ InsightFace available")
    except ImportError:
        print("⚠ InsightFace not found. Install: pip install insightface")
        print("  (Optional: only needed for local face detection)")
        return True  # Not critical
    
    return True

def test_aws():
    """Test if AWS is configured."""
    print("\nTesting AWS configuration...")
    
    try:
        import boto3
        print("✓ Boto3 available")
        
        # Try to create client
        client = boto3.client('rekognition', region_name='us-east-1')
        print("✓ AWS client created")
        
        # Try to call a simple API
        # (This will fail if credentials are invalid, but shows connection attempt)
        try:
            client.detect_labels(Image={'Bytes': b'\x89PNG\r\n\x1a\n'})
        except Exception as e:
            if 'InvalidImageFormatException' in str(e):
                print("✓ AWS credentials configured correctly")
                return True
            elif 'NoCredentialsError' in str(e) or 'Unable to locate credentials' in str(e):
                print("⚠ AWS credentials not configured")
                print("  Set environment variables:")
                print("  export AWS_ACCESS_KEY_ID=xxx")
                print("  export AWS_SECRET_ACCESS_KEY=yyy")
                return False
            else:
                print(f"⚠ AWS error: {e}")
                return True  # Might be misconfigured region, but boto3 works
        
    except ImportError:
        print("⚠ Boto3 not found. Install: pip install boto3")
        print("  (Optional: only needed for AWS Rekognition)")
        return True  # Not critical

def test_data_structure():
    """Check if data directories exist."""
    print("\nTesting data structure...")
    
    data_dir = Path('data/labeled_photos')
    if data_dir.exists():
        print(f"✓ Data directory exists: {data_dir}")
        
        emotions = ['happy', 'sad', 'angry', 'fear', 'disgusted', 'surprised', 'neutral', 'confused']
        for emotion in emotions:
            emotion_dir = data_dir / emotion
            if emotion_dir.exists():
                count = len(list(emotion_dir.glob('*.jpg'))) + len(list(emotion_dir.glob('*.png')))
                print(f"  ✓ {emotion}/: {count} images")
            else:
                print(f"  ✗ {emotion}/: directory not found")
        
        return True
    else:
        print(f"⚠ Data directory not found: {data_dir}")
        print("  Create it with:")
        print("  mkdir -p data/labeled_photos/{happy,sad,angry,fear,disgusted,surprised,neutral,confused}")
        return True  # Not critical for testing imports

def main():
    print("=" * 80)
    print("EMOTION COMPARISON PIPELINE - QUICK TEST")
    print("=" * 80)
    print()
    
    all_ok = True
    
    # Test imports
    if not test_local_imports():
        all_ok = False
    
    # Test AWS
    aws_ok = test_aws()
    if not aws_ok:
        print("\n⚠ AWS not fully configured, but script can run with --disable-aws")
    
    # Test data
    test_data_structure()
    
    # Summary
    print("\n" + "=" * 80)
    if all_ok:
        print("✓ ALL CHECKS PASSED - Ready to run emotion_comparison_pipeline.py")
        print("\nQuick start:")
        print("  python emotion_comparison_pipeline.py --data-dir data/labeled_photos --max-images 20")
    else:
        print("⚠ SOME CHECKS FAILED - Please install missing dependencies")
        print("\nInstall all at once:")
        print("  pip install opencv-python numpy boto3")
        print("  pip install hsemotion-onnx insightface")
    print("=" * 80)

if __name__ == '__main__':
    main()
