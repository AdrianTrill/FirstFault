#!/bin/bash
# Lets SREGym break something, and starts one of FirstFault's programs there.
#   run.sh <driver|save|rematch|apart> <problem> [options of SREGym...]
set -euo pipefail
program=$1 problem=$2
shift 2
cd "$(dirname "$0")/../.."
cd "${SREGYM:-data/sregym/source}"

export SREGYM_AGENT_IMAGE=firstfault-sregym SREGYM_AGENT_REGISTRY=$PWD/firstfault.yaml
cat > "$SREGYM_AGENT_REGISTRY" <<YAML
agents:
  - name: firstfault
    kickoff_command: python -m clients.firstfault.$program
    install_script: $([[ "$program" =~ ^(rematch|apart)$ ]] && echo install-holmesgpt.sh || echo null)
    agent_version: "0.50.0"
    kickoff_env:
      HOLMES_CONTEXT_WINDOW: "${MODEL_CONTEXT_WINDOW:-262144}"
YAML
exec uv run main.py --agent firstfault --problem "$problem" "$@"
