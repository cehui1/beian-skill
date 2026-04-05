#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill ICP备案查询 v4.1 (集成智能扩展版)
支持: 网站/APP/小程序/快应用 四种类型
模糊查询 + 智能简称扩展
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
import threading
from typing import Dict, List, Set, Tuple, Optional, Callable
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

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


class AliasExpander:
    """智能简称扩展器"""
    
    def __init__(self, keyword: str, log_func: Callable = None):
        self.original = keyword.strip()
        self.keyword = self.original
        self.log = log_func or (lambda x: None)
        self.expanded_names: Set[str] = set()
        self.expanded_names.add(self.keyword)
    
    def _log(self, msg: str):
        self.log(f"  [Expander] {msg}")
    
    def _add(self, name: str) -> bool:
        if name and name not in self.expanded_names and len(name) >= 6:
            self.expanded_names.add(name)
            return True
        return False
    
    def is_exam_office_style(self) -> bool:
        s = self.keyword
        patterns = [
            r'^(.{2,6}|[^考试院]+)考试院$',
            r'^(.{2,6}|[^招生考试院]+)招生考试院$',
            r'^(.{2,6}|[^教育考试院]+)教育考试院$',
        ]
        return any(re.match(p, s) for p in patterns)
    
    def extract_exam_office_parts(self) -> tuple:
        s = self.keyword
        location_patterns = [
            '北京', '上海', '天津', '重庆', '深圳', '广州', '成都', '杭州', '武汉', '西安', '南京',
            '哈尔滨', '长春', '沈阳', '大连', '青岛', '宁波', '厦门', '石家庄', '长沙', '郑州',
            '昆明', '兰州', '合肥', '南昌', '济南', '海口', '贵阳', '南宁', '拉萨', '银川', '西宁', '乌鲁木齐', '呼和浩特',
            '河北', '山西', '辽宁', '吉林', '黑龙江', '江苏', '浙江', '安徽', '福建', '江西', '山东', '河南', '湖北', '湖南',
            '广东', '海南', '四川', '贵州', '云南', '陕西', '甘肃', '青海', '台湾',
        ]
        location = None
        remaining = s
        for loc in sorted(location_patterns, key=len, reverse=True):
            if s.startswith(loc):
                location = loc
                remaining = s[len(loc):]
                break
        suffix = None
        suffixes = ['教育招生考试院', '教育考试院', '招生考试院', '自学考试办公室', '考试院']
        for sf in suffixes:
            if sf in remaining:
                suffix = sf
                remaining = remaining.replace(suffix, '')
                break
        return location, remaining, suffix
    
    def expand_exam_office(self) -> List[str]:
        location, body, suffix = self.extract_exam_office_parts()
        results = []
        locs = []
        if location:
            locs.append(location)
            if not location.endswith(('省', '市')):
                locs.append(location + '市')
                if location not in ['北京', '上海', '天津', '重庆']:
                    locs.append(location + '省')
        else:
            locs = ['']
        suf_options = ['教育招生考试院', '教育考试院', '招生考试院', '自学考试办公室', '考试院']
        for loc in locs:
            for suf in suf_options:
                if suf == suffix:
                    continue
                name = f"{loc}{body}{suf}"
                if self._add(name):
                    results.append(name)
        return results
    
    def is_university_style(self) -> bool:
        return bool(re.search(r'(大学|学院)$', self.keyword))
    
    def is_company_style(self) -> bool:
        company_suffixes = ['公司', '企业', '集团', '有限', '股份']
        return any(suf in self.keyword for suf in company_suffixes)
    
    def try_web_search(self) -> List[str]:
        self._log("搜索引擎验证...")
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        }
        try:
            url = f"https://www.baidu.com/s?wd={urllib.parse.quote(self.keyword)} 官网"
            r = requests.get(url, headers=headers, timeout=10)
            text = r.text
            clean_patterns = [
                r'>([^<]{6,30}(?:教育招生考试院|教育考试院|招生考试院))<',
                r'>([^<]{6,30}有限公司)<',
                r'>([^<]{6,30}股份有限公司)<',
                r'>([^<]{6,30}大学)<',
                r'>([^<]{6,30}学院)<',
                r'"(.{6,30}(?:教育招生考试院|教育考试院|招生考试院))"',
                r'"((?:北京|上海|天津|重庆|深圳|广州)?[^"，,。\s]{4,20}(?:考试院|大学))"',
            ]
            for pattern in clean_patterns:
                matches = re.findall(pattern, text)
                for match in matches[:3]:
                    match = match.strip()
                    if len(match) >= 6 and match != self.keyword and '(' not in match:
                        if self._add(match):
                            self._log(f"找到: {match}")
                            return [match]
        except Exception as e:
            self._log(f"搜索失败: {e}")
        return []
    
    def expand(self) -> List[str]:
        self._log(f"扩展: {self.keyword}")
        if self.is_exam_office_style():
            self._log("类型: 考试院")
            results = self.expand_exam_office()
            if results:
                return list(self.expanded_names)
            results.extend(self.try_web_search())
            return list(self.expanded_names)
        elif self.is_university_style():
            self._log("类型: 大学/学院 (无需扩展)")
            return list(self.expanded_names)
        elif self.is_company_style():
            self._log("类型: 公司 (无需扩展)")
            return list(self.expanded_names)
        else:
            self._log("类型: 通用简称")
            results = self.try_web_search()
            return list(self.expanded_names)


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


