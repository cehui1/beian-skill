#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill ICP备案查询 v4.0 (优化版)
支持: 网站/APP/小程序/快应用 四种类型
优化: 模糊查询稳定性、多引擎并行、智能重试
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
import random
import asyncio
from typing import Dict, List, Set, Tuple, Optional, Callable
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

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
SEARCH_TIMEOUT = 25
MAX_SEARCH_WORKERS = 3
DOMAIN_SCORE_THRESHOLD = 0.3


class FuzzyQueryOptimizer:
    def __init__(self, keyword: str, log_func: Callable):
        self.keyword = keyword
        self.log = log_func
        self.all_items = []
        self.confirmed = {'domains': set(), 'beians': set(), 'names': set()}
        self.engine_stats = {}
        self.lock = threading.Lock()


def log(msg: str, target: str = "") -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    if target:
        log_dir = os.path.join(OUTPUT_DIR, target, "beian")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "query.log"), 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] {msg}\n")
    print(f"[{ts}] {msg}")


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0


def kill_existing_icp() -> None:
    try:
        result = subprocess.run(['ps', 'aux'], capture_output=True, text=True, timeout=5)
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

    if is_port_in_use(ICP_PORT):
        log(f"  → 端口 {ICP_PORT} 已被占用，尝试清理...")
        kill_existing_icp()
        time.sleep(2)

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


def is_valid_domain(s: str) -> bool:
    if not s or len(s) < 4:
        return False
    pattern = r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$'
    return bool(re.match(pattern, s))


def normalize_beian(s: str) -> str:
    return re.sub(r'号-\d+$', '号', s) if s else ""


def extract_company_name(s: str) -> Optional[str]:
    patterns = [
        r'([^\s公司企业集团有限合伙工作室科技发展网络信息技术]+公司)',
        r'([^\s]+有限公司)',
        r'([^\s]+科技有限公司)',
        r'([^\s]+网络科技有限公司)',
        r'([^\s]+信息技术有限公司)',
    ]
    for pattern in patterns:
        match = re.search(pattern, s)
        if match:
            return match.group(1)
    return None


USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/604.1',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Edge/120.0.0.0',
]

SEARCH_ENGINES = [
    {
        'name': 'Google',
        'url': 'https://www.google.com/search?q={q}&hl=zh-CN',
        'weight': 0.9,
        'enabled': True,
    },
    {
        'name': 'Bing',
        'url': 'https://www.bing.com/search?q={q}&gl=cn&hl=zh-cn',
        'weight': 0.8,
        'enabled': True,
    },
    {
        'name': 'Baidu',
        'url': 'https://www.baidu.com/s?wd={q}&rn=20',
        'weight': 0.5,
        'enabled': True,
    },
    {
        'name': '360',
        'url': 'https://www.so.com/s?q={q}&src=srp_home',
        'weight': 0.4,
        'enabled': True,
    },
    {
        'name': 'Sogou',
        'url': 'https://www.sogou.com/web?query={q}',
        'weight': 0.4,
        'enabled': True,
    },
    {
        'name': 'Shenma',
        'url': 'https://m.sm.cn/s?q={q}',
        'weight': 0.3,
        'enabled': True,
    },
    {
        'name': 'Toutiao',
        'url': 'https://so.toutiao.com/search?keyword={q}',
        'weight': 0.3,
        'enabled': True,
    },
]


def get_headers():
    return {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'DNT': '1',
    }


def is_blocked(text: str) -> Tuple[bool, str]:
    blocked_keywords = [
        '安全验证', 'captcha', '验证', 'security', 'block',
        '访问受限', '请稍后', 'too many requests',
        '访问异常', '系统繁忙', '验证码', '人机验证',
        'unusual traffic', 'requires verification'
    ]
    for keyword in blocked_keywords:
        if keyword.lower() in text.lower():
            return True, keyword
    return False, ""


def is_valid_search_result(text: str) -> bool:
    valid_indicators = [
        '搜索结果', 'results', '找到', '约', '条', '百度快照',
        'search results', 'About', 'results for'
    ]
    return any(x in text for x in valid_indicators)


def extract_domains(text: str, keyword: str = "") -> List[Tuple[str, float]]:
    pattern = r'https?://([a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z0-9][-a-zA-Z0-9]*(?:\.[a-zA-Z]{2,})?)(?:/[^\s"\'<>)]+)?'
    matches = re.findall(pattern, text, re.IGNORECASE)

    domains_with_score = []
    seen = set()

    for domain in matches:
        if domain in seen:
            continue
        if not is_valid_domain(domain):
            continue
        seen.add(domain)

        score = calculate_domain_score(domain, keyword)
        if score >= DOMAIN_SCORE_THRESHOLD:
            domains_with_score.append((domain, score))

    domains_with_score.sort(key=lambda x: x[1], reverse=True)
    return domains_with_score


