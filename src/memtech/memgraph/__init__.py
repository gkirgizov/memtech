"""Memory graph: an index graph the filter walks, over a store it reads on need.

Nodes carry a short item (what the filter scores); leaves carry the payload (what the answerer
reads). Edges are CSR arrays in an injected array namespace, numpy on CPU today; the same code is
meant to run where the filter model runs later. Writes append; recall walks several feeders in
parallel and merges what they reach under one budget.
"""
