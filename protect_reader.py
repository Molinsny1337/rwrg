from __future__ import annotations

import argparse
import base64
import hashlib
import marshal
import secrets
import textwrap
import zlib
from pathlib import Path


LOADER_TEMPLATE = """# -*- coding: utf-8 -*-
\"\"\"
Auto-generated protected launcher for {source_name}.
This file was produced by protect_reader.py.
\"\"\"

from __future__ import annotations

import base64
import hashlib
import marshal
import zlib
from pathlib import Path

# Keep these imports visible so PyInstaller collects runtime dependencies.
import pymem  # noqa: F401
import pymem.process  # noqa: F401
import scanner  # noqa: F401

_PAYLOAD = (
{payload_lines}
)
_KEY_SEED = "{key_seed}"
_NONCE = "{nonce}"


def _xor_stream(data: bytes, seed: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hashlib.sha256(seed + nonce + counter.to_bytes(4, "big")).digest()
        take = min(len(block), len(data) - offset)
        for idx in range(take):
            out[offset + idx] = data[offset + idx] ^ block[idx]
        offset += take
        counter += 1
    return bytes(out)


def _bootstrap() -> None:
    encoded = "".join(_PAYLOAD).encode("ascii")
    encrypted = base64.b85decode(encoded)
    blob = _xor_stream(
        encrypted,
        bytes.fromhex(_KEY_SEED),
        bytes.fromhex(_NONCE),
    )
    code = marshal.loads(zlib.decompress(blob))
    runtime_globals = {{
        "__name__": "__main__",
        "__file__": str(Path(__file__).resolve()),
        "__package__": None,
        "__cached__": None,
    }}
    exec(code, runtime_globals)


if __name__ == "__main__":
    _bootstrap()
"""


def xor_stream(data: bytes, seed: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hashlib.sha256(seed + nonce + counter.to_bytes(4, "big")).digest()
        take = min(len(block), len(data) - offset)
        for idx in range(take):
            out[offset + idx] = data[offset + idx] ^ block[idx]
        offset += take
        counter += 1
    return bytes(out)


def protect_file(source: Path, output: Path) -> None:
    source_text = source.read_text(encoding="utf-8")
    code = compile(source_text, str(output.name), "exec")
    marshaled = marshal.dumps(code)
    compressed = zlib.compress(marshaled, level=9)
    key_seed = secrets.token_bytes(32)
    nonce = secrets.token_bytes(16)
    encrypted = xor_stream(compressed, key_seed, nonce)
    payload = base64.b85encode(encrypted).decode("ascii")
    payload_lines = "\n".join(
        f'    "{chunk}"'
        for chunk in textwrap.wrap(payload, 96)
    )

    loader = LOADER_TEMPLATE.format(
        source_name=source.name,
        payload_lines=payload_lines,
        key_seed=key_seed.hex(),
        nonce=nonce.hex(),
    )
    output.write_text(loader, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Protect a Python entry file with a marshaled loader.")
    parser.add_argument("source", nargs="?", default="reader_plain.py")
    parser.add_argument("output", nargs="?", default="reader.py")
    args = parser.parse_args()

    source = Path(args.source).resolve()
    output = Path(args.output).resolve()

    if not source.exists():
        raise SystemExit(f"Source file not found: {source}")

    protect_file(source, output)
    print(f"[OK] Protected launcher written to {output}")


if __name__ == "__main__":
    main()
