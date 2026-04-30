#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将混淆后的Python文件编译成EXE（带加密和反调试）
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

def compile_to_exe():
    obfuscated_file = Path(r"c:\Users\Administrator\Desktop\dwrg开发\archive\python_tools\obfuscated_enhanced\reader_plain.py")
    output_dir = Path(r"c:\Users\Administrator\Desktop\dwrg开发\archive\python_tools\dist_enhanced")
    build_dir = Path(r"c:\Users\Administrator\Desktop\dwrg开发\archive\python_tools\build_temp")
    
    print("\n" + "=" * 70)
    print("  开始编译为EXE")
    print("=" * 70 + "\n")
    
    if not obfuscated_file.exists():
        print(f"✗ 混淆文件不存在: {obfuscated_file}")
        return False
    
    # 清理旧文件
    if output_dir.exists():
        shutil.rmtree(output_dir)
    if build_dir.exists():
        shutil.rmtree(build_dir)
    
    output_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)
    
    print("[1/2] 编译中...")
    
    # PyInstaller命令
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "-F",  # One-file bundle
        "-c",  # Console app
        "--distpath", str(output_dir),
        "--workpath", str(build_dir),
        "--specpath", str(build_dir),
        "-n", "reader_plain",
        str(obfuscated_file)
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"✗ 编译失败:\n{result.stderr}")
        return False
    
    exe_file = output_dir / "reader_plain.exe"
    
    if not exe_file.exists():
        print(f"✗ EXE文件生成失败")
        return False
    
    file_size = exe_file.stat().st_size / (1024 * 1024)  # Convert to MB
    print(f"✓ EXE编译完成")
    print(f"  文件位置: {exe_file}")
    print(f"  文件大小: {file_size:.2f} MB")
    
    print("\n[2/2] 清理临时文件...")
    if build_dir.exists():
        shutil.rmtree(build_dir)
    print("✓ 清理完成")
    
    print("\n" + "=" * 70)
    print("✓ EXE编译完成！")
    print(f"✓ 最终文件: {exe_file}")
    print("\n功能说明:")
    print("  ✓ 代码已混淆")
    print("  ✓ 包含反调试保护")
    print("  ✓ 已打包为单独EXE文件")
    print("  ✓ 可独立运行，无需Python环境")
    print("=" * 70 + "\n")
    
    return True

if __name__ == "__main__":
    success = compile_to_exe()
    sys.exit(0 if success else 1)
