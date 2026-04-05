#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill ICP备案查询 v6.0 (全面优化版)

功能说明:
    对目标进行ICP备案查询，支持网站/APP/小程序/快应用四种类型。
    当精确查询无结果时，自动启动模糊查询，通过名称扩展+ICP验证的方式查找备案信息。

工作原理:
    1. 精确查询：直接调用工信部API，支持四类备案
    2. 模糊查询：当精确查询无结果时，
       a) 名称扩展：根据规则将片段扩展为可能的完整名称
       b) ICP验证：逐个验证扩展后的名称
       c) 合并去重：合并所有验证结果并去重

核心模块:
    - ConfigNameExpander: 名称扩展器，从config.yml读取扩展规则
    - query_type_with_retry: 带重试的ICP查询
    - fuzzy_query: 模糊查询核心流程

使用示例:
    python3 scripts/beian_query_final.py "天津市教育招生考试院"
    python3 scripts/beian_query_final.py "天津考试院"  # 片段会自动扩展

配置文件:
    ICP_query/config.yml - 所有配置项都在此文件中

作者: Claw
版本: 6.0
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
from typing import Dict, List, Set, Optional, Any
from datetime import datetime

# =============================================================================
# 常量定义
# =============================================================================

# 脚本所在目录
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Skill根目录
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
# ICP服务端口
ICP_PORT = 16181
# ICP服务API地址
ICP_API = f"http://localhost:{ICP_PORT}"
# ICP服务入口文件
ICP_DIR = os.path.join(SKILL_DIR, "ICP_query")
ICP_ENTRY = os.path.join(ICP_DIR, "icpApi.py")
# 输出目录
OUTPUT_DIR = os.path.join(SKILL_DIR, "output")


# =============================================================================
# 配置加载
# =============================================================================

def load_config() -> Dict[str, Any]:
    """
    加载配置文件config.yml
    
    Returns:
        配置字典，如果加载失败返回默认配置
    
    Note:
        配置文件使用YAML格式，包含以下主要配置项：
        - system: 系统配置（端口、超时等）
        - captcha: 验证码配置
        - proxy: 代理配置
        - name_expansion: 名称扩展配置（可自定义规则）
    """
    import yaml
    config_path = os.path.join(ICP_DIR, "config.yml")
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"配置文件加载失败: {e}，使用默认配置")
        return get_default_config()


def get_default_config() -> Dict[str, Any]:
    """
    获取默认配置（当配置文件加载失败时使用）
    
    Returns:
        包含基本扩展规则的默认配置字典
    """
    return {
        'name_expansion': {
            'suffixes': {
                # 考试院类后缀，按完整度排序
                'exam': [
                    '教育招生考试院',  # 最完整形式
                    '教育考试院',      # 简化形式
                    '招生考试院',      # 简化形式
                    '自学考试办公室',  # 特殊形式
                    '考试院'          # 最简形式
                ],
                # 大学类后缀
                'univ': ['大学', '学院'],
                # 公司类后缀
                'company': ['有限公司', '股份有限公司', '集团有限公司']
            },
            'locations': {
                # 直辖市（无省/市后缀）
                'municipalities': ['北京', '上海', '天津', '重庆'],
                # 主要城市
                'major_cities': ['深圳', '广州', '成都', '杭州', '武汉', '西安', '南京'],
                # 省份
                'provinces': [
                    '河北', '山西', '辽宁', '吉林', '黑龙江', '江苏', '浙江', 
                    '安徽', '福建', '江西', '山东', '河南', '湖北', '湖南', 
                    '广东', '海南', '四川', '贵州', '云南', '陕西', '甘肃', '青海'
                ]
            },
            'request_interval': 1.5,      # 请求间隔(秒)
            'max_retries': 3,             # 最大重试次数
            'verify_all_candidates': True, # 是否验证所有候选
            'batch_mode': {
                'enable': True,
                'intervals': [10, 15, 20, 25, 30],  # 批量查询间隔阶梯
                'max_interval': 30
            }
        }
    }


