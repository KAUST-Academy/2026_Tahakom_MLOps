# MLOps classroom slides v6.7, student edition: Overleaf project

1. Overleaf: **New Project > Upload Project**, choose this zip (files are at the zip root).
2. **Menu > Compiler: XeLaTeX** (the included `latexmkrc` forces XeLaTeX anyway).
3. **Menu > Main document**: pick one of the files below. **TeX Live version**: 2025 or newer.
4. Recompile. The first build runs two or three passes; later builds reuse them and are faster.

| Main document | Builds |
|---|---|
| `main.tex` | the full deck, student edition (788 pages) |
| `main-day01.tex` | Day 1 only |
| `main-day02.tex` | Day 2 only |
| `main-day03.tex` | Day 3 only |
| `main-day04.tex` | Day 4 only |
| `main-day05.tex` | Day 5 only |
| `main-day06.tex` | Day 6 only |
| `main-day07.tex` | Day 7 only |
| `main-day08.tex` | Day 8 only |
| `main-day09.tex` | Day 9 only |
| `main-day10.tex` | Day 10 only |

Student edition: the sources contain no speaker notes. Cross-day links in a single-day build show as unresolved: expected.

For local compilation run `latexmk -xelatex main.tex` from this directory. The first pass collects positions and navigation targets. Let latexmk finish all passes. Use a daily entry point if the combined build exceeds the available compile time.

The project bundles the original fonts and artwork. XeLaTeX embeds each logo once and reuses it on the remaining pages. No shell escape is needed.

Code examples cite file paths relative to the repository root. Use the files under `Code/` to run the labs and make code changes there. The slides display excerpts and compile independently of the lab environment.

The shared TikZ palette in common/mlops-diagrams.sty combines soft blue, lavender, teal and slate. Related components share colors. Numbered processes use the same sequence for cards and badges. Sand highlights data and storage. Dashed outlines mark optional or external elements. Local legends and status colors take priority.
