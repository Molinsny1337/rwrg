"""
qte.py — 第五人格修机 QTE 自动校准模块
检测内存中的校准状态，自动在正确时机按键
"""

import ctypes
import ctypes.wintypes as wintypes
import struct
import threading
import time

# ── 按键模拟 ──────────────────────────────────────────

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_SPACE = 0x20


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class INPUT(ctypes.Structure):
    class _INPUT(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_input", _INPUT),
    ]


def press_space():
    """模拟按下并释放空格键"""
    inputs = (INPUT * 2)()
    # key down
    inputs[0].type = INPUT_KEYBOARD
    inputs[0]._input.ki.wVk = VK_SPACE
    # key up
    inputs[1].type = INPUT_KEYBOARD
    inputs[1]._input.ki.wVk = VK_SPACE
    inputs[1]._input.ki.dwFlags = KEYEVENTF_KEYUP
    ctypes.windll.user32.SendInput(2, ctypes.pointer(inputs[0]), ctypes.sizeof(INPUT))


# ── QTE 字段搜索 ──────────────────────────────────────

# 校准相关的 msgpack 字段名候选
QTE_FIELD_CANDIDATES = [
    b"calibration", b"calibrate", b"qte", b"check",
    b"needle", b"pointer", b"cursor",
    b"is_calibrating", b"calibrating",
    b"calibration_progress", b"calibration_target",
    b"check_progress", b"check_target",
    b"cipher_calibrate", b"decode_calibrate",
    b"start_calibrate", b"do_calibrate",
    b"on_calibrate", b"sync_calibrate",
    b"calibrate_client", b"start_calibrate_client",
    b"on_start_calibrate", b"on_end_calibrate",
]


def discover_qte_fields(pm, reader_mod):
    """
    在内存中搜索 QTE 相关的字段名。
    需要在修机触发 QTE 时调用才能找到。
    """
    from scanner import _get_readable_regions
    regions = _get_readable_regions(pm.process_handle)
    CHUNK = 0x400000
    found = {}

    for candidate in QTE_FIELD_CANDIDATES:
        encoded = reader_mod._encode_msgpack_key(candidate)
        if not encoded:
            continue
        count = 0
        for base, size in regions:
            for off in range(0, size, CHUNK):
                read_size = min(CHUNK, size - off)
                if read_size <= 0:
                    continue
                try:
                    d = pm.read_bytes(base + off, read_size)
                except Exception:
                    continue
                pos = 0
                while True:
                    idx = d.find(encoded, pos)
                    if idx == -1:
                        break
                    count += 1
                    if count <= 3:
                        val_info = reader_mod._read_msgpack_value(d, idx + len(encoded))
                        val_str = str(val_info) if val_info else "?"
                        print("  [QTE] %s = %s @ 0x%X" % (
                            candidate.decode(), val_str, base + off + idx))
                    pos = idx + 1
        if count > 0:
            found[candidate.decode()] = count

    if found:
        print("\n[QTE] 发现的校准相关字段:")
        for name, cnt in sorted(found.items(), key=lambda x: -x[1]):
            print("  %-30s  出现 %d 次" % (name, cnt))
    else:
        print("[QTE] 未找到校准相关字段 (确保正在修机且触发了 QTE)")
    return found


# ── QTE 自动校准线程 ──────────────────────────────────

class QTEAutoCalibrator:
    """
    QTE 自动校准器。
    在后台线程中运行，检测校准状态并自动按键。

    目前是框架代码 — QTE 字段名需要通过 discover_qte_fields() 确认后填入。
    """

    def __init__(self, pm, reader_mod, state=None):
        self.pm = pm
        self.reader = reader_mod
        self.state = state  # GameState 引用
        self._thread = None
        self._running = False
        # QTE 配置 (需要通过字段发现确认)
        self.qte_field = None       # 校准激活字段名
        self.needle_field = None    # 指针位置字段名
        self.target_field = None    # 目标区域字段名
        self.cooldown = 0.5         # 按键后冷却时间

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        print("[QTE] 自动校准已启动")

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        print("[QTE] 自动校准已停止")

    def _loop(self):
        last_press = 0
        while self._running:
            if self.state and not self.state.qte_enabled:
                time.sleep(0.1)
                continue

            try:
                qte_state = self._detect_qte()
                if qte_state and qte_state.get("active"):
                    now = time.time()
                    if now - last_press > self.cooldown:
                        needle = qte_state.get("needle", 0)
                        target_lo = qte_state.get("target_lo", 0.4)
                        target_hi = qte_state.get("target_hi", 0.6)
                        if target_lo <= needle <= target_hi:
                            press_space()
                            last_press = now
                            if self.state:
                                self.state.qte_status = "hit"
                            print("[QTE] 自动按键! needle=%.3f" % needle)
                else:
                    if self.state:
                        self.state.qte_status = "idle"
            except Exception as e:
                pass

            time.sleep(0.005)  # 5ms 检测间隔

    def _detect_qte(self):
        """
        检测当前 QTE 状态。
        TODO: 需要根据 discover_qte_fields() 的结果实现。
        目前返回 None (未实现)。
        """
        # 当字段名确认后，这里会搜索内存中的 QTE 数据
        # 返回 {"active": bool, "needle": float, "target_lo": float, "target_hi": float}
        return None
