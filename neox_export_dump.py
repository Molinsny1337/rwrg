import argparse
import csv
import os

from pe_triage import PEView


def main():
    ap = argparse.ArgumentParser(description="Dump exports with RVA/VA")
    ap.add_argument("path", help="PE path")
    ap.add_argument("--runtime-base", help="runtime module base, eg 0x7FFBCC3B0000")
    ap.add_argument("--filter", help="substring filter", default="")
    ap.add_argument("--out", help="csv output path", required=True)
    args = ap.parse_args()

    pe = PEView(args.path)
    runtime_base = int(args.runtime_base, 16) if args.runtime_base else None
    filt = args.filter.lower()

    rows = []
    for rec in pe.parse_export_records():
        name = rec["name"]
        if filt and filt not in name.lower():
            continue
        row = {
            "name": name,
            "rva": f"0x{rec['rva']:X}",
            "image_base_va": f"0x{pe.image_base + rec['rva']:X}",
        }
        if runtime_base is not None:
            row["runtime_va"] = f"0x{runtime_base + rec['rva']:X}"
        rows.append(row)

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys() if rows else ["name", "rva", "image_base_va", "runtime_va"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote {len(rows)} rows -> {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
