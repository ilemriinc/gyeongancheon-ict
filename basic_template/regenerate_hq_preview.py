#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GeoTIFF → 고품질 Preview PNG 재생성
원본 .SAFE 없이 processed/*.tif에서 고화질 Preview 생성
"""

import sys
import numpy as np
from pathlib import Path
from PIL import Image
import rasterio

def regenerate_preview(tif_path, preview_dir, max_size=2000):
    """
    GeoTIFF → 고품질 RGBA PNG
    
    Args:
        tif_path: processed/*.tif 경로
        preview_dir: preview 저장 폴더
        max_size: 최대 픽셀 (기본 2000, 원본 크기는 None)
    """
    date_str = tif_path.stem.replace('_clipped', '')
    preview_path = preview_dir / f'{date_str}_preview.png'
    
    print(f'처리 중: {tif_path.name} → {preview_path.name}')
    
    try:
        with rasterio.open(tif_path) as src:
            # 밴드 순서: B02(Blue), B03(Green), B04(Red), B05, B08
            b = src.read(1)  # B02 - Blue
            g = src.read(2)  # B03 - Green  
            r = src.read(3)  # B04 - Red
            
        def stretch(arr):
            """2-98 백분위수 스트레칭"""
            valid = arr[arr > 0]
            if len(valid) == 0:
                return np.zeros_like(arr)
            p2, p98 = np.percentile(valid, 2), np.percentile(valid, 98)
            if p98 == p2:
                p98 = p2 + 1
            return np.clip((arr - p2) / (p98 - p2), 0, 1)
        
        # RGB 스트레칭
        rgb = np.stack([stretch(r), stretch(g), stretch(b)], axis=-1)
        rgb_uint8 = (rgb * 255).astype(np.uint8)
        
        # 알파채널: 검정(nodata) → 투명
        alpha = np.where(
            (rgb_uint8[:,:,0].astype(int) + 
             rgb_uint8[:,:,1].astype(int) + 
             rgb_uint8[:,:,2].astype(int)) < 15,
            0,    # 투명
            255   # 불투명
        ).astype(np.uint8)
        
        rgba = np.dstack([rgb_uint8, alpha])
        img = Image.fromarray(rgba, mode='RGBA')
        
        # 크기 조정
        if max_size is not None and (img.width > max_size or img.height > max_size):
            ratio = min(max_size / img.width, max_size / img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.LANCZOS)
            print(f'  축소: {img.width}x{img.height} → {new_size[0]}x{new_size[1]}')
        
        # PNG 저장 (압축 최소화)
        img.save(str(preview_path), 'PNG', compress_level=1)
        print(f'  ✅ 저장: {preview_path.name} ({preview_path.stat().st_size / 1024:.1f} KB)')
        return True
        
    except Exception as e:
        print(f'  ❌ 실패: {e}')
        return False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='GeoTIFF → 고품질 Preview 재생성')
    parser.add_argument('--processed-dir', required=True, help='processed/*.tif 폴더')
    parser.add_argument('--preview-dir', required=True, help='preview 저장 폴더')
    parser.add_argument('--max-size', type=int, default=2000, help='최대 픽셀 (기본 2000, 원본은 0)')
    parser.add_argument('--overwrite', action='store_true', help='기존 파일 덮어쓰기')
    
    args = parser.parse_args()
    
    processed_dir = Path(args.processed_dir)
    preview_dir = Path(args.preview_dir)
    max_size = None if args.max_size == 0 else args.max_size
    
    if not processed_dir.exists():
        print(f'❌ 폴더 없음: {processed_dir}')
        sys.exit(1)
    
    preview_dir.mkdir(parents=True, exist_ok=True)
    
    tif_files = sorted(processed_dir.glob('*_clipped.tif'))
    
    if not tif_files:
        print('❌ GeoTIFF 파일 없음')
        sys.exit(1)
    
    print(f'\n총 {len(tif_files)}개 파일 처리 시작')
    print(f'최대 크기: {"원본" if max_size is None else f"{max_size}px"}')
    print('─' * 60)
    
    success = 0
    skip = 0
    
    for tif in tif_files:
        date_str = tif.stem.replace('_clipped', '')
        preview_path = preview_dir / f'{date_str}_preview.png'
        
        if preview_path.exists() and not args.overwrite:
            print(f'건너뜀: {preview_path.name} (이미 존재)')
            skip += 1
            continue
        
        if regenerate_preview(tif, preview_dir, max_size):
            success += 1
    
    print('─' * 60)
    print(f'\n완료! 성공: {success}개, 건너뜀: {skip}개')
    print(f'저장 위치: {preview_dir}')


if __name__ == '__main__':
    main()