def query_single_type(keyword: str, type_name: str, type_id: str) -> List[Dict]:
    url = f"{ICP_API}/query/{type_id}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
    d = query_with_retry(url)
    return d.get('params', {}).get('list', [])


def query_all_types(keyword: str) -> Dict[str, List]:
    types = {'web': ('网站', 0), 'app': ('APP', 1), 'mapp': ('小程序', 2), 'kapp': ('快应用', 3)}
    results = {t: [] for t in types}

    for t, (name, _) in types.items():
        log(f"▶ 查询{name}: {keyword}")
        results[t] = query_single_type(keyword, name, t)
        log(f"  → {name}: {len(results[t])}条")

    return results


def is_valid_domain(s: str) -> bool:
    if not s or len(s) < 4:
        return False
    pattern = r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$'
    return bool(re.match(pattern, s))


def normalize_beian(s: str) -> str:
    return re.sub(r'号-\d+$', '号', s) if s else ""


USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/604.1',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
]

SEARCH_ENGINES = [
    {'name': 'Google', 'url': 'https://www.google.com/search?q={q}&hl=zh-CN', 'weight': 0.9, 'enabled': False},
    {'name': 'Bing', 'url': 'https://www.bing.com/search?q={q}&gl=cn&hl=zh-cn', 'weight': 0.8, 'enabled': True},
    {'name': 'Baidu', 'url': 'https://www.baidu.com/s?wd={q}&rn=20', 'weight': 0.5, 'enabled': True},
    {'name': '360', 'url': 'https://www.so.com/s?q={q}&src=srp_home', 'weight': 0.4, 'enabled': True},
    {'name': 'Sogou', 'url': 'https://www.sogou.com/web?query={q}', 'weight': 0.4, 'enabled': True},
    {'name': 'Shenma', 'url': 'https://m.sm.cn/s?q={q}', 'weight': 0.3, 'enabled': True},
    {'name': 'Toutiao', 'url': 'https://so.toutiao.com/search?keyword={q}', 'weight': 0.3, 'enabled': True},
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
        '访问受限', '请稍后', 'too many requests', '访问异常', '系统繁忙', '验证码', '人机验证',
    ]
    for keyword in blocked_keywords:
        if keyword.lower() in text.lower():
            return True, keyword
    return False, ""


def is_valid_search_result(text: str) -> bool:
    valid_indicators = ['搜索结果', 'results', '找到', '约', '条', '百度快照', 'search results', 'About']
    return any(x in text for x in valid_indicators)


def extract_domains(text: str, keyword: str = "") -> List[Tuple[str, float]]:
    pattern = r'https?://([a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z0-9][-a-zA-Z0-9]*(?:\.[a-zA-Z]{2,})?)(?:/[^\s"\'<>)]+)?'
    matches = re.findall(pattern, text, re.IGNORECASE)
    domains_with_score = []
    seen = set()
    for domain in matches:
        if domain in seen or not is_valid_domain(domain):
            continue
        seen.add(domain)
        score = 0.5 if keyword.lower() in domain.lower() else 0.3
        if domain.startswith('www.'):
            score += 0.1
        domains_with_score.append((domain, score))
    domains_with_score.sort(key=lambda x: x[1], reverse=True)
    return domains_with_score


