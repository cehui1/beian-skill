#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill 批量 ICP 备案查询（兼容入口）

此脚本是 beian_query.py 的薄封装，保留此文件以兼容旧用法。
推荐直接使用: python3 beian_query.py targets.txt
"""
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(SCRIPT_DIR))

from scripts.beian_query import query_batch, read_targets_file


def main():
    if len(sys.argv) < 2:
        print("用法:")
        print("  python3 beian_batch_query.py targets.txt")
        print("  python3 beian_batch_query.py '目标1' '目标2' '目标3'")
        print()
        print("推荐使用统一入口:")
        print("  python3 beian_query.py targets.txt")
        sys.exit(1)

    if os.path.isfile(sys.argv[1]):
        targets = read_targets_file(sys.argv[1])
    else:
        targets = sys.argv[1:]

    sys.exit(query_batch(targets))


if __name__ == "__main__":
    main()
