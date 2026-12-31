# Version 6.4 · Slides 118, 423 and 558

From lab-updates, merge Code/ into the repository root. The stream service requires the course dependencies. Run python -m unittest discover -s tests -p test_stream_delivery.py from Code/ for offline checks. The DeepStream template changes comments only.

Replay returns the enqueue count and reports broker delivery outcomes separately. A failed or incomplete flush stops the consumer before offset commit. Restart with the same group and deduplicate outputs by message_id. Retry records carry their count through consumer changes. A crash before commit may replay an earlier attempt. The three-attempt policy applies to each retry chain. The lab model returns predictions in request order. When IDs are provided they must also match.
 
## Version 6.1 · Slide 459

Copy Code/capstone/services/assist.py over the same path in the course repository. This update rejects empty and whitespace-only drafts, including empty content after removal of reasoning tags. The existing review message is returned when the checks fail. The remaining capstone dependencies and prompt file come from the course repository.

# Version 4.0 lab files

The lab files for slides 240 and 651 were carried forward from Version 3.3. The slides compile independently of these files. For labs, merge the Code folder into a working copy of 2026_Tahakom_MLOps-slides-fix at the repository root. Keep the original dependencies and review local changes before merging. Code-examples.csv maps excerpts to their files.

* 235 — Use model-ci.yml and ci/register.py together. Configure required reviewers for model-registry. The workflow records the initiator and run link. Check the environment review for the actual reviewer. For a manual run use --manual-approval with --approved-by.
* 240 — This Terraform allowlist checks prefixes. Check regional availability and exact instance types separately.
* 414 — Use a TensorRT 11.x GPU environment with trtexec, Bash, Polygraphy, ONNX Runtime and NVIDIA ModelOpt with ONNX AutoCast and quantization support. Run bash gpu/trt_lane.sh model.onnx [calib.npz] from the C06.1 lab directory. The model must accept input_ids and attention_mask with dynamic batch sizes 1 through 64 at sequence length 64. Use a fresh OUT directory for each target and model. ModelOpt prepares mixed FP16 and optional calibrated INT8 Q/DQ graphs. Validate outputs against the FP32 baseline before deployment. See https://docs.nvidia.com/deeplearning/tensorrt/latest/api/migration/tensorrt-10x-to-11x-trtexec.html
* 433 — capacity.py skips unusable decoder readings and requires valid SM activity for the near-target estimate. It stops if no usable runs remain. Below 98% of target FPS or when the ceilings differ by at most 1% of the larger estimate, it reports an undetermined cause. These illustrative margins do not replace profiling.
* 536 — From the original C07.1 lab, run python plan/placement.py --models allam-7b --hardware l4x1 l4x4 --max-model-len 4096 --min-seqs 1. It reports BF16 cache estimates. Halve the unrounded KV bytes per token for the ideal FP8 comparison, then round the slot count down. Validate quality and capacity.
* 575 and 600 — The lab trigger counts in-flight HTTP requests once, including those waiting for a batch. Confirm that the selected namespace contains just the intended target series. Eight requests per replica is illustrative. Choose a target from a load test using the actual batch distribution and latency objective. The manifest requests six replicas or the higher current count during fallback. Readiness can lag. Its HPA uses a 300-second scale-down stabilization window and a one-Pod limit per 60 seconds. The simulator rejects fallback counts outside the replica limits. The simulator uses arrival rate, defaults to ten for fallback and waits another 300 seconds per scale-down step.
* 583 — The PromQL queries are unchanged. Absent metrics display as unknown. Coverage counts available metrics out of three and does not guarantee complete time-series coverage.
* 651 — Incomplete GPU readings produce a diagnostic. Activity thresholds are illustrative.
* 707 — Use analysis-preview.yaml for the blue-green exercise. Keep the original analysis-template-quality.yaml for canaries. Substitute the course image digest, use the team-a-staging namespace, and create intent-preview and intent-active Services with the correct ports and selectors. Confirm the probe Job's model_versions output contains only the intended release before manually promoting. The slide shows strategy fragments, not full manifests.
