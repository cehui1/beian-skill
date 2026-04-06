#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill ICP备案查询 v2.1 (搜索引擎驱动)

用法:
    python3 beian_query.py "百度"
    python3 beian_query.py "baidu.com"
    python3 beian_query.py "北京XX考试院"
    python3 beian_query.py targets.txt
"""
import os
import sys
import time
import re

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SKILL_DIR)

from lib.config import load_config, OUTPUT_DIR
from lib.logger import log, banner
from lib.icp_client import (
    check_icp_system, query_all_types, query_type,
    QUERY_TYPES, get_batch_interval, ICP_API,
)
from lib.name_expander import expand_name
from lib.search_discovery import search_discover
from lib.output import output_excel, export_domains, deduplicate, classify_items, output_batch_excel

import requests
import urllib.parse


# ══════════════════════════════════════════════
#  模糊查询 — 搜索引擎驱动 + 规则回退
# ══════════════════════════════════════════════

def _query_by_domain(domain: str, config: dict) -> dict:
    """
    域名反查: 用域名查网站备案，提取主办单位名称

    流程: 域名 → ICP web查询 → 提取 unitName → 再用 unitName 查全类型
    """
    import urllib.parse
    url = f"{ICP_API}/query/web?search={urllib.parse.quote(domain)}&pageNum=1&pageSize=10"
    try:
        r = requests.get(url, timeout=30)
        data = r.json()
        if data.get('code') == 200:
            items = data.get('params', {}).get('list', [])
            if items:
                return items[0]  # 返回第一条（最匹配）
    except Exception:
        pass
    return {}


def _query_by_license(license_no: str, config: dict) -> dict:
    """
    备案号反查: 用备案号查网站备案，提取主办单位名称
    """
    import urllib.parse
    url = f"{ICP_API}/query/web?search={urllib.parse.quote(license_no)}&pageNum=1&pageSize=10"
    try:
        r = requests.get(url, timeout=30)
        data = r.json()
        if data.get('code') == 200:
            items = data.get('params', {}).get('list', [])
            if items:
                return items[0]
    except Exception:
        pass
    return {}


def _verify_names(names: list, config: dict, max_verify: int = 10) -> list:
    """
    名称复核: 逐个用ICP精确查询验证候选名称

    Returns:
        有结果的名称列表
    """
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    verified = []

    for name in names[:max_verify]:
        hit = False
        for type_id, type_name in QUERY_TYPES:
            items = query_type(name, type_id, config)
            if items:
                log(f"    ✓ {name}/{type_name}: {len(items)}条")
                hit = True
                break
        if hit:
            verified.append(name)
        time.sleep(interval)

    return verified


# ──────────────────────────────────────────────
#  候选名称生成 — 基于规则的扩展
# ──────────────────────────────────────────────

def _generate_candidates(keyword: str, config: dict) -> list:
    """
    当搜索引擎无法找到准确匹配时，生成候选企业全称建议

    扩展规则:
    - 关键词 + "有限公司"
    - 关键词 + "有限责任公司"
    - 关键词 + "集团有限公司"
    - 关键词 + "股份有限公司"
    - 地区前缀 + 关键词 + "有限公司"（如果关键词不含地区）
    """
    candidates = set()

    suffixes = ['有限公司', '有限责任公司', '集团有限公司', '股份有限公司']

    for suffix in suffixes:
        candidates.add(keyword + suffix)

    # 如果关键词不含地区，尝试添加常见地区前缀
    regions = ['天津', '北京', '上海', '深圳', '广州', '杭州', '南京', '武汉', '成都', '重庆']
    if not any(keyword.startswith(r) for r in regions):
        for region in regions[:3]:
            for suffix in suffixes[:2]:
                candidates.add(region + keyword + suffix)

    # 过滤太长的名称
    candidates = [c for c in candidates if len(c) <= 25]

    # 去重并返回最多3个
    return list(candidates)[:3]


def fuzzy_query(keyword: str, config: dict) -> dict:
    """
    模糊查询 v2 — 搜索引擎驱动

    完整流程:
    ┌─────────────────────────────────────────┐
    │ 1. 多引擎搜索                           │
    │    百度 + Bing → 提取名称/域名/备案号    │
    ├─────────────────────────────────────────┤
    │ 2. 域名反查                             │
    │    域名 → ICP查询 → 提取主办单位名称    │
    ├─────────────────────────────────────────┤
    │ 3. 备案号反查                           │
    │    备案号 → ICP查询 → 提取主办单位名称  │
    ├─────────────────────────────────────────┤
    │ 4. 名称复核                             │
    │    用发现的名称 → ICP精确查询验证       │
    ├─────────────────────────────────────────┤
    │ 5. 回退: 规则库扩展                     │
    │    搜索无果 → 传统名称扩展 + 逐个验证   │
    └─────────────────────────────────────────┘

    Returns:
        分类后的备案信息字典
    """
    log(f"模糊查询（搜索引擎驱动）: {keyword}")
    all_items = []
    found_names = set()

    # ── 第1步: 多引擎搜索 ──
    discovery = search_discover(keyword, config)

    # ── 第2步: 域名反查 ──
    if discovery.domains:
        log(f"第2步: 域名反查 (限制Top2)")
        for domain in list(discovery.domains)[:2]:
            info = _query_by_domain(domain, config)
            if info:
                unit_name = info.get('unitName', '')
                if unit_name and unit_name not in found_names:
                    log(f"  ✓ 域名 {domain} → 主办单位: {unit_name}")
                    found_names.add(unit_name)
                    all_items.append(info)
            time.sleep(0.5)

    # ── 第3步: 备案号反查 ──
    if discovery.licenses:
        log(f"第3步: 备案号反查 (限制Top2)")
        for lic in list(discovery.licenses)[:2]:
            info = _query_by_license(lic, config)
            if info:
                unit_name = info.get('unitName', '')
                if unit_name and unit_name not in found_names:
                    log(f"  ✓ 备案号 {lic} → 主办单位: {unit_name}")
                    found_names.add(unit_name)
                    all_items.append(info)
            time.sleep(0.5)

    # ── 第4步: 名称复核 ──
    verified_names_from_discovery = []
    if discovery.names:
        formal_names = [
            n for n in discovery.names
            if any(kw in n for kw in ['有限', '股份', '大学', '学院', '中心', '研究院',
                                       '医院', '银行', '考试', '教育', '集团', '研究所'])
        ]
        if formal_names:
            log(f"第4步: 名称复核 ({len(formal_names)}个正式名称)")
            verified = _verify_names(formal_names, config, max_verify=2)
            for name in verified:
                if name not in found_names:
                    found_names.add(name)
                    verified_names_from_discovery.append(name)
                    results = query_all_types(name, config)
                    for type_items in results.values():
                        all_items.extend(type_items)

    # ── 汇总搜索发现的结果 ──
    if found_names:
        log(f"搜索引擎发现 {len(found_names)} 个有效主体")

    # 用已发现的主办单位名称查全类型备案
    if found_names:
        log(f"用发现的主体查全类型备案...")
        interval = config.get('name_expansion', {}).get('request_interval', 1.5)
        for name in list(found_names)[:2]:
            results = query_all_types(name, config)
            for type_items in results.values():
                all_items.extend(type_items)

    # ── 第5步: 回退 — 仅当有有效主体时执行 ──
    # 如果第4步没有验证通过任何名称，不执行回退，而是返回候选建议
    if not verified_names_from_discovery and not all_items:
        log("搜索引擎未找到准确匹配的目标")
        candidates = _generate_candidates(keyword, config)
        log(f"生成候选企业全称建议: {candidates}")
        # 返回带有候选建议的结果
        result = {'_candidates': candidates, '_keyword': keyword}
        return result

    # ── 第5步: 回退 — 规则库扩展 ──
    if not all_items:
        log("搜索引擎无结果，回退到规则库扩展")
        all_items = _fallback_rule_expansion(keyword, config)

    # ── 去重 + 分类 ──
    deduped = deduplicate(all_items)
    result = classify_items(deduped)

    total = sum(len(v) for v in result.values())
    log(f"模糊查询完成: 共 {total} 条记录")
    return result


def _fallback_rule_expansion(keyword: str, config: dict) -> list:
    """
    回退方案: 传统规则扩展 + 逐个验证
    当搜索引擎失败时使用
    """
    log("规则库扩展回退...")

    candidates = expand_name(keyword, config)
    max_candidates = config.get('name_expansion', {}).get('max_candidates', 20)
    verify_all = config.get('name_expansion', {}).get('verify_all_candidates', True)
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)

    total_cands = min(len(candidates), max_candidates)
    log(f"扩展为 {len(candidates)} 个候选（验证前 {total_cands} 个）")

    all_items = []
    found_names = set()
    success_count = 0
    consecutive_miss = 0

    for i, candidate in enumerate(candidates[:max_candidates]):
        if candidate in found_names:
            continue

        hit = False
        for type_id, type_name in QUERY_TYPES:
            items = query_type(candidate, type_id, config)
            if items:
                log(f"  ✓ [{i+1}/{total_cands}] {candidate}/{type_name}: {len(items)}条")
                for item in items:
                    item['_source_name'] = candidate
                all_items.extend(items)
                found_names.add(candidate)
                hit = True

        time.sleep(interval)

        if hit:
            success_count += 1
            consecutive_miss = 0
        else:
            consecutive_miss += 1

        if not verify_all and consecutive_miss >= 5:
            log("连续5个无结果，提前停止")
            break

    log(f"规则扩展完成: {success_count}/{total_cands} 个有效")
    return all_items


# ══════════════════════════════════════════════
#  单目标查询
# ══════════════════════════════════════════════

def query_single(keyword: str) -> int:
    """查询单个目标"""
    banner(f"ICP备案查询 - {keyword}")

    config = load_config()

    if not check_icp_system():
        print("\n❌ ICP系统启动失败")
        return 1

    # 精确查询
    results = query_all_types(keyword, config)
    total = sum(len(v) for v in results.values())

    if total == 0:
        log("精确查询无结果，启动模糊查询")
        results = fuzzy_query(keyword, config)
        # 检查是否返回了候选建议
        if '_candidates' in results:
            candidates = results['_candidates']
            print(f"\n{'=' * 60}")
            print("⚠️ 搜索引擎未找到准确匹配的目标")
            print(f"\n以下是可能匹配的企业全称，请确认后二次查询：")
            for i, cand in enumerate(candidates, 1):
                print(f"  {i}. {cand}")
            print(f"\n如需重新查询，请提供上述企业全称之一。")
            print(f"{'=' * 60}\n")
            return 0
    else:
        log(f"精确查询命中 {total} 条")

    # 输出
    excel_file = output_excel(keyword, results)
    domains = export_domains(keyword, results)

    print(f"\n{'=' * 60}")
    if excel_file:
        print(f"✅ 完成! Excel: {excel_file}")
    print(f"   主域: {len(domains)} 个")
    print(f"{'=' * 60}\n")
    return 0


# ══════════════════════════════════════════════
#  批量查询
# ══════════════════════════════════════════════

def query_batch(targets: list) -> int:
    """批量查询多个目标"""
    banner(f"批量ICP备案查询 - {len(targets)} 个目标")

    config = load_config()

    if not check_icp_system():
        print("\n❌ ICP系统启动失败")
        return 1

    print(f"目标数量: {len(targets)}")
    print(f"查询间隔: 阶梯递增")
    print(f"{'=' * 60}")

    query_count = 0
    all_results = {}

    for target in targets:
        query_count += 1
        interval = get_batch_interval(query_count, config)

        print(f"\n[{query_count}/{len(targets)}] {target}")
        print(f"  ⏱️  等待 {interval}s ...")
        time.sleep(interval)

        log(f"查询目标: {target}")

        results = query_all_types(target, config)
        exact_total = sum(len(v) for v in results.values())

        if exact_total == 0:
            log("精确无果，启动模糊查询")
            results = fuzzy_query(target, config)

        all_results[target] = results
        total = sum(len(v) for v in results.values())
        log(f"→ {target}: 共 {total} 条")

    output_dir = os.path.join(OUTPUT_DIR, "batch_query")
    excel_path = output_batch_excel(all_results, output_dir)

    print(f"\n{'=' * 60}")
    print("✅ 批量查询完成")
    if excel_path:
        print(f"   Excel: {excel_path}")
    print(f"{'=' * 60}\n")
    return 0


# ══════════════════════════════════════════════
#  主入口
# ══════════════════════════════════════════════

def read_targets_file(filepath: str) -> list:
    """从文件读取目标列表"""
    targets = []
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                targets.append(line)
    return targets


def main():
    try:
        if len(sys.argv) > 1:
            arg = sys.argv[1]
            if os.path.isfile(arg):
                targets = read_targets_file(arg)
                print(f"从文件读取: {arg}，共 {len(targets)} 个目标")
                return query_batch(targets)
            elif len(sys.argv) > 2:
                return query_batch(sys.argv[1:])
            else:
                return query_single(arg)
        else:
            keyword = input("请输入目标名称: ").strip()
            if keyword:
                return query_single(keyword)
            print("未输入目标，退出")
            return 1
    except KeyboardInterrupt:
        print("\n\n⚠️ 用户中断")
        return 130


if __name__ == "__main__":
    sys.exit(main())
