#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
组织命名规则 - 配合ICP备案查询的智能扩展
将四段式命名规则编码化，辅助名称扩展
"""

from typing import List, Dict, Set, Tuple

# =============================================================================
# 一、行政区划前缀
# =============================================================================

ADMIN_PREFIXES = {
    # 直辖市
    '北京': ['北京', '北京市'],
    '上海': ['上海', '上海市'],
    '天津': ['天津', '天津市'],
    '重庆': ['重庆', '重庆市'],
    # 特别行政区
    '香港': ['香港', '香港特别行政区'],
    '澳门': ['澳门', '澳门特别行政区'],
    # 省份（简称 → 全称）
    '河北': ['河北省', '河北'],
    '山西': ['山西省', '山西'],
    '辽宁': ['辽宁省', '辽宁'],
    '吉林': ['吉林省', '吉林'],
    '黑龙江': ['黑龙江省', '黑龙江'],
    '江苏': ['江苏省', '江苏'],
    '浙江': ['浙江省', '浙江'],
    '安徽': ['安徽省', '安徽'],
    '福建': ['福建省', '福建'],
    '江西': ['江西省', '江西'],
    '山东': ['山东省', '山东'],
    '河南': ['河南省', '河南'],
    '湖北': ['湖北省', '湖北'],
    '湖南': ['湖南省', '湖南'],
    '广东': ['广东省', '广东'],
    '海南': ['海南省', '海南'],
    '四川': ['四川省', '四川'],
    '贵州': ['贵州省', '贵州'],
    '云南': ['云南省', '云南'],
    '陕西': ['陕西省', '陕西'],
    '甘肃': ['甘肃省', '甘肃'],
    '青海': ['青海省', '青海'],
    '台湾': ['台湾省', '台湾'],
    # 自治区
    '内蒙古': ['内蒙古自治区', '内蒙古'],
    '广西': ['广西壮族自治区', '广西'],
    '西藏': ['西藏自治区', '西藏'],
    '宁夏': ['宁夏回族自治区', '宁夏'],
    '新疆': ['新疆维吾尔自治区', '新疆'],
    # 重要城市
    '深圳': ['深圳市', '深圳'],
    '广州': ['广州市', '广州'],
    '成都': ['成都市', '成都'],
    '杭州': ['杭州市', '杭州'],
    '武汉': ['武汉市', '武汉'],
    '西安': ['西安市', '西安'],
    '南京': ['南京市', '南京'],
    '哈尔滨': ['哈尔滨市', '哈尔滨'],
    '长春': ['长春市', '长春'],
    '沈阳': ['沈阳市', '沈阳'],
    '大连': ['大连市', '大连'],
    '青岛': ['青岛市', '青岛'],
    '宁波': ['宁波市', '宁波'],
    '厦门': ['厦门市', '厦门'],
    '苏州': ['苏州市', '苏州'],
    '长沙': ['长沙市', '长沙'],
    '郑州': ['郑州市', '郑州'],
    '昆明': ['昆明市', '昆明'],
    '兰州': ['兰州市', '兰州'],
    '合肥': ['合肥市', '合肥'],
    '南昌': ['南昌市', '南昌'],
    '济南': ['济南市', '济南'],
    '海口': ['海口市', '海口'],
    '贵阳': ['贵阳市', '贵阳'],
    '南宁': ['南宁市', '南宁'],
    '拉萨': ['拉萨市', '拉萨'],
    '银川': ['银川市', '银川'],
    '西宁': ['西宁市', '西宁'],
    '乌鲁木齐': ['乌鲁木齐市', '乌鲁木齐'],
    '呼和浩特': ['呼和浩特市', '呼和浩特'],
}

def get_all_prefixes() -> List[str]:
    """获取所有地名前缀变体"""
    prefixes = set()
    for variants in ADMIN_PREFIXES.values():
        prefixes.update(variants)
    return sorted(prefixes, key=len, reverse=True)

# =============================================================================
# 二、行业特点词
# =============================================================================

INDUSTRY_WORDS = {
    '科技': ['科技', '技术', '信息技术', '网络技术'],
    '软件': ['软件', '计算机', '信息'],
    '互联网': ['互联网', '网络', '电子商务', '数字'],
    '数据': ['数据', '大数据', '云计算', '云服务'],
    '智能': ['智能', '人工智能', 'AI'],
    '教育': ['教育', '培训', '培训服务', '文化'],
    '医疗': ['医疗', '医药', '健康', '生物', '制药'],
    '金融': ['金融', '投资', '资本', '资产管理', '基金', '证券', '保险'],
    '贸易': ['贸易', '商贸', '进出口', '供应链', '物流'],
    '建设': ['建设', '建筑工程', '市政', '园林', '装饰'],
    '地产': ['房地产', '置业', '物业', '不动产'],
    '制造': ['实业', '制造', '工业', '机械', '电子'],
    '能源': ['能源', '电力', '新能源', '光伏', '石油', '燃气'],
    '农业': ['农业', '农牧', '生态', '食品'],
    '传媒': ['文化', '传媒', '影视', '广告', '创意', '传播'],
    '咨询': ['咨询', '顾问', '策划'],
    '服务': ['服务', '商务服务', '中介'],
    '环保': ['环保', '环境', '生态', '节能'],
}

def get_industry_variants(word: str) -> List[str]:
    """获取行业词的变体"""
    for key, variants in INDUSTRY_WORDS.items():
        if word in variants or word == key:
            return variants
    return [word]

# =============================================================================
# 三、组织形式后缀
# =============================================================================

ORG_SUFFIXES = {
    '有限公司': ['有限公司', '有限公司'],
    '股份': ['股份有限公司', '股份有限公司'],
    '集团': ['集团有限公司', '集团股份有限公司'],
    '工作室': ['工作室', '设计工作室'],
}

def get_suffix_variants(suffix: str) -> List[str]:
    """获取后缀的变体"""
    for key, variants in ORG_SUFFIXES.items():
        if suffix in variants or suffix == key:
            return variants
    return [suffix]

# =============================================================================
# 四、四段式组合生成
# =============================================================================

def build_full_names(keyword: str) -> List[str]:
    """
    将关键词按四段式规则扩展为可能的全称
    
    四段式：[行政区划] + [字号] + [行业特点] + [组织形式]
    
    Args:
        keyword: 用户输入的关键词
        
    Returns:
        扩展后的候选全称列表
    """
    candidates = set()
    
    # 1. 提取行政区划
    location = None
    remaining = keyword
    for prefix in get_all_prefixes():
        if keyword.startswith(prefix):
            location = prefix
            remaining = keyword[len(prefix):]
            break
        if keyword.endswith(prefix):
            location = prefix
            remaining = keyword[:-len(prefix)]
            break
    
    # 2. 提取组织形式后缀
    suffix = None
    for key, variants in ORG_SUFFIXES.items():
        for v in variants:
            if v in remaining:
                suffix = v
                remaining = remaining.replace(suffix, '')
                break
        if suffix:
            break
    
    # 3. 剩余部分作为"字号+行业"的组合
    body = remaining.strip()
    
    # 4. 生成候选
    if body:
        # 有字号/行业的情况
        body_prefixes = [body]
        # 智能切分：前N个字作为字号，后面的作为行业
        if len(body) > 2:
            body_prefixes.append(body[:2])
            body_prefixes.append(body[:3])
        
        for bp in body_prefixes:
            industry_part = body[len(bp):] if len(body) > len(bp) else ''
            
            # 行政区划 + 字号 + 行业 + 有限公司
            if location:
                for loc_var in ADMIN_PREFIXES.get(location, [location]):
                    if industry_part:
                        candidates.add(f"{loc_var}{bp}{industry_part}有限公司")
                        candidates.add(f"{loc_var}{bp}{industry_part}股份有限公司")
                    else:
                        candidates.add(f"{loc_var}{bp}科技有限公司")
                        candidates.add(f"{loc_var}{bp}股份有限公司")
            else:
                # 无行政区划，尝试加主要城市
                for city in ['北京', '上海', '深圳', '广州', '杭州']:
                    if industry_part:
                        candidates.add(f"{city}{bp}{industry_part}有限公司")
                        candidates.add(f"{city}{bp}{industry_part}股份有限公司")
                    else:
                        candidates.add(f"{city}{bp}科技有限公司")
                        candidates.add(f"{city}{bp}股份有限公司")
    
    # 5. 如果输入本身就包含"公司"，直接返回
    if '公司' in keyword:
        candidates.add(keyword)
    
    # 6. 特殊机构后缀
    if not candidates:
        special_suffixes = ['考试院', '教育局', '卫生局', '工商局', '公安局']
        for sf in special_suffixes:
            if sf in keyword:
                candidates.add(keyword)
    
    return sorted(candidates, key=len, reverse=True)

def expand_by_rules(keyword: str) -> List[str]:
    """
    基于命名规则的智能扩展
    
    Args:
        keyword: 用户输入的关键词
        
    Returns:
        扩展后的候选全称列表
    """
    if not keyword or len(keyword) < 2:
        return [keyword]
    
    return build_full_names(keyword)

if __name__ == '__main__':
    test_cases = [
        '字节跳动',
        '腾讯',
        '北京字节跳动',
        '字节跳动科技',
        '字节跳动有限公司',
    ]
    
    for kw in test_cases:
        results = expand_by_rules(kw)
        print(f'\n{kw} -> {results}')