# =============================================================================
# 名称扩展器
# =============================================================================

class ConfigNameExpander:
    """
    基于配置文件的名称扩展器
    
    功能:
        将用户输入的片段名称扩展为可能的完整备案名称
        
    工作原理:
        1. 识别输入类型（考试院/大学/公司/通用）
        2. 提取地名前缀（如"天津"）
        3. 提取主体名称（如"教育招生"）
        4. 提取后缀（如"考试院"）
        5. 根据配置的地名和后缀组合生成候选
        
    为什么需要扩展:
        工信部ICP备案API只支持精确查询，
        用户输入可能是简称或片段（如"天津考试院"），
        需要扩展为完整名称（如"天津市教育招生考试院"）再查询
        
    示例:
        输入: "天津考试院"
        识别: 包含地名"天津"，包含后缀"考试院"
        扩展: ["天津市教育招生考试院", "天津教育招生考试院", 
              "北京教育招生考试院", ...]
    """
    
    def __init__(self, keyword: str, config: Dict[str, Any]):
        """
        初始化扩展器
        
        Args:
            keyword: 用户输入的查询关键词
            config: 配置字典
        """
        self.keyword = keyword.strip()
        self.config = config
        self.candidates: Set[str] = set()
        self.candidates.add(self.keyword)  # 原词条也作为候选
    
    def _add(self, name: str) -> bool:
        """
        添加候选名称到结果集
        
        Args:
            name: 候选名称
            
        Returns:
            是否成功添加（避免重复和无效名称）
            
        过滤条件:
            - 名称不能为空
            - 名称不能与已有重复
            - 名称长度>=6（避免无意义短名）
            - 名称不能与原输入相同
        """
        if name and name not in self.candidates and len(name) >= 6 and name != self.keyword:
            self.candidates.add(name)
            return True
        return False
    
    def _get_locations(self) -> List[str]:
        """
        从配置获取所有地名
        
        Returns:
            按长度降序排列的地名列表（便于最长匹配优先）
        """
        locs = []
        loc_config = self.config.get('name_expansion', {}).get('locations', {})
        for key in ['municipalities', 'major_cities', 'provinces']:
            locs.extend(loc_config.get(key, []))
        return sorted(locs, key=len, reverse=True)
    
    def _get_suffixes(self, category: str) -> List[str]:
        """
        从配置获取指定类别的后缀
        
        Args:
            category: 后缀类别（exam/univ/company）
            
        Returns:
            该类别的后缀列表
        """
        return self.config.get('name_expansion', {}).get('suffixes', {}).get(category, [])
    
    def _get_prefix_variants(self, loc: str) -> List[str]:
        """
        获取地名前缀的变体形式
        
        Args:
            loc: 地名（如"天津"、"河北"）
            
        Returns:
            地名前缀变体列表
            
        示例:
            "天津" -> ["天津", "天津市"]
            "河北" -> ["河北", "河北省", "河北市"]
        """
        if loc in ['北京', '上海', '天津', '重庆']:
            return [loc, loc + '市']
        elif len(loc) == 2:
            return [loc, loc + '市', loc + '省']
        return [loc]
    
    def expand(self) -> List[str]:
        """
        执行名称扩展
        
        Returns:
            扩展后的候选名称列表
            
        扩展逻辑:
            1. 如果包含公司/大学后缀，认为是完整名称，不扩展
            2. 如果包含考试院后缀，调用考试院扩展
            3. 如果长度2-8字符（可能是简称），尝试多种扩展
            4. 其他情况不扩展
        """
        s = self.keyword
        
        suffixes_exam = self._get_suffixes('exam')
        suffixes_univ = self._get_suffixes('univ')
        suffixes_company = self._get_suffixes('company')
        
        # 检查是否包含各类后缀
        has_exam = any(ex in s for ex in suffixes_exam)
        has_univ = any(un in s for un in suffixes_univ)
        has_company = any(co in s for co in suffixes_company)
        
        # 公司/大学通常是完整名称，不扩展
        if has_company or has_univ:
            return list(self.candidates)
        
        # 考试院类，调用专门扩展方法
        if has_exam:
            return self._expand_exam_office(s, suffixes_exam)
        
        # 短名称（可能是简称），尝试多种扩展
        if len(s) >= 2 and len(s) <= 8:
            return self._expand_short_name(s, suffixes_exam, suffixes_univ, suffixes_company)
        
        return list(self.candidates)
    
    def _expand_exam_office(self, s: str, suffixes: List[str]) -> List[str]:
        """
        扩展考试院类名称
        
        Args:
            s: 输入字符串
            suffixes: 考试院后缀列表
            
        Returns:
            扩展后的候选列表
            
        扩展场景:
            1. "天津考试院": 有地名+有后缀 -> 换后缀
            2. "教育招生考试院": 无地名+有后缀 -> 加地名+换后缀
            3. "天津教育": 有地名+无后缀 -> 加各种后缀
        """
        locations = self._get_locations()
        
        # 查找地名
        found_loc = None
        for loc in locations:
            if s.startswith(loc):
                found_loc = loc
                break
        
        # 查找后缀
        found_suffix = None
        for suf in suffixes:
            if suf in s:
                found_suffix = suf
                break
        
        results = []
        
        # 场景1: 有地名+有后缀 -> 换后缀
        if found_loc and found_suffix:
            prefixes = self._get_prefix_variants(found_loc)
            for prefix in prefixes:
                for suf in suffixes:
                    if suf != found_suffix:  # 跳过相同后缀
                        name = f"{prefix}{suf}"
                        if self._add(name):
                            results.append(name)
        
        # 场景2: 无地名+有后缀 -> 加地名+换后缀
        elif found_suffix:
            remaining = s
            for suf in suffixes:
                remaining = remaining.replace(suf, '')
            
            # 只取前20个地名，避免过多候选
            for loc in locations[:20]:
                prefixes = self._get_prefix_variants(loc)
                for prefix in prefixes:
                    for suf in suffixes:
                        name = f"{prefix}{suf}"
                        if self._add(name):
                            results.append(name)
        
        # 场景3: 有地名+无后缀 -> 加后缀
        elif found_loc:
            for suf in suffixes:
                name = f"{found_loc}{suf}"
                if self._add(name):
                    results.append(name)
        
        return results
    
    def _expand_short_name(self, s: str, suffixes_exam, suffixes_univ, suffixes_company) -> List[str]:
        """
        扩展短名称（可能是简称）
        
        Args:
            s: 输入字符串
            suffixes_exam: 考试院后缀列表
            suffixes_univ: 大学后缀列表
            suffixes_company: 公司后缀列表
            
        Returns:
            扩展后的候选列表
            
        扩展策略:
            1. 尝试各种地名+考试院后缀组合
            2. 尝试直辖市+大学后缀组合
            3. 尝试+公司后缀组合
        """
        results = []
        locations = self._get_locations()[:15]  # 限制数量
        
        # 1. 考试院类
        for loc in locations:
            prefixes = self._get_prefix_variants(loc)
            for prefix in prefixes:
                for suf in suffixes_exam:
                    name = f"{prefix}{suf}"
                    if self._add(name):
                        results.append(name)
        
        # 2. 大学类（只尝试主要城市）
        for loc in ['北京', '上海', '天津', '重庆', '深圳', '广州']:
            prefixes = self._get_prefix_variants(loc)
            for prefix in prefixes:
                for suf in suffixes_univ:
                    name = f"{prefix}{suf}"
                    if self._add(name):
                        results.append(name)
        
        # 3. 公司类
        for suf in suffixes_company:
            name = f"{s}{suf}"
            if self._add(name):
                results.append(name)
        
        return results


