"""Exercise both graph sources and the HTTP boundary without opening a socket."""

import io
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from graph import SNAPSHOT, Live, demo
from serve import Feed, Handler, page, shared_project


def session(path, size=1, name="aaaa"):
    turns = [
        dict(
            session=name,
            index=i,
            timestamp="2026-06-20T12:30:25Z",
            text=f"Prompt {i}",
            reply=f"Long reply {i}",
        )
        for i in range(size)
    ]
    out = path / f"{name}.json"
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps({"turns": turns, "last_id": "0"}))
    temp.replace(out)
    return out


def refresh(feed):
    feed.last = 0
    before = feed.version
    feed.refresh()
    return [json.loads(chunk) for _, chunk in feed.events(before)]


def test_deltas_and_missing_provenance(tmp_path):
    feed = Feed(Live(tmp_path))
    assert not feed.graph.nodes
    path = session(tmp_path)
    [initial] = refresh(feed)
    assert len(initial["nodes"]) == 3
    assert len(initial["links"]) == 2
    assert "Long reply" not in json.dumps(initial)
    assert list(feed.graph.matches("LONG reply")) == ["c1saaaa_0"]
    assert not refresh(feed)
    session(tmp_path, 11)
    [diff] = refresh(feed)
    assert not diff["reset"]
    assert "c1saaaa_0" not in diff["nodes"]
    assert len(diff["links"]) == 11
    state = tmp_path / "graph" / "state.json"
    state.parent.mkdir()
    row = dict(conv="c1", thread="Dynamics", date="2026-06-20", block="c1saaaa_0", fact="Note")
    state.write_text(json.dumps({"format": 1, "rows": [row, row]}))
    [delta] = refresh(feed)
    assert delta["links"] == [["c1/Dynamics", "block:c1saaaa_0", "provenance"]]
    assert len(delta["nodes"]) == 1
    path.unlink()
    [removed] = refresh(feed)
    assert len(removed["unlinked"]) == 14
    assert list(feed.graph.nodes) == ["c1/Dynamics"]
    session(tmp_path)
    [restored] = refresh(feed)
    assert delta["links"][0] in restored["links"]
    assert json.loads(feed.events(0)[0][1])["reset"]


def test_unchanged_files_and_failure_recovery(tmp_path):
    session(tmp_path)
    file = session(tmp_path, name="bbbb")
    feed = Feed(Live(tmp_path))
    with patch.object(Path, "read_text", side_effect=AssertionError("unexpected reread")):
        assert refresh(feed) == []
    file.write_text("{")
    assert refresh(feed) == [] and feed.error
    assert len(feed.graph.nodes) == 6
    session(tmp_path, 2, name="bbbb")
    [diff] = refresh(feed)
    assert not feed.error
    assert "c1sbbbb_1" in diff["nodes"]
    assert all("aaaa" not in key for key in diff["nodes"])


def test_project_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMTECH_HOME", str(tmp_path))
    (tmp_path / ".git").touch()
    folder = shared_project(tmp_path / "child")
    assert folder.parent == tmp_path / "projects"
    assert folder == shared_project(tmp_path)
    assert not folder.exists()


def request(feed, path, host="127.0.0.1:8765", site="same-origin"):
    # Supply raw HTTP streams so the real request parser and response headers run.
    raw = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nSec-Fetch-Site: {site}\r\n\r\n"
    data = io.BytesIO()
    conn = SimpleNamespace(makefile=lambda *_: io.BytesIO(raw.encode()), sendall=data.write)
    server = SimpleNamespace(feed=feed, server_port=8765, name="Demo")
    Handler(conn, ("127.0.0.1", 1234), server)
    return data.getvalue().split(b"\r\n\r\n", 1)


def test_handler(tmp_path):
    session(tmp_path)
    feed = Feed(Live(tmp_path))
    head, body = request(feed, "/api/index")
    assert b"200 OK" in head and b"no-store" in head
    assert b"Long reply" not in body
    assert json.loads(request(feed, "/api/detail?id=c1saaaa_0")[1])["reply"] == "Long reply 0"
    assert json.loads(request(feed, "/api/find?q=reply")[1]) == ["c1saaaa_0"]
    assert b"application/wasm" in request(feed, "/space.wasm")[0]
    assert b"403" in request(feed, "/api/index", host="foreign.example")[0]
    assert b"403" in request(feed, "/api/index", site="cross-site")[0]
    assert b"404" in request(feed, "/../graph.py")[0]


@pytest.mark.skipif(not SNAPSHOT.exists(), reason="Generate the public snapshot first")
def test_snapshot():
    g = demo()
    assert Counter(n.kind for n in g.nodes.values()) == dict(
        theme=5, thread=27, block=92, session=10, message=886
    )
    assert Counter(t for a, b, t in g.links) == dict(member=23, provenance=308, child=978)
    assert all(a in g.nodes and b in g.nodes for a, b, _ in g.links)
    html = page(True)
    assert b"script defer" not in html and b"/style.css" not in html
    assert b'data-source="snapshot"' in html


def test_stream_updates_and_heartbeat(tmp_path):
    feed = Feed(Live(tmp_path))
    server = SimpleNamespace(feed=feed, server_port=8765, name="Demo")
    buf = io.BytesIO()
    raw = b"GET /api/events HTTP/1.1\r\nHost: localhost:8765\r\n\r\n"
    conn = SimpleNamespace(makefile=lambda *_: io.BytesIO(raw), sendall=buf.write)

    def tick(_):
        if feed.version > 1:
            raise ConnectionAbortedError()
        session(tmp_path)
        feed.last = 0

    with patch("serve.time.sleep", side_effect=tick):
        Handler(conn, ("127.0.0.1", 1234), server)
    headers, frames = buf.getvalue().split(b"\r\n\r\n", 1)
    assert b"text/event-stream" in headers
    assert b"event: status\ndata: live" in frames
    packets = [json.loads(f[6:]) for f in frames.split(b"\n\n") if f.startswith(b"data: ")]
    assert [packet["reset"] for packet in packets] == [True, False]
    assert "c1saaaa_0" in packets[1]["nodes"]


def test_unrecognized_kind_uses_plain_payload():
    from graph import project

    g = SimpleNamespace(
        kind=["chapter"],
        ids=["ch1"],
        item=["A new tier"],
        date=[""],
        edges={},
        of_kind=lambda name: [],
    )
    nodes, links = project(g)
    assert nodes["ch1"].title == "A new tier"
    assert links == []
