# memtech train image — the ONLY place the training pin lattice is resolved.
# Build/push in P1; every SkyPilot train task references the pushed tag, never rebuilds.
#
# Pin set (docs/runbook.md):
#   fla==0.5.2 [cuda]  ·  torchtitan@0b44d4c  ·  datasets==4.5.0 (flame #53)
#   flame = gkirgizov/flame@memtech (carries `import fla.models` workaround, #52)
#   flash-attn: prebuilt wheel (required by fla attention layers) — URL below, keep in sync
#   with the torch/CUDA/python ABI of the base image.

FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-devel

# TODO(P1): resolve exact flash-attn wheel URL for this ABI and record it here.
ARG FLASH_ATTN_WHEEL=""

RUN pip install --no-cache-dir "flash-linear-attention[cuda]==0.5.2" "datasets==4.5.0" wandb && \
    pip install --no-cache-dir "git+https://github.com/pytorch/torchtitan.git@0b44d4c" && \
    if [ -n "$FLASH_ATTN_WHEEL" ]; then pip install --no-cache-dir "$FLASH_ATTN_WHEEL"; fi

# flame fork, editable so config/debug diffs are inspectable on-pod
RUN git clone --branch memtech https://github.com/gkirgizov/flame /opt/flame && \
    pip install --no-cache-dir -e /opt/flame

# smoke: registration path that CPU CI can never test
RUN python -c "import fla.models; print('fla.models OK')"
