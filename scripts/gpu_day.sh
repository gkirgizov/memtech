#!/usr/bin/env bash
# DMM GPU day: one RunPod Community A40 (~$0.35/h) serving open System One filters on public
# proxy URLs. Everything else (sweeps, metrics) runs on the Mac against those URLs.
#
#   scripts/gpu_day.sh up        # create pod, start Kev-4B on :8009 and reflex-4B on :8010
#   scripts/gpu_day.sh url 8009  # https://<pod>-8009.proxy.runpod.net
#   scripts/gpu_day.sh down      # delete the pod (verify in `runpodctl pod list`)
set -euo pipefail
STATE=data/gpu_day.pod
IMAGE=${IMAGE:-runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404}
GPU=${GPU:-NVIDIA A40}

bootstrap() {
  cat <<'SH'
set -e
pip install -q uv
cd /workspace
git clone -q --depth 1 https://github.com/jaredpalmer/kev
git clone -q --depth 1 https://github.com/kshetrajna12/reflex
(cd kev && uv sync -q --extra serve && uv pip install -q flash-linear-attention \
  && nohup uv run --extra serve python -m kev.serve --run jaredpalmer/kev-4b --host 0.0.0.0 --port 8009 > /workspace/kev.log 2>&1 &)
(cd reflex && uv sync -q && nohup uv run reflex-serve --stable --host 0.0.0.0 --port 8010 > /workspace/reflex.log 2>&1 &)
sleep infinity
SH
}

case "${1:-}" in
  up)
    [[ -f $STATE ]] && { echo "pod already recorded in $STATE"; exit 1; }
    runpodctl pod create --name memtech-dmm --image "$IMAGE" --gpu-id "$GPU" \
      --cloud-type COMMUNITY --container-disk-in-gb 60 --ports "8009/http,8010/http,22/tcp" \
      --docker-args "bash -c '$(bootstrap | sed "s/'/'\\\\''/g")'" --output json | tee "$STATE.json"
    python3 -c 'import json;print(json.load(open("'"$STATE.json"'"))["id"])' > "$STATE"
    echo "pod $(cat $STATE); watch: until curl -sf \$(scripts/gpu_day.sh url 8009)/v1/models; do sleep 10; done"
    ;;
  url) echo "https://$(cat $STATE)-${2:-8009}.proxy.runpod.net" ;;
  down)
    runpodctl pod delete "$(cat $STATE)" && rm -f "$STATE" "$STATE.json"
    runpodctl pod list
    ;;
  *) sed -n 2,8p "$0"; exit 1 ;;
esac
