#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'HELP'
Uso: ./scripts/run_benchmark_suite.sh {local|azure} IMAGEM[:TAG]
Variáveis opcionais:
  REPETITIONS=5              número de repetições independentes
  RESOURCE_PROFILE=host      host (predefinição) ou matched (limita a 2 CPU/4 GiB)
  RUN_ID=identificador       identificador comum para todos os testes
  FIO_RUNTIME=30             duração FIO por repetição, em segundos
  FIO_FILESIZE=1G            tamanho do ficheiro FIO
  IOZONE_FILESIZE=1G         tamanho do ficheiro IOzone
  SYSBENCH_TOTAL_SIZE=10G    volume transferido no Sysbench
HELP
}

[[ $# -ge 2 ]] || { usage >&2; exit 2; }
ENV_SHORT="$1"
IMAGE="$2"
case "$ENV_SHORT" in
  local) LABEL="Local-CachyOS" ;;
  azure) LABEL="Azure-Standard_B2ls_v2" ;;
  *) echo "Ambiente inválido: $ENV_SHORT (usar local ou azure)" >&2; exit 2 ;;
esac

REPETITIONS="${REPETITIONS:-5}"
RESOURCE_PROFILE="${RESOURCE_PROFILE:-host}"
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
OUT="${OUT:-results/actual/$ENV_SHORT}"
WORK_DIR="$OUT/$RUN_ID/work"
STARTED_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
mkdir -p "$OUT/$RUN_ID" "$WORK_DIR"

[[ "$REPETITIONS" =~ ^[1-9][0-9]*$ ]] || { echo "REPETITIONS tem de ser inteiro positivo" >&2; exit 2; }
DOCKER_LIMITS=()
case "$RESOURCE_PROFILE" in
  host) ;;
  matched) DOCKER_LIMITS=(--cpus=2 --memory=4g --memory-swap=4g) ;;
  *) echo "RESOURCE_PROFILE deve ser host ou matched" >&2; exit 2 ;;
esac

docker image inspect "$IMAGE" >/dev/null 2>&1 || {
  echo "Imagem não encontrada: $IMAGE. Constrói-a com: docker build -t $IMAGE ." >&2; exit 1;
}
IMAGE_ID="$(docker image inspect --format '{{.Id}}' "$IMAGE")"
IMAGE_DIGESTS="$(docker image inspect --format '{{json .RepoDigests}}' "$IMAGE")"

./scripts/collect_host_info.sh "$OUT/$RUN_ID/host-info.txt"

for ((rep=1; rep<=REPETITIONS; rep++)); do
  printf '\n=== %s | execução %s | repetição %02d/%02d | perfil %s ===\n' \
    "$LABEL" "$RUN_ID" "$rep" "$REPETITIONS" "$RESOURCE_PROFILE"
  docker run --rm \
    "${DOCKER_LIMITS[@]}" \
    -e LABEL="$LABEL" \
    -e RUN_ID="$RUN_ID" \
    -e REPETITION="$rep" \
    -e FIO_RUNTIME="${FIO_RUNTIME:-30}" \
    -e FIO_FILESIZE="${FIO_FILESIZE:-1G}" \
    -e IOZONE_FILESIZE="${IOZONE_FILESIZE:-1G}" \
    -e SYSBENCH_TOTAL_SIZE="${SYSBENCH_TOTAL_SIZE:-10G}" \
    -v "$PWD/$OUT:/results" \
    -v "$PWD/$WORK_DIR:/bench-data" \
    "$IMAGE" /usr/local/bin/benchmark-container all
done

# Execute the same-host Docker bridge tests and append their metrics to metrics.json.
RUN_ID="$RUN_ID" REPETITIONS="$REPETITIONS" OUT="$OUT" \
  RESOURCE_PROFILE="$RESOURCE_PROFILE" \
  ./scripts/run_iperf_pair.sh "$ENV_SHORT" "$IMAGE"

cat > "$OUT/$RUN_ID/run-config.txt" <<EOF
run_id=$RUN_ID
environment=$LABEL
repetitions=$REPETITIONS
resource_profile=$RESOURCE_PROFILE
image=$IMAGE
image_id=$IMAGE_ID
image_repo_digests=$IMAGE_DIGESTS
fio_runtime_seconds=${FIO_RUNTIME:-30}
fio_file_size=${FIO_FILESIZE:-1G}
iozone_file_size=${IOZONE_FILESIZE:-1G}
sysbench_total_size=${SYSBENCH_TOTAL_SIZE:-10G}
run_started_utc=$STARTED_UTC
run_finished_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF
printf '\nExecução concluída. Resultados: %s/%s\n' "$OUT" "$RUN_ID"
printf 'Converter resultados: python3 scripts/parse_results.py --input "%s/%s"\n' "$OUT" "$RUN_ID"
