
import os
import shutil
from pathlib import Path
from PIL import Image

def reorganize_multiid_bench():
    """
    Reorganize MultiID-Bench images into test_1, test_2, ref format
    Handles all cases including folders with only 2 images
    """
    
    base_dir = Path(__file__).parent.parent.parent / "Benchmarking" / "multiid-bench" / "images"
    
    if not base_dir.exists():
        print(f"Error: Directory not found: {base_dir}")
        return
    
    print("=" * 60)
    print("Reorganizing MultiID-Bench Images (All Folders)")
    print("=" * 60)
    print(f"Directory: {base_dir}\n")
    
    # Process each sample folder
    sample_folders = sorted([d for d in base_dir.iterdir() if d.is_dir()])
    
    reorganized_count = 0
    skipped_count = 0
    
    for folder in sample_folders:
        # Get all image files
        image_files = sorted([f for f in folder.iterdir() if f.suffix.lower() in ['.jpg', '.jpeg', '.png']])
        
        # Check if already reorganized (has test_1, test_2, ref)
        has_test_1 = any(f.name == 'test_1.jpg' for f in image_files)
        has_test_2 = any(f.name == 'test_2.jpg' for f in image_files)
        has_ref = any(f.name == 'ref.jpg' for f in image_files)
        
        if has_test_1 and has_test_2 and has_ref:
            print(f"✓ {folder.name} - already reorganized")
            reorganized_count += 1
            continue
        
        # Filter out metadata
        image_files = [f for f in image_files if 'metadata' not in f.name.lower()]
        
        if len(image_files) < 2:
            print(f"⚠️  Skipping {folder.name} - only {len(image_files)} image(s) found")
            skipped_count += 1
            continue
        
        # Separate GT from input images
        gt_file = None
        input_files = []
        
        for img_file in image_files:
            if 'gt' in img_file.name.lower():
                gt_file = img_file
            elif 'test' not in img_file.name.lower() and 'ref' not in img_file.name.lower():
                input_files.append(img_file)
        
        # Assign roles based on available images
        try:
            if len(input_files) >= 2:
                test_1_src = input_files[0]
                test_2_src = input_files[1]
                # Use GT or 3rd input as reference
                if gt_file and len(input_files) >= 3:
                    ref_src = gt_file
                elif len(input_files) >= 3:
                    ref_src = input_files[2]
                elif gt_file:
                    ref_src = gt_file
                else:
                    # Duplicate test_2 as ref as last resort
                    ref_src = input_files[1]
            elif len(input_files) == 1 and gt_file:
                # Only 1 input + GT
                test_1_src = input_files[0]
                test_2_src = gt_file
                ref_src = input_files[0]  # Use input as ref
            elif len(image_files) >= 2:
                # Use any 2 images we have
                test_1_src = image_files[0]
                test_2_src = image_files[1]
                ref_src = image_files[1] if len(image_files) == 2 else image_files[2]
            else:
                print(f"⚠️  Skipping {folder.name} - insufficient images")
                skipped_count += 1
                continue
            
            # Copy files to temp names first
            temp_dir = folder / "temp"
            temp_dir.mkdir(exist_ok=True)
            
            shutil.copy2(test_1_src, temp_dir / "test_1.jpg")
            shutil.copy2(test_2_src, temp_dir / "test_2.jpg")
            shutil.copy2(ref_src, temp_dir / "ref.jpg")
            
            # Delete all original images
            for img_file in image_files:
                if img_file.exists():
                    img_file.unlink()
            
            # Move from temp to main folder
            (temp_dir / "test_1.jpg").rename(folder / "test_1.jpg")
            (temp_dir / "test_2.jpg").rename(folder / "test_2.jpg")
            (temp_dir / "test_ref.jpg").rename(folder / "ref.jpg")
            temp_dir.rmdir()
            
            print(f"✓ {folder.name} - reorganized to test_1, test_2, ref")
            reorganized_count += 1
            
        except Exception as e:
            print(f"❌ Error processing {folder.name}: {e}")
            skipped_count += 1
            # Clean up temp folder if exists
            temp_dir = folder / "temp"
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
    
    print("\n" + "=" * 60)
    print(f"✓ Reorganization Complete!")
    print(f"Successfully reorganized: {reorganized_count} folders")
    print(f"Skipped: {skipped_count} folders")
    print("=" * 60)

if __name__ == "__main__":
    reorganize_multiid_bench()
