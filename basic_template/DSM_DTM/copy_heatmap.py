# -*- coding: utf-8 -*-
"""
nDSM 히트맵을 frontend/public/images/yajeok_analysis/ 폴더로 복사
"""
import os
import shutil

# 소스
src = r"D:\경안천_ICT\basic_template\DSM_DTM\Manure#1\L1\output\ndsm_heatmap.png"

# 목적지
dst_dir = r"D:\경안천_ICT\basic_template\frontend\public\images\yajeok_analysis"
os.makedirs(dst_dir, exist_ok=True)

dst = os.path.join(dst_dir, "정지리434_ndsm.png")

# 복사
shutil.copy2(src, dst)
print(f"복사 완료:")
print(f"  {dst}")
