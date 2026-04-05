#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill ICP备案查询 v6.1 (整合org-naming-conventions)

整合组织命名规则到模糊扩展，提高扩展准确性

四段式结构：[行政区划] + [字号] + [行业特点] + [组织形式]
"""

import os
import sys
import time
import re
import subprocess
import socket
import signal
import requests
import urllib.parse
from typing import Dict, List, Set, Any
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)
from rules.naming import expand_by_rules
ICP_PORT = 16181
ICP_API = f"http://localhost:{ICP_PORT}"
ICP_DIR = os.path.join(SKILL_DIR, "ICP_query")
ICP_ENTRY = os.path.join(ICP_DIR, "icpApi.py")
OUTPUT_DIR = os.path.join(SKILL_DIR, "output")

# =============================================================================
# 配置与工具
# =============================================================================

def load_config() -> Dict[str, Any]:
    import yaml
    config_path = os.path.join(ICP_DIR, "config.yml")
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except:
        return {'name_expansion': {'request_interval': 1.5, 'max_retries': 3}}

def log(msg: str, target: str = "") -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    if target:
        log_dir = os.path.join(OUTPUT_DIR, target, "beian")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "query.log"), 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] {msg}\n")
    print(f"[{ts}] {msg}")

def check_icp_system() -> bool:
    try:
        r = requests.get(f"{ICP_API}/", timeout=3)
        return r.status_code == 200
    except:
        return start_icp_system()

def start_icp_system() -> bool:
    if not os.path.exists(ICP_ENTRY):
        return False
    try:
        subprocess.Popen(
            [sys.executable, "icpApi.py"],
            cwd=ICP_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
    except:
        return False
    for i in range(15):
        time.sleep(1)
        try:
            r = requests.get(f"{ICP_API}/", timeout=3)
            if r.status_code == 200:
                return True
        except:
            continue
    return False

# =============================================================================
# 查询
# =============================================================================

def query_type(keyword: str, type_id: str) -> List[Dict]:
    url = f"{ICP_API}/query/{type_id}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
    try:
        r = requests.get(url, timeout=30)
        data = r.json()
        if data.get('code') == 200:
            return data.get('params', {}).get('list', [])
    except:
        pass
    return []

def query_all(keyword: str, config: Dict) -> Dict[str, List]:
    types = [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]
    results = {t: [] for t, _ in types}
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    
    for type_id, type_name in types:
        items = query_type(keyword, type_id)
        results[type_id] = items
        log(f"▶ {type_name}: {keyword} → {len(items)}条")
        time.sleep(interval)
    
    return results

def fuzzy_query(keyword: str, config: Dict) -> Dict:
    log(f"▶ 模糊查询: {keyword}")
    
    candidates = expand_by_rules(keyword)
    log(f"  → 扩展: {candidates[:5]}...")
    
    all_items = []
    found = set()
    success = 0
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    
    for cand in candidates[:15]:
        if cand in found:
            continue
        
        hit = False
        for type_id, type_name in [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]:
            items = query_type(cand, type_id)
            if items:
                log(f"  → {cand}/{type_name}: {len(items)}条")
                for item in items:
                    item['_from'] = cand
                all_items.extend(items)
                found.add(cand)
                hit = True
        
        time.sleep(interval)
        if hit:
            success += 1
    
    # 去重
    seen = set()
    deduped = []
    for item in all_items:
        key = f"{item.get('domain', '')}|{item.get('serviceLicence', '')}|{item.get('serviceName', '')}"
        if key and key not in seen:
            seen.add(key)
            deduped.append(item)
    
    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    for item in deduped:
        if item.get('domain'):
            result['web'].append(item)
        elif item.get('serviceType') == 6:
            result['app'].append(item)
        elif item.get('serviceType') == 7:
            result['mapp'].append(item)
        elif item.get('serviceType') == 8:
            result['kapp'].append(item)
    
    total = sum(len(v) for v in result.values())
    log(f"  → 共{total}条")
    return result

# =============================================================================
# 输出
# =============================================================================

def to_excel(target: str, results: Dict) -> str:
    try:
        from openpyxl import Workbook
    except:
        return ""
    
    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    fpath = os.path.join(out_dir, f"{target}单位信息收集.xlsx")
    
    wb = Workbook()
    ws = wb.active
    ws.title = "备案查询"
    ws.append(["序号", "主域", "主办单位", "备案号", "单位性质", "小程序", "APP", "快应用", "来源"])
    
    row = 0
    for item in results.get('web', []):
        row += 1
        ws.append([row, item.get('domain', ''), item.get('unitName', ''),
                   item.get('serviceLicence', ''), item.get('natureName', ''), '', '', '', 'ICP查询'])
    
    for item in results.get('app', []):
        row += 1
        ws.append([row, '', item.get('unitName', ''), item.get('serviceLicence', ''), '',
                   '', item.get('serviceName', ''), '', 'ICP查询'])
    
    for item in results.get('mapp', []):
        row += 1
        ws.append([row, '', item.get('unitName', ''), item.get('serviceLicence', ''), '',
                   item.get('serviceName', ''), '', '', 'ICP查询'])
    
    wb.save(fpath)
    return fpath

def export_domains(target: str, results: Dict) -> List[str]:
    domains = []
    for item in results.get('web', []):
        d = item.get('domain', '')
        if d and re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', d):
            domains.append(d)
    
    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "domains.txt"), 'w', encoding='utf-8') as f:
        f.write('\n'.join(domains))
    
    return domains

# =============================================================================
# 搜索引擎辅助
# =============================================================================

# =============================================================================
# 搜索引擎配置
# =============================================================================

SEARCH_ENGINES = {
    "搜狗": {
        "url": "https://www.sogou.com/web?query={}&count=10",
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
    },
    "百度": {
        "url": "https://www.baidu.com/s?wd={}&rn=10",
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    },
    "Bing": {
        "url": "https://cn.bing.com/search?q={}&count=10",
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
    },
    "360": {
        "url": "https://www.so.com/s?q={}&count=10",
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    },
    "神马": {
        "url": "https://m.sm.cn/s?q={}&from=searchall",
        "ua": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    },
    "微信搜": {
        "url": "https://weixin.sogou.com/weixin?type=2&query={}",
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
    },
    "Google": {
        "url": "https://www.google.com/search?q={}&hl=zh-CN",
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    },
    "头条搜索": {
        "url": "https://so.toutiao.com/search?keyword={}",
        "ua": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    },
}

SEARCH_BLOCKED = ['安全验证', '验证码', 'captcha', '请完成下方验证', '验证异常']


# =============================================================================
# 搜索引擎辅助
# =============================================================================

def search_multi_engines(keyword: str) -> Dict[str, Any]:
    """
    多引擎搜索，返回候选名称、域名、备案号

    Returns:
        {
            'names': [...],      # 候选单位名称
            'domains': [...],     # 找到的域名
            'beian_nos': [...],  # 找到的备案号
        }
    """
    result = {
        'names': set(),
        'domains': set(),
        'beian_nos': set(),
    }

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log("⚠️ 未安装playwright，执行: pip install playwright")
        return result

    search_queries = [
        f"{keyword} ICP备案",
        f"{keyword} 主办单位",
        f"{keyword} 官网",
        f"{keyword} 网站备案",
        f"{keyword} 域名",
    ]

    for engine_name, engine_config in SEARCH_ENGINES.items():
        for query in search_queries[:2]:
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    page = browser.new_page(user_agent=engine_config['ua'])
                    url = engine_config['url'].format(urllib.parse.quote(query))
                    page.goto(url, timeout=20000)
                    page.wait_for_load_state('networkidle', timeout=15000)
                    text = page.inner_text('body')
                    html = page.content()
                    browser.close()

                if not text or len(text) < 100:
                    continue

                if any(blocked in text for blocked in SEARCH_BLOCKED):
                    log(f"  ⚠️ [{engine_name}] 被拦截")
                    continue

                log(f"  ✅ [{engine_name}] {len(text)}字符")

                # 提取主办单位名称
                name_patterns = [
                    r'主办单位[:：]([^\n]{2,30})',
                    r'单位名称[:：]([^\n]{2,30})',
                ]
                for pattern in name_patterns:
                    matches = re.findall(pattern, text)
                    for m in matches:
                        m = re.split(r'[\s联系方式地址电话邮编\.]', m)[0].strip()
                        if 4 <= len(m) <= 30 and re.match(r'^[\u4e00-\u9fa5]+$', m):
                            if keyword not in m:
                                result['names'].add(m)

                # 提取域名
                domain_patterns = [
                    r'([a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z0-9][-a-zA-Z0-9]*(?:\.[a-zA-Z0-9][-a-zA-Z0-9]*)+)',
                    r'(?:http[s]?://)?([a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z]+(?:\.[a-zA-Z]{2,})?)',
                ]
                for pattern in domain_patterns:
                    matches = re.findall(pattern, html)
                    for m in matches[:10]:
                        if re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', m):
                            if keyword not in m and '.' in m and len(m) > 4:
                                result['domains'].add(m)

                # 提取备案号
                beian_patterns = [
                    r'((?:[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂粤晋蒙陕吉贵川青藏琼宁][A-Z0-9]{2,20}ICP备\d{5,15}(?:号|-?\d)?))',
                    r'(ICP备\d{5,15}(?:号|-?\d)?)',
                ]
                for pattern in beian_patterns:
                    matches = re.findall(pattern, text)
                    for m in matches[:10]:
                        if len(m) >= 6 and '公安网' not in m:
                            result['beian_nos'].add(m)

            except Exception as e:
                continue

    result['names'] = sorted(result['names'], key=len, reverse=True)[:15]
    result['domains'] = sorted(result['domains'], key=len, reverse=True)[:10]
    result['beian_nos'] = sorted(result['beian_nos'], key=len, reverse=True)[:10]

    return result


def search_official_name(keyword: str) -> List[str]:
    """兼容旧接口"""
    search_result = search_multi_engines(keyword)
    return list(search_result['names'])

# =============================================================================
# 模糊查询 (名称发现流程)
# =============================================================================

def fuzzy_query(keyword: str, config: Dict) -> Dict:
    """
    模糊查询 - 名称发现流程

    流程:
    1. 多引擎搜索 → 搜狗/百度/Bing/360/神马/Google等
       - 搜索用户输入的单位名称
       - 访问官网找到备案号、主域
       - 提取主办单位名称
    2. ICP本地查询 → 用找到的名称/域名/备案号查询
    3. 规则库扩展 → 如果都没结果
    4. 名称复核 → 最终确认
    """
    log(f"▶ 模糊查询: {keyword}")
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)

    # ========== 步骤1: 多引擎搜索 ==========
    log("  [1/4] 多引擎搜索...")
    search_result = search_multi_engines(keyword)

    names = search_result['names']
    domains = search_result['domains']
    beian_nos = search_result['beian_nos']

    log(f"  → 名称: {len(names)}个, 域名: {len(domains)}个, 备案号: {len(beian_nos)}个")

    # ========== 步骤2: ICP本地查询 ==========
    log("  [2/4] ICP本地查询...")

    all_candidates = list(names)
    all_candidates.extend(domains)
    all_candidates.extend(beian_nos)

    if all_candidates:
        log(f"  → 共{len(all_candidates)}个候选待查...")
        results = query_candidates(all_candidates, interval)
        if sum(len(v) for v in results.values()) > 0:
            log(f"  ✅ ICP查询命中 {sum(len(v) for v in results.values())} 条")
            return results

    # ========== 步骤3: 规则库扩展 ==========
    log("  [3/4] 规则库扩展...")
    rule_candidates = expand_by_rules(keyword)
    if rule_candidates:
        log(f"  → 规则扩展: {rule_candidates[:3]}...")
        results = query_candidates(rule_candidates, interval)
        if sum(len(v) for v in results.values()) > 0:
            log(f"  ✅ 规则库查询命中 {sum(len(v) for v in results.values())} 条")
            return results

    # ========== 步骤4: 名称复核 ==========
    log("  [4/4] 名称复核...")
    final_candidates = list(set(names + rule_candidates))
    if final_candidates:
        results = query_candidates(final_candidates, interval)
        return results

    return {'web': [], 'app': [], 'mapp': [], 'kapp': []}


def query_candidates(candidates: List[str], interval: float) -> Dict:
    """查询候选名称列表"""
    all_items = []
    for cand in candidates[:10]:
        for type_id, type_name in [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]:
            items = query_type(cand, type_id)
            if items:
                log(f"  → {cand}/{type_name}: {len(items)}条")
                for item in items:
                    item['_from'] = cand
                all_items.extend(items)
        time.sleep(interval)

    if not all_items:
        return {'web': [], 'app': [], 'mapp': [], 'kapp': []}

    seen = set()
    deduped = []
    for item in all_items:
        key = f"{item.get('domain', '')}|{item.get('serviceLicence', '')}|{item.get('serviceName', '')}"
        if key and key not in seen:
            seen.add(key)
            deduped.append(item)

    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    for item in deduped:
        if item.get('domain'):
            result['web'].append(item)
        elif item.get('serviceType') == 6:
            result['app'].append(item)
        elif item.get('serviceType') == 7:
            result['mapp'].append(item)
        elif item.get('serviceType') == 8:
            result['kapp'].append(item)

    return result

# =============================================================================
# 主入口
# =============================================================================

def show_help():
    print(f"""
