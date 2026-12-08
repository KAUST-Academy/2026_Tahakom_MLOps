# Supply chain without GitHub OIDC (CPU / offline route)

The cloud route signs keyless from `workflows/image.yml`. Offline, the same
mechanics run with a key pair and a local registry; only the attestor changes.

```bash
# The course-wide local registry (kind-registry on localhost:5001), shared with C01.1, C02.1, C08.2 ...
# Start it once from the repo root: platform/kind/local-registry.sh   (do not start a second registry)
REGISTRY=${REGISTRY:-localhost:5001}
docker build -t $REGISTRY/mlops-labs:dev ../../.. && docker push $REGISTRY/mlops-labs:dev
REF=$REGISTRY/mlops-labs@$(crane digest $REGISTRY/mlops-labs:dev)

trivy image --severity CRITICAL --ignore-unfixed --exit-code 1 "$REF" | tee trivy-image.txt
trivy image --format cyclonedx --output sbom.cdx.json "$REF"

COSIGN_PASSWORD= cosign generate-key-pair             # cosign.key stays out of git (.gitignore)
# cosign v3 offline: classic signature format, no TUF signing config, no transparency log.
# Arrays, not strings: zsh (the macOS default shell) does not split an unquoted $OFF into flags.
OFF=(--new-bundle-format=false --use-signing-config=false --tlog-upload=false)
COSIGN_PASSWORD= cosign sign   --yes --key cosign.key "${OFF[@]}" "$REF"
COSIGN_PASSWORD= cosign attest --yes --key cosign.key "${OFF[@]}" --type cyclonedx --predicate sbom.cdx.json "$REF"
VER=(--key cosign.pub --new-bundle-format=false --insecure-ignore-tlog)
cosign verify "${VER[@]}" "$REF" > verify.json
cosign verify-attestation "${VER[@]}" --type cyclonedx "$REF" > /dev/null && echo "SBOM attestation verified"

# Tamper test: add a layer under the same tag; nothing signed the new digest.
# --platform: crane append must pick the child of the multi-arch index that matches your CPU
# (on Apple Silicon the default linux/amd64 is not there and the tag would stay unchanged).
PLATFORM=linux/$(docker version -f '{{.Server.Arch}}')
echo tamper > t.txt && tar cf t.tar t.txt
crane append --platform $PLATFORM -b $REGISTRY/mlops-labs:dev -f t.tar -t $REGISTRY/mlops-labs:dev
cosign verify "${VER[@]}" $REGISTRY/mlops-labs:dev ; TAMPER=$?     # non-zero: "no signatures found"
echo "tamper-exit=$TAMPER"                             # must NOT be 0, or the tamper test proved nothing

python ../tools/record.py supply-chain --image "$REF" --trivy trivy-image.txt --sbom sbom.cdx.json \
  --verify verify.json --tamper-exit $TAMPER
rm -f t.txt t.tar                                      # scratch files; also keep cosign.key, cosign.pub, sbom.cdx.json, verify.json out of git
```

For a key-based Kyverno attestor, replace the `keyless` entry with
`keys: {publicKeys: <contents of cosign.pub>, rekor: {ignoreTlog: true}}`.

Model artifacts are blobs, not images. Sign the ONNX file before registration
and verify it before serving (capstone band 5; `model_signing` from OpenSSF
Model Signing does the same for a whole model directory):

```bash
COSIGN_PASSWORD= cosign sign-blob --yes --key cosign.key "${OFF[@]}" --output-signature model.onnx.sig model.onnx
cosign verify-blob "${VER[@]}" --signature model.onnx.sig model.onnx     # "Verified OK"; one changed byte fails
```
