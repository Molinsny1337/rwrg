"""
web_server.py — 第五人格实时地图 Web 服务
提供 HTTP API + 静态页面，前端 Canvas 绘制玩家位置
"""

import http.server
import json
import os
import threading
import time
import webbrowser

_DIR = os.path.dirname(os.path.abspath(__file__))


class GameState:
    """线程安全的游戏状态"""

    def __init__(self):
        self._lock = threading.Lock()
        self.mode = "unknown"        # "copycat" / "normal" / "unknown"
        self.players = {}            # {id: {"name":str, "camp":int, "role":str, "ident":int}}
        self.positions = {}          # {id: [x, y, z]}
        self.map_name = ""
        self.self_id = None
        self.qte_enabled = False
        self.qte_status = ""         # "idle" / "active" / "hit"
        self.hunter_name = ""
        self.ts = 0                  # 上次更新时间戳

    def snapshot(self):
        with self._lock:
            return {
                "mode": self.mode,
                "players": dict(self.players),
                "positions": {str(k): list(v) for k, v in self.positions.items()},
                "map": self.map_name,
                "self_id": self.self_id,
                "qte_enabled": self.qte_enabled,
                "qte_status": self.qte_status,
                "hunter": self.hunter_name,
                "ts": self.ts,
            }

    def update(self, **kwargs):
        with self._lock:
            for k, v in kwargs.items():
                if hasattr(self, k):
                    setattr(self, k, v)
            self.ts = time.time()


# ── HTML 页面 ──────────────────────────────────────────

def _load_html():
    p = os.path.join(_DIR, "map.html")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>map.html not found</h1>"


# ── HTTP Handler ───────────────────────────────────────

_state_ref = None  # 全局引用，在 start_server 中设置


class _Handler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        pass  # 静默日志

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            html = _load_html()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self._cors()
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        elif self.path == "/api/state":
            data = _state_ref.snapshot() if _state_ref else {}
            body = json.dumps(data, ensure_ascii=False)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._cors()
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        elif self.path.startswith("/maps/"):
            # 提供地图图片文件
            import urllib.parse
            filename = urllib.parse.unquote(self.path[6:])  # 去掉 /maps/
            # 安全检查
            if ".." in filename or "/" in filename or "\\" in filename:
                self.send_error(403)
                return
            filepath = os.path.join(_DIR, "maps", filename)
            if os.path.isfile(filepath):
                ext = os.path.splitext(filename)[1].lower()
                content_types = {
                    ".png": "image/png", ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg", ".webp": "image/webp",
                }
                ct = content_types.get(ext, "application/octet-stream")
                with open(filepath, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ct)
                self.send_header("Cache-Control", "max-age=3600")
                self._cors()
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)

        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/api/qte":
            if _state_ref:
                _state_ref.qte_enabled = not _state_ref.qte_enabled
                resp = {"qte_enabled": _state_ref.qte_enabled}
            else:
                resp = {"error": "no state"}
            body = json.dumps(resp)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))
        else:
            self.send_error(404)

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()


# ── 启动 ──────────────────────────────────────────────

