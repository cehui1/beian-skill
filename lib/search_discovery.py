# -*- coding: utf-8 -*-
"""
beian-skill 搜索引擎发现模块

模糊查询新流程:
  1. 多引擎搜索 → 用搜索引擎发现真实名称/域名/备案号
  2. 搜索结果反查 → 用发现的数据查ICP
  3. 域名反查 → 用域名查备案
  4. 备案号反查 → 用备案号查主体
  5. 名称复核 → 验证结果准确性
  回退: 搜索失败 → 规则库扩展
"""
import re
import time
import requests
import urllib.parse
from typing import Dict, List, Set, Optional, Tuple
from dataclasses import dataclass, field

from .logger import log


@dataclass
class DiscoveryResult:
    """搜索引擎发现的结果"""
    names: Set[str] = field(default_factory=set)      # 发现的实体名称
    domains: Set[str] = field(default_factory=set)     # 发现的域名
    licenses: Set[str] = field(default_factory=set)    # 发现的备案号


# ──────────────────────────────────────────────
#  域名 / 备案号 正则
# ──────────────────────────────────────────────

DOMAIN_PATTERN = re.compile(
    r'(?:[a-zA-Z0-9][-a-zA-Z0-9]*\.)+[a-zA-Z]{2,}'
)

LICENSE_PATTERN = re.compile(
    r'[\u4e00-\u9fa5]ICP[备证]\d+号'
)

# 常见的备案主体名称模式: "XXX有限公司"、"XXX股份有限公司"
ENTITY_PATTERN = re.compile(
    r'[\u4e00-\u9fa5A-Za-z0-9（）\(\)]+?(?:有限公司|股份有限公司|集团有限公司|有限责任公司|'
    r'大学|学院|研究所|研究院|中心|医院|银行|报社|出版社|电视台)'
)

# 名称前缀黑名单（搜索结果中常见的无关前缀）
_NAME_PREFIX_BLACKLIST = [
    '查询', '搜索', '关于', '了解', '查看', '详情', '信息',
    '什么是', '如何', '怎么', '最新', '全面', '官方',
]


# ──────────────────────────────────────────────
#  搜索引擎
# ──────────────────────────────────────────────

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
}


def _fetch_page(url: str, timeout: int = 15) -> str:
    """获取页面内容"""
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, verify=False)
        r.raise_for_status()
        # 尝试检测编码
        if r.encoding and 'gb' in r.encoding.lower():
            return r.content.decode('gbk', errors='ignore')
        return r.text
    except Exception as e:
        return ''


def _search_baidu(keyword: str) -> str:
    """百度搜索"""
    queries = [
        f'{keyword} ICP备案',
        f'{keyword} 备案号',
        f'{keyword} site:beian.miit.gov.cn',
    ]
    pages = []
    for q in queries:
        url = f'https://www.baidu.com/s?wd={urllib.parse.quote(q)}&rn=20'
        log(f"  百度搜索: {q}")
        pages.append(_fetch_page(url))
        time.sleep(1.0)  # 间隔避免封禁
    return '\n'.join(pages)


def _search_bing(keyword: str) -> str:
    """Bing搜索"""
    queries = [
        f'{keyword} ICP备案',
        f'{keyword} 备案信息',
    ]
    pages = []
    for q in queries:
        url = f'https://www.bing.com/search?q={urllib.parse.quote(q)}&count=20'
        log(f"  Bing搜索: {q}")
        pages.append(_fetch_page(url))
        time.sleep(1.0)
    return '\n'.join(pages)


def _extract_from_text(text: str) -> DiscoveryResult:
    """从搜索结果页面提取域名、备案号、实体名称"""
    result = DiscoveryResult()

    # 提取域名
    for m in DOMAIN_PATTERN.finditer(text):
        domain = m.group(0).lower()
        # 过滤搜索引擎自身域名
        if any(skip in domain for skip in [
            'baidu.com', 'bing.com', 'google.com', 'sogou.com',
            'so.com', '360.cn', 'qq.com', 'weixin',
            'github.com', 'wikipedia.org',
        ]):
            continue
        # 只保留合理的域名
        if len(domain) <= 60 and '.' in domain:
            result.domains.add(domain)

    # 提取备案号
    for m in LICENSE_PATTERN.finditer(text):
        lic = m.group(0)
        result.licenses.add(lic)

    # 提取实体名称
    for m in ENTITY_PATTERN.finditer(text):
        name = m.group(0)
        # 过滤太短或太长的
        if not (6 <= len(name) <= 30):
            continue
        # 去除常见无关前缀
        for prefix in _NAME_PREFIX_BLACKLIST:
            if name.startswith(prefix):
                name = name[len(prefix):]
                break
        # 过滤掉搜索结果中的片段（如"备案信息XXX有限公司"）
        if any(bad in name[:4] for bad in ['备案', '信息', '结果', '详情', '页面']):
            continue
        if 6 <= len(name) <= 30:
            result.names.add(name)

    return result


# ──────────────────────────────────────────────
#  主发现流程
# ──────────────────────────────────────────────

def search_discover(keyword: str, config: Optional[Dict] = None) -> DiscoveryResult:
    """
    多引擎搜索发现真实备案信息

    流程:
    1. 百度搜索 "关键词 ICP备案" / "关键词 备案号"
    2. Bing搜索 "关键词 ICP备案" / "关键词 备案信息"
    3. 从结果页面提取: 域名、备案号、实体名称
    4. 按关键词匹配度排序，限制为 top 2

    Args:
        keyword: 查询关键词
        config: 配置（可选）

    Returns:
        DiscoveryResult 包含发现的 names/domains/licenses
    """
    log(f"搜索引擎发现: {keyword}")
    combined_text = ''

    # 1. 百度
    baidu_text = _search_baidu(keyword)
    combined_text += baidu_text

    # 2. Bing
    bing_text = _search_bing(keyword)
    combined_text += bing_text

    # 3. 提取
    result = _extract_from_text(combined_text)

    # 4. 按匹配度排序名称，最多保留 top 2
    result.names = _sort_by_relevance(result.names, keyword, top_n=2)

    log(f"  发现: {len(result.names)}个名称, {len(result.domains)}个域名, {len(result.licenses)}个备案号")

    if result.names:
        log(f"  名称(Top2): {list(result.names)}")
    if result.domains:
        preview = list(result.domains)[:5]
        log(f"  域名: {preview}")
    if result.licenses:
        preview = list(result.licenses)[:3]
        log(f"  备案号: {preview}")

    return result


def _sort_by_relevance(names: set, keyword: str, top_n: int = 2) -> set:
    """
    按与关键词的匹配度排序名称

    评分规则:
    - 完全包含关键词 → 最高分
    - 以关键词开头 → 次高分
    - 包含关键词任意位置 → 中等分数
    - 其他 → 低分
    """
    if not names:
        return set()

    def score(name: str) -> tuple:
        name_lower = name.lower()
        keyword_lower = keyword.lower()
        # 完全包含
        if keyword_lower in name_lower:
            return (3, -len(name))
        # 前缀匹配
        if name_lower.startswith(keyword_lower):
            return (2, -len(name))
        # 包含
        return (1, -len(name))

    sorted_names = sorted(names, key=score, reverse=True)
    return set(sorted_names[:top_n])
