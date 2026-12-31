#!/bin/bash
# Prepares a Linux computer with Docker, kubectl, Helm, kind, jq and uv: SREGym, its cluster, and
# its agent image with FirstFault added. SREGym wants 8 cores and 16 GB of memory.
set -euo pipefail
cd "$(dirname "$0")/../.."
sregym=${SREGYM:-data/sregym/source}

if [ ! -d "$sregym" ]; then
  git clone --quiet https://github.com/SREGym/SREGym "$sregym"
  git -C "$sregym" checkout --quiet "$(jq -r .commit src/firstfault/sregym/problems.json)"
  git -C "$sregym" submodule update --quiet --init --recursive
  # SREGym's network filter only lets agents through that it knows.
  sed -i 's/^LITELLM_AGENTS = {/&"firstfault", /' "$sregym/sregym/service/provider_endpoints.py"
  grep -q '^LITELLM_AGENTS = {"firstfault"' "$sregym/sregym/service/provider_endpoints.py"
fi

rm -rf dist
uv build --quiet --wheel
uv export --quiet --no-dev --no-emit-project --no-hashes --output-file dist/requirements.txt
docker build --quiet --file integrations/sregym/Dockerfile --tag firstfault-sregym .

sudo sysctl -q -w fs.inotify.max_user_instances=1024 fs.inotify.max_user_watches=1048576
sudo mkdir -p /run/udev
cd "$sregym"
uv sync --quiet
kind get clusters 2>/dev/null | grep -q '^kind$' || bash kind/setup_kind_cluster.sh
