# memtech eval image — lm-eval + kvpress + fla (for evaluating fla checkpoints).
# flash-attn included: fla transformer/hybrid rows hard-require it at inference too.

FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-devel

ARG FLASH_ATTN_WHEEL=""

RUN pip install --no-cache-dir \
        "flash-linear-attention[cuda]==0.5.2" \
        "lm_eval[hf]==0.4.12" \
        "kvpress==0.5.4" \
        wandb && \
    if [ -n "$FLASH_ATTN_WHEEL" ]; then pip install --no-cache-dir "$FLASH_ATTN_WHEEL"; fi

RUN python -c "import fla.models, lm_eval, kvpress; print('eval image OK')"
