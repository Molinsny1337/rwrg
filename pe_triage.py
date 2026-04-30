import argparse
import hashlib
import math
import os
import re
import struct
from typing import Dict, List, Optional, Tuple


IMAGE_DOS_SIGNATURE = 0x5A4D
IMAGE_NT_SIGNATURE = 0x00004550
IMAGE_DIRECTORY_ENTRY_EXPORT = 0
IMAGE_DIRECTORY_ENTRY_IMPORT = 1
IMAGE_NUMBEROF_DIRECTORY_ENTRIES = 16


def read_c_string(data: bytes, offset: int) -> str:
    end = data.find(b"\x00", offset)
    if end == -1:
        end = len(data)
    return data[offset:end].decode("ascii", errors="replace")


def shannon_entropy(blob: bytes) -> float:
    if not blob:
        return 0.0
    counts = [0] * 256
    for b in blob:
        counts[b] += 1
    entropy = 0.0
    size = float(len(blob))
    for c in counts:
        if c:
            p = c / size
            entropy -= p * math.log2(p)
    return entropy


class PEFormatError(Exception):
    pass


class PEView:
    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        self._parse_headers()

    def _parse_headers(self) -> None:
        if len(self.data) < 0x40:
            raise PEFormatError("file too small")
        e_magic, = struct.unpack_from("<H", self.data, 0x00)
        if e_magic != IMAGE_DOS_SIGNATURE:
            raise PEFormatError("not a PE/MZ file")
        e_lfanew, = struct.unpack_from("<I", self.data, 0x3C)
        if e_lfanew + 4 + 20 > len(self.data):
            raise PEFormatError("invalid e_lfanew")
        signature, = struct.unpack_from("<I", self.data, e_lfanew)
        if signature != IMAGE_NT_SIGNATURE:
            raise PEFormatError("invalid PE signature")

        file_header_off = e_lfanew + 4
        (
            self.machine,
            self.number_of_sections,
            self.time_date_stamp,
            _ptr_sym,
            _num_sym,
            self.size_of_optional_header,
            self.characteristics,
        ) = struct.unpack_from("<HHIIIHH", self.data, file_header_off)

        optional_off = file_header_off + 20
        magic, = struct.unpack_from("<H", self.data, optional_off)
        if magic == 0x20B:
            self.is_64 = True
            self.image_base, = struct.unpack_from("<Q", self.data, optional_off + 24)
            self.size_of_image, = struct.unpack_from("<I", self.data, optional_off + 56)
            self.size_of_headers, = struct.unpack_from("<I", self.data, optional_off + 60)
            self.subsystem, = struct.unpack_from("<H", self.data, optional_off + 68)
            number_of_rva_and_sizes, = struct.unpack_from("<I", self.data, optional_off + 108)
            data_directory_off = optional_off + 112
        elif magic == 0x10B:
            self.is_64 = False
            self.image_base, = struct.unpack_from("<I", self.data, optional_off + 28)
            self.size_of_image, = struct.unpack_from("<I", self.data, optional_off + 56)
            self.size_of_headers, = struct.unpack_from("<I", self.data, optional_off + 60)
            self.subsystem, = struct.unpack_from("<H", self.data, optional_off + 68)
            number_of_rva_and_sizes, = struct.unpack_from("<I", self.data, optional_off + 92)
            data_directory_off = optional_off + 96
        else:
            raise PEFormatError(f"unknown optional header magic: 0x{magic:X}")

        self.data_directories: List[Tuple[int, int]] = []
        for i in range(min(number_of_rva_and_sizes, IMAGE_NUMBEROF_DIRECTORY_ENTRIES)):
            rva, size = struct.unpack_from("<II", self.data, data_directory_off + i * 8)
            self.data_directories.append((rva, size))

        self.sections = []
        section_off = optional_off + self.size_of_optional_header
        for i in range(self.number_of_sections):
            off = section_off + i * 40
            name = self.data[off:off + 8].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            (
                virtual_size,
                virtual_address,
                size_of_raw_data,
                pointer_to_raw_data,
                _ptr_reloc,
                _ptr_linenum,
                _num_reloc,
                _num_linenum,
                characteristics,
            ) = struct.unpack_from("<IIIIIIHHI", self.data, off + 8)
            self.sections.append(
                {
                    "name": name,
                    "virtual_size": virtual_size,
                    "virtual_address": virtual_address,
                    "size_of_raw_data": size_of_raw_data,
                    "pointer_to_raw_data": pointer_to_raw_data,
                    "characteristics": characteristics,
                }
            )

    def rva_to_offset(self, rva: int) -> Optional[int]:
        for sec in self.sections:
            va = sec["virtual_address"]
            span = max(sec["virtual_size"], sec["size_of_raw_data"])
            if va <= rva < va + span:
                return sec["pointer_to_raw_data"] + (rva - va)
        if 0 <= rva < self.size_of_headers:
            return rva
        return None

    def parse_imports(self) -> List[Dict]:
        if len(self.data_directories) <= IMAGE_DIRECTORY_ENTRY_IMPORT:
            return []
        rva, _size = self.data_directories[IMAGE_DIRECTORY_ENTRY_IMPORT]
        off = self.rva_to_offset(rva) if rva else None
        if off is None:
            return []
        imports = []
        thunk_size = 8 if self.is_64 else 4
        ordinal_flag = 0x8000000000000000 if self.is_64 else 0x80000000

        while True:
            original_first_thunk, _time_date_stamp, _forwarder_chain, name_rva, first_thunk = struct.unpack_from(
                "<IIIII", self.data, off
            )
            if not any((original_first_thunk, name_rva, first_thunk)):
                break
            name_off = self.rva_to_offset(name_rva)
            dll_name = read_c_string(self.data, name_off) if name_off is not None else "<bad-name>"
            thunk_rva = original_first_thunk or first_thunk
            thunk_off = self.rva_to_offset(thunk_rva) if thunk_rva else None
            funcs = []
            if thunk_off is not None:
                cursor = thunk_off
                while True:
                    if self.is_64:
                        thunk_data, = struct.unpack_from("<Q", self.data, cursor)
                    else:
                        thunk_data, = struct.unpack_from("<I", self.data, cursor)
                    if thunk_data == 0:
                        break
                    if thunk_data & ordinal_flag:
                        funcs.append({"ordinal": thunk_data & 0xFFFF, "name": None})
                    else:
                        ibn_off = self.rva_to_offset(thunk_data)
                        if ibn_off is None:
                            funcs.append({"ordinal": None, "name": "<bad-ibn>"})
                        else:
                            hint, = struct.unpack_from("<H", self.data, ibn_off)
                            func_name = read_c_string(self.data, ibn_off + 2)
                            funcs.append({"ordinal": hint, "name": func_name})
                    cursor += thunk_size
            imports.append({"dll": dll_name, "functions": funcs})
            off += 20
        return imports

    def parse_export_records(self) -> List[Dict[str, int]]:
        if len(self.data_directories) <= IMAGE_DIRECTORY_ENTRY_EXPORT:
            return []
        rva, _size = self.data_directories[IMAGE_DIRECTORY_ENTRY_EXPORT]
        off = self.rva_to_offset(rva) if rva else None
        if off is None:
            return []
        (
            _characteristics,
            _time_date_stamp,
            _major,
            _minor,
            _name_rva,
            _base,
            _number_of_functions,
            number_of_names,
            address_of_functions,
            address_of_names,
            address_of_name_ordinals,
        ) = struct.unpack_from("<IIHHIIIIIII", self.data, off)
        names_off = self.rva_to_offset(address_of_names)
        ord_off = self.rva_to_offset(address_of_name_ordinals)
        fn_off = self.rva_to_offset(address_of_functions)
        if names_off is None or ord_off is None or fn_off is None:
            return []
        out = []
        for i in range(number_of_names):
            name_rva, = struct.unpack_from("<I", self.data, names_off + i * 4)
            name_off = self.rva_to_offset(name_rva)
            if name_off is not None:
                ordinal_index, = struct.unpack_from("<H", self.data, ord_off + i * 2)
                func_rva, = struct.unpack_from("<I", self.data, fn_off + ordinal_index * 4)
                out.append({"name": read_c_string(self.data, name_off), "rva": func_rva})
        return out

    def parse_exports(self) -> List[str]:
        return [x["name"] for x in self.parse_export_records()]

    def extract_strings(self, min_len: int = 6) -> List[str]:
        ascii_pat = re.compile(rb"[\x20-\x7E]{%d,}" % min_len)
        wide_pat = re.compile((rb"(?:[\x20-\x7E]\x00){%d,}" % min_len))
        out = []
        for m in ascii_pat.finditer(self.data):
            out.append(m.group().decode("ascii", errors="replace"))
        for m in wide_pat.finditer(self.data):
            try:
                out.append(m.group().decode("utf-16le", errors="replace"))
            except UnicodeDecodeError:
                pass
        return out


