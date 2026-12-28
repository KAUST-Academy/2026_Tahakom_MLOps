# Machine Learning Operations

Course site and materials for **Machine Learning Operations (MLOps)**, an advanced
track of the Tahakom Training Program, delivered by KAUST Academy at KAUST: ten
days, dates to be confirmed.

**Site:** <https://kaust-academy.github.io/2026_Tahakom_MLOps/>
(once Pages is switched on; see [Deployment](#deployment))

| Day | Topic | Topics | Labs (extension) |
|---|---|---|---|
| 1 | AI Infrastructure and GPU Platforms | 7 | C01.1 GPU Container Isolation; C01.2 GPU Platform Evidence |
| 2 | Production ML Pipelines | 7 | C02.1 Reproducible Pipeline Execution; C02.2 Invalid Data Quarantine |
| 3 | Training, Experiment Tracking, and Model Management | 7 | C03.1 Training, HPO and Recovery; C03.2 Candidate Quality Gates |
| 4 | CI/CD for Machine Learning | 7 | C04.1 Gated Registry Release; C04.2 GPU Infrastructure Delivery |
| 5 | Production Model Serving | 7 | C05.1 Serving Platform Comparison; C05.2 Secure Serving Batches |
| 6 | Performance Optimization | 8 | C06.1 Optimization Gates; C06.2 Multi-Camera Inference Capacity |
| 7 | Large Language Model Operations | 10 | C07.1 Distributed LLM Serving; C07.2 Observable Agent Recovery (X2 Arabic Language Models in Production) |
| 8 | Scalable AI Systems | 9 | C08.1 Tiered Architecture and Caching; C08.2 Autoscaling and Failure Recovery (X1 Air-Gapped and On-Premises Delivery) |
| 9 | AI Observability and Production Reliability | 8 | C09.1 Telemetry, Drift and Production Evaluation; C09.2 SLO Incident Response |
| 10 | AI Deployment and Governance | 10, then the course close | C10.1 Verified Canary Rollback; C10.2 Capstone Readiness Demonstration (X3 PDPL Compliance as Engineering Controls) |

Generated from
[`Course_Website_Template`](https://github.com/KAUST-Academy/Course_Website_Template),
the same way as
[`2026_Tahakom_Advanced_Data_Engineering`](https://github.com/KAUST-Academy/2026_Tahakom_Advanced_Data_Engineering),
whose `build.py` and theme this repository uses.

**The website is generated from one file.** You edit [`course.toml`](course.toml),
run `python3 build.py`, and every page is rebuilt. There is no HTML to
hand-edit, and hand-editing it is always wrong — the next build overwrites it.

---

## Where the material comes from

Version 2.1 of the course, from its author (8 November 2026): the teaching deck
(**MLOps Slides v2.1**), the labs (**MLOps Labs and Capstone v2.1**) and the lab
code. The two LaTeX projects are in [`LaTeX/`](LaTeX/README.md), the code in
[`Code/`](Code/README.md), and **every PDF the site links is built from them
here**:

```bash
LaTeX/build.sh                                                     # every deck, about 8 minutes
LaTeX/build.sh slides/Day_2/03_Batch_and_Streaming_Data_Ingestion.tex    # one deck
python3 build.py --check
```

Never edit the PDFs in `Slides/`, `Labs/` or `Extra/` directly; the next build
overwrites them. The build needs XeLaTeX; [`LaTeX/README.md`](LaTeX/README.md)
covers installing it, how the decks are split, and where each source came from.

**Slides.** The deck is ten days of teaching topics. Each topic is a PDF of its own,
so a day page lists the day's overview (its cover and architecture map) and then
its topics in teaching order, seven to ten a day; the last topic of each day ends
with the day's recap. Day 1's overview also opens the course, and Day 10 ends with
a **Course Close** deck. `Extra/` has the whole deck in one PDF.

**Labs.** Two required labs a day, twenty in all, identified as in the source
(C01.1 to C10.2), and three optional extension labs on the days they belong to:
X2 (Arabic language models) on Day 7, X1 (air-gapped and on-premises delivery) on
Day 8 and X3 (PDPL compliance) on Day 10. Each lab is a PDF: its brief, its
instructions and its worksheets; the day's second lab ends with that day's
evidence handoff. Two more PDFs sit on Day 1: the **Hands-On Execution Guide**
(lab environment and hardware routes, GPU and CPU execution pathways, evidence
contracts and milestones) and the **Enterprise MLOps Capstone** brief, which the
labs build towards and C10.2 demonstrates. `Extra/` has the source's complete labs
deck, with its lab index.

**Code.** [`Code/`](Code/README.md) is what the labs run against: a folder per lab,
the shared `mlopslab` package, deterministic synthetic data (English and Arabic),
the platform bootstrap for a laptop (`kind`) or a cloud GPU sandbox (Terraform),
and the capstone. Day 1 offers it as one download, `Code.zip`. Every lab has a CPU
route (a laptop with Python 3.11+ and Docker) and a GPU route (one NVIDIA L4 per
team); the GPU sandbox, its images and models are for the instructors to provision
before the course, see [`OFFLINE.md`](OFFLINE.md).

---

## Repository layout

```
.
├── course.toml                 # ALL site content: days, topics, labs, timetables. The only file most people touch.
├── build.py                    # the generator. Standard library only — no pip install.
├── OFFLINE.md                  # delivery with no internet
├── Slides/Day_N/               # one PDF per day overview and per topic, built by LaTeX/build.sh. Never edit them.
├── Labs/Day_N/                 # one PDF per lab, built by LaTeX/build.sh
├── Labs/*.pdf                  # the Hands-On Execution Guide and the capstone brief
├── Extra/                      # the complete teaching deck and the complete labs deck
├── Code/                       # the lab code and capstone; zipped into Code.zip by the build
├── LaTeX/                      # the sources: slides/ and labs/ (v2.1), their deck files, build.sh
├── theme/                      # the KAUST Academy theme. Copied to _site/assets/.
│   ├── css/style.css           #   byte-identical to the other course sites
│   ├── css/schedule.css        #   the timetables: day pages and the Schedule page
│   ├── css/labsheet.css        #   Markdown lab sheet pages, if any are added
│   ├── img/                    #   logo
│   └── vendor/                 #   bootstrap + the two icon fonts the markup uses
├── _site/                      # BUILT OUTPUT — git-ignored, never commit
├── dist/                       # offline bundles — git-ignored, never commit
└── .github/workflows/pages.yml # build + link-check on every push and PR; deploy when enabled
```

Design rules worth knowing before you change anything:

- **Content and presentation are separate.** `course.toml` holds what the
  course *is*; `theme/` holds what it *looks like*.
- **Every emitted path is relative.** That is what lets the identical output
  tree work on GitHub Pages *and* off a USB stick. Never introduce a
  leading-`/` path.
- **No CDN and no network at build time.** Bootstrap and the icon fonts are
  vendored.
- **The theme matches the other course sites.** Same class names, byte-identical
  `style.css`.

---

## Requirements

- **Python 3.11 or newer** to build the site. That's it.
- To rebuild the PDFs: XeLaTeX, from TinyTeX, with the packages listed in
  [`LaTeX/README.md`](LaTeX/README.md).

`build.py` imports only the standard library. There is deliberately no
`pip install` step, no Ruby and no Node, because the people maintaining these repos
are often on managed laptops without admin rights. TinyTeX installs into your home
folder, so it needs none either.

---

## Building

```bash
python3 build.py              # build _site/
python3 build.py --check      # build, then verify every link resolves  <- use this one
python3 build.py --offline    # build, check, then zip a USB-ready bundle into dist/
python3 build.py --serve      # build, then serve on http://localhost:8000
```

`--check` is what CI runs. It exits non-zero and names the offender:

```
links: 111 ready, 0 coming soon
  orphan (in repo, not on any page): Slides/Day_2/08_Old_Draft.pdf
  BROKEN: Day 1: 'C01.1: GPU Container Isolation' -> missing file Labs/Day_1/C01.1_GPU_Container_Isolation.pdf

1 broken link(s).
```

| Report | Means | Fails the build? |
|---|---|---|
| `BROKEN` | a row names a file that does not exist, or a built page links to one | **yes** |
| `orphan` | a slide, lab or Extra PDF is in the repo but no row links to it | no — a warning |

`--serve` is closest to how Pages behaves; double-clicking `_site/index.html`
is closest to how the classroom will. **Test both.**

---

## Adding things

### A topic

Add a deck file in `LaTeX/slides/Day_N/` (copy a neighbour and change its
`\input`), run `LaTeX/build.sh` on it, then add its row:

```toml
  [[days.resources]]
  name   = "Topic 3: Batch and Streaming Data Ingestion"
  detail = "Apache Kafka Event Streaming, Apache Spark Data Processing, ..."
  kind   = "slides"
  file   = "Slides/Day_2/03_Batch_and_Streaming_Data_Ingestion.pdf"
  status = "ready"
```

### A lab

Add a deck file in `LaTeX/labs/Day_N/` that inputs the lab's brief, instructions
and worksheets, build it, then:

```toml
  [[days.resources]]
  name   = "C02.1: Reproducible Pipeline Execution"
  detail = "Execute a reproducible, orchestrated ML pipeline. ..."
  kind   = "lab"
  file   = "Labs/Day_2/C02.1_Reproducible_Pipeline_Execution.pdf"
  status = "ready"
```

### The schedule

Each day page shows a timetable, and the **Schedule** page shows all ten with a
table of how each day ends against the plan. Nothing in them is typed as a time:
`course.toml` gives the day's hours once (`[schedule]`, `starts` and `ends`) and
each day an ordered list of blocks with their lengths, and `build.py` lays them
end to end:

```toml
  [[days.schedule]]
  item    = "Topic 4"        # the start of a resource's name: the row links to it
  minutes = 20

  [[days.schedule]]
  item    = "Lunch and prayer"   # anything else is a plain row; Break/Lunch show as breaks
  minutes = 60
```

Change a block's minutes, move it, or delete it, and every time after it moves. A
block that ends after `ends` is shown as late on both pages, and the build prints
the day and how far over it runs. `--check` fails if a block names a topic or lab
that is not on its day.

**Every day fits 09:00 to 16:00.** Lecture lengths are estimated at two minutes
per content slide, rounded up to five minutes per topic, and slides marked
**Optional** are not counted: they stay in the PDFs as reading material and are
skipped in class (107 of the 774 slides; see [LaTeX/README.md](LaTeX/README.md)).
That leaves about 135 minutes of lecture a day. Each lab gets 90 minutes, then a
15-minute capstone thread on Days 1 to 9; the v2.1 lab guide itself plans 120
minutes per lab and a 30-minute thread, for longer days. Each day is laid out the
same way: overview and the first half of the topics, a break, the rest of the
topics, lunch, then the two labs and the capstone thread. Day 10 ends with the
capstone demonstration (C10.2) and the course close.

### Material that isn't ready yet

Leave `status = "todo"` and omit `file`. The row renders greyed out as
*"Coming soon"*, is not linked, and is skipped by `--check`.

### A new day

Add a `[[days]]` block. Order in the file is the order on the site; the nav and
the home page cards follow automatically.

`icon` is a [Remix Icon](https://remixicon.com) class. Only classes in the
shipped font render — check first, because a missing one renders as a blank box
and `--check` will not catch it:

```bash
grep '^\.ri-flow-chart:before' theme/vendor/remixicon/remixicon.css
```

---

## Offline delivery

```bash
python3 build.py --offline      # -> dist/Machine_Learning_Operations_offline.zip
```

[`OFFLINE.md`](OFFLINE.md) covers handing the bundle out and what the lab
environment needs before an offline course. Read it before the course.

---

## Deployment

`.github/workflows/pages.yml` runs on every push and pull request to `main`:

1. `python3 build.py --check` — **a broken link fails the build before it can
   reach the site.**
2. `python3 build.py --offline` — a bundle that does not build fails CI. To
   download one, start the workflow by hand (Actions → Build and deploy site →
   Run workflow): it uploads the bundle as an artifact and keeps it for 7 days.
3. Deploys `_site/` to GitHub Pages — **only when enabled**, see below.

CI does not run LaTeX: it publishes the PDFs as committed. Rebuild them with
`LaTeX/build.sh` and commit them with the source change.

### Turning the site on — two independent switches

| Switch | Where | Why |
|---|---|---|
| Repo **public** | Settings → General → Change visibility | Pages on the org's free plan requires it |
| `DEPLOY_PAGES` = `true` | Settings → Secrets and variables → Actions → Variables | Un-skips the deploy job |

While the repo is **private**, the deploy job is skipped and CI stays green. The
offline bundle still builds on every push.

> Going public publishes every slide and lab. Going private again
> **unpublishes** the site, but in the public window the repo can be cloned,
> forked and indexed. Decide once, per course.

---

## Naming conventions

| Thing | Convention | Example |
|---|---|---|
| Repo | `<year>_<Client>_<Course>` | `2026_Tahakom_MLOps` |
| Day folders | `Day_N`, **underscores, never spaces** | `Slides/Day_3/` |
| Topic PDFs | `NN_Topic_Title.pdf`, named after their deck file in `LaTeX/slides/Day_N/` | `03_Batch_and_Streaming_Data_Ingestion.pdf` |
| Day overview | `00_Day_Overview.pdf` | `Slides/Day_7/00_Day_Overview.pdf` |
| Lab PDFs | `CDD.K_Lab_Title.pdf`, named after their deck file in `LaTeX/labs/Day_N/` | `Labs/Day_1/C01.1_GPU_Container_Isolation.pdf` |
| Lab IDs | `CDD.K`, as in the deck: day, then lab 1 or 2; extension labs `XN` | `C03.2`, `X2` |

---

## Making changes

`main` is protected: every change goes through a pull request, and the pull
request can only be merged once CI (`build.py --check`) passes. Work on a branch:

```bash
git switch -c fix/day5-batching-slide
# edit LaTeX/ or Code/, rebuild the decks you touched, run python3 build.py --check
git commit -am "fix(day5): correct the batching window on the Triton slide"
git push -u origin fix/day5-batching-slide && gh pr create
```

**Updating from Overleaf.** `LaTeX/slides/` and `LaTeX/labs/` are Overleaf
projects as they stand (each has its `README-OVERLEAF.md` and `latexmkrc`); zip
one and upload it to edit it there. To bring a new version back, replace the
contents of that folder, not the repository: keep `Day_N/`, `Guide/` and `Extra/`
(the deck files), and `days/dayNN.tex` with its `\input` lines, then rebuild with
`LaTeX/build.sh`. New lab code replaces the contents of `Code/` the same way.
Never delete `course.toml`, `build.py`, `theme/` or the built PDFs: they are the
site.

## Commit convention

Follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):
`<type>(<scope>): <description>`, imperative mood.

```
feat(day7): split the LLM serving topic into two decks
fix(labs): correct the C05.2 worksheet's queue limit
docs(offline): list the images the Day 5 labs pull
chore(build): build the decks in parallel
```

| Type | Use for |
|---|---|
| `feat` | new slides, labs, days |
| `fix` | corrections to existing material |
| `docs` | README, OFFLINE, comments |
| `chore` | build script, CI, theme, dependencies |

---

## Things that will catch you out

- **Editing `_site/` does nothing.** It is deleted and regenerated on every
  build, and it is git-ignored. Edit `course.toml` or `theme/`.
- **Editing a PDF does not last.** `LaTeX/build.sh` overwrites it. Edit the source
  in `LaTeX/` and rebuild.
- **The two LaTeX projects are not interchangeable.** `slides/common/` and
  `labs/common/` differ; a fix to the theme in one is not in the other.
- **A topic file's name is not its position.** `03-d02-t02.tex` is Day 2's third
  topic: the `tNN` keeps the proposal's topic number. The deck files and
  `days/dayNN.tex` give the order.
- **A link to a slide in another deck points at nothing.** Each topic and lab is
  its own PDF; the complete decks in `Extra/` are where cross-references work.
- **An `icon` that isn't in the shipped remixicon font renders as a blank
  box.** `--check` does not catch this; grep the CSS first.
- **`status = "ready"` without a `file`** fails `--check`. That is deliberate —
  it is how a half-finished row gets caught.
- **Python 3.10 and older will not run the build**, because `tomllib` does not
  exist there. The script says so and exits rather than failing obscurely.

---

## License

GPL-3.0, as with other KAUST Academy course material. Recording and uploading
lectures online is not permitted.
