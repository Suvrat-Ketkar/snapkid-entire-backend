import sys
import os
import traceback
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def verify_setup():
    print("="*60)
    print("SnapKid Local ML Verification Script")
    print("="*60)
    
    # 1. Check Python Version
    print(f"\n[1/5] Checking Python architecture...")
    print(f"Python: {sys.version}")
    is_64bits = sys.maxsize > 2**32
    print(f"Architecture: {'64-bit' if is_64bits else '32-bit'}")
    if not is_64bits:
        print("❌ ERROR: Python 32-bit detected. InsightFace requires 64-bit Python.")
        return False
    print("✅ Passed")

    # 2. Check Basic Imports
    print(f"\n[2/5] Checking basic libraries (numpy, cv2)...")
    try:
        import numpy as np
        print(f"NumPy version: {np.__version__}")
        import cv2
        print(f"OpenCV version: {cv2.__version__}")
        print("✅ Passed")
    except ImportError as e:
        print(f"❌ ERROR: Failed to import basic libraries: {e}")
        return False
    except Exception as e:
        print(f"❌ ERROR: Unexpected error importing basics: {e}")
        return False

    # 3. Check ONNX Runtime (Critical for C++ Build Tools)
    print(f"\n[3/5] Checking ONNX Runtime (C++ Build Tools dependency)...")
    try:
        import onnxruntime
        print(f"ONNX Runtime version: {onnxruntime.__version__}")
        print(f"Available Providers: {onnxruntime.get_available_providers()}")
        print("✅ Passed")
    except ImportError as e:
        print(f"❌ ERROR: Failed to import onnxruntime. This usually means Visual Studio C++ Build Tools are missing.")
        print(f"Details: {e}")
        return False
    except Exception as e:
        print(f"❌ ERROR: DLL load failed or other error. Missing C++ Redistributable?")
        print(f"Details: {e}")
        return False

    # 4. Check InsightFace
    print(f"\n[4/5] Checking InsightFace...")
    try:
        import insightface
        from insightface.app import FaceAnalysis
        print(f"InsightFace version: {insightface.__version__}")
        print("✅ Passed")
    except ImportError as e:
        print(f"❌ ERROR: Failed to import insightface: {e}")
        return False
    except Exception as e:
        print(f"❌ ERROR: Unexpected error importing insightface: {e}")
        return False

    # 5. Run Model Inference
    print(f"\n[5/5] Running Model Inference (buffalo_sc)...")
    try:
        # Initialize model
        print("Initializing FaceAnalysis (this may download models if missing)...")
        app = FaceAnalysis(name='buffalo_sc', providers=['CPUExecutionProvider'])
        app.prepare(ctx_id=-1, det_size=(640, 640))
        
        # Create dummy image (black square)
        img = np.zeros((640, 640, 3), dtype=np.uint8)
        
        # Run detection
        print("Running detection on dummy image...")
        faces = app.get(img)
        print(f"Detection successful. Found {len(faces)} faces (expected 0).")
        print("✅ Passed")
        
    except Exception as e:
        print(f"❌ ERROR: Model inference failed.")
        print(f"Details: {e}")
        print("\nPossible solutions:")
        print("1. If 'CRC check failed', delete ~/.insightface/models/buffalo_sc and try again.")
        print("2. If 'DLL load failed', install Visual C++ Redistributable 2015-2022.")
        return False

    print("\n" + "="*60)
    print("🎉 SUCCESS: Local ML environment is correctly configured!")
    print("="*60)
    return True

if __name__ == "__main__":
    try:
        success = verify_setup()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\nCancelled by user.")
        sys.exit(1)
