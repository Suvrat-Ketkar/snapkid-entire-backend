
import os
import shutil
import logging
from pathlib import Path

# Configuration
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BENCHMARKING_IMAGES_DIR = os.path.join(BASE_DIR, "Benchmarking", "data", "multiid-bench", "images")
REFERENCE_DIR = os.path.join(BASE_DIR, "Benchmarking", "reference")

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def main():
    if not os.path.exists(BENCHMARKING_IMAGES_DIR):
        logger.error(f"Benchmarking images directory not found: {BENCHMARKING_IMAGES_DIR}")
        return

    # Create reference directory if it doesn't exist
    if not os.path.exists(REFERENCE_DIR):
        os.makedirs(REFERENCE_DIR)
        logger.info(f"Created reference directory: {REFERENCE_DIR}")

    # Iterate through ID folders
    try:
        folders = sorted([f for f in os.listdir(BENCHMARKING_IMAGES_DIR) if os.path.isdir(os.path.join(BENCHMARKING_IMAGES_DIR, f))])
    except Exception as e:
        logger.error(f"Error listing directories: {e}")
        return

    processed_count = 0
    
    for folder_name in folders:
        folder_path = os.path.join(BENCHMARKING_IMAGES_DIR, folder_name)
        
        # Look for reference image (starts with 'ref')
        files = os.listdir(folder_path)
        ref_files = [f for f in files if f.lower().startswith("ref") and f.lower().endswith(('.jpg', '.jpeg', '.png'))]
        
        if ref_files:
            # Take the first one found
            ref_file = ref_files[0]
            src_path = os.path.join(folder_path, ref_file)
            
            # Destination path: {id}_ref.jpg
            file_ext = os.path.splitext(ref_file)[1]
            dest_filename = f"{folder_name}_ref{file_ext}"
            dest_path = os.path.join(REFERENCE_DIR, dest_filename)
            
            try:
                shutil.copy2(src_path, dest_path)
                logger.info(f"Copied {src_path} -> {dest_path}")
                processed_count += 1
            except Exception as e:
                logger.error(f"Failed to copy {src_path}: {e}")
        else:
            logger.warning(f"No reference image found in {folder_name}")

    logger.info(f"Processing complete. Organized {processed_count} reference images.")

if __name__ == "__main__":
    main()
