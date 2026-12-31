#!/usr/bin/env bash
# Docker and the kind nodes wait for minutes, or forever, on a download that stalls. This closes their connections
# that received less than MIN_MB in EVERY seconds (a new one is usually fast here); they then download that layer again. Started by lib.sh, ends with the run.
#   bash net_watch.sh PID     until this process ends
NAMES=${NAMES:-dockerd|containerd}; PORT=${PORT:-443}; EVERY=${EVERY:-20}; MIN_MB=${MIN_MB:-10}
nodes() { docker ps -q --filter label=io.x-k8s.kind.cluster 2> /dev/null | xargs -r docker inspect -f '{{.State.Pid}}' 2> /dev/null; }
in_net() { local p=$1; shift; if [ "$p" = 1 ]; then "$@"; else nsenter -t "$p" -n "$@"; fi; }     # 1 = the VM itself, else a kind node
conns() { in_net "$1" ss -tinpHO state established "( dport = :$PORT )" 2> /dev/null | grep -E "\"($NAMES)\"" | awk -v p="$1" '{n = split($3, a, ":"); b = 0; for (i = 5; i <= NF; i++) if ($i ~ /^bytes_received:/) b = substr($i, 16); print p, a[n], b, $4}'; }
declare -A old
while kill -0 "$1" 2> /dev/null; do
  declare -A now=()
  while read -r p lport bytes peer; do
    k=$p:$lport; now[$k]=$bytes
    if [ -n "${old[$k]:-}" ] && [ $((bytes - old[$k])) -lt $((MIN_MB * 1000000)) ]; then
      in_net "$p" ss -K state established "( dport = :$PORT and sport = :$lport )" > /dev/null 2>&1; how="ss -K"
      if conns "$p" | grep -q "^$p $lport "; then      # the kernel cannot do that: answer its next keepalive with a reset
        how=iptables; R="OUTPUT -p tcp --sport $lport --dport $PORT -j REJECT --reject-with tcp-reset"
        (in_net "$p" iptables -I $R && sleep 25; in_net "$p" iptables -D $R) > /dev/null 2>&1 &
      fi
      echo "$(date +%T) closed a slow connection to $peer: $(((bytes - old[$k]) / 1000)) KB in $EVERY s ($([ "$p" = 1 ] && echo Docker || echo "kind node"), $how)"; unset "now[$k]"
    fi
  done < <(for n in 1 ${NODES:-$(nodes)}; do conns "$n"; done)
  old=(); for k in "${!now[@]}"; do old[$k]=${now[$k]}; done
  for ((i = 0; i < EVERY; i++)); do kill -0 "$1" 2> /dev/null || break; sleep 1; done
done
wait
