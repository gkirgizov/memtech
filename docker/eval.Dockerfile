# memtech eval image — lm-eval + kvpress + fla (for evaluating fla checkpoints).
# flash-attn included: fla transformer/hybrid rows hard-require it at inference too.

FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-devel

# keep in sync with docker/train.Dockerfile
ARG FLASH_ATTN_WHEEL="https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.3.post1/flash_attn-2.8.3.post1+cu12torch2.7cxx11abiTRUE-cp311-cp311-linux_x86_64.whl"

RUN pip install --no-cache-dir \
        "flash-linear-attention[cuda]==0.5.2" \
        "lm_eval[hf]==0.4.12" \
        "kvpress==0.5.4" \
        wandb && \
    pip install --no-cache-dir "$FLASH_ATTN_WHEEL"

RUN python -c "import fla.models, lm_eval, kvpress, flash_attn; print('eval image OK')"
