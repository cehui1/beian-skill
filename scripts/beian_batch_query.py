#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill 批量ICP备案查询 v6.0

功能：
- 从文件读取批量目标
- 阶梯式请求间隔：10s→15s→20s→25s→30s
- 查询结果合并输出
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
ICP_PORT = 16181
ICP_API = f"http://localhost:{ICP_PORT}"
ICP_DIR = os.path.join(SKILL_DIR, "ICP_query")
ICP_ENTRY = os.path.join(ICP_DIR, "icpApi.py")
OUTPUT_DIR = os.path.join(SKILL_DIR, "output")


def load_config() -> Dict[str, Any]:
    """加载配置文件"""
    import yaml
    config_path = os.path.join(ICP_DIR, "config.yml")
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except:
        return get_default_config()


def get_default_config() -> Dict[str, Any]:
    return {
        'name_expansion': {
            'suffixes': {
                'exam': ['教育招生考试院', '教育考试院', '招生考试院', '自学考试办公室', '考试院'],
                'univ': ['大学', '学院'],
                'company': ['有限公司', '股份有限公司', '集团有限公司']
            },
            'locations': {
                'municipalities': ['北京', '上海', '天津', '重庆'],
                'major_cities': ['深圳', '广州', '成都', '杭州', '武汉', '西安', '南京'],
                'provinces': ['河北', '山西', '辽宁', '吉林', '黑龙江', '江苏', '浙江', '安徽', '福建', '江西', '山东', '河南', '湖北', '湖南', '广东', '海南', '四川', '贵州', '云南', '陕西', '甘肃', '青海']
            },
            'request_interval': 1.5,
            'max_retries': 3,
            'verify_all_candidates': True,
            'batch_mode': {
                'enable': True,
                'intervals': [10, 15, 20, 25, 30],
                'max_interval': 30
            }
        }
    }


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
                        time.sleep(1)
                    except:
                        pass
    except:
        pass


def check_icp_system() -> bool:
    try:
        r = requests.get(f"{ICP_API}/", timeout=3)
        if r.status_code == 200:
            return True
    except:
        pass
    return start_icp_system()


def start_icp_system() -> bool:
    if not os.path.exists(ICP_ENTRY):
        return False

    if is_port_in_use(ICP_PORT):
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


def query_type(keyword: str, type_id: str) -> List[Dict]:
    url = f"{ICP_API}/query/{type_id}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
    try:
        r = requests.get(url, timeout=30)
        data = r.json()
        return data.get('params', {}).get('list', [])
    except:
        return []


def get_batch_interval(query_count: int, config: Dict) -> float:
    """获取当前查询的间隔时间（阶梯递增）"""
    batch_config = config.get('name_expansion', {}).get('batch_mode', {})
    
    if not batch_config.get('enable', True):
        return config.get('name_expansion', {}).get('request_interval', 1.5)
    
    intervals = batch_config.get('intervals', [10, 15, 20, 25, 30])
    max_interval = batch_config.get('max_interval', 30)
    
    if query_count <= 0:
        return intervals[0]
    
    index = min(query_count - 1, len(intervals) - 1)
    return intervals[index]


