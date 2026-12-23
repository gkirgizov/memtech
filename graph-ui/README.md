# memtech graph

Open [memtech.html](snapshots/memtech.html) for the self-contained BEAM demo. The HTML includes the Rust WebAssembly module and a compressed public benchmark snapshot. A modern browser can open it from disk. No model, network, build step or API key is needed for this file.

## Run locally

From the repository root, using the existing environment with the DMM dependencies, run one of the following commands and open [127.0.0.1:8765](http://127.0.0.1:8765).

```sh
# Frozen development graph
.venv/bin/python graph-ui/serve.py

# Follow the installed memtech service for this checkout
.venv/bin/python graph-ui/serve.py --live .

# Follow a specific project folder, e.g. a saved BEAM development run
.venv/bin/python graph-ui/serve.py --store data/omnimem/state-beam10m-graph/projects/beam_exp_user_graph-v1-10m_1
```

The server binds to IPv4 loopback. Use `--port 8766` for a second instance. A live view contains the selected project's prompts and replies. Keep it local. Other processes on this machine can request those records while the server is running.

`--live` resolves the repository root and its shared project under `$MEMTECH_HOME/projects` (default `~/.memtech/projects`). Use `--store` for legacy plugin folders. An empty project waits for its first completed exchange. The viewer never starts the writer, invokes recall, reads API credentials or writes into the service store. Session files supply messages and blocks. Threads appear when the service writes `graph/state.json`. The service currently does not persist themes.

## Explore

- Select a star or title to bring it into focus. Select the central title to read its contents and see **every** direct link. Select a message to read the prompt and reply.
- Hover over a node or move keyboard focus to its label to trace a shortest path in coral. On touchscreens, hold for 300 ms and release to preview without entering. Direct neighbors keep their usual highlight. A hollow coral marker represents a step outside the sampled scene.
- Start with **Multivariable Calculus → Gradients**. Open a source block, then follow a different linked thread or its enclosing session. The left level selector lists all nodes of that kind. It moves to the bottom on phones.
- Drag to pan, pinch or scroll to zoom, and use the crosshair or **0** to recenter. The back arrow or **Esc** restores the previous camera. The logo returns home.
- **/** searches titles, notes, prompts and replies. **Enter** opens the first match. Arrow keys pan and **+** and **−** zoom. The settings menu controls mist, distant labels and reduced motion.

## Data and rendering

The demo uses conversation 6 of BEAM 1M and the repository's existing theme and ledger runs for `beam-1m:15`. It preserves the graph builder's 5 themes, 27 threads, 92 blocks, 10 sessions and 886 messages. The 1,309 links represent 23 theme memberships, 308 thread-to-block provenance links and 978 session-to-block or block-to-message links. The two paths meet at blocks. Display excerpts use recorded notes or the first prompt. The graph title drops a trailing “Concepts” for compactness. Full titles remain in the inspector.

The layout encodes navigation distance and hierarchy. Euclidean distance is not a similarity score. The first ring is capped at 12 labels on desktop and 6 on narrow screens. A breadth-first traversal interleaves branches for up to four hops and 1,633 points. Cross-links among those points are retained. This is a local explorer. The index and inspector provide access to nodes outside the current projection.

I reviewed [cosmos.gl v3](https://openjsf.org/blog/cosmos-gl-v3), [Sigma v4](https://www.sigmajs.org/concepts/styles-and-primitives/) and [Graphistry's edge renderer](https://www.graphistry.com/blog/graphistry-2-53-0-large-graph-visualization-at-10-million-edges). The key choices here were to keep connections visible during gestures, batch similar strokes and avoid running a continuous layout. A bounded, text-first neighborhood fits a smaller rendering pipeline.

- Paths count each link once in either direction. The search expands the full adjacency index by breadth-first layers only when needed, caches predecessors per scene and prefers a fully drawn route on ties.
- Rust in `src/lib.rs` owns deterministic placement, depth projection, viewport culling, picking and the density texture. It shares a packed buffer with JavaScript.
- Canvas 2D draws batched curved links, cached glow sprites and a separate static sky. DOM buttons provide accessible text with collision checks. The camera sleeps once motion settles. The mist transition uses transient compositor layers.
- Live mode loads topology and short labels. The server keeps the full records and returns bodies on demand. While the page is visible, the sidecar checks file metadata about every 800 ms. A change reparses affected files and compares the assembled index. Server-sent events carry deltas. A reconnect resynchronizes the index. An unrelated update skips repainting the graph.
- Initial index and server memory scale with the whole project. Search scans text on demand. This PoC does not benchmark million-node rendering or guarantee a particular frame rate.

## Reproduce

Generated snapshots stay out of Git, following the repository's treatment of benchmark transcripts. To regenerate them on a checkout with the local BEAM parquet data and `results/dmm/{ledger,themes}-beam-1m:15.jsonl`, run the following from the repository root.

```sh
.venv/bin/python graph-ui/graph.py
.venv/bin/python graph-ui/serve.py --export
```

The export command only packages the public demo. The web directory includes the small compiled module. To rebuild it with a Rust toolchain that has the WebAssembly target, run these commands from `graph-ui`.

```sh
rustup target add wasm32-unknown-unknown
rustup run stable cargo build --release --target wasm32-unknown-unknown
cp target/wasm32-unknown-unknown/release/memtech_graph.wasm web/space.wasm
../.venv/bin/python serve.py --export
```

Run the tests from `graph-ui`. Generate the snapshot first to include the data-specific assertions.

```sh
cargo test --offline
node --test tests/model.test.cjs
../.venv/bin/python -m pytest -q tests
```
