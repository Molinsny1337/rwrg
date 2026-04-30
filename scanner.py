"""
scanner.py — dwrg.exe 内存扫描器模块
提供内存搜索、筛选、dump、监控和配置管理功能
"""

import ctypes
import ctypes.wintypes as wintypes
import json
import os
import struct
import time

# Windows API 常量
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
PAGE_READWRITE = 0x04
PAGE_READONLY = 0x02
PAGE_EXECUTE_READ = 0x20
PAGE_EXECUTE_READWRITE = 0x40

READABLE_PROTECTIONS = (
    PAGE_READWRITE, PAGE_READONLY,
    PAGE_EXECUTE_READ, PAGE_EXECUTE_READWRITE,
)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def _get_readable_regions(handle):
    """枚举进程中所有可读的内存区域"""
    regions = []
    addr = 0
    mbi = MEMORY_BASIC_INFORMATION()
    mbi_size = ctypes.sizeof(mbi)

    while addr < 0x7FFFFFFFFFFF:
        result = kernel32.VirtualQueryEx(
            handle, ctypes.c_void_p(addr), ctypes.byref(mbi), mbi_size
        )
        if result == 0:
            break
        if mbi.State == MEM_COMMIT and mbi.Protect in READABLE_PROTECTIONS:
            regions.append((mbi.BaseAddress, mbi.RegionSize))
        addr = (mbi.BaseAddress or 0) + mbi.RegionSize
    return regions


def scan_value(pm, value, size=4):
    """
    全内存搜索指定整数值
    pm: pymem 实例
    value: 要搜索的整数值
    size: 字节数 (1=byte, 2=short, 4=int)
    返回匹配地址列表
    """
    fmt = {1: "<B", 2: "<H", 4: "<i"}[size]
    target = struct.pack(fmt, value)
    results = []
    regions = _get_readable_regions(pm.process_handle)
    total = len(regions)

    print(f"[扫描] 搜索值 {value} (size={size}), 共 {total} 个内存区域...")

    for idx, (base, region_size) in enumerate(regions):
        if idx % 200 == 0:
            print(f"  进度: {idx}/{total} 区域, 已找到 {len(results)} 个", end="\r")
        try:
            data = pm.read_bytes(base, region_size)
        except Exception:
            continue

        offset = 0
        while True:
            pos = data.find(target, offset)
            if pos == -1:
                break
            results.append(base + pos)
            offset = pos + size

    print(f"\n[扫描] 完成, 找到 {len(results)} 个匹配地址")
    return results


def filter_value(pm, addresses, new_value, size=4):
    """在已有地址列表中筛选当前值等于 new_value 的地址"""
    fmt = {1: "<B", 2: "<H", 4: "<i"}[size]
    filtered = []
    for addr in addresses:
        try:
            data = pm.read_bytes(addr, size)
            val = struct.unpack(fmt, data)[0]
            if val == new_value:
                filtered.append(addr)
        except Exception:
            continue
    print(f"[筛选] {len(addresses)} -> {len(filtered)} 个地址 (值={new_value})")
    return filtered


def dump_region(pm, addr, length=256):
    """十六进制 dump 指定地址附近的内存"""
    try:
        data = pm.read_bytes(addr, length)
    except Exception as e:
        print(f"[dump] 读取失败: {e}")
        return

    print(f"\n[dump] 地址 {hex(addr)}, 长度 {length} 字节:")
    print("-" * 75)
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"  {hex(addr + i):>14s}  {hex_part:<48s}  {ascii_part}")
    print("-" * 75)

    print("  [int32 视图]:")
    for i in range(0, min(len(data), 64), 4):
        if i + 4 <= len(data):
            val = struct.unpack("<i", data[i:i + 4])[0]
            print(f"    +{hex(i):>6s} = {val}")


def watch_addresses(pm, addresses, size=4, interval=1.0, duration=10):
    """实时监控一组地址的值变化"""
    fmt = {1: "<B", 2: "<H", 4: "<i"}[size]
    print(f"[监控] 监控 {len(addresses)} 个地址, 持续 {duration}s...")
    print(f"{'地址':>16s}", end="")
    for i in range(len(addresses)):
        print(f"  {'值':>8s}", end="")
    print()

    end_time = time.time() + duration
    prev_values = [None] * len(addresses)

    while time.time() < end_time:
        line = ""
        changed = False
        for i, addr in enumerate(addresses):
            try:
                data = pm.read_bytes(addr, size)
                val = struct.unpack(fmt, data)[0]
            except Exception:
                val = "ERR"
            marker = " *" if prev_values[i] is not None and val != prev_values[i] else "  "
            line += f"  {val!s:>6s}{marker}"
            if prev_values[i] != val:
                changed = True
            prev_values[i] = val

        if changed:
            print(f"  {time.strftime('%H:%M:%S')}{line}")
        time.sleep(interval)
    print("[监控] 结束")


def read_players(pm, config):
    """根据配置读取 12 个玩家的身份值"""
    import pymem.process
    values = []
    role_map = config.get("role_map", {})

    if config.get("mode") == "direct":
        for addr_str in config.get("player_addresses", []):
            addr = int(addr_str, 16)
            try:
                val = pm.read_int(addr)
            except Exception:
                val = -1
            values.append(val)
    else:
        module_name = config.get("base_module", "dwrg.exe")
        try:
            mod = pymem.process.module_from_name(pm.process_handle, module_name)
            base = mod.lpBaseOfDll
        except Exception:
            base = pm.base_address
        base_off = int(config.get("base_offset", "0x0"), 16)

        pointer_chain = config.get("pointer_chain", [])
        if pointer_chain:
            addr = base + base_off
            for off in pointer_chain:
                try:
                    addr = pm.read_longlong(addr) + int(off, 16)
                except Exception:
                    addr = 0
                    break
            final_base = addr
        else:
            final_base = base + base_off

        for off_str in config.get("player_offsets", []):
            addr = final_base + int(off_str, 16)
            try:
                val = pm.read_int(addr)
            except Exception:
                val = -1
            values.append(val)

    return values, role_map


def save_config(config_data):
    """保存配置到 config.json"""
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2, ensure_ascii=False)
    print(f"[✓] 配置已保存到 {CONFIG_PATH}")


def load_config():
    """加载配置"""
    if not os.path.exists(CONFIG_PATH):
        return None
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def list_results(addresses, count=20):
    """列出扫描结果（前 N 个）"""
    show = addresses[:count]
    for i, addr in enumerate(show):
        print(f"  [{i:>4d}] {hex(addr)}")
    if len(addresses) > count:
        print(f"  ... 共 {len(addresses)} 个, 仅显示前 {count} 个")


def auto_detect_stride(pm, addresses, size=4):
    """尝试自动检测玩家数据的步长（相邻玩家地址差）"""
    if len(addresses) < 2:
        return None
    diffs = []
    for i in range(1, min(len(addresses), 13)):
        diffs.append(addresses[i] - addresses[i - 1])

    from collections import Counter
    counter = Counter(diffs)
    most_common = counter.most_common(1)
    if most_common and most_common[0][1] >= 2:
        stride = most_common[0][0]
        print(f"[分析] 检测到可能的步长: {hex(stride)} ({stride} 字节)")
        return stride
    return None
