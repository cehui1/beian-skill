#!/bin/bash
# beian-skill 一键配置脚本
# 使用方法: bash setup.sh

echo "========================================="
echo "  beian-skill 快速配置脚本"
echo "========================================="
echo ""

# 检测当前目录
CURRENT_DIR="$(cd "$(dirname "$0")" && pwd)"
echo "检测到技能目录: $CURRENT_DIR"
echo ""

# 检查ICP备案系统
echo "▶ 检查ICP备案查询系统..."
if curl -s http://localhost:16181/ | grep -q "ICP备案"; then
    echo "  ✅ ICP备案系统已在运行 (localhost:16181)"
else
    echo "  ⚠️ ICP备案系统未运行"
    echo "  ▶ 启动中..."
    nohup "$CURRENT_DIR/ICP_query/icpApi" > /dev/null 2>&1 &
    sleep 2
    if curl -s http://localhost:16181/ | grep -q "ICP备案"; then
        echo "  ✅ ICP备案系统启动成功"
    else
        echo "  ❌ ICP备案系统启动失败"
    fi
fi
echo ""

# 检查xvfb虚拟显示器
echo "▶ 检查Xvfb虚拟显示器..."
if command -v Xvfb &> /dev/null; then
    echo "  ✅ Xvfb已安装"
    # 尝试启动
    pkill -9 -f "Xvfb :99" 2>/dev/null
    Xvfb :99 -screen 0 1920x1080x24 > /dev/null 2>&1 &
    sleep 1
    if pgrep -f "Xvfb :99" > /dev/null; then
        echo "  ✅ Xvfb虚拟显示器已启动 (:99)"
    else
        echo "  ⚠️ Xvfb启动失败"
    fi
else
    echo "  ⚠️ Xvfb未安装（浏览器将占用GUI）"
    echo "  安装命令: apt install xvfb"
fi
echo ""

# 检查浏览器
echo "▶ 检查Chrome浏览器..."
if command -v google-chrome &> /dev/null; then
    CHROME_PATH=$(which google-chrome)
    echo "  ✅ 找到Chrome: $CHROME_PATH"
elif [ -f "/usr/bin/google-chrome" ]; then
    CHROME_PATH="/usr/bin/google-chrome"
    echo "  ✅ 找到Chrome: $CHROME_PATH"
else
    echo "  ❌ 未找到Chrome浏览器"
    echo "  请安装Chrome或修改SKILL.md中的CHROME_PATH"
fi
echo ""

# 检查Python依赖
echo "▶ 检查Python依赖..."
if python3 -c "import requests" 2>/dev/null; then
    echo "  ✅ requests库已安装"
else
    echo "  ⚠️ requests库未安装，正在安装..."
    pip3 install requests -q
    echo "  ✅ requests库安装完成"
fi
echo ""

echo "========================================="
echo "  配置检查完成！"
echo "========================================="
echo ""
echo "下一步:"
echo "  1. 确保SKILL.md中的路径配置正确"
echo "  2. 对我说 '备案查询' + 单位名称 即可开始查询"
echo ""
