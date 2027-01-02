# Tahakom MLOps course v6.7
"""Populate the RWO volumes before serving. Run only on the reserved lab sandbox."""
import argparse
import json
from preflight import LAB, ROOT, get, kubectl, profile, reserve


def create(obj):
    kubectl("create", "-f", "-", data=json.dumps(obj))


def stage(mode):
    name = "allam-7b" if mode == "allam" else "qwen3-0.6b"
    path = ROOT / "assets" / name
    if not ((path / "config.json").is_file() and any(path.glob("*.safetensors")) and any(path.glob("tokenizer.*"))):
        raise SystemExit(f"Fetch the full model into {path} first.")
    pod = profile("allam" if mode == "allam" else "single")[0]["spec"]["template"]["spec"]
    node = reserve()
    pod["nodeSelector"]["kubernetes.io/hostname"] = node["metadata"]["labels"]["kubernetes.io/hostname"]
    pod["restartPolicy"] = "Never"
    pod["automountServiceAccountToken"] = False
    container = pod["containers"][0]
    for key in ("ports", "args", "readinessProbe"):
        container.pop(key)
    container.update(command=["python", "-c", "import time; time.sleep(7200)"],
                     resources={"requests": {"cpu": "1", "memory": "6Gi"}, "limits": {"cpu": "2", "memory": "10Gi"}})
    for m in container["volumeMounts"]:
        m.pop("readOnly", None)
    existing = {p["metadata"]["name"] for p in get("pvc")["items"]}
    claims = {"course-assets": "40Gi"}
    if mode == "qwen3":
        claims["c071-adapters"] = "2Gi"
    for claim, size in claims.items():
        if claim not in existing:
            create({"apiVersion": "v1", "kind": "PersistentVolumeClaim", "metadata": {"name": claim},
                    "spec": {"accessModes": ["ReadWriteOnce"], "resources": {"requests": {"storage": size}}}})
    loader = "day7-loader"
    create({"apiVersion": "v1", "kind": "Pod", "metadata": {"name": loader}, "spec": pod})
    try:
        kubectl("wait", "--for=condition=Ready", "pod/"+loader, "--timeout=10m")

        def remote(script):
            return kubectl("exec", loader, "--", "python", "-c", script).strip()

        size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
        target = "/assets/" + name
        if remote(f"import os; print(os.path.exists('{target}'))") == "False":
            if int(remote("import shutil; print(shutil.disk_usage('/assets').free)")) <= size:
                raise SystemExit("Insufficient PVC space")
            kubectl("cp", "--no-preserve", str(path), loader + ":" + target)
        verify = f"""from pathlib import Path
p=Path('{target}')
assert (p/'config.json').read_bytes() and any(p.glob('tokenizer.*'))
for f in { {f.name:f.stat().st_size for f in path.glob('*.safetensors')}!r }.items():
    assert (p/f[0]).stat().st_size == f[1] and (p/f[0]).open('rb').read(1)
"""
        remote(verify)
        if mode == "qwen3":
            if remote("import os; print(any(x.startswith('tone-') for x in os.listdir('/adapters')))") != "True":
                cm = kubectl("create", "configmap", "day7-builder", "--from-file="+str(LAB/"lora/make_adapters.py"),
                             "--dry-run=client", "-o", "yaml")
                kubectl("apply", "-f", "-", data=cm)
                pod["volumes"].append({"name": "builder", "configMap": {"name": "day7-builder"}})
                container["volumeMounts"].append({"name": "builder", "mountPath": "/builder"})
                container["command"] = ["python", "/builder/make_adapters.py", "--base", target, "--out", "/adapters", "--mode", "random"]
                create({"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": "day7-build"},
                        "spec": {"backoffLimit": 0, "template": {"spec": pod}}})
                kubectl("wait", "--for=condition=complete", "job/day7-build", "--timeout=15m")
                kubectl("delete", "job/day7-build", "configmap/day7-builder")
            print(remote("""import hashlib,json
from pathlib import Path
digests={}
for name in ['tone-arabic','tone-formal','tone-brief']:
    p=Path('/adapters')/name
    assert json.loads((p/'adapter_config.json').read_text())['r']==8
    data=(p/'adapter_model.safetensors').read_bytes()
    assert data
    digests[name]='sha256:'+hashlib.sha256(data).hexdigest()
print(json.dumps(digests))"""))
    finally:
        kubectl("delete", "pod/"+loader)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["qwen3", "allam"])
    stage(parser.parse_args().mode)
