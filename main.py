"""Entrypoint: hand in the video's keyframe sheet as the judged image."""

import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.join(HERE, "keyframes.jpg")

target_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
target = os.path.join(target_dir, "entry.png")

shutil.copyfile(SHEET, target)
print(target)
