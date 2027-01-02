# Tahakom MLOps course v6.7
"""From the full course checkout, check slide paths and selected excerpts against Code/."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    teaching = ROOT / "LaTeX/slides/lessons"
    labs = ROOT / "LaTeX/labs"
    if not teaching.is_dir() or not labs.is_dir():
        raise SystemExit("Run from a full course checkout with LaTeX and Code side by side.")
    refs = blocks = checked = 0
    for path in teaching.rglob("*.tex"):
        for frame in path.read_text().split(r"\end{frame}"):
            m = re.search(r"\\source\{[^\n]*?\\file\{(Code/[^}]+)", frame)
            if not m:
                continue
            refs += 1
            src = ROOT / m[1].replace(r"\_", "_")
            text = src.read_text()
            if src.name not in {"vllm-l4.yaml", "ddp-single-node.yaml", "register.py", "showback.py", "analysis-preview.yaml", "placement.py", "vllm-tp2-vs-dp2.md", "governance_gate.py"}:
                continue
            for title, snippet in re.findall(r"\\begin\{code\}(.*?)\n(.*?)\\end\{code\}", frame, re.S):
                if src.name == "analysis-preview.yaml":
                    filename = re.search(r"\(([\w-]+\.yaml)\)", title)[1]
                    text = src.with_name(filename).read_text()
                    if "bluegreen" in filename and "templateName: intent-preview-quality" not in text:
                        raise ValueError("Missing preview analysis")
                remaining = "".join(text.split())
                for line in snippet.splitlines():
                    token = "".join(line.split("#", 1)[0].split())
                    if not token:
                        continue
                    if token not in remaining:
                        raise ValueError(f"{path.name}: check {line.strip()} against {src}")
                    remaining = remaining.split(token, 1)[1]
                checked += 1
    for path in labs.rglob("*.tex"):
        for block in re.findall(r"\\begin\{shell\}(.*?)\\end\{shell\}", path.read_text(), re.S):
            subprocess.run(["bash", "-n"], input=block, text=True, check=True)
            blocks += 1
    if refs < 87 or blocks < 26 or checked < 12:
        raise ValueError("Expected teaching references or lab blocks are missing")
    print(f"Verified {refs} source paths, {checked} selected excerpts and {blocks} lab shell blocks.")


if __name__ == "__main__":
    main()
