# -*- coding: utf-8 -*-
"""
기존 preview PNG의 검정색(nodata) 영역을 투명하게 변환
sentinel_data/preview/*.png → RGBA PNG (검정 → 투명)
"""

import sys, os, io
from pathlib import Path
import numpy as np

if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    except Exception:
        pass

SCRIPT_DIR   = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
PREVIEW_DIR  = PROJECT_ROOT / 'sentinel_data' / 'preview'


def make_transparent(img_path):
    from PIL import Image

    img  = Image.open(img_path).convert('RGBA')
    data = np.array(img)

    r, g, b, a = data[:,:,0], data[:,:,1], data[:,:,2], data[:,:,3]

    # 검정/거의 검정 픽셀 → 투명 처리 (R+G+B < 15 이면 투명)
    black_mask = (r.astype(int) + g.astype(int) + b.astype(int)) < 15
    data[:,:,3] = np.where(black_mask, 0, 255)

    result = Image.fromarray(data, 'RGBA')
    result.save(str(img_path), 'PNG')


def main():
    png_files = sorted(PREVIEW_DIR.glob('*_preview.png'))
    total = len(png_files)
    print(f'총 {total}개 PNG 처리 시작...')

    for i, f in enumerate(png_files, 1):
        make_transparent(f)
        print(f'  ({i}/{total}) {f.name} → 투명 처리 완료')

    print(f'\n✅ 완료! {total}개 파일 투명 처리됨')


if __name__ == '__main__':
    main()
