"""
capture_map.py — 从第五人格游戏中截取地图图片
使用方法:
  1. 在游戏中打开地图界面 (按 Tab 或对应按键)
  2. 运行此脚本: python capture_map.py
  3. 脚本会截取游戏窗口中的地图区域并保存到 maps/ 目录

也可以手动截图:
  1. 在游戏中打开地图界面
  2. 用截图工具截取地图区域 (只要地图部分，不要UI)
  3. 保存为 maps/圣心医院.png, maps/军工厂.png 等
"""

import ctypes
import ctypes.wintypes as wintypes
import os
import sys
import struct

try:
    from PIL import Image, ImageGrab
except ImportError:
    print("需要安装 Pillow: pip install Pillow")
    sys.exit(1)

_DIR = os.path.dirname(os.path.abspath(__file__))
MAPS_DIR = os.path.join(_DIR, "maps")
os.makedirs(MAPS_DIR, exist_ok=True)

# 地图名列表
MAP_NAMES = [
    "圣心医院", "军工厂", "红教堂", "月亮河公园",
    "湖景村", "永眠镇", "白沙疯人院", "闪金石窟",
    "里奥的回忆", "唐人街",
]


def find_game_window():
    """查找第五人格游戏窗口"""
    user32 = ctypes.windll.user32

    result = []

    def enum_callback(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
                if "第五人格" in title or "Identity V" in title or "dwrg" in title.lower():
                    result.append((hwnd, title))
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))
    user32.EnumWindows(WNDENUMPROC(enum_callback), 0)
    return result


def capture_window(hwnd):
    """截取指定窗口的内容"""
    user32 = ctypes.windll.user32

    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))

    x, y = rect.left, rect.top
    w = rect.right - rect.left
    h = rect.bottom - rect.top

    img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    return img


def crop_map_region(img):
    """
    从游戏截图中裁剪地图区域。
    根据游戏UI布局，地图通常在屏幕中央偏左的正方形区域。
    """
    w, h = img.size

    # 地图区域大约在: 左边10%到右边75%, 上边10%到下边90%
    # 这是估算值，可能需要根据实际分辨率调整
    map_left = int(w * 0.05)
    map_top = int(h * 0.08)
    map_right = int(w * 0.72)
    map_bottom = int(h * 0.95)

    # 尽量保持正方形
    map_w = map_right - map_left
    map_h = map_bottom - map_top
    size = min(map_w, map_h)

    # 居中裁剪
    cx = (map_left + map_right) // 2
    cy = (map_top + map_bottom) // 2

    crop = img.crop((cx - size//2, cy - size//2, cx + size//2, cy + size//2))
    return crop


def main():
    print("=" * 50)
    print("第五人格 地图截取工具")
    print("=" * 50)
    print()

    # 检查已有的地图图片
    existing = []
    for name in MAP_NAMES:
        path = os.path.join(MAPS_DIR, name + ".png")
        if os.path.exists(path):
            existing.append(name)

    if existing:
        print("已有地图图片:")
        for name in existing:
            path = os.path.join(MAPS_DIR, name + ".png")
            img = Image.open(path)
            print("  ✓ %s (%dx%d)" % (name, img.width, img.height))
        print()

    missing = [n for n in MAP_NAMES if n not in existing]
    if missing:
        print("缺少地图图片:")
        for name in missing:
            print("  ✗ %s" % name)
        print()

    print("选择操作:")
    print("  [1] 自动截取 (需要游戏正在运行且打开了地图界面)")
    print("  [2] 手动模式 (截取整个屏幕，手动裁剪)")
    print("  [3] 查看使用说明")
    print()

    choice = input("选择 (1/2/3): ").strip()

    if choice == "1":
        windows = find_game_window()
        if not windows:
            print("[!] 未找到第五人格游戏窗口")
            print("    请确保游戏正在运行")
            return

        hwnd, title = windows[0]
        print("[i] 找到窗口: %s" % title)

        map_name = input("输入当前地图名称 (如 圣心医院): ").strip()
        if not map_name:
            print("[!] 未输入地图名称")
            return

        input("在游戏中打开地图界面，然后按回车截取...")

        print("[i] 截取中...")
        img = capture_window(hwnd)

        # 保存完整截图
        full_path = os.path.join(MAPS_DIR, map_name + "_full.png")
        img.save(full_path)
        print("[i] 完整截图已保存: %s" % full_path)

        # 裁剪地图区域
        crop = crop_map_region(img)
        crop_path = os.path.join(MAPS_DIR, map_name + ".png")
        crop.save(crop_path)
        print("[✓] 地图图片已保存: %s (%dx%d)" % (crop_path, crop.width, crop.height))
        print()
        print("如果裁剪不准确，可以手动编辑 %s" % crop_path)
        print("或用图片编辑器从 %s 中裁剪" % full_path)

    elif choice == "2":
        map_name = input("输入当前地图名称 (如 圣心医院): ").strip()
        if not map_name:
            print("[!] 未输入地图名称")
            return

        input("打开游戏地图界面，然后按回车截取整个屏幕...")

        img = ImageGrab.grab()
        full_path = os.path.join(MAPS_DIR, map_name + "_full.png")
        img.save(full_path)
        print("[i] 屏幕截图已保存: %s" % full_path)
        print()
        print("请用图片编辑器裁剪出地图区域，保存为:")
        print("  %s" % os.path.join(MAPS_DIR, map_name + ".png"))

    elif choice == "3":
        print()
        print("使用说明:")
        print("-" * 40)
        print("方法1: 自动截取")
        print("  1. 运行游戏，进入对局")
        print("  2. 按 Tab 打开地图界面")
        print("  3. 运行此脚本，选择自动截取")
        print("  4. 脚本会自动裁剪地图区域")
        print()
        print("方法2: 手动截图")
        print("  1. 在游戏中打开地图界面")
        print("  2. 用 Win+Shift+S 或其他工具截取地图区域")
        print("  3. 只截取地图部分 (不要包含UI按钮)")
        print("  4. 保存到 maps/ 目录，文件名为地图名.png")
        print("  例如: maps/圣心医院.png")
        print()
        print("方法3: 从网上下载")
        print("  搜索 '第五人格 地图 俯视图' 下载高清地图图片")
        print("  保存到 maps/ 目录")
        print()
        print("校准坐标:")
        print("  1. 启动地图服务后，在网页上点击 '校准模式'")
        print("  2. 让角色站在地图的一个角落，记下坐标")
        print("  3. 在网页地图上点击对应位置，输入坐标")
        print("  4. 重复第二个点 (对角位置)")
        print("  5. 点击 '保存校准'")

    print()
    input("按回车退出...")


if __name__ == "__main__":
    main()
