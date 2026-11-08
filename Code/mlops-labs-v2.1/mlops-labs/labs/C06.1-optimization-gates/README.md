# Lab C06.1 - Optimization Gates

**Day 6 - Performance Optimization - 120 min + 30 min capstone thread**

An optimized model is a new artifact, and it is accepted only through a gate.
You measure the execution-provider ladder (cold start, warm latency, throughput
by batch size), build a TensorRT engine and watch the engine cache remove the
build from startup, quantize to INT8 with two calibration sets, and let a
written gate reject the one whose aggregate accuracy looks fine.

| Route | EP ladder | Quantization |
|---|---|---|
| GPU | CPU, CUDA, TensorRT EPs + `gpu/trt_lane.sh` (trtexec FP16/INT8, ModelOpt, Polygraphy) | ORT static INT8 + ModelOpt INT8 |
| CPU | CPU EP | ORT static INT8 (identical gate) |

## Step 1 - The EP ladder (30 min)

```bash
cd labs/C06.1-optimization-gates
M=../../artifacts/candidates/baseline/model.onnx
python opt/ep_ladder.py --model $M --providers CPU CUDA TensorRT --trt-cache /tmp/trt-cache --out results/ladder.json
#   CPU route: --providers CPU
```

TensorRT runs twice: `first` (builds the engine) and `cached-engine`. Record
both cold starts. Why is the INT8 gain at batch 1 much smaller than at batch 16?
(At batch 1 the GPU is launch- and memory-bound; Day 6 GPU optimization explains.)

GPU route, the same with trtexec and an explicit build time:

```bash
python opt/save_calib.py --recipe indomain --out results/calib_indomain.npz
gpu/trt_lane.sh $M results/calib_indomain.npz
```

## Step 2 - Quantize with two calibration sets (30 min)

```bash
python opt/quantize.py --model $M --out results/quant
cat results/quant/*/recipe.json
```

Three artifacts: `indomain` (embedding kept FP32), `indomain_all` (embedding
quantized too, about 4x smaller file) and `mismatched` (calibrated on
concatenated "transcripts": the wrong length distribution).

Before Step 3, predict which one you would ship if you only looked at macro F1.

## Step 3 - The gate (20 min)

```bash
cat opt/gate.yaml
python opt/ep_ladder.py --model results/quant/indomain_all/model.int8.onnx --out results/ladder_int8.json
python opt/gate.py --quant results/quant --ladder results/ladder.json results/ladder_int8.json
```

Reference result: `mismatched` has the *highest* macro F1 of the three and
fails anyway: 2 % of messages change prediction and the output distribution
moved (KL about 1000x the in-domain recipe). Averages hid it; per-item
comparison caught it. Commit `recipe.json` and re-run: if the calibration hash
were missing, the next retrain could not reproduce this artifact.

Also read the ladder for the INT8 file on CPU: it is *not* faster for this
model, whose cost is the embedding gather, not the matrix multiplies. Smaller
(3.2 MB instead of 12.6 MB) is a real gain for cold start and memory; speed is
not, here. When would you switch to QAT? (When PTQ fails the gate with an
in-domain calibration set.)

## Step 4 - Serve the accepted artifact (15 min)

Rebuild the C05.1 repository with the accepted INT8 file and rerun the same
load sweep. The capstone asks for "an optimized variant with a measured speedup":
if the speedup is not there on your hardware, record that, with the numbers.

```bash
python ../C05.1-serving-platforms/build_repository.py --model results/quant/indomain_all/model.int8.onnx --out model_repository_int8
```

## Evidence

`ep_ladder`, `quantization_gate` in `evidence/C06.1/`.

```bash
make -C ../.. evidence-check LAB=C06.1
```

## Capstone thread (30 min, M4)

Add `opt/gate.py` as a CI step after quantization, and store `recipe.json` next
to the optimized artifact in MLflow (`mlflow.log_artifact`).
