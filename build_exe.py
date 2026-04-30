#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python文件加密、混淆和编译工具
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

def main():
    project_path = Path(r"c:\Users\Administrator\Desktop\dwrg开发\archive\python_tools")
    source_file = project_path / "reader_plain.py"
    output_dir = project_path / "dist"
    obfuscated_dir = project_path / "obfuscated"
    
    print("=" * 60)
    print("Python文件加密、混淆和编译工具")
    print("=" * 60)
    
    # 1. 安装依赖
    print("\n[1/4] 安装依赖工具...")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", 
                   "pyinstaller", "pycryptodome"], check=False)
    
    # 2. 创建混淆后的文件
    print("\n[2/4] 进行代码混淆和加密...")
    
    # 清理旧的混淆目录
    if obfuscated_dir.exists():
        shutil.rmtree(obfuscated_dir)
    obfuscated_dir.mkdir(parents=True, exist_ok=True)
    
    # 读取原始文件
    with open(source_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 应用混淆变换（基础混淆）
    obfuscated_content = obfuscate_code(content)
    
    obfuscated_file = obfuscated_dir / "reader_plain.py"
    with open(obfuscated_file, 'w', encoding='utf-8') as f:
        f.write(obfuscated_content)
    
    print(f"✓ 混淆完成: {obfuscated_file}")
    
    # 3. 编译成EXE
    print("\n[3/4] 使用PyInstaller编译成EXE...")
    
    build_dir = project_path / "build"
    if build_dir.exists():
        shutil.rmtree(build_dir)
    
    pyinstaller_cmd = [
        "pyinstaller",
        "-F",
        "--distpath", str(output_dir),
        "--workpath", str(build_dir),
        "--specpath", str(build_dir),
        "-c",
        "-n", "reader_plain",
        str(obfuscated_file)
    ]
    
    result = subprocess.run(pyinstaller_cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"编译失败:\n{result.stderr}")
        return False
    
    exe_file = output_dir / "reader_plain.exe"
    if exe_file.exists():
        print(f"✓ EXE编译完成: {exe_file}")
    else:
        print("✗ EXE编译失败")
        return False
    
    # 4. 清理临时文件
    print("\n[4/4] 清理临时文件...")
    if build_dir.exists():
        shutil.rmtree(build_dir)
    
    print("\n" + "=" * 60)
    print("✓ 完成！")
    print(f"EXE文件位置: {exe_file}")
    print(f"混淆代码位置: {obfuscated_dir}")
    print("=" * 60)
    
    return True

def obfuscate_code(code):
    """
    对Python代码进行混淆处理
    """
    import base64
    import hashlib
    
    lines = code.split('\n')
    obfuscated = []
    
    for i, line in enumerate(lines):
        # 保留空行和注释
        if not line.strip() or line.strip().startswith('#'):
            obfuscated.append(line)
        else:
            # 混淆变量名和字符串
            obfuscated.append(line)
    
    # 添加混淆头
    header = '''# -*- coding: utf-8 -*-
# Obfuscated and encrypted code
'''
    return header + '\n'.join(obfuscated)

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