def file_hashes(path: str) -> Dict[str, str]:
    h_md5 = hashlib.md5()
    h_sha1 = hashlib.sha1()
    h_sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h_md5.update(chunk)
            h_sha1.update(chunk)
            h_sha256.update(chunk)
    return {
        "md5": h_md5.hexdigest(),
        "sha1": h_sha1.hexdigest(),
        "sha256": h_sha256.hexdigest(),
    }


def print_summary(pe: PEView, args) -> None:
    print(f"Path: {pe.path}")
    print(f"Size: 0x{os.path.getsize(pe.path):X} ({os.path.getsize(pe.path)} bytes)")
    print(f"Arch: {'x64' if pe.is_64 else 'x86'}")
    print(f"ImageBase: 0x{pe.image_base:X}")
    print(f"SizeOfImage: 0x{pe.size_of_image:X}")
    print(f"Sections: {pe.number_of_sections}")
    print(f"Hashes: {file_hashes(pe.path)}")
    print()

    print("Sections:")
    for sec in pe.sections:
        raw = b""
        raw_off = sec["pointer_to_raw_data"]
        raw_size = sec["size_of_raw_data"]
        if raw_off < len(pe.data):
            raw = pe.data[raw_off:raw_off + raw_size]
        ent = shannon_entropy(raw)
        print(
            f"  {sec['name']:<8} RVA=0x{sec['virtual_address']:08X} "
            f"VSZ=0x{sec['virtual_size']:08X} RAW=0x{raw_size:08X} "
            f"Entropy={ent:.3f}"
        )
    print()

    imports = pe.parse_imports()
    print(f"Imports: {len(imports)} DLL(s)")
    for imp in imports[: args.max_dlls]:
        print(f"  [{imp['dll']}] {len(imp['functions'])} funcs")
        for fn in imp["functions"][: args.max_funcs]:
            if fn["name"]:
                print(f"    {fn['name']}")
            else:
                print(f"    ordinal_{fn['ordinal']}")
    if len(imports) > args.max_dlls:
        print(f"  ... truncated {len(imports) - args.max_dlls} DLL(s)")
    print()

    exports = pe.parse_exports()
    print(f"Exports: {len(exports)}")
    for name in exports[: args.max_exports]:
        print(f"  {name}")
    if len(exports) > args.max_exports:
        print(f"  ... truncated {len(exports) - args.max_exports}")
    print()

    strings = pe.extract_strings(args.min_string_len)
    if args.filter:
        filt = args.filter.lower()
        strings = [s for s in strings if filt in s.lower()]
    uniq = []
    seen = set()
    for s in strings:
        if s not in seen:
            uniq.append(s)
            seen.add(s)
    print(f"Strings ({'filtered' if args.filter else 'sample'}): {len(uniq)}")
    for s in uniq[: args.max_strings]:
        print(f"  {s}")
    if len(uniq) > args.max_strings:
        print(f"  ... truncated {len(uniq) - args.max_strings}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Offline PE triage helper")
    ap.add_argument("path", help="PE file path")
    ap.add_argument("--filter", help="substring filter for extracted strings")
    ap.add_argument("--min-string-len", type=int, default=6)
    ap.add_argument("--max-dlls", type=int, default=12)
    ap.add_argument("--max-funcs", type=int, default=20)
    ap.add_argument("--max-exports", type=int, default=50)
    ap.add_argument("--max-strings", type=int, default=80)
    args = ap.parse_args()

    pe = PEView(args.path)
    print_summary(pe, args)


if __name__ == "__main__":
    main()
