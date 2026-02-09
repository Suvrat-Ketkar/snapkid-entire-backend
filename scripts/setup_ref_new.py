
import os
import shutil
from pathlib import Path
import hashlib

def setup_ref_new():
    """
    Clear ref_new folder and populate with unique ref images from multiid-bench
    Uses hash-based deduplication to ensure no duplicate images
    """
    
    # Paths
    multiid_dir = Path(__file__).parent.parent.parent / "Benchmarking" / "data" / "multiid-bench" / "images"
    ref_new_dir = Path(__file__).parent.parent.parent / "Benchmarking" / "ref_new"
    
    print("=" * 60)
    print("Setting up ref_new folder")
    print("=" * 60)
    print(f"Source: {multiid_dir}")
    print(f"Destination: {ref_new_dir}\n")
    
    # Step 1: Clear ref_new folder
    if ref_new_dir.exists():
        print("Clearing existing ref_new folder...")
        shutil.rmtree(ref_new_dir)
    
    ref_new_dir.mkdir(parents=True, exist_ok=True)
    print("ref_new folder ready\n")
    
    # Step 2: Collect all ref images with hash-based deduplication
    folders = sorted([d for d in multiid_dir.iterdir() if d.is_dir()])
    
    print(f"Processing {len(folders)} identity folders...")
    
    seen_hashes = set()
    copied_count = 0
    duplicate_count = 0
    
    for folder in folders:
        ref_image = folder / "ref.jpg"
        
        if not ref_image.exists():
            continue
        
        # Calculate hash of image
        with open(ref_image, 'rb') as f:
            image_hash = hashlib.md5(f.read()).hexdigest()
        
        # Check if duplicate
        if image_hash in seen_hashes:
            print(f"  {folder.name}: DUPLICATE reference image, skipping")
            duplicate_count += 1
            continue
        
        # Copy unique image
        seen_hashes.add(image_hash)
        dest_path = ref_new_dir / f"{folder.name}_ref.jpg"
        shutil.copy2(ref_image, dest_path)
        
        copied_count += 1
    
    print("\n" + "=" * 60)
    print(f"Setup Complete!")
    print(f"Unique images copied: {copied_count}")
    print(f"Duplicates skipped: {duplicate_count}")
    print(f"Location: {ref_new_dir}")
    print("=" * 60)

if __name__ == "__main__":
    setup_ref_new()