# =============================================================================
# 日志输出
# =============================================================================

def log(msg: str, target: str = "") -> None:
    """
    输出日志到控制台和文件
    
    Args:
        msg: 日志消息
        target: 查询目标名称（用于创建日志目录）
        
    日志格式:
        [HH:MM:SS] 消息内容
        
    日志位置:
        output/{target}/beian/query.log
    """
    ts = datetime.now().strftime("%H:%M:%S")
    if target:
        log_dir = os.path.join(OUTPUT_DIR, target, "beian")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "query.log"), 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] {msg}\n")
    print(f"[{ts}] {msg}")


# =============================================================================
# ICP服务管理
# =============================================================================

def is_port_in_use(port: int) -> bool:
    """
    检查端口是否被占用
    
    Args:
        port: 端口号
        
    Returns:
        True表示端口已被占用
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0


def kill_existing_icp() -> None:
    """
    终止已存在的ICP服务进程
    
    处理逻辑:
        1. 获取所有进程列表
        2. 查找icpApi.py进程
        3. 发送SIGTERM信号终止
    """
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
    """
    检查ICP服务是否运行
    
    Returns:
        True表示服务正在运行或已成功启动
    """
    try:
        r = requests.get(f"{ICP_API}/", timeout=3)
        if r.status_code == 200:
            return True
    except:
        pass
    return start_icp_system()


def start_icp_system() -> bool:
    """
    启动ICP服务
    
    处理逻辑:
        1. 检查入口文件是否存在
        2. 如果端口被占用，先终止旧进程
        3. 启动新进程
        4. 等待服务就绪（最多15秒）
        
    Returns:
        True表示启动成功
    """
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

    # 等待服务就绪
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
# ICP查询
# =============================================================================

def query_type_with_retry(keyword: str, type_id: str, config: Dict) -> List[Dict]:
    """
    带重试的ICP备案查询
    
    功能:
        查询指定类型的备案信息，失败自动重试
        
    Args:
        keyword: 查询关键词
        type_id: 查询类型 (web/app/mapp/kapp)
        config: 配置字典
        
    Returns:
        备案信息列表
        
    重试策略:
        1. 最多重试max_retries次
        2. 被创宇盾拦截时，递增等待时间
        3. 限流(429)时，递增等待时间
        4. 连接失败时，等待后重试
        
    错误码处理:
        - 200: 成功，返回数据
        - 429: 限流，等待后重试
        - 500: 创宇盾拦截，等待后重试
        - 其他: 根据重试次数决定是否继续
    """
    max_retries = config.get('name_expansion', {}).get('max_retries', 3)
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    
    url = f"{ICP_API}/query/{type_id}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
    
    for attempt in range(max_retries):
        try:
            r = requests.get(url, timeout=30)
            data = r.json()
            
            if data.get('code') == 200:
                return data.get('params', {}).get('list', [])
            
            elif '创宇盾' in data.get('message', ''):
                # 创宇盾拦截，递增等待
                wait_time = interval * (attempt + 2)
                log(f"  ⚠️ 被拦截，等待{wait_time:.1f}秒...")
                time.sleep(wait_time)
                continue
            
            elif data.get('code') == 429:
                # 限流，递增等待
                wait_time = interval * (attempt + 2)
                log(f"  ⚠️ 限流，等待{wait_time:.1f}秒...")
                time.sleep(wait_time)
                continue
            
            else:
                if attempt < max_retries - 1:
                    time.sleep(interval)
                    continue
                return []
                
        except requests.exceptions.ConnectionError:
            if attempt < max_retries - 1:
                log(f"  ⚠️ 连接失败，重试...")
                time.sleep(interval * 2)
                continue
        except Exception:
            if attempt < max_retries - 1:
                time.sleep(interval)
                continue
            return []
    
    return []


def query_all_types(keyword: str, config: Dict) -> Dict[str, List]:
    """
    查询所有类型的备案信息
    
    Args:
        keyword: 查询关键词
        config: 配置字典
        
    Returns:
        包含四类备案信息的字典
        {'web': [...], 'app': [...], 'mapp': [...], 'kapp': [...]}
        
    查询类型:
        - web: 网站备案
        - app: APP备案
        - mapp: 小程序备案
        - kapp: 快应用备案
    """
    types = [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]
    results = {t: [] for t, _ in types}
    
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    
    for type_id, type_name in types:
        items = query_type_with_retry(keyword, type_id, config)
        results[type_id] = items
        log(f"▶ 查询{type_name}: {keyword} → {len(items)}条")
        time.sleep(interval)
    
    return results


# =============================================================================
# 模糊查询
# =============================================================================

def fuzzy_query(keyword: str, config: Dict) -> Dict:
    """
    模糊查询核心流程
    
    功能:
        当精确查询无结果时，通过名称扩展+ICP验证查找备案信息
        
    处理流程:
        1. 名称扩展：将片段扩展为可能的完整名称
        2. 逐个验证：对每个候选进行ICP查询
        3. 合并去重：合并所有结果并去重
        
    Args:
        keyword: 查询关键词（可能是片段）
        config: 配置字典
        
    Returns:
        包含所有类型备案信息的字典
        
    扩展验证逻辑:
        - verify_all_candidates=True: 验证所有候选（默认）
        - verify_all_candidates=False: 找到3个有效名称后继续验证但减少详细输出
    """
    log(f"▶ 模糊查询: {keyword}")
    
    # 1. 名称扩展
    expander = ConfigNameExpander(keyword, config)
    candidates = expander.expand()
    log(f"  → 生成{len(candidates)}个候选")
    
    verify_all = config.get('name_expansion', {}).get('verify_all_candidates', True)
    interval = config.get('name_expansion', {}).get('request_interval', 1.5)
    
    all_items = []
    found_names = set()
    success_count = 0
    
    # 2. 逐个验证（最多20个候选）
    for candidate in candidates[:20]:
        if candidate in found_names:
            continue
        
        log(f"  → 验证: {candidate}")
        found = False
        
        # 查询所有类型
        for type_id, type_name in [('web', '网站'), ('app', 'APP'), ('mapp', '小程序'), ('kapp', '快应用')]:
            items = query_type_with_retry(candidate, type_id, config)
            if items:
                log(f"    → {type_name}: {len(items)}条")
                for item in items:
                    item['_source_name'] = candidate
                all_items.extend(items)
                found_names.add(candidate)
                found = True
        
        time.sleep(interval)
        
        if found:
            success_count += 1
    
    log(f"  → 验证完成，共找到{success_count}个有效名称")
    
    # 3. 去重分类
    deduped = deduplicate(all_items)
    
    result = {'web': [], 'app': [], 'mapp': [], 'kapp': []}
    for item in deduped:
        if item.get('domain'):
            result['web'].append(item)
        elif item.get('serviceType'):
            st = item.get('serviceType', 0)
            if st == 6: result['app'].append(item)
            elif st == 7: result['mapp'].append(item)
            elif st == 8: result['kapp'].append(item)
        elif item.get('serviceName'):
            result['mapp'].append(item)
    
    total = sum(len(v) for v in result.values())
    log(f"  → 共{total}条记录")
    
    return result


def deduplicate(items: List[Dict]) -> List[Dict]:
    """
    备案信息去重
    
    去重依据:
        - domain: 主域名
        - serviceLicence: 备案号
        - serviceName: 应用名称
        
    Args:
        items: 原始备案信息列表
        
    Returns:
        去重后的备案信息列表
    """
    seen = set()
    result = []
    for item in items:
        key = f"{item.get('domain', '')}|{item.get('serviceLicence', '')}|{item.get('serviceName', '')}"
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    return result


# =============================================================================
# 结果输出
# =============================================================================

def output_excel(target: str, results: Dict) -> str:
    """
    将查询结果导出为Excel文件
    
    Excel结构:
        Row 1: 表头
        Row 2+: 数据行，按类型分组（网站/小程序/APP/快应用）
        
    字段映射:
        网站: 主域、主办单位、备案号、单位性质
        小程序: 小程序名称、主办单位、备案号
        APP: APP名称、主办单位、备案号
        快应用: 快应用名称、主办单位、备案号
        
    Args:
        target: 查询目标名称（用于文件名）
        results: 查询结果字典
        
    Returns:
        Excel文件路径，失败返回空字符串
    """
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

    headers = [
        "序号", "主域", "主办单位", "备案号", "单位性质",
        "小程序", "小程序主办", "小程序备案",
        "APP", "APP主办", "APP备案",
        "快应用", "快应用主办", "快应用备案", "来源"
    ]
    ws.append(headers)

    row = 1
    for item in results.get('web', []):
        row += 1
        ws.append([
            row-1, 
            item.get('domain', ''), 
            item.get('unitName', ''),
            item.get('serviceLicence', ''), 
            item.get('natureName', ''),
            '', '', '', '', '', '', '', '', '', '', 
            'ICP备案查询'
        ])

    for item in results.get('mapp', []):
        row += 1
        ws.append([
            row-1, '', '', '', '',
            item.get('serviceName', ''), 
            item.get('unitName', ''), 
            item.get('serviceLicence', ''),
            '', '', '', '', '', '', 
            'ICP备案查询'
        ])

    for item in results.get('app', []):
        row += 1
        ws.append([
            row-1, '', '', '', '',
            '', '', '',
            item.get('serviceName', ''), 
            item.get('unitName', ''), 
            item.get('serviceLicence', ''),
            '', '', '', 
            'ICP备案查询'
        ])

    for item in results.get('kapp', []):
        row += 1
        ws.append([
            row-1, '', '', '', '',
            '', '', '', '', '', '',
            item.get('serviceName', ''), 
            item.get('unitName', ''), 
            item.get('serviceLicence', ''),
            'ICP备案查询'
        ])

    wb.save(fpath)
    return fpath


def export_domains(target: str, results: Dict) -> List[str]:
    """
    导出域名列表到文件
    
    域名来源:
        仅从网站备案中提取
        
    域名格式:
        每行一个域名
        
    Args:
        target: 查询目标名称
        results: 查询结果字典
        
    Returns:
        域名列表
    """
    domains = []
    for item in results.get('web', []):
        domain = item.get('domain', '')
        # 验证域名格式
        if domain and re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', domain):
            domains.append(domain)

    out_dir = os.path.join(OUTPUT_DIR, target)
    os.makedirs(out_dir, exist_ok=True)
    fpath = os.path.join(out_dir, "domains.txt")

    with open(fpath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(domains))

    return domains


# =============================================================================
# 主入口
# =============================================================================

def main(keyword: str) -> int:
    """
    主函数：执行ICP备案查询
    
    处理流程:
        1. 加载配置
        2. 检查/启动ICP服务
        3. 精确查询
        4. 精确无果则模糊查询
        5. 输出结果
        
    Args:
        keyword: 查询关键词
        
    Returns:
        0表示成功，1表示失败
    """
    print(f"\n{'=' * 60}")
    print(f"📋 ICP备案查询 - {keyword}")
    print(f"{'=' * 60}")
    
    config = load_config()

    if not check_icp_system():
        print("\n❌ ICP系统启动失败")
        return 1

    # 精确查询
    results = query_all_types(keyword, config)
    total = sum(len(v) for v in results.values())

    if total == 0:
        log("⚠️ 精确查询无结果，启动模糊查询")
        results = fuzzy_query(keyword, config)
    else:
        log(f"✅ 精确查询命中 {total} 条")

    # 输出结果
    excel_file = output_excel(keyword, results)
    domains = export_domains(keyword, results)

    print(f"\n{'=' * 60}")
    if excel_file:
        print(f"✅ 完成! Excel: {excel_file}")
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
                sys.exit(1)
        sys.exit(main(keyword))
    except KeyboardInterrupt:
        sys.exit(130)