def calculate_domain_score(domain: str, keyword: str) -> float:
    score = 0.0
    domain_lower = domain.lower()
    keyword_lower = keyword.lower().replace(' ', '')

    if keyword_lower in domain_lower:
        score += 0.5

    if domain_lower.startswith('www.'):
        score += 0.1

    common_suffixes = ['.com', '.cn', '.net', '.org', '.com.cn']
    for suffix in common_suffixes:
        if domain_lower.endswith(suffix):
            score += 0.1
            break

    suspicious_patterns = ['baidu', 'alibaba', 'tencent', 'jd', 'taobao']
    for pattern in suspicious_patterns:
        if pattern in domain_lower and keyword_lower not in pattern:
            score -= 0.3

    if len(domain) > 15:
        score += 0.1

    return max(0.0, min(1.0, score))


def search_single_engine(engine: Dict, keyword: str, optimizer: FuzzyQueryOptimizer) -> List[Tuple[str, float]]:
    import time

    if not engine['enabled']:
        return []

    engine_name = engine['name']
    url_template = engine['url']

    try:
        search_url = url_template.format(q=urllib.parse.quote(keyword))
        delay = random.uniform(1, 3)
        optimizer.log(f"  → [{engine_name}] 搜索中...")
        time.sleep(delay)

        r = requests.get(search_url, headers=get_headers(), timeout=SEARCH_TIMEOUT)

        if r.status_code != 200:
            with optimizer.lock:
                optimizer.engine_stats[engine_name] = {'success': False, 'status': r.status_code}
            return []

        text = r.text

        blocked, reason = is_blocked(text)
        if blocked:
            with optimizer.lock:
                optimizer.engine_stats[engine_name] = {'success': False, 'reason': f'blocked:{reason}'}
            optimizer.log(f"  → [{engine_name}] 被拦截 ({reason})")
            return []

        if not is_valid_search_result(text):
            with optimizer.lock:
                optimizer.engine_stats[engine_name] = {'success': False, 'reason': 'invalid_result'}
            return []

        domains_with_score = extract_domains(text, keyword)

        with optimizer.lock:
            optimizer.engine_stats[engine_name] = {
                'success': True,
                'domains_found': len(domains_with_score),
                'top_score': domains_with_score[0][1] if domains_with_score else 0
            }

        if domains_with_score:
            optimizer.log(f"  → [{engine_name}] 发现 {len(domains_with_score)} 个域名, 最高分: {domains_with_score[0][1]:.2f}")

        return domains_with_score

    except requests.Timeout:
        with optimizer.lock:
            optimizer.engine_stats[engine_name] = {'success': False, 'reason': 'timeout'}
        optimizer.log(f"  → [{engine_name}] 超时")
        return []
    except Exception as e:
        with optimizer.lock:
            optimizer.engine_stats[engine_name] = {'success': False, 'reason': str(e)}
        optimizer.log(f"  → [{engine_name}] 失败: {e}")
        return []


def search_domains_parallel(keyword: str, optimizer: FuzzyQueryOptimizer) -> List[Tuple[str, float]]:
    all_domains = []
    all_domains_lock = threading.Lock()

    def search_wrapper(engine):
        results = search_single_engine(engine, keyword, optimizer)
        return results

    enabled_engines = [e for e in SEARCH_ENGINES if e['enabled']]

    with ThreadPoolExecutor(max_workers=MAX_SEARCH_WORKERS) as executor:
        futures = {executor.submit(search_wrapper, engine): engine for engine in enabled_engines}

        for future in as_completed(futures, timeout=SEARCH_TIMEOUT + 10):
            try:
                results = future.result()
                with all_domains_lock:
                    for domain, score in results:
                        all_domains.append((domain, score))
            except Exception as e:
                pass

    deduped = {}
    for domain, score in all_domains:
        if domain not in deduped or deduped[domain] < score:
            deduped[domain] = score

    result = [(d, s) for d, s in deduped.items()]
    result.sort(key=lambda x: x[1], reverse=True)

    return result


def search_with_fallback(keyword: str, optimizer: FuzzyQueryOptimizer) -> Tuple[List[str], List[str]]:
    domains_found = []
    names_found = []

    domains_with_scores = search_domains_parallel(keyword, optimizer)

    successful_engines = [e for e, stats in optimizer.engine_stats.items()
                          if stats.get('success', False)]

    if domains_with_scores:
        domains_found = [d for d, s in domains_with_scores[:10]]
        optimizer.log(f"  → 多引擎搜索完成, 成功引擎: {len(successful_engines)}, 域名数: {len(domains_found)}")
    else:
        optimizer.log(f"  → 多引擎搜索全部失败, 成功引擎: {len(successful_engines)}")

        for engine in SEARCH_ENGINES:
            if not engine['enabled']:
                continue
            if engine['name'] in successful_engines:
                continue

            results = search_single_engine(engine, keyword, optimizer)
            if results:
                domains_found = [d for d, s in results[:5]]
                break

    return domains_found, names_found


def query_icp_with_beian(keyword: str, optimizer: FuzzyQueryOptimizer) -> List[Dict]:
    optimizer.log(f"  → 通过备案关键词直接查询: {keyword}")

    url = f"{ICP_API}/query/web?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
    try:
        d = query_with_retry(url)
        items = d.get('params', {}).get('list', [])
        if items:
            optimizer.log(f"  → 关键词查询返回 {len(items)} 条")
            return items
    except Exception as e:
        optimizer.log(f"  → 关键词查询失败: {e}")

    return []