def start_server(state, port=8888, open_browser=True):
    """在后台线程启动 HTTP server，返回 (server, thread)"""
    global _state_ref
    _state_ref = state

    server = http.server.HTTPServer(("127.0.0.1", port), _Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    url = "http://localhost:%d" % port
    print("[Web] 地图服务已启动: %s" % url)
    if open_browser:
        webbrowser.open(url)
    return server, t


def update_loop(pm, state, reader_mod, interval=0.1):
    """
    主循环：每 interval 秒读取内存并更新 state。
    自动检测地图、模式、新对局。
    """
    import msvcrt

    print("[i] 数据更新循环已启动 (%.0fms 间隔)" % (interval * 1000))
    print("[i] 按 q 退出, 按 t 切换 QTE 自动校准")
    print()

    cached_map = None
    cached_active_eids = None
    eid_scan_count = 0
    tick = 0                    # 总循环计数
    prev_eid_set = set()        # 上一次的 eid 集合，用于检测换局
    no_pos_count = 0            # 连续无位置数据的次数
    MAP_DETECT_INTERVAL = 30    # 每 30 次循环 (~3秒) 重新检测地图
    MODE_DETECT_INTERVAL = 100  # 每 100 次循环 (~10秒) 重新检测模式
    EID_SCAN_INTERVAL = 50      # 每 50 次循环 (~5秒) 重新扫描 eid

    def _reset_game_state(reason):
        """重置对局状态 (新一局)"""
        nonlocal cached_map, cached_active_eids, eid_scan_count, prev_eid_set, no_pos_count
        print("[!] 检测到新对局: %s" % reason)
        cached_map = None
        cached_active_eids = None
        eid_scan_count = 0
        prev_eid_set = set()
        no_pos_count = 0
        # 重置位置缓存
        reader_mod._pos_cached_regions = []
        reader_mod._pos_cache_ts = 0
        state.update(
            players={},
            positions={},
            map_name="",
            self_id=None,
        )

    while True:
        # 非阻塞按键检测
        if msvcrt.kbhit():
            ch = msvcrt.getch()
            if ch in (b'q', b'Q'):
                print("\n[i] 退出")
                break
            elif ch in (b't', b'T'):
                state.qte_enabled = not state.qte_enabled
                print("[QTE] 自动校准: %s" % ("开启" if state.qte_enabled else "关闭"))

        try:
            # ── 定期重新检测游戏模式 ──
            if tick % MODE_DETECT_INTERVAL == 0:
                new_mode = reader_mod._detect_game_mode(pm)
                if new_mode != "unknown" and new_mode != state.mode:
                    old_mode = state.mode
                    state.mode = new_mode
                    print("[i] 模式变更: %s → %s" % (old_mode, new_mode))
                    _reset_game_state("模式变更")

            # ── 定期重新检测地图 ──
            if tick % MAP_DETECT_INTERVAL == 0 or not cached_map or cached_map == "未知地图":
                new_map = reader_mod._detect_map(pm)
                if new_map and new_map != "未知地图":
                    if cached_map and cached_map != "未知地图" and new_map != cached_map:
                        _reset_game_state("地图变更: %s → %s" % (cached_map, new_map))
                    cached_map = new_map

            # ── 读取位置数据 ──
            if state.mode == "normal":
                # 普通模式: 用活跃 eid 过滤
                if cached_active_eids is None or eid_scan_count >= EID_SCAN_INTERVAL:
                    cached_active_eids, entities, self_eid = reader_mod._find_current_game_eids(pm)
                    eid_scan_count = 0

                    # 检测是否换局: eid 集合完全不同
                    if cached_active_eids and prev_eid_set:
                        overlap = cached_active_eids & prev_eid_set
                        if len(overlap) == 0 and len(prev_eid_set) >= 3:
                            _reset_game_state("玩家 eid 完全变化")
                            # 重新扫描
                            cached_active_eids, entities, self_eid = reader_mod._find_current_game_eids(pm)

                    if cached_active_eids:
                        prev_eid_set = set(cached_active_eids)
                        if tick % (EID_SCAN_INTERVAL * 2) == 0 or not state.players:
                            print("[i] 活跃 eid: %s" % sorted(cached_active_eids))

                    # 更新玩家信息
                    if entities and (not state.players or tick % (EID_SCAN_INTERVAL * 4) == 0):
                        player_dict = {}
                        for uid, info in entities.items():
                            ut = info.get("unit_type")
                            player_name = info.get("name", "")
                            character = info.get("character", "")
                            char_id = info.get("character_id", 0)
                            is_bot = info.get("is_bot", True)
                            camp = 2 if ut == 1 else 1
                            # 角色名: 优先用 character (如 "前锋"), 否则用通用名
                            if not character:
                                character = "监管者" if ut == 1 else "求生者"
                            player_dict[str(uid)] = {
                                "role": character,
                                "camp": camp,
                                "ident": char_id,
                                "name": player_name,
                                "character": character,
                                "is_bot": is_bot,
                            }
                        state.update(players=player_dict)
                    if self_eid:
                        state.self_id = self_eid
                eid_scan_count += 1

                if cached_active_eids:
                    positions = reader_mod._read_all_positions(pm, filter_eids=cached_active_eids)
                else:
                    positions = reader_mod._read_all_positions(pm, max_players=5)
            else:
                positions = reader_mod._read_player_positions(pm)

            pos_dict = {}
            for cid, coords in positions.items():
                pos_dict[str(cid)] = list(coords)

            # ── 检测新对局: 位置数据消失后重新出现 ──
            if len(pos_dict) == 0:
                no_pos_count += 1
                # 连续 5 秒无数据 → 可能在加载/结算
                if no_pos_count >= 50:
                    if state.positions:
                        _reset_game_state("位置数据消失 (结算/加载中)")
            else:
                if no_pos_count >= 30 and len(pos_dict) >= 2:
                    # 从无数据恢复 → 新对局开始
                    _reset_game_state("位置数据恢复 (新对局)")
                no_pos_count = 0

            # 更新 state
            map_name = cached_map if cached_map else ""
            state.update(
                positions=pos_dict,
                map_name=map_name,
            )
        except Exception as e:
            if tick % 50 == 0:
                print("[!] 更新出错: %s" % e)

        tick += 1
        time.sleep(interval)
