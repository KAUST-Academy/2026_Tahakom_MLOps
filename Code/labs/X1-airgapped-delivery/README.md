# Lab X1 - Air-Gapped and On-Premises Delivery (extension, 90 min)

**Extension to Day 4 (delivery) and Day 8 (edge, cloud and hybrid).** Run it
in a buffer, or as the capstone's on-premises rehearsal.

Many Saudi deployments run on premises or in a disconnected enclave: the data
classification, NCA controls or the customer's own policy keep the cluster off
the internet. Everything the platform pulls at install and at run time
(images, charts, Python wheels, model weights, scanner databases, Terraform
providers) must then arrive as a verified bundle, and the manifests must not
change on the way: digests, signatures and admission policies keep working
only if the bytes are identical. You build such a bundle, verify it, catch a
tampered file, load it into an internal registry with digests preserved, and
point containerd at the mirror.

| Route | Upstream | Internal registry | Cluster |
|---|---|---|---|
| CPU (rehearsal) | a local registry playing "the internet" (`crane registry serve`) | the course registry `kind-registry` (`localhost:5001`) | the course kind cluster, or a one-node `mlops-airgap`, with `platform/kind/airgap-registry.sh` |
| Cloud / on-prem | the real registries (`platform/list-images.sh`) | Harbor, Quay or the cloud registry in the enclave | the sandbox or the customer cluster |

Tools: `crane` (go-containerregistry), `pip`, `helm` (charts), optional `trivy`.

## Step 1 - Inventory (15 min)

All commands run from `Code/` (`cd ../..` from this directory).

```bash
platform/list-images.sh                 # every image the course needs, from manifests and versions.env
cat platform/AIRGAP.md                  # the other six kinds of thing that need mirroring
```

Write down what is still missing from the list for your capstone. Typical
answers: the vLLM and Triton images (10-20 GB each), the Trivy vulnerability
database, the Hugging Face model snapshots, OS packages for the GPU driver.

## Step 2 - Build and transfer the bundle (25 min)

CPU rehearsal (two local registries stand in for the internet and the enclave):

```bash
mkdir -p data/work/x1                                # git-ignored scratch space; /tmp is wiped on reboot
crane registry serve --address localhost:5011 &      # "upstream" (stop it at the end: kill %1)
echo hello > data/work/x1/a.txt && tar -C data/work/x1 -cf data/work/x1/a.tar a.txt
crane append -f data/work/x1/a.tar -t localhost:5011/team-a/intent:1 --insecure
echo localhost:5011/team-a/intent:1 > data/work/x1/images.txt
python platform/airgap/bundle.py --out data/work/x1/bundle --images-file data/work/x1/images.txt --insecure --skip-charts --skip-wheels
```

`--skip-wheels` keeps the rehearsal short. Without it, wheels are downloaded for the enclave (Linux x86-64, Python 3.12;
`--wheel-platform` / `--wheel-python` change that, `--wheels-for-this-machine` fetches for your own laptop) and take
several hundred MB on a cold cache. The repository tarball contains the files git tracks only: no `cosign.key`, no
`evidence/`, no local databases (commit or `git add` what the enclave needs).

Cloud route: `python platform/airgap/bundle.py --out /mnt/transfer/bundle` (all
images, wheels and charts; plan for tens of GB). Read `BUNDLE.json`: every file
with its SHA-256, every image with its upstream digest.

## Step 3 - Verify on the other side, and catch tampering (15 min)

```bash
python platform/airgap/load.py --bundle data/work/x1/bundle --verify-only     # 0 mismatched
echo x >> data/work/x1/bundle/versions.env
python platform/airgap/load.py --bundle data/work/x1/bundle --verify-only     # MISMATCH versions.env, exit 1
```

Restore the file (rebuild the bundle, or remove the line you appended). Why is a hash list in the same bundle
not enough against a deliberate attacker, and what closes the gap? (Sign
`BUNDLE.json` with cosign on the connected side and verify with the public key
in the enclave, as in C04.2 Step 4.)

## Step 4 - Load with digests preserved (20 min)

```bash
platform/kind/local-registry.sh                     # the internal registry kind-registry (idempotent), localhost:5001 on the laptop
python platform/airgap/load.py --bundle data/work/x1/bundle --registry localhost:5001 --insecure --record
```

Each image is pushed to the internal registry and its digest compared with
the upstream digest: `OK` means a manifest pinned to `image@sha256:...` works
unchanged, and the Kyverno digest and signature policies still hold. Inside a
kind node `localhost` is the node itself: the nodes reach the same registry as
`kind-registry:5000`, which `local-registry.sh` and `airgap-registry.sh` configure.

Now point containerd at the mirror. **Option A** (default: the course cluster is already running and a second cluster
does not fit next to the full platform in a laptop-sized Docker VM):

```bash
platform/kind/airgap-registry.sh mlops              # hosts.toml for 5 upstreams on every node of the cluster "mlops"
D=$(jq -r '.images[0].digest' data/work/x1/bundle/BUNDLE.json)
docker exec mlops-worker crictl pull docker.io/team-a/intent@$D     # resolved through the mirror, by the upstream name
platform/kind/airgap-registry.sh --remove mlops     # UNDO: pulls go upstream again (do this before the next lab)
```

**Option B** (a machine with spare memory, about 1 GB): a one-node cluster beside the course cluster, with no host port
mappings (the course cluster owns 8088):

```bash
kind create cluster --config platform/kind/airgap-cluster.yaml    # kind also switches kubectl to this cluster
platform/kind/airgap-registry.sh mlops-airgap
kind delete cluster --name mlops-airgap             # when done
kubectl config use-context kind-mlops               # back to the course cluster: the delete leaves no current context
```

containerd on every node now resolves `docker.io`, `registry.k8s.io`,
`ghcr.io`, `nvcr.io` and `quay.io` through the internal registry. The image
names in the manifests do not change; only the node configuration does.
(The scripts address the cluster you name with `kubectl --context kind-<cluster>`; your current context does not matter.)

## Step 5 - Keeping it current (15 min, discussion)

Decide and write down: bundle cadence (monthly, plus emergency CVE bundles),
who signs bundles, how the Trivy database reaches the enclave
(`trivy image --download-db-only` on the connected side), how model updates are
approved (same registry gate as C04.1), and how long the previous bundle is
kept for rollback.

Clean up: `kill %1` (the upstream registry) and, if you do not need it, `rm -r data/work/x1`.

## Evidence

`bundle_load` in `evidence/X1/`.

```bash
make -C ../.. evidence-check LAB=X1
```

## Capstone thread

Add an "on-premises delivery" section to your architecture document: bundle
contents, cadence, signer, and the internal registry that replaces each
upstream.
