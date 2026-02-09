r"""
merge_coco_with_splits.py

Merge multiple COCO datasets (with train/test/valid splits) plus an existing
merged folder into one unified folder.

For each source dataset:
  - Looks in train/, test/, valid/ subdirectories
  - Finds _annotations.coco.json in each
  - Copies ALL images from all splits

Usage:
  python tools\merge_coco_with_splits.py \
    --base merged_user_combined \
    --sources "C:\path\to\dataset1" "C:\path\to\dataset2" \
    --dest merged_user_combined_all \
    --out-name _annotations.merged.coco.json
"""

import argparse
import json
import shutil
from pathlib import Path
from typing import List, Dict


def load_coco(json_path: Path) -> Dict:
    with json_path.open('r', encoding='utf-8') as f:
        return json.load(f)


def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)


def merge_with_splits(base_path: Path, source_paths: List[Path], dest: Path, out_name: str):
    """
    Merge a base dataset folder with multiple source dataset folders
    (each having train/test/valid splits).
    """
    images_out = []
    annotations_out = []
    categories_out = []

    category_map: Dict[str, int] = {}
    next_cat_id = 1
    next_image_id = 1
    next_ann_id = 1

    dest_images_dir = dest / 'images'
    ensure_dir(dest_images_dir)

    # First, merge base folder (already merged)
    all_paths = [base_path] + source_paths
    
    for dataset_idx, dataset_path in enumerate(all_paths, start=1):
        dataset_path = dataset_path.resolve()
        
        if dataset_idx == 1:
            # Base folder - look for _annotations.merged.coco.json at root
            print(f"[Dataset {dataset_idx}] Processing base folder: {dataset_path}")
            splits_to_check = [dataset_path]
        else:
            # New source folders - check train/, test/, valid/
            print(f"[Dataset {dataset_idx}] Processing source folder: {dataset_path}")
            splits_to_check = [
                dataset_path / 'train',
                dataset_path / 'test',
                dataset_path / 'valid'
            ]

        for split_path in splits_to_check:
            if not split_path.exists():
                continue
            
            # Find COCO JSON in this split
            ann_candidates = [
                split_path / '_annotations.merged.coco.json',
                split_path / '_annotations.coco.json',
                split_path / 'annotations.coco.json',
            ]
            ann_path = None
            for c in ann_candidates:
                if c.exists():
                    ann_path = c
                    break
            
            if ann_path is None:
                print(f"  Warning: no annotation JSON in {split_path} - skipping")
                continue
            
            print(f"  Found annotations: {ann_path.name}")
            coco = load_coco(ann_path)
            
            # Merge categories by name
            for cat in coco.get('categories', []):
                cname = cat.get('name')
                if cname is None:
                    continue
                if cname not in category_map:
                    category_map[cname] = next_cat_id
                    categories_out.append({
                        'id': next_cat_id,
                        'name': cname,
                        'supercategory': cat.get('supercategory', '')
                    })
                    next_cat_id += 1
            
            # Copy images and remap
            img_id_map: Dict[int, int] = {}
            for img in coco.get('images', []):
                old_img_id = img['id']
                filename = Path(img.get('file_name', ''))
                
                # Image might be in split_path or split_path/images
                candidate_paths = [split_path / filename, split_path / 'images' / filename, split_path / filename.name]
                src_img_path = None
                for p in candidate_paths:
                    if p.exists():
                        src_img_path = p
                        break
                
                if src_img_path is None:
                    print(f"    Warning: image {filename} not found - skipping")
                    continue
                
                # Destination filename (avoid collisions)
                dest_name = filename.name
                if (dest_images_dir / dest_name).exists():
                    dest_name = f"ds{dataset_idx}_sp_{'tv'.find(split_path.name[0]) if split_path.name in ['train','test','valid'] else 'x'}_{old_img_id}_{dest_name}"
                
                shutil.copy2(src_img_path, dest_images_dir / dest_name)
                
                new_img = {
                    'id': next_image_id,
                    'file_name': dest_name,
                    'width': img.get('width'),
                    'height': img.get('height')
                }
                images_out.append(new_img)
                img_id_map[old_img_id] = next_image_id
                next_image_id += 1
            
            # Copy annotations
            for ann in coco.get('annotations', []):
                old_img_id = ann['image_id']
                if old_img_id not in img_id_map:
                    continue
                old_cat_id = ann['category_id']
                cat_name = None
                for c in coco.get('categories', []):
                    if c.get('id') == old_cat_id:
                        cat_name = c.get('name')
                        break
                if cat_name is None:
                    continue
                new_cat_id = category_map[cat_name]
                new_ann = ann.copy()
                new_ann['id'] = next_ann_id
                new_ann['image_id'] = img_id_map[old_img_id]
                new_ann['category_id'] = new_cat_id
                annotations_out.append(new_ann)
                next_ann_id += 1
    
    # Write combined COCO
    combined = {
        'info': {'description': 'Merged COCO with splits'},
        'licenses': [],
        'images': images_out,
        'annotations': annotations_out,
        'categories': categories_out
    }
    out_path = dest / out_name
    with out_path.open('w', encoding='utf-8') as f:
        json.dump(combined, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'='*60}")
    print(f"✓ Merged {len(images_out)} images and {len(annotations_out)} annotations")
    print(f"✓ Output: {out_path}")
    print(f"✓ Categories: {[c['name'] for c in categories_out]}")
    print(f"{'='*60}\n")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Merge COCO datasets with train/test/valid splits')
    parser.add_argument('--base', required=True, help='Base merged folder to extend')
    parser.add_argument('--sources', nargs='+', required=True, help='One or more new source dataset folders')
    parser.add_argument('--dest', required=True, help='Destination folder for final merged dataset')
    parser.add_argument('--out-name', default='_annotations.merged.coco.json', help='Output coco json filename')
    args = parser.parse_args()
    
    base_path = Path(args.base)
    src_paths = [Path(p) for p in args.sources]
    dest_path = Path(args.dest)
    ensure_dir(dest_path)
    
    merge_with_splits(base_path, src_paths, dest_path, args.out_name)
