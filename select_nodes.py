#!/usr/bin/env python3
"""Keep only the fastest residential exits in public/nodes.txt.

Reads public/data.json + public/nodes.txt produced by vpngate.py, dedupes by
exit IP, keeps the lowest-latency residential nodes, and writes one entry per
node (with latency in the remark). Runs inside GitHub Actions after vpngate.py.
"""

import json
import os
from pathlib import Path

TOP_N = max(1, int(os.environ.get("TOP_N", "12")))
PUBLIC_DIR = Path(os.environ.get("PUBLIC_DIR", "public"))


def main() -> None:
    data = json.loads((PUBLIC_DIR / "data.json").read_text(encoding="utf-8"))
    nodes = []
    for group in (data.get("countries") or {}).values():
        for node in group.get("nodes") or []:
            if node.get("success") and node.get("latency_ms") is not None:
                nodes.append(node)

    residential = [n for n in nodes if n.get("residential") == "residential"]
    pool = residential or nodes
    pool.sort(
        key=lambda n: (
            n.get("latency_ms") is None,
            n.get("latency_ms") or 10**9,
            n.get("country_code") or "",
        )
    )

    # Deduplicate by exit IP so each line is a different residential exit.
    selected = []
    seen_exits = set()
    for node in pool:
        exit_info = node.get("exit") or {}
        key = exit_info.get("ip") or f"{node.get('host')}:{node.get('port')}"
        if key in seen_exits:
            continue
        seen_exits.add(key)
        selected.append(node)
        if len(selected) >= TOP_N:
            break

    nodes_path = PUBLIC_DIR / "nodes.txt"
    original_lines = nodes_path.read_text(encoding="utf-8").splitlines()
    by_link = {}
    for line in original_lines:
        line = line.strip()
        if "$" not in line:
            continue
        link = line.split("$", 1)[1].strip()
        by_link.setdefault(link, line)

    out = []
    for node in selected:
        link = node.get("link") or f"sstp://vpn:vpn@{node.get('host')}:{node.get('port')}"
        line = by_link.get(link)
        if not line:
            print(f"[select] no edge entry found for {link}, skipped")
            continue
        entry_part, rest = line.split("$", 1)
        if "#" in entry_part:
            entry, remark = entry_part.split("#", 1)
            entry_part = f"{entry}#{remark}-{int(node.get('latency_ms'))}ms"
        out.append(f"{entry_part}${rest}")

    if not out:
        print("[select] no matched nodes, keeping original nodes.txt")
        return

    nodes_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"[select] kept {len(out)} fastest residential nodes (TOP_N={TOP_N}):")
    for node in selected[: len(out)]:
        print(
            f"  {node.get('latency_ms')}ms {node.get('country_code')} "
            f"{(node.get('exit') or {}).get('org')} {node.get('host')}:{node.get('port')}"
        )


if __name__ == "__main__":
    main()
