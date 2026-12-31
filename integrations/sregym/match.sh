#!/bin/bash
# Lets FirstFault and HolmesGPT play the locked faults, or those that are named, one by one.
#   METER=<address of `firstfault sregym meter`> MODEL=<its name> match.sh <folder> [problem...]
# Whatever is complete in the folder isn't played again, so an interrupted match goes on.
set -euo pipefail
mkdir -p "$1"
folder=$(cd "$1" && pwd)
shift
cd "$(dirname "$0")/../.."
[ $# -gt 0 ] || mapfile -t problems < <(jq -r '.locked[]' src/firstfault/sregym/problems.json)
[ $# -eq 0 ] || problems=("$@")
results=$(cd "${SREGYM:-data/sregym/source}" && pwd)/results
mkdir -p "$results"
export AGENT_API_KEY=none JUDGE_API_KEY=none JUDGE_API_BASE=$METER/judge/v1

note() { echo "$(date -u +%FT%TZ) $*" >> "$folder/$log"; }

# The meter only takes questions for the model, so 501 is its answer to anything else.
while sleep 10; do
  code=$(curl --silent --max-time 8 --output /dev/null --write-out '%{http_code}' "$METER" || true)
  [ "$code" = 501 ] || log=outages.log note "the model can't be reached ($code)"
done &
trap "kill $!" EXIT

for index in "${!problems[@]}"; do
  number=$(printf %02d $((index + 1)))
  [ ! -e "$folder/$number/complete" ] || continue
  log=progress.log note "$number starts"
  touch "$folder/started"
  # The tools see the address of the model. So it has numbers instead of the fault's name, and the
  # time, because a fault can be played again.
  AGENT_API_BASE=$METER/$number-$(date -u +%m%d%H%M%S) bash integrations/sregym/run.sh rematch "${problems[$index]}" \
    --model "openai/$MODEL" --stages diagnosis --agent-timeout 3600 > "$folder/$number.log" 2>&1 || true
  rm -rf "${folder:?}/$number"
  # If the setup breaks early, SREGym leaves no results.
  new=$(find "$results" -mindepth 1 -maxdepth 1 -type d -newer "$folder/started" | tail -1)
  mkdir "$folder/$number"
  [ -z "$new" ] || cp -r "$new/firstfault/." "$folder/$number"
  runs=$(find "$folder/$number" -path '*/rematch/*-[0-9].json' \
    -exec jq --raw-output 'select(has("error") | not) | .tool' {} + | wc -l)
  [ "$runs" -ne 6 ] || touch "$folder/$number/complete"
  log=progress.log note "$number has $runs runs"
done
