
import os
import random
from pathlib import Path
from datasets import load_dataset
from PIL import Image
import shutil
import json

def download_non_overlapping_dataset():
    """
    Download 50 additional samples to data/multiid-bench/images
    Ensures no overlap with existing multiid-bench/images samples
    """
    
    # Setup paths
    existing_dir = Path(__file__).parent.parent.parent / "Benchmarking" / "multiid-bench" / "images"
    new_dir = Path(__file__).parent.parent.parent / "Benchmarking" / "data" / "multiid-bench" / "images"
    
    # Create new directory
    new_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 60)
    print("MultiID-Bench Non-Overlapping Dataset Downloader")
    print("=" * 60)
    print(f"Existing dataset: {existing_dir}")
    print(f"New dataset: {new_dir}\n")
    
    # Read existing sample IDs
    existing_ids = set()
    if existing_dir.exists():
        for folder in existing_dir.iterdir():
            if folder.is_dir():
                metadata_file = folder / "metadata.txt"
                if metadata_file.exists():
                    with open(metadata_file, 'r') as f:
                        for line in f:
                            if line.startswith("Sample ID:"):
                                sample_id = line.split(":", 1)[1].strip()
                                existing_ids.add(sample_id)
    
    print(f"Found {len(existing_ids)} existing samples to avoid\n")
    
    # Load dataset
    print("Loading dataset from Hugging Face...")
    dataset = load_dataset("WithAnyone/MultiID-Bench", split="train")
    
    print(f"Dataset loaded: {len(dataset)} total samples\n")
    
    # Filter valid samples (2+ input images and GT) that aren't already used
    valid_samples = []
    for idx, sample in enumerate(dataset):
        sample_id = sample['ID']
        if sample_id in existing_ids:
            continue
            
        input_images = sample.get('input_images', [])
        gt_image = sample.get('GT', None)
        
        if len(input_images) >= 2 and gt_image is not None:
            valid_samples.append(idx)
    
    print(f"Found {len(valid_samples)} new valid samples (excluding existing ones)")
    
    # Select 50 random samples
    num_to_download = min(50, len(valid_samples))
    selected_indices = random.sample(valid_samples, num_to_download)
    
    print(f"Downloading {num_to_download} samples\n")
    
    # Download images
    success_count = 0
    
    for idx_num, sample_idx in enumerate(selected_indices, 1):
        sample = dataset[sample_idx]
        sample_id = sample['ID']
        
        # Create folder
        sample_folder = new_dir / f"id_{idx_num:04d}"
        sample_folder.mkdir(exist_ok=True)
        
        input_images = sample['input_images']
        gt_image = sample['GT']
        
        print(f"[{idx_num}/{num_to_download}] Sample {sample_id[:12]}...")
        
        try:
            # Save images
            if isinstance(input_images[0], Image.Image):
                input_images[0].save(sample_folder / "test_1.jpg")
            
            if isinstance(input_images[1], Image.Image):
                input_images[1].save(sample_folder / "test_2.jpg")
            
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
                f.write(f"  test_1.jpg = Person A\n")
                f.write(f"  test_2.jpg = Person B\n")
                f.write(f"  ref.jpg = Both A+B\n")
            
            print(f"  ✓ Saved to {sample_folder.name}")
            success_count += 1
            
        except Exception as e:
            print(f"  ❌ Error: {e}")
            if sample_folder.exists():
                shutil.rmtree(sample_folder)
    
    print("\n" + "=" * 60)
    print(f"✓ Download Complete!")
    print(f"New dataset: {success_count} folders")
    print(f"Location: {new_dir}")
    print(f"No overlap with existing {len(existing_ids)} samples")
    print("=" * 60)

if __name__ == "__main__":
    download_non_overlapping_dataset()
