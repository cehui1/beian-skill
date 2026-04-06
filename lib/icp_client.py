# -*- coding: utf-8 -*-
"""
beian-skill ICP 服务管理与查询客户端
统一管理 ICP 服务的启动、检测、查询、重试
"""
import os
import sys
import time
import socket
import signal
import subprocess
import requests
import urllib.parse
from typing import Dict, List, Optional, Any
from functools import wraps

from .config import load_config, ICP_DIR
from .logger import log

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICP_PORT = 16181
ICP_API = f"http://localhost:{ICP_PORT}"
ICP_ENTRY = os.path.join(ICP_DIR, "icpApi.py")

# 查询类型定义
QUERY_TYPES = [
    ('web', '网站'),
    ('app', 'APP'),
    ('mapp', '小程序'),
    ('kapp', '快应用'),
]


# ──────────────────────────────────────────────
#  服务管理
# ──────────────────────────────────────────────

def is_port_in_use(port: int = ICP_PORT) -> bool:
    """检查端口是否被占用"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(2)
        return s.connect_ex(('127.0.0.1', port)) == 0


def kill_existing_icp() -> None:
    """终止已存在的 ICP 服务进程"""
    try:
        result = subprocess.run(['ps', 'aux'], capture_output=True, text=True, timeout=5)
        for line in result.stdout.splitlines():
            if 'icpApi.py' in line and 'grep' not in line:
                parts = line.split()
                if len(parts) > 1:
                    try:
                        pid = int(parts[1])
                        os.kill(pid, signal.SIGTERM)
                        time.sleep(1)
                    except (ValueError, ProcessLookupError):
                        pass
    except Exception:
        pass


def check_icp_system(quiet: bool = False) -> bool:
    """
    检查 ICP 服务是否运行，未运行则尝试启动

    Args:
        quiet: 静默模式，不输出日志

    Returns:
        True 表示服务可用
    """
    try:
        r = requests.get(f"{ICP_API}/", timeout=3)
        if r.status_code == 200:
            if not quiet:
                log("ICP 服务已在运行")
            return True
    except requests.ConnectionError:
        pass

    return start_icp_system(quiet=quiet)


def start_icp_system(quiet: bool = False) -> bool:
    """启动 ICP 服务"""
    if not os.path.exists(ICP_ENTRY):
        log(f"ICP 入口文件不存在: {ICP_ENTRY}", level="ERROR")
        return False

    if is_port_in_use():
        if not quiet:
            log("端口被占用，终止旧进程...")
        kill_existing_icp()
        time.sleep(2)

    try:
        subprocess.Popen(
            [sys.executable, "icpApi.py"],
            cwd=ICP_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        log(f"启动 ICP 服务失败: {e}", level="ERROR")
        return False

    if not quiet:
        log("正在启动 ICP 服务...")

    for i in range(15):
        time.sleep(1)
        try:
            r = requests.get(f"{ICP_API}/", timeout=3)
            if r.status_code == 200:
                if not quiet:
                    log("ICP 服务启动成功")
                return True
        except requests.ConnectionError:
            continue

    log("ICP 服务启动超时 (15s)", level="ERROR")
    return False


# ──────────────────────────────────────────────
#  查询
# ──────────────────────────────────────────────

def query_type(
    keyword: str,
    type_id: str,
    config: Optional[Dict] = None,
    max_retries: Optional[int] = None,
    interval: Optional[float] = None,
) -> List[Dict]:
    """
    查询指定类型的备案信息（带重试）

    Args:
        keyword: 查询关键词
        type_id: 查询类型 (web/app/mapp/kapp)
        config: 配置字典（可选）
        max_retries: 最大重试次数（覆盖配置）
        interval: 请求间隔秒数（覆盖配置）

    Returns:
        备案信息列表
    """
    if config is None:
        config = load_config()

    ne = config.get('name_expansion', {})
    retries = max_retries if max_retries is not None else ne.get('max_retries', 3)
    wait = interval if interval is not None else ne.get('request_interval', 1.5)

    url = f"{ICP_API}/query/{type_id}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"

    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=30)
            data = r.json()

            code = data.get('code')
            msg = data.get('message', '')

            if code == 200:
                return data.get('params', {}).get('list', [])

            if '创宇盾' in msg or '黑客攻击' in msg:
                backoff = wait * (attempt + 3) * 2
                log(f"被创宇盾拦截，等待 {backoff:.1f}s 后重试 ({attempt+1}/{retries})", level="WARN")
                time.sleep(backoff)
                continue

            if code == 429:
                backoff = wait * (attempt + 3) * 2
                log(f"触发限流，等待 {backoff:.1f}s 后重试 ({attempt+1}/{retries})", level="WARN")
                time.sleep(backoff)
                continue

            # 其他错误
            if attempt < retries - 1:
                time.sleep(wait)
                continue
            return []

        except requests.ConnectionError:
            if attempt < retries - 1:
                log(f"连接失败，重试 ({attempt+1}/{retries})", level="WARN")
                time.sleep(wait * 2)
                continue
        except Exception as e:
            if attempt < retries - 1:
                log(f"查询异常: {e}，重试 ({attempt+1}/{retries})", level="WARN")
                time.sleep(wait)
                continue

    return []


def query_all_types(
    keyword: str,
    config: Optional[Dict] = None,
) -> Dict[str, List]:
    """
    查询所有类型的备案信息

    Returns:
        {'web': [...], 'app': [...], 'mapp': [...], 'kapp': [...]}
    """
    if config is None:
        config = load_config()

    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    results = {}

    for type_id, type_name in QUERY_TYPES:
        items = query_type(keyword, type_id, config)
        results[type_id] = items
        log(f"查询{type_name}: {keyword} → {len(items)}条")
        time.sleep(interval)

    return results


# ──────────────────────────────────────────────
#  批量查询辅助
# ──────────────────────────────────────────────

def get_batch_interval(query_count: int, config: Dict) -> float:
    """获取批量查询的阶梯间隔"""
    batch = config.get('name_expansion', {}).get('batch_mode', {})
    if not batch.get('enable', True):
        return config.get('name_expansion', {}).get('request_interval', 1.5)

    intervals = batch.get('intervals', [10, 15, 20, 25, 30])
    if query_count <= 0:
        return intervals[0]
    idx = min(query_count - 1, len(intervals) - 1)
    return intervals[idx]
