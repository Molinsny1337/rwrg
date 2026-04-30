import argparse
import os
from collections import defaultdict

from pe_triage import PEView


DEFAULT_KEYWORDS = [
    "player",
    "entity",
    "character",
    "role",
    "position",
    "coord",
    "vector",
    "move",
    "velocity",
    "speed",
    "skill",
    "cooldown",
    "state",
    "match",
    "scene",
    "attack",
    "interact",
    "window",
    "pallet",
    "hit",
]


def score_text(text: str, keywords):
    low = text.lower()
    hits = [kw for kw in keywords if kw in low]
    return len(hits), hits


def scan_list(items, keywords):
    grouped = defaultdict(list)
    for item in items:
        score, hits = score_text(item, keywords)
        if score:
            grouped[tuple(hits)].append(item)
    flat = []
    for hits, values in grouped.items():
        for value in values:
            flat.append((len(hits), list(hits), value))
    flat.sort(key=lambda x: (-x[0], x[2].lower()))
    return flat


def main():
    ap = argparse.ArgumentParser(description="Keyword triage for NeoX binaries")
    ap.add_argument("path", help="PE path")
    ap.add_argument(
        "--keywords",
        nargs="*",
        default=DEFAULT_KEYWORDS,
        help="keywords to search",
    )
    ap.add_argument("--max-strings", type=int, default=120)
    ap.add_argument("--max-exports", type=int, default=120)
    ap.add_argument("--max-imports", type=int, default=120)
    args = ap.parse_args()

    pe = PEView(args.path)
    strings = pe.extract_strings(6)
    exports = pe.parse_export_records()
    imports = []
    for dll in pe.parse_imports():
        imports.append(dll["dll"])
        for fn in dll["functions"]:
            if fn["name"]:
                imports.append(f"{dll['dll']}!{fn['name']}")

    strings_hit = scan_list(strings, args.keywords)
    exports_hit = scan_list([f"{x['name']} @ 0x{x['rva']:X}" for x in exports], args.keywords)
    imports_hit = scan_list(imports, args.keywords)

    print(f"Path: {os.path.abspath(args.path)}")
    print(f"Keywords: {', '.join(args.keywords)}")
    print()

    print(f"[Exports] matched={len(exports_hit)}")
    for score, hits, value in exports_hit[: args.max_exports]:
        print(f"  ({score}) [{', '.join(hits)}] {value}")
    if len(exports_hit) > args.max_exports:
        print(f"  ... truncated {len(exports_hit) - args.max_exports}")
    print()

    print(f"[Imports] matched={len(imports_hit)}")
    for score, hits, value in imports_hit[: args.max_imports]:
        print(f"  ({score}) [{', '.join(hits)}] {value}")
    if len(imports_hit) > args.max_imports:
        print(f"  ... truncated {len(imports_hit) - args.max_imports}")
    print()

    print(f"[Strings] matched={len(strings_hit)}")
    for score, hits, value in strings_hit[: args.max_strings]:
        print(f"  ({score}) [{', '.join(hits)}] {value}")
    if len(strings_hit) > args.max_strings:
        print(f"  ... truncated {len(strings_hit) - args.max_strings}")


if __name__ == "__main__":
    main()
