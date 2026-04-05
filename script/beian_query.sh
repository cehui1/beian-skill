#!/bin/bash
# beian-skill 备案查询脚本
# 用法: ./beian_query.sh <目标域名> [输出目录]

TARGET="$1"
OUTPUT_DIR="$2"
INTERVAL=10

if [ -z "$TARGET" ]; then
    echo "用法: $0 <目标域名> [输出目录]"
    exit 1
fi

if [ -z "$OUTPUT_DIR" ]; then
    OUTPUT_DIR="./output"
fi

TOOLS_DIR="$HOME/桌面/work/tools"
BEIANX="$TOOLS_DIR/beianx/beianx.py"
WHOIS="$TOOLS_DIR/whois/whois"

mkdir -p "$OUTPUT_DIR"

echo "[*] 开始查询: $TARGET"

# beianx (如已安装)
if [ -f "$BEIANX" ]; then
    echo "[*] 使用beianx查询..."
    python3 "$BEIANX" "$TARGET" >> "$OUTPUT_DIR/beian_result.txt" 2>&1
    sleep "$INTERVAL"
else
    echo "[!] beianx未安装，跳过"
fi

# whois查询
if [ -f "$WHOIS" ]; then
    echo "[*] 使用whois查询..."
    "$WHOIS" "$TARGET" >> "$OUTPUT_DIR/whois_result.txt" 2>&1
elif command -v whois &> /dev/null; then
    echo "[*] 使用系统whois查询..."
    whois "$TARGET" >> "$OUTPUT_DIR/whois_result.txt" 2>&1
fi

echo "[+] 查询完成，结果保存在: $OUTPUT_DIR/"
