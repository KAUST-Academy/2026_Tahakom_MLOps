# Running the course without internet access

The default delivery uses the cloud sandbox, which pulls images, charts, wheels
and model assets from the internet. For an on-prem or air-gapped site, mirror
everything once on a connected machine, carry it across, and point the course
at the internal copies. This page is the checklist; the Day 4 and Day 10 slides
explain the design reasons (promotion by digest, provenance, signed artifacts).

| What | Where it comes from | How to mirror | How the course finds it |
|---|---|---|---|
| Container images | `platform/list-images.sh` (add `--with-charts` for images inside Helm charts) | `skopeo copy --all docker://<img> docker://registry.internal:5000/<img>` for each line | containerd registry mirror on every node (`/etc/containerd/certs.d/<upstream>/hosts.toml`), so manifests stay unchanged |
| Helm charts | repos named in `platform/bootstrap.sh` at the versions in `versions.env` | `helm pull <repo>/<chart> --version <v>` then push to an internal OCI registry or ChartMuseum | `helm repo add` lines in `bootstrap.sh` point at the internal repo |
| Raw manifests (cert-manager, Kueue, KEDA, Rollouts, KServe) | GitHub release URLs built by `gh_release()` in `bootstrap.sh` | download each URL once; store under `platform/vendor/` | replace `gh_release` with a function that returns the local path |
| Python wheels | `requirements/*.txt` | `pip download -r requirements/dev.txt -d wheelhouse/` (and `gpu.txt` on a GPU host) | `pip install --no-index --find-links wheelhouse/ -r requirements/dev.txt` |
| Models and datasets | `scripts/fetch_assets.py` (pinned Hugging Face revisions) | run it on the connected machine; copy `assets/` with `assets/ASSETS.lock.json` | set `HF_HUB_OFFLINE=1`; the script's `--verify` re-checks hashes offline |
| Terraform providers | `platform/terraform/sandbox` | `terraform providers mirror /opt/terraform/providers` | `export TF_CLI_CONFIG_FILE=$PWD/platform/terraform/mirror.tfrc` |
| NVIDIA drivers | GPU Operator driver container or the node image | pre-install on the node image (the sandbox already disables the driver container) | GPU Operator `driver.enabled=false` (see `helm-values/gpu-operator.yaml`) |

Fixtures under `data/fixtures` are generated locally by `make fixtures`, so they
need nothing from outside.

## Tools

`platform/airgap/bundle.py` builds the whole bundle on the connected side
(images, wheels, charts, assets, repository) with a SHA-256 manifest;
`platform/airgap/load.py` verifies it in the enclave and pushes images with
their digests preserved. Lab X1 rehearses both.

## Verification before the first lab day

```bash
platform/list-images.sh | while read -r img; do
  crane digest "registry.internal:5000/${img}" >/dev/null || echo "MISSING ${img}"
done
python scripts/fetch_assets.py --verify          # hashes match ASSETS.lock.json
platform/verify-platform.sh                      # same checks as the connected route
```

## What changes in the labs

- C04.2: the Kyverno digest policy and the chart schema already require
  digests, so a mirrored image keeps its digest and no lab step changes.
- C05.1, C07.1: Triton and vLLM images are large (10 to 20 GB); mirror them
  before the course week, not the night before.
- C07.2 and the capstone: the agent and the RAG assistant use the mock LLM by
  default; a site with an internal OpenAI-compatible endpoint sets
  `LLM_URL` (and `LLM_MODEL`) instead.
- `scripts/check_versions.py` needs GitHub access; run it on the connected
  machine when refreshing the mirror.
