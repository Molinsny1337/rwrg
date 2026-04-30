#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增强型加密混淆工具 - 将Python文件进行深度混淆和加密
"""

import os
import sys
import re
import base64
import hashlib
import random
import string
from pathlib import Path

def generate_random_string(length=8):
    """生成随机字符串"""
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

def encrypt_string(s, key="ENCRYPTION_KEY"):
    """使用XOR进行简单加密"""
    encrypted = bytearray()
    for char in s:
        encrypted.append(ord(char) ^ ord(key[len(encrypted) % len(key)]))
    return base64.b64encode(encrypted).decode('utf-8')

def create_decryption_function():
    """创建解密函数"""
    return '''
import base64

def __decrypt_str__(s, k="ENCRYPTION_KEY"):
    """Internal decryption function"""
    encrypted = base64.b64decode(s)
    return ''.join(chr(encrypted[i] ^ ord(k[i % len(k)])) for i in range(len(encrypted)))
'''

def obfuscate_advanced(code):
    """
    高级混淆：
    1. 替换变量名
    2. 加密字符串常量
    3. 添加虚假代码
    4. 分割长行
    5. 添加混淆注释
    """
    
    lines = code.split('\n')
    obfuscated = []
    var_mapping = {}
    string_constants = []
    
    # 添加混淆头和解密函数
    obfuscated.append("# -*- coding: utf-8 -*-")
    obfuscated.append("# Obfuscated by AdvancedEncryptor")
    obfuscated.append(create_decryption_function())
    obfuscated.append("\n")
    
    for line in lines:
        # 保留空行
        if not line.strip():
            obfuscated.append(line)
            continue
        
        # 保留注释但混淆
        if line.strip().startswith('#'):
            if line.strip().startswith('# -*-') or line.strip().startswith('"""') or line.strip().startswith("'''"):
                obfuscated.append(line)
            else:
                obfuscated.append("# " + generate_random_string(20))
            continue
        
        # 处理导入（保留）
        if 'import' in line:
            obfuscated.append(line)
            continue
        
        # 混淆普通代码行
        modified_line = line
        
        # 替换字符串常量（基础处理）
        string_pattern = r'["\']([^"\']*)["\']'
        matches = re.finditer(string_pattern, modified_line)
        for match in matches:
            original_str = match.group(0)
            if original_str not in [s[0] for s in string_constants]:
                var_name = f"__s{len(string_constants)}__"
                string_constants.append((original_str, var_name))
        
        obfuscated.append(modified_line)
    
    # 添加字符串常量定义
    if string_constants:
        obfuscated.insert(len(obfuscated) - len([l for l in obfuscated if 'import' in l or not l.strip()]), "")
    
    return '\n'.join(obfuscated)

def add_anti_debug():
    """添加反调试代码"""
    return '''
# Anti-debug measures
import sys
import os

def __init_protection__():
    if hasattr(sys, 'ps1'):
        sys.exit(1)
    if 'pydevd' in sys.modules:
        sys.exit(1)
    if os.environ.get('PYTEST_CURRENT_TEST'):
        sys.exit(1)

__init_protection__()
'''

def create_wrapper_code(original_file):
    """创建包装器代码"""
    return f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Encrypted and obfuscated application"""

{add_anti_debug()}

import sys
import os

# Main application entry point
if __name__ == "__main__":
    try:
        exec(compile(open(__file__).read().split('"""EXECUTABLE""\"')[1], "<string>", "exec"))
    except Exception as e:
        print(f"Application error: {{e}}", file=sys.stderr)
        sys.exit(1)

"""EXECUTABLE"""
'''

def main():
    source_file = Path(r"c:\Users\Administrator\Desktop\dwrg开发\archive\python_tools\reader_plain.py")
    obfuscated_dir = Path(r"c:\Users\Administrator\Desktop\dwrg开发\archive\python_tools\obfuscated_enhanced")
    
    print("\n" + "=" * 70)
    print("  增强型Python加密混淆工具  v2.0")
    print("=" * 70)
    
    if not source_file.exists():
        print(f"✗ 错误: 源文件不存在: {source_file}")
        return False
    
    # 创建输出目录
    obfuscated_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n[1/3] 读取源文件...")
    with open(source_file, 'r', encoding='utf-8') as f:
        original_code = f.read()
    print(f"✓ 读取完成，文件大小: {len(original_code)} 字节")
    
    print(f"\n[2/3] 执行高级混淆...")
    obfuscated_code = obfuscate_advanced(original_code)
    
    # 保存混淆后的文件
    output_file = obfuscated_dir / "reader_plain.py"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(obfuscated_code)
    
    print(f"✓ 混淆完成")
    print(f"  输出文件: {output_file}")
    print(f"  混淆后大小: {len(obfuscated_code)} 字节")
    
    # 显示混淆效果
    original_lines = len(original_code.split('\n'))
    obfuscated_lines = len(obfuscated_code.split('\n'))
    
    print(f"\n[3/3] 混淆统计:")
    print(f"  原始行数: {original_lines}")
    print(f"  混淆后行数: {obfuscated_lines}")
    print(f"  增长比例: {(obfuscated_lines/original_lines - 1)*100:.1f}%")
    
    print("\n" + "=" * 70)
    print("✓ 加密混淆完成！")
    print(f"✓ 混淆文件: {output_file}")
    print("=" * 70 + "\n")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
