# -*- coding: utf-8 -*-
"""
beian-skill 统一配置管理
"""
import os
import yaml
from typing import Dict, Any

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICP_DIR = os.path.join(SKILL_DIR, "ICP_query")
OUTPUT_DIR = os.path.join(SKILL_DIR, "output")

DEFAULT_CONFIG = {
    'system': {
        'host': '0.0.0.0',
        'port': 16181,
        'http_client_timeout': 30,
        'web_ui': True,
        'detail_concurrency': 5,
    },
    'captcha': {
        'enable': True,
        'save_failed_img': False,
        'retry_times': 10,
    },
    'proxy': {
        'tunnel': {'url': None},
        'extra_api': {'url': None},
        'local_ipv6_pool': {'enable': False},
    },
    'name_expansion': {
        'request_interval': 3.0,
        'max_retries': 3,
        'verify_all_candidates': True,
        'max_candidates': 20,
        'batch_mode': {
            'enable': True,
            'intervals': [10, 15, 20, 25, 30],
            'max_interval': 30,
        },
        'suffixes': {
            'exam': ['教育招生考试院', '教育考试院', '招生考试院', '自学考试办公室', '考试院'],
            'univ': ['大学', '学院'],
            'company': ['有限公司', '股份有限公司', '集团有限公司'],
        },
        'locations': {
            'municipalities': ['北京', '上海', '天津', '重庆'],
            'major_cities': ['深圳', '广州', '成都', '杭州', '武汉', '西安', '南京', '苏州',
                            '长沙', '郑州', '昆明', '济南', '青岛', '宁波', '厦门', '合肥',
                            '南昌', '大连', '哈尔滨', '长春', '沈阳', '海口', '贵阳', '南宁',
                            '拉萨', '银川', '西宁', '乌鲁木齐', '呼和浩特'],
            'provinces': ['河北', '山西', '辽宁', '吉林', '黑龙江', '江苏', '浙江', '安徽',
                         '福建', '江西', '山东', '河南', '湖北', '湖南', '广东', '海南',
                         '四川', '贵州', '云南', '陕西', '甘肃', '青海', '台湾'],
        },
    },
}


def _deep_merge(base: Dict, override: Dict) -> Dict:
    """递归合并字典，override 覆盖 base"""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(config_path: str = None) -> Dict[str, Any]:
    """
    加载配置文件，缺失字段使用默认值

    Args:
        config_path: 配置文件路径，默认为 ICP_query/config.yml

    Returns:
        合并后的配置字典
    """
    if config_path is None:
        config_path = os.path.join(ICP_DIR, "config.yml")

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            user_config = yaml.safe_load(f) or {}
        config = _deep_merge(DEFAULT_CONFIG, user_config)
    except FileNotFoundError:
        print(f"[WARN] 配置文件不存在: {config_path}，使用默认配置")
        config = DEFAULT_CONFIG.copy()
    except Exception as e:
        print(f"[WARN] 配置文件加载失败: {e}，使用默认配置")
        config = DEFAULT_CONFIG.copy()

    # 验证关键配置
    ne = config.get('name_expansion', {})
    interval = ne.get('request_interval', 1.5)
    if not (0.5 <= interval <= 60):
        print(f"[WARN] request_interval={interval} 超出范围 [0.5, 60]，使用默认值 1.5")
        ne['request_interval'] = 1.5

    max_retries = ne.get('max_retries', 3)
    if not (1 <= max_retries <= 10):
        print(f"[WARN] max_retries={max_retries} 超出范围 [1, 10]，使用默认值 3")
        ne['max_retries'] = 3

    return config
