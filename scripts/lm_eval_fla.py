#!/usr/bin/env python
"""lm-eval entry point that works for fla checkpoints.

Since fla 0.5.0, `import fla` does NOT register model classes with transformers
(flame issue #52) — the stock `lm_eval` CLI therefore cannot load fla-hub or
flame-trained checkpoints, and `trust_remote_code` does not help (configs resolve
against the installed package). This wrapper is the mandated entry point for every
T1/T3/A0 invocation; use it exactly like `lm_eval` (same flags).
"""

import fla.models  # noqa: F401  (side effect: AutoConfig/AutoModel registration)
from lm_eval.__main__ import cli_evaluate

if __name__ == "__main__":
    cli_evaluate()
