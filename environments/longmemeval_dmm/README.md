# longmemeval-dmm

LongMemEval QA over the context a memory arm retrieved, judged with LongMemEval's own per-type prompts (byte-identical to `src/evaluation/evaluate_qa.py`). The answer prompt already holds the arm's context, so every arm is compared at the same answerer, judge and context budget.

Rows come from the DMM track:

```bash
uv run python -m memtech.dmm.qa build results/dmm/s-turn-bm25-norm.jsonl --budget 16000   # or: oracle | none
uv run eval @ configs/dmm/qa.toml --env.taskset.tasks-file results/dmm/qa/<rows>.jsonl --env.taskset.split test
uv run python -m memtech.dmm.qa summary outputs/longmemeval-dmm--*/<run>/ --ref <oracle run dir>
```

Reward `correct` is the judge's yes/no. Metrics: `evidence_sessions_in_context` (share of gold sessions the arm put in context; −1 for abstention questions) and `context_chars`. Splits `dev` / `test` / `all` follow `memtech.dmm.data.split`.