class NameExpander:
    """名称扩展器"""
    
    def __init__(self, keyword: str, config: Dict):
        self.keyword = keyword.strip()
        self.config = config
        self.candidates: Set[str] = set()
        self.candidates.add(self.keyword)
    
    def _add(self, name: str) -> bool:
        if name and name not in self.candidates and len(name) >= 6 and name != self.keyword:
            self.candidates.add(name)
            return True
        return False
    
    def _get_locations(self) -> List[str]:
        locs = []
        loc_config = self.config.get('name_expansion', {}).get('locations', {})
        for key in ['municipalities', 'major_cities', 'provinces']:
            locs.extend(loc_config.get(key, []))
        return sorted(locs, key=len, reverse=True)
    
    def _get_suffixes(self, category: str) -> List[str]:
        return self.config.get('name_expansion', {}).get('suffixes', {}).get(category, [])
    
    def _get_prefix_variants(self, loc: str) -> List[str]:
        if loc in ['北京', '上海', '天津', '重庆']:
            return [loc, loc + '市']
        elif len(loc) == 2:
            return [loc, loc + '市', loc + '省']
        return [loc]
    
    def expand(self) -> List[str]:
        s = self.keyword
        suffixes_exam = self._get_suffixes('exam')
        suffixes_univ = self._get_suffixes('univ')
        suffixes_company = self._get_suffixes('company')
        
        has_exam = any(ex in s for ex in suffixes_exam)
        has_univ = any(un in s for un in suffixes_univ)
        has_company = any(co in s for co in suffixes_company)
        
        if has_company or has_univ:
            return list(self.candidates)
        
        if has_exam:
            return self._expand_exam(s, suffixes_exam)
        
        if len(s) >= 2 and len(s) <= 8:
            return self._expand_short(s, suffixes_exam, suffixes_univ, suffixes_company)
        
        return list(self.candidates)
    
    def _expand_exam(self, s: str, suffixes: List[str]) -> List[str]:
        locations = self._get_locations()
        found_loc = None
        for loc in locations:
            if s.startswith(loc):
                found_loc = loc
                break
        
        found_suffix = None
        for suf in suffixes:
            if suf in s:
                found_suffix = suf
                break
        
        results = []
        
        if found_loc and found_suffix:
            prefixes = self._get_prefix_variants(found_loc)
            for prefix in prefixes:
                for suf in suffixes:
                    if suf != found_suffix:
                        name = f"{prefix}{suf}"
                        if self._add(name):
                            results.append(name)
        elif found_suffix:
            remaining = s
            for suf in suffixes:
                remaining = remaining.replace(suf, '')
            for loc in locations[:20]:
                prefixes = self._get_prefix_variants(loc)
                for prefix in prefixes:
                    for suf in suffixes:
                        name = f"{prefix}{suf}"
                        if self._add(name):
                            results.append(name)
        elif found_loc:
            for suf in suffixes:
                name = f"{found_loc}{suf}"
                if self._add(name):
                    results.append(name)
        
        return results
    
    def _expand_short(self, s: str, suffixes_exam, suffixes_univ, suffixes_company) -> List[str]:
        results = []
        locations = self._get_locations()[:15]
        
        for loc in locations:
            prefixes = self._get_prefix_variants(loc)
            for prefix in prefixes:
                for suf in suffixes_exam:
                    name = f"{prefix}{suf}"
                    if self._add(name):
                        results.append(name)
        
        for loc in ['北京', '上海', '天津', '重庆', '深圳', '广州']:
            prefixes = self._get_prefix_variants(loc)
            for prefix in prefixes:
                for suf in suffixes_univ:
                    name = f"{prefix}{suf}"
                    if self._add(name):
                        results.append(name)
        
        for suf in suffixes_company:
            name = f"{s}{suf}"
            if self._add(name):
                results.append(name)
        
        return results


def query_single_target(keyword: str, config: Dict) -> Dict[str, List]:
    """查询单个目标"""
    types = [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]
    results = {t: [] for t, _ in types}
    
    for type_id, type_name in types:
        items = query_type(keyword, type_id)
        results[type_id] = items
    
    return results


def fuzzy_query(keyword: str, config: Dict) -> Dict[str, List]:
    """模糊查询"""
    log(f"  模糊查询: {keyword}")
    
    expander = NameExpander(keyword, config)
    candidates = expander.expand()
    
    all_items = []
    found_names = set()
    
    for candidate in candidates[:15]:
        if candidate in found_names:
            continue
        
        found = False
        for type_id, type_name in [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]:
            items = query_type(candidate, type_id)
            if items:
                for item in items:
                    item['_source_name'] = candidate
                all_items.extend(items)
                found_names.add(candidate)
                found = True
        
        if found:
            time.sleep(0.5)
    
    return _process_items(all_items)


def _process_items(items: List[Dict]) -> Dict[str, List]:
    seen = set()
    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    
    for item in items:
        key = f"{item.get('domain', '')}|{item.get('serviceLicence', '')}|{item.get('serviceName', '')}"
        if key and key not in seen:
            seen.add(key)
            if item.get('domain'):
                result['web'].append(item)
            elif item.get('serviceType'):
                st = item.get('serviceType', 0)
                if st == 6: result['app'].append(item)
                elif st == 7: result['mapp'].append(item)
                elif st == 8: result['kapp'].append(item)
            elif item.get('serviceName'):
                result['mapp'].append(item)
    
    return result


def read_targets_from_file(filepath: str) -> List[str]:
    """从文件读取目标列表"""
    targets = []
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                targets.append(line)
    return targets


