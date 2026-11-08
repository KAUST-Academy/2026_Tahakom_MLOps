# MLOps classroom slides v2.1, student edition: Overleaf project

1. Overleaf: **New Project > Upload Project**, choose this zip (files are at the zip root).
2. **Menu > Compiler: XeLaTeX** (the included `latexmkrc` forces XeLaTeX anyway).
3. **Menu > Main document**: pick one of the files below. **TeX Live version**: 2025 or newer.
4. Recompile. The first build runs two or three passes; later builds reuse them and are faster.

| Main document | Builds |
|---|---|
| `main.tex` | the full deck, student edition (788 pages; about 2.5 minutes for a first build) |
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

**Plan needed:** the free Overleaf plan stops compiles after 10 seconds. Use a premium, group or
institutional (Commons) account (240 s), or build locally with `latexmk -pdf <main file>`.

Fonts are bundled in `fonts/` and loaded by path; nothing needs installing. No shell escape is used.
