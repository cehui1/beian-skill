# -*- coding: utf-8 -*-
"""
beian-skill 统一名称扩展器 v2
智能分类 + 优先级排序，避免生成无关候选

核心改进:
1. 短名称不再无脑生成考试院组合
2. 按语义分类：公司名优先加公司后缀，考试院优先换后缀
3. 候选按相关性排序，高优先级先验证
4. 限制候选数量上限，减少无效请求
"""
from typing import Dict, List, Set, Optional, Tuple

# ── 常用地名 ──
LOCATIONS = {
    'municipalities': ['北京', '上海', '天津', '重庆'],
    'major_cities': [
        '深圳', '广州', '成都', '杭州', '武汉', '西安', '南京', '苏州',
        '长沙', '郑州', '昆明', '济南', '青岛', '宁波', '厦门', '合肥',
        '南昌', '大连', '哈尔滨', '长春', '沈阳', '海口', '贵阳', '南宁',
        '拉萨', '银川', '西宁', '乌鲁木齐', '呼和浩特',
    ],
    'provinces': [
        '河北', '山西', '辽宁', '吉林', '黑龙江', '江苏', '浙江', '安徽',
        '福建', '江西', '山东', '河南', '湖北', '湖南', '广东', '海南',
        '四川', '贵州', '云南', '陕西', '甘肃', '青海', '台湾',
    ],
}

# ── 后缀定义 ──
SUFFIXES = {
    'exam': ['教育招生考试院', '教育考试院', '招生考试院', '自学考试办公室', '考试院'],
    'univ': ['大学', '学院'],
    'company': ['有限公司', '股份有限公司', '集团有限公司', '有限责任公司'],
}

# ── 考试院/政府类关键词 ──
EXAM_KEYWORDS = ['考试', '招生', '教育', '考试院']
# ── 大学/教育类关键词 ──
UNIV_KEYWORDS = ['大学', '学院', '中学', '小学', '学校']
# ── 公司类关键词 ──
COMPANY_KEYWORDS = ['科技', '网络', '信息', '软件', '电子', '数据', '云', '互联']


def _get_all_locations() -> List[str]:
    """获取所有地名，按长度降序"""
    locs = []
    for key in ['municipalities', 'major_cities', 'provinces']:
        locs.extend(LOCATIONS.get(key, []))
    return sorted(set(locs), key=len, reverse=True)


def _get_loc_variants(loc: str) -> List[str]:
    """地名变体"""
    if loc in ['北京', '上海', '天津', '重庆']:
        return [loc, f'{loc}市']
    if len(loc) == 2:
        return [loc, f'{loc}市', f'{loc}省']
    return [loc]


def _find_location(s: str) -> Optional[str]:
    """查找地名前缀"""
    for loc in _get_all_locations():
        if s.startswith(loc):
            return loc
    return None


def _find_suffix_and_cat(s: str) -> Tuple[Optional[str], Optional[str]]:
    """查找后缀和类别"""
    for cat in ['exam', 'univ', 'company']:
        for suf in SUFFIXES.get(cat, []):
            if suf in s:
                return suf, cat
    return None, None


def _classify_keyword(s: str) -> str:
    """
    语义分类：判断关键词最可能属于哪类实体

    Returns:
        'exam' | 'univ' | 'company' | 'unknown'
    """
    # 已有明确后缀
    _, cat = _find_suffix_and_cat(s)
    if cat:
        return cat

    # 基于关键词判断
    for kw in EXAM_KEYWORDS:
        if kw in s:
            return 'exam'
    for kw in UNIV_KEYWORDS:
        if kw in s:
            return 'univ'
    for kw in COMPANY_KEYWORDS:
        if kw in s:
            return 'company'

    return 'unknown'