def verify_domain_ownership(domain: str, keyword: str, optimizer: FuzzyQueryOptimizer) -> Optional[Dict]:
    url = f"{ICP_API}/query/web?search={urllib.parse.quote(domain)}&pageNum=1&pageSize=10"
    try:
        d = query_with_retry(url)
        items = d.get('params', {}).get('list', [])
        for item in items:
            unit_name = item.get('unitName', '')
            if unit_name and keyword in unit_name:
                return item
            if item.get('domain') == domain:
                return item
        return items[0] if items else None
    except:
        return None


def smart_fuzzy_query(keyword: str) -> Dict:
    log(f"▶ 模糊查询(优化版): {keyword}")

    optimizer = FuzzyQueryOptimizer(keyword, log)

    domains_pool = set()
    beians_pool = set()
    names_pool = set()

    log("  → 第1步：多引擎并行搜索...")
    search_domains, search_names = search_with_fallback(keyword, optimizer)

    for d in search_domains[:10]:
        domains_pool.add(d)

    for n in search_names:
        names_pool.add(n)

    time.sleep(2)

    log("  → 第2步：ICP关键词直接查询...")
    icp_results = query_icp_with_beian(keyword, optimizer)
    optimizer.all_items.extend(icp_results)

    for item in icp_results:
        if item.get('domain'):
            domains_pool.add(item['domain'])
        if item.get('serviceLicence'):
            beians_pool.add(item['serviceLicence'])
        if item.get('unitName'):
            names_pool.add(item['unitName'])

    time.sleep(2)

    log("  → 第3步：域名反查(验证所有权)...")
    verified_domains = []
    for domain in list(domains_pool)[:8]:
        log(f"  → 域名反查: {domain}")
        item = verify_domain_ownership(domain, keyword, optimizer)
        if item:
            optimizer.all_items.append(item)
            if item.get('serviceLicence'):
                beians_pool.add(item['serviceLicence'])
            if item.get('unitName'):
                names_pool.add(item['unitName'])
            verified_domains.append(domain)
        time.sleep(2)

    log("  → 第4步：备案号反查...")
    for beian in list(beians_pool)[:5]:
        log(f"  → 备案号反查: {beian}")
        url = f"{ICP_API}/query/web?search={urllib.parse.quote(normalize_beian(beian))}&pageNum=1&pageSize=100"
        try:
            d = query_with_retry(url)
            items = d.get('params', {}).get('list', [])
            optimizer.all_items.extend(items)
            for item in items:
                if item.get('domain'):
                    verified_domains.append(item['domain'])
                if item.get('unitName'):
                    names_pool.add(item['unitName'])
        except:
            pass
        time.sleep(2)

    log("  → 第5步：名称复核(扩展查询)...")
    for name in list(names_pool)[:5]:
        if len(name) < 4:
            continue
        log(f"  → 名称复核: {name}")
        for t, tname in [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]:
            url = f"{ICP_API}/query/{t}?search={urllib.parse.quote(name)}&pageNum=1&pageSize=100"
            try:
                d = query_with_retry(url)
                items = d.get('params', {}).get('list', [])
                if items:
                    log(f"    → {tname}: {len(items)}条")
                    optimizer.all_items.extend(items)
            except:
                pass
        time.sleep(2)

    deduped_items = deduplicate_items(optimizer.all_items)

    log(f"  → 模糊查询完成, 总记录: {len(optimizer.all_items)}, 去重后: {len(deduped_items)}")

    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    for item in deduped_items:
        if 'domain' in item or 'serviceName' not in item:
            result['web'].append(item)
        elif 'serviceType' in item:
            st = item.get('serviceType', 0)
            if st == 6:
                result['app'].append(item)
            elif st == 7:
                result['mapp'].append(item)
            elif st == 8:
                result['kapp'].append(item)
            else:
                result['web'].append(item)
        else:
            result['web'].append(item)

    return result


def deduplicate_items(items: List[Dict]) -> List[Dict]:
    seen = set()
    result = []

    for item in items:
        domain = item.get('domain', '')
        service_licence = normalize_beian(item.get('serviceLicence', ''))
        service_name = item.get('serviceName', '')
        unit_name = item.get('unitName', '')

        key_parts = [domain, service_licence, service_name, unit_name]
        key = '|'.join(str(p) for p in key_parts)

        if key and key not in seen:
            seen.add(key)
            result.append(item)

    return result


def fuzzy_query(keyword: str) -> Dict:
    return smart_fuzzy_query(keyword)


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


def main(keyword: str) -> int:
    print(f"\n{'=' * 60}")
    print(f"📋 ICP备案查询(优化版) - {keyword}")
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
        log("⚠️ 精确查询无结果，启动模糊查询(优化版)")
        results = fuzzy_query(keyword)
    else:
        log(f"✅ 精确查询命中 {total} 条")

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
