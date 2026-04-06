# -*- coding: utf-8 -*-
"""
beian-skill 统一日志模块
"""
import os
from datetime import datetime
from typing import Optional

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")


def log(msg: str, target: Optional[str] = None, level: str = "INFO") -> None:
    """
    统一日志输出

    Args:
        msg: 日志消息
        target: 查询目标名称（用于创建日志目录）
        level: 日志级别 (INFO/WARN/ERROR)
    """
    ts = datetime.now().strftime("%H:%M:%S")
    prefix = {"INFO": "  ", "WARN": "⚠️", "ERROR": "❌"}.get(level, "  ")
    line = f"[{ts}] {prefix} {msg}"
    print(line)

    if target:
        log_dir = os.path.join(OUTPUT_DIR, target, "beian")
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, "query.log")
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] [{level}] {msg}\n")


def banner(title: str) -> None:
    """打印标题横幅"""
    sep = "=" * 60
    print(f"\n{sep}\n📋 {title}\n{sep}")
