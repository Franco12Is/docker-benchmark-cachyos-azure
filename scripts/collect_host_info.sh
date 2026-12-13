#!/usr/bin/env bash
set -Eeuo pipefail

OUT="${1:-host-info-$(hostname)-$(date -u +%Y%m%dT%H%M%SZ).txt}"
mkdir -p "$(dirname "$OUT")"
{
  echo "=== UTC ==="; date -u --iso-8601=seconds
  echo "=== OS ==="; cat /etc/os-release 2>/dev/null || true
  echo "=== KERNEL / ARCH ==="; uname -a; uname -m
  echo "=== CPU ==="; lscpu
  echo "=== MEMORY ==="; free -h
  echo "=== STORAGE DEVICES ==="; lsblk -o NAME,MODEL,SIZE,ROTA,FSTYPE,MOUNTPOINTS
  echo "=== FILESYSTEMS ==="; df -hT
  echo "=== DOCKER VERSION ==="; docker version 2>&1 || true
  echo "=== DOCKER INFO ==="; docker info 2>&1 || true
  echo "=== DOCKER CONTAINERS ==="; docker ps --no-trunc 2>&1 || true
  echo "=== NETWORK INTERFACES ==="; ip -brief address 2>&1 || true
  echo "=== PACKAGE VERSIONS ==="
  command -v fio >/dev/null && fio --version || true
  command -v iozone >/dev/null && iozone -v 2>&1 | head -n 2 || true
  command -v iperf3 >/dev/null && iperf3 --version | head -n 1 || true
  command -v sysbench >/dev/null && sysbench --version || true
} > "$OUT"
echo "Informação do anfitrião guardada em $OUT"
