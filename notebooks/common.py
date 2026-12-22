"""노트북 공용 설정: 프로젝트 경로와 한글 그래프."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # 노트북에서 coffee 패키지를 import하기 위해

BLUE, RED, GRAY, DARK = "#2f6fb0", "#c8553d", "#b8bcc2", "#33373d"

plt.rcParams.update({
    "font.family": ["Apple SD Gothic Neo", "AppleGothic", "NanumGothic"], "axes.unicode_minus": False,
    "figure.dpi": 110, "savefig.bbox": "tight", "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25,
    "axes.titlelocation": "left",
})
