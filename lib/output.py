# -*- coding: utf-8 -*-
"""
beian-skill 统一输出模块
Excel 导出 + 域名列表导出
"""
import os
import re
from typing import Dict, List
from datetime import datetime

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")


def deduplicate(items: List[Dict]) -> List[Dict]:
    """备案信息去重"""
    seen = set()
    result = []
    for item in items:
        key = f"{item.get('domain', '')}|{item.get('serviceLicence', '')}|{item.get('serviceName', '')}"
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    return result


def classify_items(items: List[Dict]) -> Dict[str, List]:
    """将备案信息按类型分类"""
    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    for item in items:
        if item.get('domain'):
            result['web'].append(item)
        else:
            st = item.get('serviceType', 0)
            if st == 6:
                result['app'].append(item)
            elif st == 7:
                result['mapp'].append(item)
            elif st == 8:
                result['kapp'].append(item)
            elif item.get('serviceName'):
                result['mapp'].append(item)  # fallback
    return result


def output_excel(target: str, results: Dict[str, List]) -> str:
    """
    导出 Excel 报表

    统一格式（15列）:
    序号 | 主域 | 主办单位 | 备案号 | 单位性质 |
    小程序 | 小程序主办 | 小程序备案 |
    APP | APP主办 | APP备案 |
    快应用 | 快应用主办 | 快应用备案 | 来源

    Args:
        target: 查询目标名称
        results: 分类后的结果字典

    Returns:
        Excel 文件路径，失败返回空字符串
    """
    try:
        from openpyxl import Workbook
    except ImportError:
        return ""

    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    fpath = os.path.join(out_dir, f"{target}单位信息收集.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "备案查询"

    headers = [
        "序号", "主域", "主办单位", "备案号", "单位性质",
        "小程序", "小程序主办", "小程序备案",
        "APP", "APP主办", "APP备案",
        "快应用", "快应用主办", "快应用备案", "来源",
    ]
    ws.append(headers)

    seq = 0

    for item in results.get('web', []):
        seq += 1
        ws.append([
            seq,
            item.get('domain', ''),
            item.get('unitName', ''),
            item.get('serviceLicence', ''),
            item.get('natureName', ''),
            '', '', '', '', '', '', '', '', '',
            'ICP备案查询',
        ])

    for item in results.get('mapp', []):
        seq += 1
        ws.append([
            seq, '', '', '', '',
            item.get('serviceName', ''),
            item.get('unitName', ''),
            item.get('serviceLicence', ''),
            '', '', '', '', '', '',
            'ICP备案查询',
        ])

    for item in results.get('app', []):
        seq += 1
        ws.append([
            seq, '', '', '', '',
            '', '', '',
            item.get('serviceName', ''),
            item.get('unitName', ''),
            item.get('serviceLicence', ''),
            '', '', '',
            'ICP备案查询',
        ])

    for item in results.get('kapp', []):
        seq += 1
        ws.append([
            seq, '', '', '', '',
            '', '', '', '', '', '',
            item.get('serviceName', ''),
            item.get('unitName', ''),
            item.get('serviceLicence', ''),
            'ICP备案查询',
        ])

    wb.save(fpath)
    return fpath


def export_domains(target: str, results: Dict[str, List]) -> List[str]:
    """导出域名列表到文件"""
    domains = []
    domain_pattern = re.compile(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$')

    for item in results.get('web', []):
        domain = item.get('domain', '')
        if domain and domain_pattern.match(domain):
            domains.append(domain)

    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    fpath = os.path.join(out_dir, "domains.txt")

    with open(fpath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(domains))

    return domains


def output_batch_excel(all_results: Dict[str, Dict], output_dir: str) -> str:
    """批量查询结果导出"""
    os.makedirs(output_dir, exist_ok=True)

    try:
        from openpyxl import Workbook
    except ImportError:
        return ""

    wb = Workbook()
    ws = wb.active
    ws.title = "批量备案查询"

    headers = ["序号", "查询目标", "类型", "主域/名称", "主办单位", "备案号", "单位性质"]
    ws.append(headers)

    seq = 0
    for target, results in all_results.items():
        for item in results.get('web', []):
            seq += 1
            ws.append([seq, target, "网站",
                       item.get('domain', ''), item.get('unitName', ''),
                       item.get('serviceLicence', ''), item.get('natureName', '')])
        for item in results.get('app', []):
            seq += 1
            ws.append([seq, target, "APP",
                       item.get('serviceName', ''), item.get('unitName', ''),
                       item.get('serviceLicence', ''), ''])
        for item in results.get('mapp', []):
            seq += 1
            ws.append([seq, target, "小程序",
                       item.get('serviceName', ''), item.get('unitName', ''),
                       item.get('serviceLicence', ''), ''])
        for item in results.get('kapp', []):
            seq += 1
            ws.append([seq, target, "快应用",
                       item.get('serviceName', ''), item.get('unitName', ''),
                       item.get('serviceLicence', ''), ''])

    fpath = os.path.join(output_dir, "批量备案查询结果.xlsx")
    wb.save(fpath)

    # 导出所有域名
    domains_path = os.path.join(output_dir, "all_domains.txt")
    domain_pattern = re.compile(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$')
    with open(domains_path, 'w', encoding='utf-8') as f:
        for target, results in all_results.items():
            for item in results.get('web', []):
                d = item.get('domain', '')
                if d and domain_pattern.match(d):
                    f.write(f"{d}\n")

    return fpath
