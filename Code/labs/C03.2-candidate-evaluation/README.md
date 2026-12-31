# Lab C03.2 - Candidate Quality Gates

**Day 3 - Training, Experiment Tracking and Model Management - 120 min + 30 min capstone thread**

Two frozen candidates from C03.1, one frozen test set, one written acceptance
rule. You compute overall and per-slice F1 with bootstrap intervals, the paired
difference, calibration before and after temperature scaling, and invariance
under typos, greetings and Arabic diacritics; apply the rule; check an LLM
judge against human labels; and write a model card that cites real numbers.

Route: CPU on every route. The LLM judge step uses any OpenAI-compatible
endpoint (the Day 7 vLLM or a llama-server); offline, a heuristic stand-in runs
the same mechanics. Prerequisite: C03.1 Step 4 (`artifacts/candidates/`), which `make fixtures` does not create.
If you skipped C03.1 (about 1 min):
`(cd ../C03.1-training-hpo-recovery && python train/hpo.py search --study c031 --trials 6 && python train/hpo.py export --study c031)`.
The LLM judge needs an endpoint you can reach on Day 3: the Day 7 vLLM has not run yet, so
use your own llama-server/vLLM (GPU route or instructor demo) or stay on `--judge heuristic`.

## Requirements and run times

No GPU, except for the LLM judge: one GPU and driver 580 or newer for vLLM, 21 GB of disk for its image. vLLM reserves
about 90 % of the GPU's memory, whatever the model needs.

Tested on 31 December 2026: 46 vCPU, 98 GB RAM, Ubuntu 22.04, RTX 4090 with driver 580.95.05 for the judge.
Command time only, without reading:

| Step | Time |
|---|---|
| 1 evaluate | 25 s |
| 2 rule | 1 s |
| 3 heuristic judge | 2 s |
| 3 LLM judge | 2 min, with the start of vLLM; 1 min more with thinking |
| 4 active learning | 20 s |
| 5 model card | 1 s |

## Step 1 - Evaluate both candidates (25 min)

```bash
cd labs/C03.2-candidate-evaluation
python eval/evaluate.py --out report
open report/reliability.png      # macOS; Linux: xdg-open; or copy it out of the pod
```

Read `report/report.json` (`candidates.<name>.overall`, `.slices`, and `paired_delta_macro_f1`; the MLflow
warnings in the output can be ignored). The test set is touched once, here. Expected shape
of the result (your numbers differ slightly): the HPO-selected candidate is
*not* better than the baseline on test; the paired difference CI spans zero.
That is C03.1's selection optimism showing up where it matters.

Per-item predictions are in `report/predictions.parquet`. If you had stored
only aggregate metrics in C03.1, you could not compute the paired CI: why?

## Step 2 - Apply the written rule (15 min)

```bash
cat gate/acceptance_rule.yaml
python gate/apply_gate.py --report report/report.json --rule gate/acceptance_rule.yaml
```

Expected: usually `KEEP_BASELINE`, failing on non-inferiority (CI low bound -0.0056 and -0.0123 in two dry runs, against
the -0.005 margin). If HPO picked another trial and yours says `PROMOTE`, look at how close the bound is to
the margin before concluding anything. Note that
`mlflow.validate_evaluation_results` (run inside `evaluate.py`) *passes*: it
checks an absolute floor and cannot express "not worse, with uncertainty".
Which gate would you put in CI on Day 4, and why both?

Discuss with your neighbour: the Arabic slice CI is about twice as wide as the
English one. What would you change before trusting a slice-level decision?
(More Arabic test items, or a stratified test set.)

## Step 3 - Calibrate the judge before trusting it (25 min)

```bash
python eval/judge.py --judge heuristic                                  # offline mechanics
# real judge, GPU route: serve it first and wait for "Application startup complete" in `docker logs -f judge`
source ../../platform/versions.env; pip install huggingface_hub && python ../../scripts/fetch_assets.py --only qwen3-0.6b
docker run -d --name judge --gpus device=0 --ipc=host -p 8000:8000 -v $PWD/../../assets:/assets:ro \
  vllm/vllm-openai:${VLLM} --model=/assets/qwen3-0.6b --served-model-name=Qwen/Qwen3-0.6B --max-model-len=8192
JUDGE_BASE_URL=http://localhost:8000/v1 JUDGE_MODEL=Qwen/Qwen3-0.6B \
  python eval/judge.py --judge llm                                       # JUDGE_THINK=1: let Qwen3 think first
docker rm -f judge
```

Every pair is judged A/B and B/A. Read `position_swap_consistency`, `kappa`
against the 20 human labels, and `accuracy_by_flaw`. A small model judge
typically misses the wrong-language and unsafe flaws and flips with position (the heuristic
stand-in will not show this: its swap consistency and flaw accuracy are 1.0, and only its kappa against the human
labels (about 0.73) shows a gap, so reason about the LLM case instead). On the test machine Qwen3-0.6B did worse than that:

| Qwen3-0.6B | Ties of 50 | Swap consistency | Accuracy | kappa |
|---|---|---|---|---|
| answers at once | 50 | 0.86 | 0 % | 0.0 |
| thinks first | 46 | 0.46 | 8 % | -0.10 |

Why is the swap consistency of the first row high although the judge is useless?
Write one sentence: is this judge good enough to gate the capstone's LLM
replies on its own? (Day 9 uses it as a trend signal with human audit, not a gate.)

## Step 4 - Spend a labelling budget: active learning against random (20 min)

Production traffic has shifted (more Arabic, more typos) and you can afford 200
human labels. Which 200? `active/al_round.py` runs one round both ways on the
same pool: uncertainty sampling with a per-intent cap and a random slice
(`capstone/tools/select_for_labeling.py`, the capstone's label queue), and plain
random. Fixture labels stand in for the annotators. Each arm retrains from
scratch with the same seed and epochs and is scored on a held-out half of the
shifted traffic that neither arm could pick. About 40 s on a laptop.

```bash
python active/al_round.py --budget 200 --record
```

Read two things separately:

1. Selection quality: how many current-model errors each arm puts in front of
   annotators (reference: 64 of 200 for active, 22 for random).
2. Learning value: the paired per-seed F1 difference after retraining
   (reference: within seed noise, about +0.003).

Questions: why can a selection that finds three times as many errors still not
improve the retrained model much here (hint: 200 rows against 6000, and what
uncertain items look like)? Why does the selection keep a random slice at all?
What would you change first: the budget, the selection, or how the new labels
are weighted? Run one variant (`--budget 400`, or `--seeds 0 1 2`) and say
whether the conclusion moved.

## Step 5 - Model card from evidence (15 min)

```bash
python eval/model_card.py --report report/report.json --decision ../../evidence/C03.2/gate_decision.json
```

Fill every TODO in `report/model_card.md` yourself. Three real limitations,
starting from the weakest slice. A card with blanks scores zero in the capstone.

## Evidence

`evaluation_report`, `gate_decision`, `judge_agreement`, `active_learning` in `evidence/C03.2/`.

```bash
make -C ../.. evidence-check LAB=C03.2
```

## Capstone thread (30 min, M2)

Commit the acceptance rule and your model card to the team repository. C04.1
turns `apply_gate.py` into the CI quality gate in front of the registry.
