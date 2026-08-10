"""Verifies the red-team's Mac-local concern: zoology's MQAR data generation must be
importable and runnable WITHOUT fla/triton (which cannot install on macOS or CPU CI).
zoology is NOT pip-installed locally (its setup.py needs torch at build time and pulls
CUDA-only deps); it is reached via pytest pythonpath = third_party/zoology.
"""

import pytest

zoology_data = pytest.importorskip("zoology.data.multiquery_ar", reason="synth group not installed")

pytestmark = pytest.mark.synth


def _gen(**kw):
    defaults = dict(vocab_size=256, num_examples=8, input_seq_len=64, seed=0, num_kv_pairs=4)
    return zoology_data.multiquery_ar(**{**defaults, **kw})


def test_shapes():
    seg = _gen()
    assert seg.inputs.shape == (8, 64)
    assert seg.labels.shape == (8, 64)


def test_determinism_with_fixed_filler():
    # random_non_queries fills via the GLOBAL torch RNG (not `seed`) — determinism is
    # only guaranteed with it off. Sweep configs must set torch seeds themselves.
    a = _gen(random_non_queries=False)
    b = _gen(random_non_queries=False)
    assert (a.inputs == b.inputs).all()
    assert (a.labels == b.labels).all()


def test_labels_supervise_exactly_num_kv_queries():
    seg = _gen(random_non_queries=False)
    supervised = (seg.labels != -100).sum(dim=-1)
    assert (supervised == 4).all(), "each key is queried exactly once"


def test_power_a_knob_accepted():
    seg = _gen(vocab_size=512, input_seq_len=128, num_kv_pairs=8, power_a=0.5, seed=2)
    assert seg.inputs.shape == (8, 128)
    assert seg.slices["num_kv_pairs"] == 8
