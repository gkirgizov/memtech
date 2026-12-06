# Local (macOS-safe) commands. GPU workloads go through skypilot/*.yaml — see docs/runbook.md.

default:
    @just --list

sync:
    uv sync --group dev --group synth --group dmm

lint:
    uv run ruff check .
    uv run ruff format --check .

fmt:
    uv run ruff check --fix .
    uv run ruff format .

test:
    uv run pytest -m "not gpu and not network" -q

test-all:
    uv run pytest -q

# --- cloud launch stubs (filled in P1) ---

dev-box:
    sky launch -c memtech-dev skypilot/dev.yaml

zoology-pool:
    @echo "P2: sky jobs launch skypilot/zoology-pool.yaml  (see runbook)"

train-340m ARCH:
    @echo "P3: sky jobs launch skypilot/train-340m.yaml --env ARCH={{ARCH}}  (see runbook)"
