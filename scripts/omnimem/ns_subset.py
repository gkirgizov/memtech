"""OmniMemEval's non-streaming BEAM ingestion and search, run unchanged on a range of conversations.

The run script's range flags only reach its streaming mode, and non-streaming loads every
conversation of a scale. Search rewrites its results file from the conversations it loads, reusing
saved results for those already searched, so a later half searches every conversation so far.
argv: version, scale, ingest range a:b, search range c:d, workers."""

import os
import sys

from lab import HARNESS

os.chdir(HARNESS)

import beam_ingestion  # noqa: E402
import beam_search  # noqa: E402

version, scale, workers = sys.argv[1], sys.argv[2], int(sys.argv[5])
ingest, search = (slice(*map(int, r.split(":"))) for r in sys.argv[3:5])
for module, part in ((beam_ingestion, ingest), (beam_search, search)):
    load = module.load_beam_data
    module.load_beam_data = lambda s, load=load, part=part: load(s)[part]

beam_ingestion.main("memtech", version, num_workers=workers, scale=scale)
beam_search.main("memtech", version, num_workers=workers, scale=scale)
