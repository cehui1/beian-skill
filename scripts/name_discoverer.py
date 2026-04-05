#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能全称发现器 v4
用户输入是全称的一个片段（必定包含在全称中）
任务：找到所有包含这个片段的完整备案名称
"""

import re
import requests
import urllib.parse
from typing import List, Set, Optional, Callable


class FullNameDiscoverer:
    """从片段发现完整名称"""
    
    def __init__(self, keyword: str, log_func: Callable = None):
        self.keyword = keyword.strip()
        self.log = log_func or (lambda x: None)
        self.found_names: Set[str] = set()
        self.found_names.add(self.keyword)
    
    def _log(self, msg: str):
        self.log(f"  [Discoverer] {msg}")
    
    def _add(self, name: str) -> bool:
        """添加发现的名称"""
        if not name or len(name) < 6 or name in self.found_names:
            return False
        if len(name) < len(self.keyword):
            return False
        self.found_names.add(name)
        return True
    
    def is_likely_fragment(self) -> bool:
        """判断是否是可能的片段（而不是完整名称）"""
        s = self.keyword
        
        if len(s) < 4:
            return True
        
        complete_patterns = [
            r'.{6,}(?:有限公司|股份有限公司|集团有限公司)',
            r'.{6,}大学$',
            r'.{6,}学院$',
            r'.{6,}(?:考试院|招生考试院|教育考试院)$',
        ]
        
        for pattern in complete_patterns:
            if re.match(pattern, s):
                return False
        
        return True
    
    def try_icp_query(self) -> List[str]:
        """通过ICP精确查询（如果片段正好是全称的一部分）"""
        self._log("尝试ICP查询...")
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
        }
        
        try:
            url = f"http://localhost:16181/query/web?search={urllib.parse.quote(self.keyword)}&pageNum=1&pageSize=50"
            r = requests.get(url, headers=headers, timeout=15)
            data = r.json()
            items = data.get('params', {}).get('list', [])
            
            results = []
            for item in items:
                unit_name = item.get('unitName', '')
                if unit_name and self._add(unit_name):
                    results.append(unit_name)
                    self._log(f"ICP找到: {unit_name}")
            
            return results
        except Exception as e:
            self._log(f"ICP查询失败: {e}")
            return []
    
    def try_web_search(self) -> List[str]:
        """通过搜索引擎找包含片段的完整名称"""
        self._log("尝试搜索引擎...")
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        }
        
        results = []
        
        search_patterns = [
            f"{self.keyword}官方网站",
            f"{self.keyword}有限公司",
            f"{self.keyword}招生考试院",
            f"{self.keyword}教育考试院",
            f"{self.keyword}大学",
            f"{self.keyword}学院",
        ]
        
        try:
            url = f"https://www.baidu.com/s?wd={urllib.parse.quote(search_patterns[0])}&rn=20"
            r = requests.get(url, headers=headers, timeout=15)
            text = r.text
            
            patterns = [
                r'"((?:[^"<>\s]{4,30}(?:教育招生考试院|教育考试院|招生考试院|考试院))[^"<>\s]{0,10})"',
                r'"((?:[^"<>\s]{4,30}有限公司)[^"<>\s]{0,10})"',
                r'"((?:[^"<>\s]{4,30}大学)[^"<>\s]{0,10})"',
                r'>([^<]{6,40}(?:教育招生考试院|教育考试院|招生考试院))<',
                r'>([^<]{6,40}有限公司)<',
            ]
            
            for pattern in patterns:
                matches = re.findall(pattern, text)
                for match in matches[:10]:
                    match = match.strip()
                    if len(match) >= 6 and self.keyword in match:
                        if self._add(match):
                            self._log(f"搜索找到: {match}")
                            results.append(match)
            
        except Exception as e:
            self._log(f"搜索失败: {e}")
        
        return results
    
    def try_beian_reverse(self, domain_fragment: str) -> List[str]:
        """通过域名反查发现更多名称"""
        self._log("尝试域名反查...")
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
        }
        
        results = []
        
        domain_patterns = [
            f"*.{domain_fragment}.cn",
            f"*.{domain_fragment}.com.cn",
            f"*.{domain_fragment}.net",
            f"*.{domain_fragment}.cn",
        ]
        
        try:
            url = f"https://www.baidu.com/s?wd={urllib.parse.quote(domain_fragment)}+site:beian.miit.gov.cn&rn=10"
            r = requests.get(url, headers=headers, timeout=15)
            text = r.text
            
            beian_patterns = [
                r'主办单位[：:]\s*([^\s<]{4,30})',
                r'备案号[：:]\s*([^\s<]{6,20})',
            ]
            
            for pattern in beian_patterns:
                matches = re.findall(pattern, text)
                for match in matches[:5]:
                    match = match.strip()
                    if len(match) >= 4 and self.keyword in match:
                        if self._add(match):
                            results.append(match)
                            
        except Exception as e:
            self._log(f"域名反查失败: {e}")
        
        return results
    
    def discover(self) -> List[str]:
        """执行发现流程"""
        self._log(f"发现完整名称: {self.keyword}")
        
        if not self.is_likely_fragment():
            self._log("输入可能是完整名称")
            return list(self.found_names)
        
        self.try_icp_query()
        
        if len(self.found_names) <= 1:
            self.try_web_search()
        
        if len(self.found_names) <= 1 and len(self.keyword) >= 4:
            parts = self.keyword.split()
            if len(parts) >= 2:
                for part in parts:
                    if len(part) >= 4:
                        temp = FullNameDiscoverer(part, self.log)
                        temp.try_web_search()
                        for name in temp.found_names:
                            if name != part:
                                self._add(name)
        
        return list(self.found_names)


def discover_full_names(keyword: str, log_func=None) -> List[str]:
    """便捷函数：从片段发现完整名称"""
    discoverer = FullNameDiscoverer(keyword, log_func)
    return discoverer.discover()


if __name__ == "__main__":
    from datetime import datetime
    
    def test_log(msg):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")
    
    test_cases = [
        "天津考试院",
        "教育招生考试院",
        "腾讯",
        "清华大学",
        "字节跳动",
        "百度在线网络技术有限公司",
    ]
    
    print("=" * 60)
    print("全称发现测试")
    print("=" * 60)
    
    for keyword in test_cases:
        print(f"\n>>> {keyword}")
        results = discover_full_names(keyword, test_log)
        print(f"  -> {results[:8]}")
