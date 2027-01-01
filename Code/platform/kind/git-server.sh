#!/usr/bin/env bash
# Tahakom MLOps course v6.6
# CPU route: a throwaway Git server on the kind network, so Argo CD (C04.2 Step 6, capstone M3) has a
# repository it can reach without a GitHub fork. Anonymous git:// protocol, for the lab only.
#
#   platform/kind/git-server.sh            # start it (idempotent); prints the repoURL for argocd/*.yaml
#   platform/kind/git-server.sh --push     # push the current branch of the repo you are in, as `main`
#   platform/kind/git-server.sh --remove   # stop and delete it
#
# Inside the cluster the URL is git://course-git/team-repo.git (the container name resolves on the
# kind network); from your laptop it is git://localhost:9418/team-repo.git.
set -euo pipefail
NAME=course-git
REPO=team-repo.git
case "${1:-}" in
  --remove) docker rm -f "$NAME" >/dev/null 2>&1 || true; echo "removed $NAME"; exit 0 ;;
  --push)
    git push --force "git://127.0.0.1:9418/${REPO}" HEAD:refs/heads/main
    echo "pushed $(git rev-parse --short HEAD) to git://course-git/${REPO} (branch main)"; exit 0 ;;
  "") ;;
  *) echo "usage: $0 [--push|--remove]" >&2; exit 2 ;;
esac

if [ "$(docker inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null || true)" != "true" ]; then
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker run -d --name "$NAME" --restart=unless-stopped --network kind -p 127.0.0.1:9418:9418 alpine:3.20 sh -c "
    apk add --no-cache git git-daemon >/dev/null &&
    git init --bare -q -b main /srv/git/${REPO} &&
    exec git daemon --reuseaddr --export-all --enable=receive-pack --base-path=/srv/git --verbose /srv/git" >/dev/null
  printf 'waiting for the git daemon '
  for _ in $(seq 1 60); do
    git ls-remote "git://127.0.0.1:9418/${REPO}" >/dev/null 2>&1 && break
    printf '.'; sleep 2
  done
  echo
fi
git ls-remote "git://127.0.0.1:9418/${REPO}" >/dev/null 2>&1 || { echo "git daemon did not start: docker logs $NAME" >&2; exit 1; }
echo "repoURL for argocd/project.yaml and argocd/application.yaml: git://${NAME}/${REPO}"