def batch_query(targets: List[str], config: Dict) -> Dict[str, Dict[str, List]]:
    """批量查询"""
    print(f"\n{'=' * 60}")
    print(f"📋 批量ICP备案查询 - {len(targets)}个目标")
    print(f"{'=' * 60}")
    
    query_count = 0
    all_results = {}
    
    for target in targets:
        query_count += 1
        interval = get_batch_interval(query_count, config)
        
        print(f"\n[{query_count}/{len(targets)}] 处理: {target}")
        print(f"  ⏱️  等待 {interval} 秒...")
        time.sleep(interval)
        
        log(f"▶ 查询目标: {target}")
        
        exact_results = query_single_target(target, config)
        exact_total = sum(len(v) for v in exact_results.values())
        
        if exact_total > 0:
            log(f"  ✅ 精确查询: {exact_total}条")
            all_results[target] = exact_results
        else:
            log(f"  ⚠️ 精确查询无结果，启动模糊查询")
            fuzzy_results = fuzzy_query(target, config)
            fuzzy_total = sum(len(v) for v in fuzzy_results.values())
            log(f"  ✅ 模糊查询: {fuzzy_total}条")
            all_results[target] = fuzzy_results
        
        total = sum(len(v) for v in all_results[target].values())
        log(f"  → {target}: 共{total}条")
    
    return all_results


def export_batch_results(all_results: Dict[str, Dict], output_dir: str) -> None:
    """导出批量结果"""
    os.makedirs(output_dir, exist_ok=True)
    
    try:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "批量备案查询"
        
        headers = ["序号", "查询目标", "类型", "主域/名称", "主办单位", "备案号", "单位性质"]
        ws.append(headers)
        
        row = 0
        for target, results in all_results.items():
            for item in results.get('web', []):
                row += 1
                ws.append([
                    row, target, "网站",
                    item.get('domain', ''),
                    item.get('unitName', ''),
                    item.get('serviceLicence', ''),
                    item.get('natureName', '')
                ])
            
            for item in results.get('app', []):
                row += 1
                ws.append([
                    row, target, "APP",
                    item.get('serviceName', ''),
                    item.get('unitName', ''),
                    item.get('serviceLicence', ''),
                    ''
                ])
            
            for item in results.get('mapp', []):
                row += 1
                ws.append([
                    row, target, "小程序",
                    item.get('serviceName', ''),
                    item.get('unitName', ''),
                    item.get('serviceLicence', ''),
                    ''
                ])
            
            for item in results.get('kapp', []):
                row += 1
                ws.append([
                    row, target, "快应用",
                    item.get('serviceName', ''),
                    item.get('unitName', ''),
                    item.get('serviceLicence', ''),
                    ''
                ])
        
        excel_path = os.path.join(output_dir, "批量备案查询结果.xlsx")
        wb.save(excel_path)
        print(f"\n✅ Excel已保存: {excel_path}")
    except ImportError:
        print("\n⚠️ openpyxl未安装，无法导出Excel")
    
    domains_path = os.path.join(output_dir, "all_domains.txt")
    with open(domains_path, 'w', encoding='utf-8') as f:
        for target, results in all_results.items():
            for item in results.get('web', []):
                domain = item.get('domain', '')
                if domain and re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', domain):
                    f.write(f"{domain}\n")
    
    print(f"📤 域名列表已保存: {domains_path}")


def main(targets: List[str]) -> None:
    config = load_config()
    
    if not check_icp_system():
        print("\n❌ ICP系统启动失败")
        return
    
    print(f"\n{'=' * 60}")
    print("📋 批量ICP备案查询")
    print(f"{'=' * 60}")
    print(f"目标数量: {len(targets)}")
    print(f"查询间隔: 阶梯递增 (10s → 15s → 20s → 25s → 30s)")
    print(f"{'=' * 60}")
    
    all_results = batch_query(targets, config)
    
    output_dir = os.path.join(OUTPUT_DIR, "batch_query")
    export_batch_results(all_results, output_dir)
    
    print(f"\n{'=' * 60}")
    print("✅ 批量查询完成")
    print(f"{'=' * 60}\n")


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            if os.path.isfile(sys.argv[1]):
                targets = read_targets_from_file(sys.argv[1])
                print(f"从文件读取: {sys.argv[1]}")
                print(f"目标数量: {len(targets)}")
            else:
                targets = sys.argv[1:]
        else:
            print("请提供目标列表:")
            print("  python3 beian_batch_query.py targets.txt")
            print("  python3 beian_batch_query.py \"目标1\" \"目标2\" ...")
            sys.exit(1)
        
        main(targets)
    except KeyboardInterrupt:
        print("\n\n⚠️ 用户中断")
        sys.exit(130)
