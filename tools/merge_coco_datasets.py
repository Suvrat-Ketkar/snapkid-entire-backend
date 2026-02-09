"""
merge_coco_datasets.py

Merge multiple COCO-format datasets (images + _annotations.coco.json)
into a single folder with a combined COCO annotations file.

Usage:
  python tools\merge_coco_datasets.py \
    --sources "C:\path\to\dataset1" "C:\path\to\dataset2" \
    --dest "C:\path\to\merged" \
    --out-name _annotations.merged.coco.json

Behavior:
- Reads each source folder's `_annotations.coco.json` (exact name) and `train/` images (or images at root)
- Copies images into the destination `images/` subfolder, deduplicating filenames by prefixing when needed
- Re-assigns `image.id` and `annotation.id` to be globally unique
- Merges categories by name (keeps a single category list)
- Writes combined COCO JSON to the destination with the provided output name

Note: Make a backup of datasets before running.
"""

import argparse
import json
import shutil
from pathlib import Path
import os
from typing import List, Dict


def load_coco(json_path: Path) -> Dict:
    with json_path.open('r', encoding='utf-8') as f:
        return json.load(f)


def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)


def merge_datasets(sources: List[Path], dest: Path, out_name: str):
    images_out = []
    annotations_out = []
    categories_out = []

    # category name -> new id
    category_map: Dict[str, int] = {}
    next_cat_id = 1

    next_image_id = 1
    next_ann_id = 1

    dest_images_dir = dest / 'images'
    ensure_dir(dest_images_dir)

    for src_idx, src in enumerate(sources, start=1):
        src = src.resolve()
        # find annotation file (common name)
        ann_candidates = [
            src / '_annotations.coco.json',
            src / 'annotations.coco.json',
            src / 'train' / '_annotations.coco.json',
            src / 'train' / 'annotations.coco.json'
        ]
        ann_path = None
        for c in ann_candidates:
            if c.exists():
                ann_path = c
                break
        if ann_path is None:
            print(f"Warning: no annotation file found for {src} -> skipping")
            continue

        coco = load_coco(ann_path)

        # Local mapping for this file: old image id -> new image id
        img_id_map: Dict[int, int] = {}

        # Merge categories (map by name)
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

        # Copy images
        for img in coco.get('images', []):
            old_img_id = img['id']
            filename = Path(img['file_name'])

            # Possible relative paths in COCO - try common locations
            candidate_paths = [
                src / filename,
                src / 'train' / filename,
                src / 'images' / filename,
                src / filename.name
            ]
            src_img_path = None
            for p in candidate_paths:
                if p.exists():
                    src_img_path = p
                    break

            if src_img_path is None:
                print(f"Warning: image file {filename} referenced in {ann_path} not found in {src} - skipping image")
                continue

            # Ensure unique filename in dest
            dest_name = filename.name
            if (dest_images_dir / dest_name).exists():
                # prefix with source index and image id to avoid collisions
                dest_name = f"src{src_idx}_{old_img_id}_{dest_name}"

            shutil.copy2(src_img_path, dest_images_dir / dest_name)

            new_img = {
                'id': next_image_id,
                'file_name': dest_name,
                'width': img.get('width', None),
                'height': img.get('height', None)
            }
            images_out.append(new_img)
            img_id_map[old_img_id] = next_image_id
            next_image_id += 1

        # Copy annotations, remap image_id and category_id
        for ann in coco.get('annotations', []):
            old_img_id = ann['image_id']
            if old_img_id not in img_id_map:
                # this annotation's image wasn't copied (missing) — skip
                continue
            old_cat_id = ann['category_id']
            # find category name from old id
            cat_name = None
            for c in coco.get('categories', []):
                if c['id'] == old_cat_id:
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

    combined = {
        'info': {'description': 'Merged COCO dataset'},
        'licenses': [],
        'images': images_out,
        'annotations': annotations_out,
        'categories': categories_out
    }

    out_path = dest / out_name
    with out_path.open('w', encoding='utf-8') as f:
        json.dump(combined, f, ensure_ascii=False, indent=2)

    print(f"Merged {len(images_out)} images and {len(annotations_out)} annotations into {out_path}")
    print(f"Categories: {[c['name'] for c in categories_out]}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Merge multiple COCO datasets into one')
    parser.add_argument('--sources', nargs='+', required=True, help='One or more source dataset folders')
    parser.add_argument('--dest', required=True, help='Destination folder for merged dataset')
    parser.add_argument('--out-name', default='_annotations.merged.coco.json', help='Output coco json filename')

    args = parser.parse_args()

    src_paths = [Path(s) for s in args.sources]
    dest_path = Path(args.dest)
    ensure_dir(dest_path)

    merge_datasets(src_paths, dest_path, args.out_name)
