FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1
WORKDIR /work

# IOzone is packaged in Ubuntu's Multiverse component.
RUN if [ -f /etc/apt/sources.list.d/ubuntu.sources ]; then \
      sed -i '/^Components:/ { /multiverse/! s/$/ multiverse/; }' /etc/apt/sources.list.d/ubuntu.sources; \
    fi \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates \
       fio \
       iperf3 \
       iozone3 \
       jq \
       procps \
       python3 \
       sysbench \
       util-linux \
    && rm -rf /var/lib/apt/lists/*

COPY scripts/benchmark-container.sh /usr/local/bin/benchmark-container
COPY scripts/benchmark_container.py /usr/local/bin/benchmark_container.py
RUN chmod 0755 /usr/local/bin/benchmark-container /usr/local/bin/benchmark_container.py \
    && mkdir -p /results /bench-data

# Geekbench is proprietary and is not redistributed in this image.
# If used, install/provide its licensed CLI separately and archive its JSON export.
CMD ["bash"]
