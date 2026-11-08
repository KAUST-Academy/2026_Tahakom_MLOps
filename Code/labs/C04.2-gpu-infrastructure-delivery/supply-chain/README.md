# Supply chain without GitHub OIDC (CPU / offline route)

The cloud route signs keyless from `workflows/image.yml`. Offline, the same
mechanics run with a key pair and a local registry; only the attestor changes.

```bash
docker run -d -p 5001:5000 --name reg registry:2      # plain HTTP: add --allow-insecure-registry to cosign if needed
docker build -t localhost:5001/mlops-labs:dev ../../.. && docker push localhost:5001/mlops-labs:dev
REF=localhost:5001/mlops-labs@$(crane digest localhost:5001/mlops-labs:dev)

trivy image --severity CRITICAL --ignore-unfixed --exit-code 1 "$REF" | tee trivy-image.txt
trivy image --format cyclonedx --output sbom.cdx.json "$REF"

COSIGN_PASSWORD= cosign generate-key-pair             # cosign.key stays out of git (.gitignore)
# cosign v3 offline: classic signature format, no TUF signing config, no transparency log
OFF="--new-bundle-format=false --use-signing-config=false --tlog-upload=false"
COSIGN_PASSWORD= cosign sign   --yes --key cosign.key $OFF "$REF"
COSIGN_PASSWORD= cosign attest --yes --key cosign.key $OFF --type cyclonedx --predicate sbom.cdx.json "$REF"
VER="--key cosign.pub --new-bundle-format=false --insecure-ignore-tlog"
cosign verify $VER "$REF" > verify.json
cosign verify-attestation $VER --type cyclonedx "$REF" > /dev/null && echo "SBOM attestation verified"

# Tamper test: add a layer under the same tag; nothing signed the new digest.
echo tamper > t.txt && tar cf t.tar t.txt && crane append -b localhost:5001/mlops-labs:dev -f t.tar -t localhost:5001/mlops-labs:dev
cosign verify $VER localhost:5001/mlops-labs:dev ; echo "exit=$?"     # non-zero: "no signatures found"

python ../tools/record.py supply-chain --image "$REF" --trivy trivy-image.txt --sbom sbom.cdx.json \
  --verify verify.json --tamper-exit 10
```

For a key-based Kyverno attestor, replace the `keyless` entry with
`keys: {publicKeys: <contents of cosign.pub>, rekor: {ignoreTlog: true}}`.

Model artifacts are blobs, not images. Sign the ONNX file before registration
and verify it before serving (capstone band 5; `model_signing` from OpenSSF
Model Signing does the same for a whole model directory):

```bash
COSIGN_PASSWORD= cosign sign-blob --yes --key cosign.key $OFF --output-signature model.onnx.sig model.onnx
cosign verify-blob $VER --signature model.onnx.sig model.onnx     # "Verified OK"; one changed byte fails
```
