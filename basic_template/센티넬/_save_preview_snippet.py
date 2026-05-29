def save_preview_png(bands_data, clip_profile, date_str, preview_dir):
    """
    RGBA 미리보기 PNG 저장 — 검정(nodata) 영역은 투명 처리
    B04=Red, B03=Green, B02=Blue (자연색)
    """
    from PIL import Image

    preview_path = preview_dir / f'{date_str}_preview.png'
    if preview_path.exists():
        return str(preview_path)

    try:
        h = clip_profile['height']
        w = clip_profile['width']

        r = bands_data['B04'].astype(np.float32)[:h, :w]
        g = bands_data['B03'].astype(np.float32)[:h, :w]
        b = bands_data['B02'].astype(np.float32)[:h, :w]

        def stretch(arr):
            valid = arr[arr > 0]
            if len(valid) == 0:
                return np.zeros_like(arr)
            p2, p98 = np.percentile(valid, 2), np.percentile(valid, 98)
            if p98 == p2: p98 = p2 + 1
            return np.clip((arr - p2) / (p98 - p2), 0, 1)

        r_s = stretch(r)
        g_s = stretch(g)
        b_s = stretch(b)

        rgb = np.stack([r_s, g_s, b_s], axis=-1)
        rgb_uint8 = (rgb * 255).astype(np.uint8)

        # ── RGBA 알파채널 추가 — 검정 픽셀 투명 처리 ──
        alpha = np.where(
            (rgb_uint8[:,:,0].astype(int) +
             rgb_uint8[:,:,1].astype(int) +
             rgb_uint8[:,:,2].astype(int)) < 15,
            0,    # 검정(nodata) → 투명
            255   # 나머지 → 불투명
        ).astype(np.uint8)

        rgba = np.dstack([rgb_uint8, alpha])
        img  = Image.fromarray(rgba, mode='RGBA')

        # 최대 1000px 축소
        max_size = 1000
        if img.width > max_size or img.height > max_size:
            ratio = min(max_size / img.width, max_size / img.height)
            img = img.resize((int(img.width*ratio), int(img.height*ratio)), Image.LANCZOS)

        img.save(str(preview_path), 'PNG', optimize=True)
        return str(preview_path)

    except Exception as e:
        log_json(f'  PNG 저장 실패: {e}', 'warn')
        return None