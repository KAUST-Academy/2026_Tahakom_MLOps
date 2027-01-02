#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Save calibration token ids for ModelOpt / trtexec (GPU route).

    python opt/save_calib.py --recipe indomain --out results/calib_indomain.npz
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from quantize import calibration_texts  # noqa: E402

from mlopslab.text import encode_batch  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--recipe", default="indomain")
ap.add_argument("--out", required=True)
a = ap.parse_args()
enc = encode_batch(calibration_texts(a.recipe))
np.savez(a.out, **enc)
print(f"wrote {a.out}: {enc['input_ids'].shape[0]} rows")