def search_domains_parallel(keyword: str) -> List[Tuple[str, float]]:
    all_domains = []
    all_domains_lock = threading.Lock()
    engine_stats = {}

    def search_single_engine(engine):
        if not engine['enabled']:
            return []
        engine_name = engine['name']
        try:
            search_url = engine['url'].format(q=urllib.parse.quote(keyword))
            time.sleep(random.uniform(1, 2))
            r = requests.get(search_url, headers=get_headers(), timeout=SEARCH_TIMEOUT)
            if r.status_code != 200:
                engine_stats[engine_name] = False
                return []
            text = r.text
            blocked, _ = is_blocked(text)
            if blocked:
                engine_stats[engine_name] = False
                return []
            if not is_valid_search_result(text):
                engine_stats[engine_name] = False
                return []
            results = extract_domains(text, keyword)
            engine_stats[engine_name] = True
            return results
        except:
            engine_stats[engine_name] = False
            return []

    with ThreadPoolExecutor(max_workers=MAX_SEARCH_WORKERS) as executor:
        futures = {executor.submit(search_single_engine, e): e for e in SEARCH_ENGINES}
        try:
            for future in as_completed(futures, timeout=SEARCH_TIMEOUT + 10):
                results = future.result()
                with all_domains_lock:
                    for domain, score in results:
                        all_domains.append((domain, score))
        except:
            pass

    deduped = {}
    for domain, score in all_domains:
        if domain not in deduped or deduped[domain] < score:
            deduped[domain] = score
    result = [(d, s) for d, s in deduped.items()]
    result.sort(key=lambda x: x[1], reverse=True)
    return result


def smart_fuzzy_query(keyword: str) -> Dict:
    log(f"▶ 模糊查询(智能扩展版): {keyword}")
    all_items = []
    confirmed = {'domains': set(), 'beians': set(), 'names': set()}
    
    log("  → 智能扩展简称...")
    expander = AliasExpander(keyword, log)
    expanded_names = expander.expand()
    log(f"  → 扩展为: {expanded_names[:5]}...")
    
    if len(expanded_names) == 1 and expanded_names[0] == keyword:
        log("  → 无需扩展，直接查询")
        results = query_all_types(keyword)
        return results
    
    log("  → 逐个扩展名称查询...")
    for name in expanded_names[:8]:
        log(f"  → 查询: {name}")
        try:
            types = {'web': 0, 'app': 1, 'mapp': 2, 'kapp': 3}
            for t, _ in types.items():
                items = query_single_type(name, t, t)
                if items:
                    log(f"    → {t}: {len(items)}条")
                    all_items.extend(items)
                    for item in items:
                        if item.get('domain'):
                            confirmed['domains'].add(item['domain'])
                        if item.get('serviceLicence'):
                            confirmed['beians'].add(item['serviceLicence'])
                        if item.get('unitName'):
                            confirmed['names'].add(item['unitName'])
        except Exception as e:
            log(f"    → 失败: {e}")
    
    if not all_items:
        log("  → 扩展查询无结果，尝试搜索引擎...")
        domains_with_scores = search_domains_parallel(keyword)
        if domains_with_scores:
            domains = [d for d, _ in domains_with_scores[:5]]
            log(f"  → 搜索引擎找到域名: {domains}")
            for domain in domains:
                items = query_single_type(domain, 'web', 'web')
                all_items.extend(items)
    
    deduped = deduplicate_items(all_items)
    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    for item in deduped:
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
    
    total = sum(len(v) for v in result.values())
    log(f"  → 查询完成, 共{total}条")
    return result


def deduplicate_items(items: List[Dict]) -> List[Dict]:
    seen = set()
    result = []
    for item in items:
        domain = item.get('domain', '')
        service_licence = normalize_beian(item.get('serviceLicence', ''))
        service_name = item.get('serviceName', '')
        unit_name = item.get('unitName', '')
        key = f"{domain}|{service_licence}|{service_name}|{unit_name}"
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    return result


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
    print(f"📋 ICP备案查询(智能扩展版) - {keyword}")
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
        log("⚠️ 精确查询无结果，启动智能模糊查询")
        results = smart_fuzzy_query(keyword)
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
