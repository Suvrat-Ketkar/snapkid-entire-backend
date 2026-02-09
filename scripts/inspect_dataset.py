
import os
from datasets import load_dataset

print("Loading dataset to inspect structure...")
dataset = load_dataset("WithAnyone/MultiID-Bench", split="train")

print(f"\nDataset loaded: {len(dataset)} samples")
print(f"\nFirst sample keys: {list(dataset[0].keys())}")
print(f"\nFirst sample:")
for key, value in dataset[0].items():
    print(f"  {key}: {type(value)} - {str(value)[:100]}")

# Count unique identities
print("\nAnalyzing identities...")
identities = set()
for item in dataset:
    for key in item.keys():
        if 'id' in key.lower() or 'identity' in key.lower():
            identities.add(str(item[key]))

print(f"Found {len(identities)} unique values in identity-related fields")
print(f"Sample identities: {list(identities)[:10]}")
