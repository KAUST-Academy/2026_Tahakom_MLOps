# CPU route: kind cluster, fake GPUs, local registry

Run everything from the `Code/` directory. Needs Docker (8 CPUs and 10 GB or more for Docker Desktop; the
full platform uses about 8.5 GB, more once Argo CD manages an application; about 30 GB of free disk), `kind`, `kubectl`, `helm`, `jq`.

```bash
kind create cluster --config platform/kind/cluster.yaml      # about 30 s
platform/kind/local-registry.sh                              # the course-wide registry, about 2 s
platform/kind/fake-gpus.sh                                   # 4 fake nvidia.com/gpu on the "gpu" worker
platform/bootstrap.sh --cpu                                  # 15-25 min on a good connection
platform/verify-platform.sh                                  # every line PASS (or SKIP for optional ones)
export REGISTRY=localhost:5001                               # in every shell you use for the labs
```

`bootstrap.sh` creates the `postgres-auth` secret (random password, kept only in the cluster), the `mlops` and
`observability` namespaces and the Envoy `GatewayClass` named `eg`; re-running it is safe.

## One registry for the whole course

`local-registry.sh` starts one container, `kind-registry`, on `127.0.0.1:5001` and tells containerd on every node
that `localhost:5001/...` means that container. So `docker push localhost:5001/team-a/x:1` works on your laptop and
a manifest that says `image: localhost:5001/team-a/x@sha256:...` works in the cluster. C01.1, C02.1, C04.2, C08.2,
C10.1 and X1 all use it (`REGISTRY=localhost:5001`). `airgap-registry.sh` (X1) adds mirrors for docker.io, ghcr.io,
quay.io ... on top of the same container; `airgap-registry.sh --remove` takes them away again. If port 5001 is busy,
`PORT=5002 platform/kind/local-registry.sh` and `REGISTRY=localhost:5002`.

## Ports

The labs run their local reference servers on `localhost:8080`. The cluster's ingress NodePort 30080 is therefore
published on host port **8088**, so the two do not clash. Nothing in the course reaches the cluster through 8088
today; use `kubectl port-forward` for UIs.

## Docker 29 and `kind load docker-image`

Docker 29 stores images with the containerd image store, and `kind load docker-image` fails with `content digest
sha256:... not found`. Save an archive for your node's platform and load that (a file, not a pipe: `/dev/stdin`
gives `invalid tar header`):

```bash
docker save --platform linux/$(docker version -f '{{.Server.Arch}}') -o /tmp/img.tar my/image:tag
kind load image-archive /tmp/img.tar --name mlops
```

An image loaded this way has no repository digest: for digest-pinned manifests push to the local registry instead.

## Big images stall inside the cluster

If a pull inside a node makes no progress (a 700 MB image over a slow line), pull on the laptop, then
`docker save --platform ... -o x.tar` and `kind load image-archive x.tar --name mlops`, or push to `localhost:5001` and let the
registry serve the nodes.

## Git server for Argo CD (C04.2 Step 6)

`platform/kind/git-server.sh` starts a throwaway `git://` server on the kind network (no GitHub fork needed);
see the lab README.