用法:
  python3 scripts/beian_query.py <关键词>
  python3 scripts/beian_query.py --help | -h

示例:
  python3 scripts/beian_query.py "北京XX科技有限公司"
  python3 scripts/beian_query.py "example.com"
  python3 scripts/beian_query.py "XX考试院"

支持:
  - 企业全称/简称/域名/备案号
  - 自动模糊扩展
  - 四类备案查询
""")

def main(keyword: str) -> int:
    if keyword in ('-h', '--help'):
        show_help()
        return 0
    
    print(f"\n{'='*50}\n📋 ICP备案查询 - {keyword}\n{'='*50}")
    
    config = load_config()
    
    if not check_icp_system():
        print("\n❌ ICP服务启动失败")
        return 1
    
    results = query_all(keyword, config)
    total = sum(len(v) for v in results.values())
    
    if total == 0:
        log("⚠️ 精确无果，启动模糊查询")
        results = fuzzy_query(keyword, config)
        fuzzy_total = sum(len(v) for v in results.values())
        if fuzzy_total > 0:
            log(f"✅ 模糊查询找到 {fuzzy_total} 条")
    else:
        log(f"✅ 精确查询 {total} 条")
    
    excel = to_excel(keyword, results)
    domains = export_domains(keyword, results)
    
    print(f"\n{'='*50}")
    print(f"✅ 完成! Excel: {excel}" if excel else "⚠️ Excel失败")
    print(f"   域名: {len(domains)}个")
    print(f"{'='*50}\n")
    return 0

if __name__ == "__main__":
    if len(sys.argv) == 1 or sys.argv[1] in ('-h', '--help'):
        show_help()
        sys.exit(0)
    try:
        kw = sys.argv[1]
        sys.exit(main(kw))
    except KeyboardInterrupt:
        sys.exit(130)
