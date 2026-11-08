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
| CPU (rehearsal) | a local registry playing "the internet" (`crane registry serve`) | a second local registry | kind with `platform/kind/airgap-registry.sh` |
| Cloud / on-prem | the real registries (`platform/list-images.sh`) | Harbor, Quay or the cloud registry in the enclave | the sandbox or the customer cluster |

Tools: `crane` (go-containerregistry), `pip`, `helm` (charts), optional `trivy`.

## Step 1 - Inventory (15 min)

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
crane registry serve --address localhost:5011 &      # "upstream"
crane registry serve --address localhost:5012 &      # "internal"
echo hello > a.txt && tar cf a.tar a.txt
crane append -f a.tar -t localhost:5011/team-a/intent:1 --insecure
echo localhost:5011/team-a/intent:1 > images.txt
python platform/airgap/bundle.py --out /tmp/bundle --images-file images.txt --insecure --skip-charts
```

Cloud route: `python platform/airgap/bundle.py --out /mnt/transfer/bundle` (all
images, wheels and charts; plan for tens of GB). Read `BUNDLE.json`: every file
with its SHA-256, every image with its upstream digest.

## Step 3 - Verify on the other side, and catch tampering (15 min)

```bash
python platform/airgap/load.py --bundle /tmp/bundle --verify-only     # 0 mismatched
echo x >> /tmp/bundle/versions.env
python platform/airgap/load.py --bundle /tmp/bundle --verify-only     # MISMATCH versions.env, exit 1
```

Restore the file (rebuild the bundle). Why is a hash list in the same bundle
not enough against a deliberate attacker, and what closes the gap? (Sign
`BUNDLE.json` with cosign on the connected side and verify with the public key
in the enclave, as in C04.2 Step 4.)

## Step 4 - Load with digests preserved (20 min)

```bash
python platform/airgap/load.py --bundle /tmp/bundle --registry localhost:5012 --insecure --record
```

Each image is pushed to the internal registry and its digest compared with
the upstream digest: `OK` means a manifest pinned to `image@sha256:...` works
unchanged, and the Kyverno digest and signature policies still hold. Then:

```bash
kind create cluster --name mlops-airgap --config platform/kind/cluster.yaml
platform/kind/airgap-registry.sh mlops-airgap
```

containerd on every node now resolves `docker.io`, `registry.k8s.io`,
`ghcr.io`, `nvcr.io` and `quay.io` through the internal registry. The image
names in the manifests do not change; only the node configuration does.

## Step 5 - Keeping it current (15 min, discussion)

Decide and write down: bundle cadence (monthly, plus emergency CVE bundles),
who signs bundles, how the Trivy database reaches the enclave
(`trivy image --download-db-only` on the connected side), how model updates are
approved (same registry gate as C04.1), and how long the previous bundle is
kept for rollback.

## Evidence

`bundle_load` in `evidence/X1/`.

```bash
make -C ../.. evidence-check LAB=X1
```

## Capstone thread

Add an "on-premises delivery" section to your architecture document: bundle
contents, cadence, signer, and the internal registry that replaces each
upstream.
