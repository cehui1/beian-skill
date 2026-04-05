#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能简称扩展器 v3
规则：
1. 带地名的考试院（如"天津考试院"）→ 扩展为正式考试院名称
2. 大学/学院类（如"清华大学"）→ 已经是完整名称
3. 通用简称（如"华为"、"腾讯"）→ 不随意扩展，通过搜索引擎验证
"""

import re
import requests
import urllib.parse
from typing import List, Set, Optional


class AliasExpander:
    """智能简称扩展器"""
    
    def __init__(self, keyword: str, log_func=None):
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
        """是否是考试院风格名称"""
        s = self.keyword
        patterns = [
            r'^(.{2,6}|[^考试院]+)考试院$',
            r'^(.{2,6}|[^招生考试院]+)招生考试院$',
            r'^(.{2,6}|[^教育考试院]+)教育考试院$',
            r'^(.{2,6}|[^教育招生考试院]+)教育招生考试院$',
        ]
        return any(re.match(p, s) for p in patterns)
    
    def extract_exam_office_parts(self) -> tuple:
        """提取考试院名称的组成部分"""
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
        """扩展考试院类名称"""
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
        """是否是大学风格"""
        return bool(re.search(r'(大学|学院)$', self.keyword))
    
    def is_company_style(self) -> bool:
        """是否像公司名"""
        company_suffixes = ['公司', '企业', '集团', '有限', '股份']
        return any(suf in self.keyword for suf in company_suffixes)
    
    def try_web_search(self) -> List[str]:
        """通过搜索引擎找官方全称"""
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
        """执行扩展"""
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


def expand_alias(keyword: str, log_func=None) -> List[str]:
    """便捷函数"""
    expander = AliasExpander(keyword, log_func)
    return expander.expand()


if __name__ == "__main__":
    def test_log(msg):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")
    
    from datetime import datetime
    
    test_cases = [
        "天津考试院",
        "北京考试院",
        "清华大学",
        "华为",
        "腾讯",
        "北京大学",
        "河北考试院",
        "上海公司",
        "小米科技",
        "美团",
    ]
    
    print("=" * 60)
    print("智能简称扩展测试 v3")
    print("=" * 60)
    
    for keyword in test_cases:
        print(f"\n>>> {keyword}")
        results = expand_alias(keyword, test_log)
        print(f"  -> {results[:6]}")
