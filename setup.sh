#!/bin/bash
# ============================================================
# beian-skill 一键配置脚本 v3.0
# 纯 Python 实现 · 零编译 · 全架构支持
# 用法: bash setup.sh
# ============================================================
set -e

SKILL_DIR="$(cd "$(dirname "$0")" && pwd)"
ICP_DIR="$SKILL_DIR/ICP_query"
LOG_FILE="$SKILL_DIR/logs/icp_server.log"

# 颜色
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

ok()   { echo -e "  ${GREEN}✅ $1${NC}"; }
warn() { echo -e "  ${YELLOW}⚠️  $1${NC}"; }
fail() { echo -e "  ${RED}❌ $1${NC}"; exit 1; }

echo ""
echo "========================================="
echo "  📋 beian-skill 配置 v3.0"
echo "  $SKILL_DIR"
echo "========================================="

# ── Step 1: Python3 ──
echo ""
echo "▶ [1/4] 检查 Python3..."
PYTHON=$(command -v python3 2>/dev/null || command -v python 2>/dev/null)
if [ -z "$PYTHON" ]; then
    fail "未找到 python3，请先安装: apt install python3 python3-pip"
fi
PYVER=$($PYTHON -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYMAJOR=$($PYTHON -c "import sys; print(sys.version_info.major)")
PYMINOR=$($PYTHON -c "import sys; print(sys.version_info.minor)")
if [ "$PYMAJOR" -lt 3 ] || ([ "$PYMAJOR" -eq 3 ] && [ "$PYMINOR" -lt 8 ]); then
    fail "需要 Python 3.8+，当前版本: $PYVER"
fi
ok "python3 $PYVER ($PYTHON)"

# ── Step 2: 安装依赖 ──
echo ""
echo "▶ [2/4] 安装 Python 依赖..."

# 检测 pip 可用性
PIP=""
if command -v pip3 &>/dev/null; then
    PIP="pip3"
elif command -v pip &>/dev/null; then
    PIP="pip"
elif $PYTHON -m pip --version &>/dev/null; then
    PIP="$PYTHON -m pip"
fi

if [ -z "$PIP" ]; then
    warn "pip 未安装，尝试自动安装..."
    if command -v apt-get &>/dev/null; then
        apt-get update -qq && apt-get install -y -qq python3-pip 2>/dev/null
    elif command -v yum &>/dev/null; then
        yum install -y python3-pip 2>/dev/null
    fi
    PIP="pip3"
fi

# 安装依赖（静默模式，兼容 --break-system-packages）
PIP_ARGS="--quiet"
$PIP install $PIP_ARGS --break-system-packages -r "$ICP_DIR/requirements.txt" 2>/dev/null || \
$PIP install $PIP_ARGS -r "$ICP_DIR/requirements.txt" 2>/dev/null || \
$PYTHON -m pip install $PIP_ARGS -r "$ICP_DIR/requirements.txt" 2>/dev/null

$PIP install $PIP_ARGS --break-system-packages requests openpyxl 2>/dev/null || \
$PIP install $PIP_ARGS requests openpyxl 2>/dev/null || \
$PYTHON -m pip install $PIP_ARGS requests openpyxl 2>/dev/null

# 验证关键依赖
MISSING=$($PYTHON -c "
import importlib, sys
deps = ['aiohttp', 'requests', 'openpyxl', 'yaml', 'PIL', 'numpy']
missing = [d for d in deps if importlib.util.find_spec(d) is None]
print(','.join(missing) if missing else '')
" 2>/dev/null)

if [ -n "$MISSING" ]; then
    fail "依赖安装不完整: $MISSING，请手动执行: pip3 install -r ICP_query/requirements.txt requests openpyxl"
fi
ok "所有依赖已安装"

# ── Step 3: 启动 ICP 系统 ──
echo ""
echo "▶ [3/4] 启动 ICP 备案查询系统..."

# 检查端口占用
if curl -sf http://localhost:16181/ >/dev/null 2>&1; then
    ok "ICP 系统已在运行 (localhost:16181)"
else
    # 清理残留进程
    $PYTHON -c "
import subprocess, signal
import os
for line in subprocess.check_output(['ps', 'aux']).decode().splitlines():
    if 'icpApi.py' in line and 'grep' not in line:
        pid = int(line.split()[1])
        try: os.kill(pid, signal.SIGTERM)
        except: pass
" 2>/dev/null
    sleep 1

    mkdir -p "$SKILL_DIR/logs" "$SKILL_DIR/output"

    # 启动服务
    cd "$ICP_DIR"
    nohup $PYTHON icpApi.py >> "$LOG_FILE" 2>&1 &
    ICP_PID=$!

    # 等待启动（最多15秒）
    STARTED=false
    for i in $(seq 1 15); do
        sleep 1
        if curl -sf http://localhost:16181/ >/dev/null 2>&1; then
            ok "ICP 系统启动成功 (PID: $ICP_PID)"
            STARTED=true
            break
        fi
    done

    if [ "$STARTED" = false ]; then
        warn "ICP 系统未在 15 秒内响应"
        if [ -f "$LOG_FILE" ]; then
            echo "  最近日志:"
            tail -5 "$LOG_FILE" | sed 's/^/    /'
        fi
        echo ""
        echo "  尝试手动启动:"
        echo "    cd $ICP_DIR && python3 icpApi.py"
        echo ""
        echo "  脚本查询时也会自动尝试启动，可继续使用。"
    fi
fi

# ── Step 4: 创建目录 ──
echo ""
echo "▶ [4/4] 创建输出目录..."
mkdir -p "$SKILL_DIR/output" "$SKILL_DIR/logs"
ok "输出目录: $SKILL_DIR/output"

# ── 完成 ──
echo ""
echo "========================================="
echo "  ✅ 配置完成！"
echo "========================================="
echo ""
echo "  使用方法:"
echo "    python3 scripts/beian_query.py \"XX科技有限公司\""
echo "    python3 scripts/beian_query.py \"example.com\""
echo "    python3 scripts/beian_query.py \"北京XX考试院\""
echo ""
echo "  输出位置:"
echo "    $SKILL_DIR/output/{目标}/"
echo ""
echo "  ICP 服务状态:"
echo "    curl http://localhost:16181/"
echo ""
