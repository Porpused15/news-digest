#!/usr/bin/env python3
"""How much faster is writing with several requests at once? Sends the same writing-sized request
1 at a time, then N at a time, to the local llama-server, and prints total tokens per second.

    python3 compare/parallel_bench.py --url http://127.0.0.1:8090 --n 4
Stdlib only. The server needs -np N (and -kvu) for the N requests to run together.
"""
import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PROMPT = ("Write a 250-word news summary of a city council approving a new transit line: the vote, "
          "the cost, the timeline and what critics said. Plain prose, no headings.")


def one(url, tokens, no_spec=False):
    body = {"messages": [{"role": "user", "content": PROMPT}], "max_tokens": tokens, "temperature": 0.7,
            "chat_template_kwargs": {"enable_thinking": False}}
    if no_spec:  # turn the server's speculative decoding (MTP) off for this request
        body["speculative.n_max"] = 0
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        resp = json.loads(r.read())
    return (resp.get("timings") or {}).get("predicted_n") or resp["usage"]["completion_tokens"]


def run(url, n, tokens, no_spec=False):
    t = time.monotonic()
    with ThreadPoolExecutor(n) as pool:
        made = sum(pool.map(lambda _: one(url, tokens, no_spec), range(n)))
    s = time.monotonic() - t
    print(f"{n} at once: {made} tokens in {s:.0f} s = {made / s:.1f} tokens/s", flush=True)
    return made / s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090")
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--tokens", type=int, default=400)
    ap.add_argument("--no-spec", action="store_true", help="ask the server not to draft (MTP) for these requests")
    a = ap.parse_args()
    base = run(a.url, 1, a.tokens, a.no_spec)
    par = run(a.url, a.n, a.tokens, a.no_spec)
    print(f"{a.n} at once is {par / base:.1f}x the total speed of 1")


if __name__ == "__main__":
    main()
