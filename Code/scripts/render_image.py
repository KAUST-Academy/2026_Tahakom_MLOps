# Tahakom MLOps course v6.4
"""Render one course manifest to stdout with an operator-approved image digest."""
import argparse
import re
from pathlib import Path


def render(template: str, image: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9._:/-]*[a-z0-9]@sha256:[0-9a-f]{64}", image):
        raise ValueError("Supply the full image repository and @sha256: followed by 64 lowercase hex digits")
    markers = [m for m in ("VLLM_IMAGE_DIGEST", "COURSE_IMAGE_DIGEST") if m in template]
    if len(markers) != 1:
        raise ValueError("Expected exactly one kind of image placeholder")
    return template.replace(markers[0], image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("image")
    args = parser.parse_args()
    try:
        print(render(args.manifest.read_text(), args.image), end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
