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
- Start with **Multivariable Calculus → Gradients**. Open a source block, then follow a different linked thread or its enclosing session. Choose **Themes** on the left (at the bottom on phones) to pull back and see the whole level.
- In **Themes**, hover over a line to preview the shared source blocks and their overlap. Select the line to inspect the two endpoints and open any supporting record. Choose **Threads** to bring the faint stars into the foreground. Select any star or visible label to enter its neighborhood, including the faint records from other levels. The dataset menu lists every item at the current level.
- On a level map press **G**, or switch **Group related nodes** in View settings, to compare the grouped and original layouts in place. Grouping starts on. The choice lasts for this page session and leaves the focus layout, zoom and history intact.
- Drag to pan, pinch or scroll to zoom, and use the crosshair or **0** to recenter. The back arrow or **Esc** restores the previous camera. The logo returns home.
- **/** searches titles, notes, prompts and replies. **Enter** opens the first match. Use **[** and **]** to step through on-screen stars, including unlabeled ones, and **Enter** to explore. Arrow keys pan and **+** and **−** zoom. The settings menu controls mist, distant labels and reduced motion.

## Data and rendering

The demo uses conversation 6 of BEAM 1M and the repository's existing theme and ledger runs for `beam-1m:15`. It preserves the graph builder's 5 themes, 27 threads, 92 blocks, 10 sessions and 886 messages. The 1,309 links represent 23 theme memberships, 308 thread-to-block provenance links and 978 session-to-block or block-to-message links. The two paths meet at blocks. Display excerpts use recorded notes or the first prompt. The graph title drops a trailing “Concepts” for compactness. Full titles remain in the inspector.

Focus uses a radial layout. Immediate neighbors occupy a staggered ellipse. Deeper points fan out from their first discovered parent, with offsets seeded by node ID. Distance on screen does not measure similarity. The first ring is capped at 12 labels on desktop and 6 on narrow screens. A breadth-first traversal interleaves branches for up to four hops and 1,633 points. Cross-links among those points are retained. The index and inspector provide access to nodes outside the current projection.

All level maps share positions. Small levels start unparented nodes on a ring, and larger ones start them on a golden-angle spiral. Children start near their parents’ centroid. Large sibling groups spread over a disk. A spatial hash checks local spacing. These seeds are also the original layout available with **G**.

The default layout refines each level in hierarchy order. The strongest direct and shared-evidence links act as springs. Direct links get full strength. For shared records the strength is squared Jaccard overlap relative to the strongest overlap in the level. Greedy matching combines strongly linked peers, solves the smaller graph, then refines the individual positions. Tethers limit travel from the initial hierarchy placement. A local repulsion pass helps keep nearby labels legible. Map distance is a cue, and the link inspector gives the exact evidence.

The grouped layout is computed on demand. Rust runs at most 42 iterations per refinement in a separate instance of the same Wasm module. No force simulation runs while panning or at rest. Surviving records stay pinned on live updates. New records settle around them, and changes to links appear immediately. Reload the page to recompute the full layout after major changes to existing relationships.

Map transitions interpolate the projected screen positions and radii of shared records. At high zoom or after a long pan, switching levels refits the map. Back restores the original framing. Reduced motion skips the transition.

On dense maps each node contributes its strongest two or three projected connections, with distance breaking ties. Small levels show all of them. Direct links survive thinning. Layers above 1,100 records use a grid of representatives that subdivides on zoom. At most 360 neighboring records give depth cues. The level footer counts records in that level and links in the current rendering window.

I reviewed [cosmos.gl v3](https://openjsf.org/blog/cosmos-gl-v3), [Sigma v4](https://www.sigmajs.org/concepts/styles-and-primitives/) and [Graphistry's edge renderer](https://www.graphistry.com/blog/graphistry-2-53-0-large-graph-visualization-at-10-million-edges). The key choices here were to keep connections visible during gestures, batch similar strokes and avoid running a continuous layout. A bounded, text-first neighborhood fits a smaller rendering pipeline.

- Paths count each link once in either direction. The search expands the full adjacency index by breadth-first layers only when needed, caches predecessors per scene and prefers a fully drawn route on ties.
- Rust in `src/lib.rs` owns deterministic focus placement, depth projection, viewport culling, picking and the density texture. It shares a packed buffer with JavaScript.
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
node --test tests/*.test.cjs
../.venv/bin/python -m pytest -q tests
```

The snapshot layout test compares the mean length of the top 10% of projected links with the mean distance over all pairs in that level. It includes at least three links and all ties at the cutoff, using normalized map coordinates before camera transforms. This ratio controls for a uniform change in scale. The demo’s message overlaps all have equal weight, so the comparison covers the other four levels.

## Projection model

The viewer discovers levels from the kinds actually present. It reads each source link as parent → child for ordering and keeps a separate undirected index for exploration and shortest paths. Multiple parents, skipped tiers, isolated nodes and parallel branches are allowed. A cycle gets a deterministic display order. A cyclic relation has no unique depth.

The optional `schema` on an initial graph supplies display hints under `levels[kind]`, an `anchor` kind for evidence, and `crossLinks` for relations that should not impose hierarchy. Plain nodes need only a kind and title. The Python adapter formats memtech payloads and supplies its hints in `schema()`. Extra kinds use their item text and a stable color. A schema change can accompany a live patch.

`Memory.project(kind)` returns all nodes of that kind, including isolates. Each node has a set of distinct supporting records. By default a non-leaf uses reachable leaves and a leaf uses its parents. An explicit evidence kind overrides the graph anchor. Descendant and ancestor comparisons use all directed paths. Comparisons across parallel branches follow shortest paths in the type graph. A deleted level needs surviving source links to convey the relationships that remain.

For memtech, themes and threads share source blocks, sessions and blocks share threads, and messages share a block. The evidence weight is the size of the intersection divided by the size of the union (Jaccard). Direct links are kept separately. A level projection never adds inferred edges to the underlying graph. Very common records shared by more than 64 visible nodes generate a sparse set of candidate pairs. Pair inspection always computes the exact supporting records.
