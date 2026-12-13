#!/usr/bin/env bash
set -Eeuo pipefail

[[ $# -ge 2 ]] || { echo "Uso: $0 {local|azure} IMAGEM[:TAG]" >&2; exit 2; }
ENV_SHORT="$1"
IMAGE="$2"
case "$ENV_SHORT" in
  local) LABEL="Local-CachyOS" ;;
  azure) LABEL="Azure-Standard_B2ls_v2" ;;
  *) echo "Ambiente inválido: $ENV_SHORT" >&2; exit 2 ;;
esac
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
REPETITIONS="${REPETITIONS:-5}"
UDP_BANDWIDTH="${UDP_BANDWIDTH:-500M}"
OUT="${OUT:-results/actual/$ENV_SHORT}"
DOCKER_LIMITS=()
case "${RESOURCE_PROFILE:-host}" in
  host) ;;
  matched) DOCKER_LIMITS=(--cpus=2 --memory=4g --memory-swap=4g) ;;
  *) echo "RESOURCE_PROFILE deve ser host ou matched" >&2; exit 2 ;;
esac

for ((rep=1; rep<=REPETITIONS; rep++)); do
  REP_DIR="$OUT/$RUN_ID/rep-$(printf '%02d' "$rep")"
  mkdir -p "$REP_DIR"
  SUFFIX="${ENV_SHORT//[^a-zA-Z0-9]/-}-$RUN_ID-$rep"
  NETWORK="bench-net-$SUFFIX"
  SERVER="iperf-server-$SUFFIX"
  cleanup() {
    docker rm -f "$SERVER" >/dev/null 2>&1 || true
    docker network rm "$NETWORK" >/dev/null 2>&1 || true
  }
  trap cleanup EXIT
  cleanup
  docker network create "$NETWORK" >/dev/null
  docker run -d "${DOCKER_LIMITS[@]}" --name "$SERVER" --network "$NETWORK" "$IMAGE" iperf3 -s >/dev/null
  sleep 2
  docker run --rm "${DOCKER_LIMITS[@]}" --network "$NETWORK" "$IMAGE" \
    iperf3 -c "$SERVER" -t "${IPERF_DURATION:-30}" -P 1 -J \
    > "$REP_DIR/iperf_tcp_forward.json"
  docker run --rm "${DOCKER_LIMITS[@]}" --network "$NETWORK" "$IMAGE" \
    iperf3 -c "$SERVER" -t "${IPERF_DURATION:-30}" -P 1 -R -J \
    > "$REP_DIR/iperf_tcp_reverse.json"
  docker run --rm "${DOCKER_LIMITS[@]}" --network "$NETWORK" "$IMAGE" \
    iperf3 -c "$SERVER" -u -b "$UDP_BANDWIDTH" -t "${IPERF_DURATION:-30}" -J \
    > "$REP_DIR/iperf_udp.json"
  cleanup
  trap - EXIT
  python3 scripts/append_iperf_metrics.py \
    --metrics "$REP_DIR/metrics.json" \
    --tcp-forward "$REP_DIR/iperf_tcp_forward.json" \
    --tcp-reverse "$REP_DIR/iperf_tcp_reverse.json" \
    --udp "$REP_DIR/iperf_udp.json"
  echo "iPerf3 repetição $rep/$REPETITIONS concluída: $REP_DIR"
done
