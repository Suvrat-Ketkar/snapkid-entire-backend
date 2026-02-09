"""
merge_coco_from_files.py

Merge several COCO JSON files (full paths) into a single folder with merged
images and combined COCO annotations. This script is similar to the existing
merge tool but takes COCO json file paths directly.

Usage:
  python tools\merge_coco_from_files.py \
    "C:\path\to\a\_annotations.coco.json" \
    "C:\path\to\b\_annotations.coco.json" \
    --dest "C:\...\merged_out" --out-name _annotations.merged.coco.json

It copies referenced image files (resolving relative paths against the JSON's
parent folder) into dest/images and remaps ids.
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


def merge_from_files(coco_files: List[Path], dest: Path, out_name: str):
    images_out = []
    annotations_out = []
    categories_out = []

    category_map: Dict[str, int] = {}
    next_cat_id = 1
    next_image_id = 1
    next_ann_id = 1

    dest_images_dir = dest / 'images'
    ensure_dir(dest_images_dir)

    for src_idx, coco_path in enumerate(coco_files, start=1):
        coco_path = coco_path.resolve()
        if not coco_path.exists():
            print(f"Warning: coco file not found: {coco_path} -> skipping")
            continue
        base_dir = coco_path.parent
        coco = load_coco(coco_path)

        # merge categories by name
        for cat in coco.get('categories', []):
            cname = cat.get('name')
            if cname is None:
                continue
            if cname not in category_map:
                category_map[cname] = next_cat_id
                categories_out.append({'id': next_cat_id, 'name': cname, 'supercategory': cat.get('supercategory', '')})
                next_cat_id += 1

        # copy images referenced by this coco
        img_id_map: Dict[int, int] = {}
        for img in coco.get('images', []):
            old_img_id = img['id']
            filename = Path(img.get('file_name', ''))

            candidate_paths = [base_dir / filename, base_dir / 'images' / filename, base_dir / filename.name]
            src_img_path = None
            for p in candidate_paths:
                if p.exists():
                    src_img_path = p
                    break
            if src_img_path is None:
                print(f"Warning: image file {filename} referenced in {coco_path} not found - skipping image")
                continue

            dest_name = filename.name
            if (dest_images_dir / dest_name).exists():
                dest_name = f"src{src_idx}_{old_img_id}_{dest_name}"

            shutil.copy2(src_img_path, dest_images_dir / dest_name)

            new_img = {'id': next_image_id, 'file_name': dest_name, 'width': img.get('width'), 'height': img.get('height')}
            images_out.append(new_img)
            img_id_map[old_img_id] = next_image_id
            next_image_id += 1

        # copy annotations
        for ann in coco.get('annotations', []):
            old_img_id = ann['image_id']
            if old_img_id not in img_id_map:
                continue
            old_cat_id = ann['category_id']
            # find cat name in this coco's categories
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

    combined = {'info': {'description': 'Merged COCO from files'}, 'licenses': [], 'images': images_out, 'annotations': annotations_out, 'categories': categories_out}
    out_path = dest / out_name
    with out_path.open('w', encoding='utf-8') as f:
        json.dump(combined, f, ensure_ascii=False, indent=2)

    print(f"Merged {len(images_out)} images and {len(annotations_out)} annotations into {out_path}")
    print(f"Categories: {[c['name'] for c in categories_out]}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Merge COCO json files into one folder')
    parser.add_argument('coco_files', nargs='+', help='One or more COCO json files')
    parser.add_argument('--dest', required=True, help='Destination folder')
    parser.add_argument('--out-name', default='_annotations.merged.coco.json', help='Output coco json filename')
    args = parser.parse_args()
    coco_paths = [Path(p) for p in args.coco_files]
    dest_path = Path(args.dest)
    ensure_dir(dest_path)
    merge_from_files(coco_paths, dest_path, args.out_name)
