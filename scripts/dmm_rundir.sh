#!/usr/bin/env bash
# Newest eval output dir whose config uses the given QA rows file and that has traces.
# usage: scripts/dmm_rundir.sh <rows stem, e.g. beam-100k-turn-jev--b32000>
set -euo pipefail
for d in $(ls -td outputs/longmemeval-dmm--*/*/); do
  if [[ -s "$d/traces.jsonl" ]] && grep -q "tasks_file = \"results/dmm/qa/$1.jsonl\"" "$d/config.toml"; then
    echo "$d"; exit 0
  fi
done
exit 1
