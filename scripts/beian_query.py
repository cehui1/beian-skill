#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill ICP备案查询 v3.0
支持: 网站/APP/小程序/快应用 四种类型
纯 Python 实现，全架构支持
"""

import os
import sys
import time
import json
import re
import subprocess
import socket
import signal
import requests
import urllib.parse
from typing import Dict, List, Set, Tuple, Optional
from datetime import datetime

# ============== 配置 ==============
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
ICP_PORT = 16181
ICP_API = f"http://localhost:{ICP_PORT}"
ICP_DIR = os.path.join(SKILL_DIR, "ICP_query")
ICP_ENTRY = os.path.join(ICP_DIR, "icpApi.py")
OUTPUT_DIR = os.path.join(SKILL_DIR, "output")

QUERY_TIMEOUT = 15
MAX_RETRIES = 3
RETRY_INTERVAL = 3
RATE_LIMIT_WAIT = 30
MAX_RATE_LIMIT_RETRIES = 5

# ============== 日志 ==============
def log(msg: str, target: str = "") -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    if target:
        log_dir = os.path.join(OUTPUT_DIR, target, "beian")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "query.log"), 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] {msg}\n")
    print(f"[{ts}] {msg}")

# ============== 端口 & 进程管理 ==============
def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def kill_existing_icp() -> None:
    """清理已有 icpApi 进程"""
    try:
        result = subprocess.run(
            ['ps', 'aux'], capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.splitlines():
            if 'icpApi.py' in line and 'grep' not in line:
                parts = line.split()
                if len(parts) > 1:
                    try:
                        pid = int(parts[1])
                        os.kill(pid, signal.SIGTERM)
                        log(f"  → 已终止旧进程 PID={pid}")
                        time.sleep(1)
                    except (ProcessLookupError, ValueError):
                        pass
    except Exception:
        pass

# ============== 系统检查 ==============
def check_icp_system() -> bool:
    try:
        r = requests.get(f"{ICP_API}/", timeout=3)
        if r.status_code == 200:
            log("✅ ICP备案查询系统运行中")
            return True
    except requests.ConnectionError:
        pass
    log("⚠️ ICP系统未运行，尝试启动...")
    return start_icp_system()

def start_icp_system() -> bool:
    if not os.path.exists(ICP_ENTRY):
        log(f"❌ 找不到入口文件: {ICP_ENTRY}")
        return False

    # 如果端口被占用，先清理
    if is_port_in_use(ICP_PORT):
        log(f"  → 端口 {ICP_PORT} 已被占用，尝试清理...")
        kill_existing_icp()
        time.sleep(2)

    # 启动
    try:
        subprocess.Popen(
            [sys.executable, "icpApi.py"],
            cwd=ICP_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
    except Exception as e:
        log(f"❌ 启动失败: {e}")
        return False

    # 等待就绪
    for i in range(15):
        time.sleep(1)
        try:
            r = requests.get(f"{ICP_API}/", timeout=3)
            if r.status_code == 200:
                log(f"✅ ICP系统启动成功 ({i+1}秒)")
                return True
        except requests.ConnectionError:
            continue

    log("❌ ICP系统启动超时 (15秒)")
    return False

# ============== 查询 ==============
def query_with_retry(url: str) -> Dict:
    retries = rate_retries = 0
    while retries < MAX_RETRIES and rate_retries < MAX_RATE_LIMIT_RETRIES:
        try:
            r = requests.get(url, timeout=QUERY_TIMEOUT)
            d = r.json()
            if d.get('code') == 429:
                rate_retries += 1
                wait = RATE_LIMIT_WAIT * rate_retries
                log(f"⚠️ 限流，等待{wait}秒...")
                time.sleep(wait)
                continue
            if d.get('code') not in (200, 0):
                retries += 1
                time.sleep(RETRY_INTERVAL)
                continue
            return d
        except Exception:
            retries += 1
            time.sleep(RETRY_INTERVAL)
    return {"code": 500, "params": {"total": 0, "list": []}}

def query_all_types(keyword: str) -> Dict[str, List]:
    types = {'web': '网站', 'app': 'APP', 'mapp': '小程序', 'kapp': '快应用'}
    results = {t: [] for t in types}

    for t, name in types.items():
        url = f"{ICP_API}/query/{t}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
        log(f"▶ 查询{name}: {keyword}")
        d = query_with_retry(url)
        results[t] = d.get('params', {}).get('list', [])
        log(f"  → {name}: {len(results[t])}条")

    return results

# ============== 验证工具 ==============
def is_valid_domain(s: str) -> bool:
    return bool(re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', s))

def normalize_beian(s: str) -> str:
    return re.sub(r'号-\d+$', '号', s) if s else ""

# ============== 搜索引擎 ==============
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
]

def get_headers():
    import random
    return {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
    }

def search_domains(keyword: str) -> Tuple[str, str]:
    import random

    def is_blocked(text):
        blocked = ['安全验证', 'captcha', '验证', 'security', 'block', '访问受限', '请稍后', 'too many requests']
        return any(x in text.lower() for x in blocked)

    def is_valid(text):
        return any(x in text for x in ['搜索结果', 'results', '找到', '约', '条', '百度快照'])

    def extract_domains(text):
        pattern = r'https?://([a-zA-Z0-9][-a-zA-Z0-9]*\.(?:com|cn|net|org|gov\.cn|edu\.cn)(?:/[^\s"\'<>)]+)?)'
        return re.findall(pattern, text, re.IGNORECASE)

    search_engines = [
        ('Bing', 'https://www.bing.com/search?q={q}&gl=cn&hl=zh-cn'),
        ('百度', 'https://www.baidu.com/s?wd={q}&rn=20'),
        ('360', 'https://www.so.com/s?q={q}&src=srp_home'),
        ('搜狗', 'https://www.sogou.com/web?query={q}'),
        ('神马', 'https://m.sm.cn/s?q={q}'),
        ('头条', 'https://so.toutiao.com/search?keyword={q}'),
        ('有道', 'https://www.youdao.com/search?q={q}'),
    ]

    for engine_name, url_template in search_engines:
        try:
            search_url = url_template.format(q=urllib.parse.quote(keyword))
            log(f"  → 尝试{engine_name}搜索...")
            time.sleep(random.uniform(1, 3))
            r = requests.get(search_url, headers=get_headers(), timeout=20)

            if r.status_code != 200:
                continue
            text = r.text

            if is_blocked(text):
                log(f"  → {engine_name}触发安全验证")
                continue

            if not is_valid(text):
                continue

            domains = extract_domains(text)
            for d in domains:
                if keyword.replace(' ', '') in d or len(d) > 6:
                    log(f"  → {engine_name}发现域名: {d}")
                    return d, ""

        except Exception:
            continue

    log("  → 所有搜索引擎均失败")
    return "", ""

# ============== 模糊查询 ==============
def fuzzy_query(keyword: str) -> Dict:
    log(f"▶ 模糊查询: {keyword}")
    all_items = []
    confirmed = {'domains': set(), 'beians': set(), 'names': set()}

    # 第1步：多引擎搜索
    log("  → 第1步：多引擎搜索...")
    domain, name = search_domains(keyword)
    if domain:
        confirmed['domains'].add(domain)
    if name:
        confirmed['names'].add(name)
    time.sleep(2)

    # 第2步：搜索结果反查ICP
    if domain or name:
        log("  → 第2步：搜索结果反查...")
        search_kw = name if name else domain
        r = query_all_types(search_kw)
        for items in r.values():
            all_items.extend(items)
        for item in r.get('web', []):
            if item.get('domain'):
                confirmed['domains'].add(item['domain'])
            if item.get('serviceLicence'):
                confirmed['beians'].add(item['serviceLicence'])
            if item.get('unitName'):
                confirmed['names'].add(item['unitName'])
        time.sleep(3)

    # 第3步：域名反查
    for d in list(confirmed['domains'])[:5]:
        log(f"  → 第3步：域名反查 {d}")
        r = query_all_types(d)
        for items in r.values():
            all_items.extend(items)
        for item in r.get('web', []):
            if item.get('serviceLicence'):
                confirmed['beians'].add(item['serviceLicence'])
            if item.get('unitName'):
                confirmed['names'].add(item['unitName'])
        time.sleep(3)

    # 第4步：备案号反查
    for b in list(confirmed['beians'])[:3]:
        log(f"  → 第4步：备案号反查 {b}")
        r = query_all_types(normalize_beian(b))
        for items in r.values():
            if items:
                all_items.extend(items)
        time.sleep(3)

    # 第5步：名称复核
    for n in list(confirmed['names'])[:3]:
        log(f"  → 第5步：名称复核 {n}")
        r = query_all_types(n)
        for items in r.values():
            all_items.extend(items)
        time.sleep(3)

    log(f"  → 模糊查询完成，共{len(all_items)}条记录")
    return {'web': all_items, 'app': [], 'mapp': [], 'kapp': []}

# ============== 去重 ==============
def deduplicate(results: Dict) -> Dict:
    deduped = {t: [] for t in ['web', 'app', 'mapp', 'kapp']}
    for t in ['web', 'app', 'mapp', 'kapp']:
        seen: Set[str] = set()
        for item in results.get(t, []):
            key = item.get('domain', '') or item.get('serviceName', '')
            beian = normalize_beian(item.get('serviceLicence', ''))
            combo = f"{beian}_{key}" if beian else key
            if key and key not in seen and combo not in seen:
                seen.add(key)
                seen.add(combo)
                deduped[t].append(item)
        log(f"  → 去重 {t}: {len(results.get(t, []))} → {len(deduped[t])}条")
    return deduped

# ============== Excel输出 ==============
def output_excel(target: str, results: Dict) -> str:
    try:
        from openpyxl import Workbook
    except ImportError:
        log("❌ openpyxl 未安装，请执行: pip3 install openpyxl")
        return ""

    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    fpath = os.path.join(out_dir, f"{target}单位信息收集.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "备案查询"

    headers = ["序号", "主域", "主办单位", "备案号", "单位性质",
               "小程序", "小程序主办", "小程序备案",
               "APP", "APP主办", "APP备案",
               "快应用", "快应用主办", "快应用备案", "来源"]
    ws.append(headers)

    deduped = deduplicate(results)
    row = 1

    for item in deduped.get('web', []):
        row += 1
        ws.append([row - 1, item.get('domain', ''), item.get('unitName', ''),
                   item.get('serviceLicence', ''), item.get('natureName', ''),
                   '', '', '', '', '', '', '', '', '', 'ICP备案查询系统'])

    for item in deduped.get('mapp', []):
        row += 1
        ws.append([row - 1, '', '', '', '',
                   item.get('serviceName', ''), item.get('unitName', ''), item.get('serviceLicence', ''),
                   '', '', '', '', '', '', 'ICP备案查询系统'])

    for item in deduped.get('app', []):
        row += 1
        ws.append([row - 1, '', '', '', '',
                   '', '', '',
                   item.get('serviceName', ''), item.get('unitName', ''), item.get('serviceLicence', ''),
                   '', '', '', 'ICP备案查询系统'])

    for item in deduped.get('kapp', []):
        row += 1
        ws.append([row - 1, '', '', '', '',
                   '', '', '', '', '', '',
                   item.get('serviceName', ''), item.get('unitName', ''), item.get('serviceLicence', ''),
                   'ICP备案查询系统'])

    wb.save(fpath)
    log(f"✅ Excel: {fpath}")
    return fpath

# ============== 域名导出 ==============
def export_domains(target: str, results: Dict) -> List[str]:
    domains = [item['domain'] for item in results.get('web', [])
               if item.get('domain') and is_valid_domain(item['domain'])]

    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    fpath = os.path.join(out_dir, "domains.txt")

    with open(fpath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(domains))

    log(f"📤 主域列表: {fpath} ({len(domains)}个)")
    return domains

# ============== 主函数 ==============
def main(keyword: str) -> int:
    """返回 0=成功, 1=失败"""
    print(f"\n{'=' * 60}")
    print(f"📋 ICP备案查询 - {keyword}")
    print(f"{'=' * 60}")

    if not check_icp_system():
        print(f"\n{'=' * 60}")
        print("❌ ICP系统启动失败，请检查:")
        print(f"   1. cd {ICP_DIR} && python3 icpApi.py")
        print(f"   2. 检查日志: {os.path.join(SKILL_DIR, 'logs', 'icp_server.log')}")
        print(f"{'=' * 60}")
        return 1

    results = query_all_types(keyword)
    total = sum(len(v) for v in results.values())

    if total == 0:
        log("⚠️ 精确查询无结果，启动模糊查询")
        results = fuzzy_query(keyword)

    excel_file = output_excel(keyword, results)
    domains = export_domains(keyword, results)

    print(f"\n{'=' * 60}")
    if excel_file:
        print(f"✅ 完成!")
        print(f"   Excel:  {excel_file}")
        print(f"   主域:   {len(domains)}个")
    else:
        print(f"⚠️ 查询完成但 Excel 输出失败")
        print(f"   主域: {len(domains)}个")
    print(f"{'=' * 60}\n")
    return 0

if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            keyword = sys.argv[1]
        else:
            keyword = input("请输入目标名称: ").strip()
            if not keyword:
                print("未输入目标，退出")
                sys.exit(1)
        sys.exit(main(keyword))
    except KeyboardInterrupt:
        print("\n用户中断")
        sys.exit(130)
