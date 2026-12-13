#!/usr/bin/env bash
set -Eeuo pipefail

case "${1:-all}" in
  all) shift || true; exec python3 /usr/local/bin/benchmark_container.py "$@" ;;
  help|-h|--help)
    echo "Uso: benchmark-container all"
    echo "Executa uma repetição; a orquestração das repetições é feita no host."
    ;;
  *) echo "Modo desconhecido: $1" >&2; exit 2 ;;
esac
