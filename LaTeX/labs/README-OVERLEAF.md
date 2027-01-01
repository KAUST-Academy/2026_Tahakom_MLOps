# MLOps labs and capstone v6.6, student edition: Overleaf project

1. Overleaf: **New Project > Upload Project**, choose this zip (files are at the zip root).
2. **Menu > Compiler: XeLaTeX** (the included `latexmkrc` forces XeLaTeX anyway).
3. **Menu > Main document**: pick one of the files below. **TeX Live version**: 2025 or newer.
4. Recompile. The first build runs two or three passes; later builds reuse them and are faster.

| Main document | Builds |
|---|---|
| `main.tex` | the lab guide, student edition (185 pages; about 30 seconds) |

Student edition: the sources contain no reference answers or facilitation notes.

**Plan needed:** the free Overleaf plan stops compiles after 10 seconds. Use a premium, group or
institutional (Commons) account (240 s), or build locally with `latexmk -pdf <main file>`.

Fonts are bundled in `fonts/` and loaded by path; nothing needs installing. No shell escape is used.
