
import os
import random
from pathlib import Path
from datasets import load_dataset
from PIL import Image
import shutil

def download_multiid_bench():
    """
    Download MultiID-Bench dataset with correct structure:
    - test_1.jpg: Person A alone (from input_images[0])
    - test_2.jpg: Person B alone (from input_images[1])
    - ref.jpg: Both Person A and B together (from GT)
    """
    
    # Setup paths
    base_dir = Path(__file__).parent.parent.parent / "Benchmarking" / "multiid-bench" / "images"
    
    # Clear existing data
    if base_dir.exists():
        print(f"Clearing existing data in {base_dir}...")
        shutil.rmtree(base_dir)
    
    base_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 60)
    print("MultiID-Bench Dataset Downloader (Multi-Person)")
    print("=" * 60)
    print(f"Target directory: {base_dir}")
    print("\nStructure:")
    print("  test_1.jpg = Person A alone")
    print("  test_2.jpg = Person B alone")
    print("  ref.jpg = Both A and B together\n")
    
    # Load dataset
    print("Loading dataset from Hugging Face...")
    dataset = load_dataset("WithAnyone/MultiID-Bench", split="train")
    
    print(f"Dataset loaded: {len(dataset)} total samples\n")
    
    # Filter samples that have at least 2 input images AND a GT
    valid_samples = []
    for idx, sample in enumerate(dataset):
        input_images = sample.get('input_images', [])
        gt_image = sample.get('GT', None)
        
        # We need at least 2 different people (2 input images) and a combined GT
        if len(input_images) >= 2 and gt_image is not None:
            valid_samples.append(idx)
    
    print(f"Found {len(valid_samples)} samples with 2+ people and GT image")
    
    # Select 50 random valid samples
    num_to_download = min(50, len(valid_samples))
    selected_indices = random.sample(valid_samples, num_to_download)
    
    print(f"Selecting {num_to_download} random samples\n")
    
    # Download images
    success_count = 0
    
    for idx_num, sample_idx in enumerate(selected_indices, 1):
        sample = dataset[sample_idx]
        sample_id = sample['ID']
        
        # Create folder
        sample_folder = base_dir / f"id_{idx_num:04d}"
        sample_folder.mkdir(exist_ok=True)
        
        input_images = sample['input_images']
        gt_image = sample['GT']
        
        print(f"[{idx_num}/{num_to_download}] Sample {sample_id[:12]}...")
        
        try:
            # Save images with correct mapping
            # test_1 = Person A (first input image)
            if isinstance(input_images[0], Image.Image):
                input_images[0].save(sample_folder / "test_1.jpg")
            
            # test_2 = Person B (second input image)
            if isinstance(input_images[1], Image.Image):
                input_images[1].save(sample_folder / "test_2.jpg")
            
            # ref = Both A and B together (GT image)
            if isinstance(gt_image, Image.Image):
                gt_image.save(sample_folder / "ref.jpg")
            
            # Verify all 3 files exist
            if not all((sample_folder / f).exists() for f in ["test_1.jpg", "test_2.jpg", "ref.jpg"]):
                print(f"  ❌ Failed to save all images")
                shutil.rmtree(sample_folder)
                continue
            
            # Save metadata
            metadata_path = sample_folder / "metadata.txt"
            with open(metadata_path, 'w', encoding='utf-8') as f:
                f.write(f"Sample ID: {sample_id}\n")
                f.write(f"Task Type: {sample.get('task_type', 'N/A')}\n")
                f.write(f"Num Persons: {sample.get('num_persons', 'N/A')}\n")
                f.write(f"Prompt: {sample.get('prompt', 'N/A')[:100]}...\n\n")
                f.write(f"Image Mapping:\n")
                f.write(f"  test_1.jpg = Person A (from input_0)\n")
                f.write(f"  test_2.jpg = Person B (from input_1)\n")
                f.write(f"  ref.jpg = Both A+B (from GT)\n")
            
            print(f"  ✓ Saved to {sample_folder.name}")
            success_count += 1
            
        except Exception as e:
            print(f"  ❌ Error: {e}")
            if sample_folder.exists():
                shutil.rmtree(sample_folder)
    
    print("\n" + "=" * 60)
    print(f"✓ Download Complete!")
    print(f"Successfully created: {success_count} folders")
    print(f"Location: {base_dir}")
    print("=" * 60)

if __name__ == "__main__":
    download_multiid_bench()