def expand_name(keyword: str, config: Optional[Dict] = None) -> List[str]:
    """
    将关键词扩展为可能的完整名称

    策略:
    1. 公司类短名 → 优先加公司后缀（高优先级）
    2. 考试院类 → 换地名/换后缀
    3. 大学类 → 尝试主要城市组合
    4. 未知短名 → 公司后缀 > 考试院（限前5城市） > 大学（限直辖市）
    5. 长名称（>8字） → 不扩展

    Args:
        keyword: 用户输入的关键词
        config: 可选配置

    Returns:
        按优先级排序的候选名称列表（原词在首位）
    """
    s = keyword.strip()
    if not s or len(s) < 2:
        return [s] if s else []

    # 长名称不扩展（通常已完整）
    if len(s) > 15:
        return [s]

    candidates: List[str] = []
    seen: Set[str] = set()

    def _add(name: str, priority: int = 0) -> bool:
        """添加候选，返回是否成功添加"""
        if (name and name not in seen and len(name) >= 4
                and name != s and len(name) <= 30):
            seen.add(name)
            candidates.append((priority, name))
            return True
        return False

    # 加载自定义配置
    all_locs = _get_all_locations()
    suffixes = {k: list(v) for k, v in SUFFIXES.items()}
    if config:
        ne = config.get('name_expansion', {})
        loc_cfg = ne.get('locations', {})
        suf_cfg = ne.get('suffixes', {})
        if loc_cfg:
            extra = []
            for key in ['municipalities', 'major_cities', 'provinces']:
                extra.extend(loc_cfg.get(key, []))
            all_locs = sorted(set(all_locs + extra), key=len, reverse=True)
        if suf_cfg:
            for k in suf_cfg:
                if k in suffixes:
                    suffixes[k] = suf_cfg[k]

    loc_found = _find_location(s)
    suffix_found, suffix_cat = _find_suffix_and_cat(s)
    semantic_cat = _classify_keyword(s)

    # ── 场景1: 考试院类 ──
    if suffix_cat == 'exam' or (semantic_cat == 'exam' and suffix_found):
        body = s
        if loc_found:
            body = body[len(loc_found):]
        for suf in suffixes.get('exam', []):
            body = body.replace(suf, '')
        body = body.strip()

        # 换后缀（同地名）- 高优先级
        if loc_found:
            for var in _get_loc_variants(loc_found):
                for suf in suffixes.get('exam', []):
                    name = f'{var}{body}{suf}' if body else f'{var}{suf}'
                    _add(name, priority=1)

        # 换地名 - 中优先级，只试前10个城市
        search_locs = [l for l in all_locs[:10] if l != loc_found]
        for loc in search_locs:
            for var in _get_loc_variants(loc):
                for suf in suffixes.get('exam', []):
                    name = f'{var}{body}{suf}' if body else f'{var}{suf}'
                    _add(name, priority=2)

    # ── 场景2: 大学类 ──
    elif suffix_cat == 'univ' or semantic_cat == 'univ':
        # 大学名称通常已有地名前缀，尝试补全
        if loc_found:
            # "北京XX大学" → 换后缀
            for suf in suffixes.get('univ', []):
                if suf != suffix_found:
                    _add(f'{s}', priority=0)  # 原词
        else:
            # 无地名 → 加直辖市和主要城市
            for loc in ['北京', '上海', '天津', '重庆', '深圳', '广州']:
                for var in _get_loc_variants(loc):
                    _add(f'{var}{s}', priority=1)

    # ── 场景3: 公司类 ──
    elif suffix_cat == 'company':
        # 已有公司后缀，通常完整
        pass

    # ── 场景4: 未知短名（最需要智能扩展） ──
    elif 2 <= len(s) <= 8 and not suffix_found:
        # 优先级 1: 加公司后缀（最常见）
        for suf in suffixes.get('company', []):
            _add(f'{s}{suf}', priority=1)

        # 优先级 2: 常见公司变体
        if len(s) <= 5:
            for middle in ['科技', '网络', '信息', '软件', '']:
                for suf in suffixes.get('company', []):
                    name = f'{s}{middle}{suf}' if middle else f'{s}{suf}'
                    _add(name, priority=2)

        # 优先级 3: 如果可能也是考试院，试前5个城市
        if semantic_cat in ('exam', 'unknown'):
            for loc in all_locs[:5]:
                for var in _get_loc_variants(loc):
                    for suf in suffixes.get('exam', []):
                        _add(f'{var}{suf}', priority=3)

        # 优先级 4: 大学，只试直辖市
        if semantic_cat in ('univ', 'unknown'):
            for loc in ['北京', '上海', '天津', '重庆']:
                for var in _get_loc_variants(loc):
                    for suf in suffixes.get('univ', []):
                        _add(f'{var}{suf}', priority=3)

    # ── 按优先级排序，同优先级短的排前面 ──
    candidates.sort(key=lambda x: (x[0], len(x[1])))

    # 原词放首位
    result = [s]
    for _, name in candidates:
        if name != s:
            result.append(name)

    return result
