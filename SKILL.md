---
name: beian-skill
description: 对目标进行ICP备案查询，支持网站/APP/小程序/快应用四种类型自动识别。当用户要求"备案查询"、"查询ICP备案"、"beian"时触发。
metadata:
  version: "2.0"
  author: "Claw"
  tags: ["ICP", "备案", "域名", "测绘"]
  openclaw:
    emoji: "📋"
    requires:
      bins: ["python3"]
---

# beian-skill 备案查询

## 快速参考

| 命令 | 说明 |
|------|------|
| `备案查询 目标名称` | 对目标进行完整备案查询 |

### 数据源

| 优先级 | 数据源 | 说明 |
|--------|--------|------|
| 主 | ICP备案查询系统（端口16181） | web/app/mapp/kapp四种类型 |
| 辅 | Bing搜索 | Bing搜索发现官网域名和单位全称 |

### 输出文件

```
~/桌面/work/cache/{目标}/
├── domains.txt          # 主域列表
└── {目标}单位信息收集.xlsx  # Excel报告
```

---

## 使用方法

### 1. 一键启动（首次）

```bash
cd beian-skill目录
bash setup.sh
```

### 2. 直接使用

```
备案查询 目标名称
```

---

## 全行业模糊查询策略

### 通用变体规则（不区分行业）

```
1. 原名称 → 直接查询
2. 全称 → 简称（去掉市/省/县等地域前缀）
3. 简称 → 全称（加上地域前缀）
4. 括号处理 → 中文括号↔英文括号↔去掉括号
5. 符号清理 → 去除特殊符号、空格
6. 域名反推 → 根据全称生成可能的域名后缀
```

### 域名后缀猜测库（全行业通用）

```python
DOMAIN_SUFFIXES = [
    '.com', '.cn', '.com.cn', '.net', '.org',  # 通用
    '.gov.cn',  # 政府机关
    '.edu.cn',  # 教育机构
    '.ac.cn',   # 科研机构
]
```

---

## 配置说明

### 内置配置（无需修改）

```python
ICP_PORT = "16181"
QUERY_TIMEOUT = 15
MAX_RETRIES = 3
RETRY_INTERVAL = 3
RATE_LIMIT_WAIT = 30
MAX_RATE_LIMIT_RETRIES = 5
QUERY_INTERVAL = 15
CACHE_EXPIRE = 86400
```

### 浏览器配置（无头模式）

```python
CHROME_PATH = "/usr/bin/google-chrome"
USE_XVFB = True
```

---

## 代码实现

### 完整Python代码

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
beian-skill 备案查询 - 全行业通用版
支持: 网站/APP/小程序/快应用
"""

import os
import sys
import time
import json
import re
import subprocess
import requests
import urllib.parse
from typing import Dict, List, Any, Optional, Set, Tuple
from datetime import datetime

# ============== 配置 ==============
ICP_PORT = os.environ.get("ICP_PORT", "16181")
ICP_API_URL = f"http://localhost:{ICP_PORT}"
QUERY_TIMEOUT = 15
MAX_RETRIES = 3
RETRY_INTERVAL = 3
RATE_LIMIT_WAIT = 30
MAX_RATE_LIMIT_RETRIES = 5
QUERY_INTERVAL = 15
CACHE_EXPIRE = 86400

# ============== 缓存 ==============
def get_cache_dir() -> str:
    cache_dir = os.path.expanduser("~/桌面/work/cache/")
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir

def get_cache(key: str) -> Optional[Dict]:
    cache_file = os.path.join(get_cache_dir(), f"{key}.json")
    if os.path.exists(cache_file):
        mtime = os.path.getmtime(cache_file)
        if time.time() - mtime < CACHE_EXPIRE:
            with open(cache_file, 'r', encoding='utf-8') as f:
                return json.load(f)
    return None

def save_cache(key: str, data: Dict) -> None:
    os.makedirs(get_cache_dir(), exist_ok=True)
    cache_file = os.path.join(get_cache_dir(), f"{key}.json")
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ============== 日志 ==============
def log(message: str, target: str = "") -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_dir = os.path.expanduser(f"~/桌面/work/cache/{target}/beian/")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "query.log")
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(f"[{ts}] {message}\n")
    print(f"[{ts}] {message}")

# ============== 系统检查 ==============
def check_icp_system() -> bool:
    try:
        r = requests.get(f"{ICP_API_URL}/", timeout=3)
        if "ICP备案" in r.text or r.status_code == 200:
            log("✅ ICP备案查询系统运行中")
            return True
    except:
        pass
    log("⚠️ ICP备案查询系统未运行，尝试启动...")
    return start_icp_system()

def start_icp_system() -> bool:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    icp_api = os.path.join(script_dir, "ICP_query", "icpApi")
    if not os.path.exists(icp_api):
        log(f"❌ icpApi不存在: {icp_api}")
        return False
    subprocess.Popen([icp_api], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for i in range(10):
        time.sleep(1)
        try:
            r = requests.get(f"{ICP_API_URL}/", timeout=3)
            if "ICP备案" in r.text or r.status_code == 200:
                log(f"✅ 系统启动成功 ({i+1}秒)")
                return True
        except:
            continue
    log("❌ 系统启动失败")
    return False

# ============== 查询 ==============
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
        except:
            retries += 1
            time.sleep(RETRY_INTERVAL)
    return {"code": 500, "params": {"total": 0, "list": []}}

def query_all_types(keyword: str) -> Dict[str, List]:
    types = {'web': '网站', 'app': 'APP', 'mapp': '小程序', 'kapp': '快应用'}
    results = {t: [] for t in types}
    
    cached = get_cache(f"beian_{keyword}")
    if cached:
        log(f"📦 使用缓存: {keyword}")
        return cached
    
    for t, name in types.items():
        url = f"{ICP_API_URL}/query/{t}?search={urllib.parse.quote(keyword)}&pageNum=1&pageSize=100"
        log(f"▶ 查询{name}: {keyword}")
        d = query_with_retry(url)
        results[t] = d.get('params', {}).get('list', [])
        log(f"  → {name}: {len(results[t])}条")
    
    save_cache(f"beian_{keyword}", results)
    return results

# ============== 验证 ==============
def is_valid_domain(s: str) -> bool:
    return bool(re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', s))

def is_valid_beian(s: str) -> bool:
    return bool(re.match(r'^.+密集\d+号-?\d*$', s))

def normalize_beian(s: str) -> str:
    return re.sub(r'号-\d+$', '号', s) if s else ""

# ============== 全行业模糊变体生成 ==============
def generate_variants(keyword: str) -> List[str]:
    """生成通用关键词变体（全行业适用）"""
    variants = [keyword]
    
    # 1. 括号转换
    if '（' in keyword or '）' in keyword:
        variants.append(keyword.replace('（', '(').replace('）', ')'))
        variants.append(keyword.replace('（', '').replace('）', ''))
    
    # 2. 常见符号清理
    for sym in [' ', '　', '"', '"', ''', ''', '\\', '/']:
        if sym in keyword:
            variants.append(keyword.replace(sym, ''))
    
    # 3. 简称推断（去掉地域前缀）
    prefixes = ['北京市', '上海市', '天津市', '重庆市',
                '河北省', '山西省', '辽宁省', '吉林省', '黑龙江省',
                '江苏省', '浙江省', '安徽省', '福建省', '江西省', '山东省',
                '河南省', '湖北省', '湖南省', '广东省', '海南省', '四川省', '贵州省', '云南省', '陕西省', '甘肃省', '青海省', '台湾省',
                '内蒙古自治区', '广西壮族自治区', '西藏自治区', '宁夏回族自治区', '新疆维吾尔自治区',
                '香港特别行政区', '澳门特别行政区',
                '石家庄市', '唐山市', '秦皇岛市', '邯郸市', '邢台市', '保定市', '张家口市', '承德市', '沧州市', '廊坊市', '衡水市',
                '南京市', '无锡市', '徐州市', '常州市', '苏州市', '南通市', '连云港市', '淮安市', '盐城市', '扬州市', '镇江市', '泰州市', '宿迁市',
                '杭州市', '宁波市', '温州市', '嘉兴市', '湖州市', '绍兴市', '金华市', '衢州市', '舟山市', '台州市', '丽水市',
                '福州市', '厦门市', '莆田市', '三明市', '泉州市', '漳州市', '南平市', '龙岩市', '宁德市',
                '南昌市', '景德镇市', '萍乡市', '九江市', '新余市', '鹰潭市', '赣州市', '吉安市', '宜春市', '抚州市', '上饶市',
                '济南市', '青岛市', '淄博市', '枣庄市', '东营市', '烟台市', '潍坊市', '济宁市', '泰安市', '威海市', '日照市', '临沂市', '德州市', '聊城市', '滨州市', '菏泽市',
                '武汉市', '黄石市', '十堰市', '宜昌市', '襄阳市', '鄂州市', '荆门市', '孝感市', '荆州市', '黄冈市', '咸宁市', '随州市',
                '长沙市', '株洲市', '湘潭市', '衡阳市', '邵阳市', '岳阳市', '常德市', '张家界市', '益阳市', '郴州市', '永州市', '怀化市', '娄底市', '湘西土家族苗族自治州',
                '广州市', '韶关市', '深圳市', '珠海市', '汕头市', '佛山市', '江门市', '湛江市', '茂名市', '肇庆市', '惠州市', '梅州市', '汕尾市', '河源市', '阳江市', '清远市', '东莞市', '中山市', '潮州市', '揭阳市', '云浮市',
                '成都市', '自贡市', '攀枝花市', '泸州市', '德阳市', '绵阳市', '广元市', '遂宁市', '内江市', '乐山市', '南充市', '眉山市', '宜宾市', '广安市', '达州市', '雅安市', '巴中市', '资阳市',
                '贵阳市', '六盘水市', '遵义市', '安顺市', '毕节市', '铜仁市', '黔西南布依族苗族自治州', '黔东南苗族侗族自治州', '黔南布依族苗族自治州',
                '昆明市', '曲靖市', '玉溪市', '保山市', '昭通市', '丽江市', '普洱市', '临沧市',
                '西安市', '铜川市', '宝鸡市', '咸阳市', '渭南市', '延安市', '汉中市', '榆林市', '安康市', '商洛市',
                '兰州市', '嘉峪关市', '金昌市', '白银市', '天水市', '武威市', '张掖市', '平凉市', '酒泉市', '庆阳市', '定西市', '陇南市', '临夏回族自治州', '甘南藏族自治州',
                '市', '县', '区', '镇', '乡', '村']
    
    for p in prefixes:
        if keyword.startswith(p) and len(keyword) > len(p) + 1:
            short = keyword[len(p):]
            if short:
                variants.append(short)
            break
    
    # 4. 去除重复
    return list(dict.fromkeys(variants))

# ============== 去重 ==============
def get_key(item: Dict, t: str) -> str:
    if t == 'web':
        return item.get('domain', '')
    return item.get('serviceName', '')

def deduplicate(results: Dict) -> Dict:
    deduped = {t: [] for t in ['web', 'app', 'mapp', 'kapp']}
    for t in ['web', 'app', 'mapp', 'kapp']:
        seen: Set[str] = set()
        for item in results.get(t, []):
            key = get_key(item, t)
            beian = normalize_beian(item.get('serviceLicence', ''))
            combo = f"{beian}_{key}" if beian else key
            if key and key not in seen and combo not in seen:
                seen.add(key)
                seen.add(combo)
                deduped[t].append(item)
        log(f"  → {t}: {len(results.get(t, []))} → {len(deduped[t])}条")
    return deduped

# ============== Bing搜索发现官网 ==============
def search_bing_domains(keyword: str) -> Tuple[str, str]:
    """通过Bing搜索发现官网域名和单位全称"""
    try:
        import re
        search_url = f"https://www.bing.com/search?q={urllib.parse.quote(keyword + ' 官网')}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml'
        }
        r = requests.get(search_url, headers=headers, timeout=15)
        
        domain_pattern = r'[a-zA-Z0-9][-a-zA-Z0-9]*\\.(com|cn|net|org|gov\\.cn|edu\\.cn)[^"'\\s]*'
        domains = re.findall(domain_pattern, r.text)
        
        confirmed_domain = ""
        for d in domains:
            if keyword.replace(' ', '') in d or keyword.replace('公司', '') in d:
                confirmed_domain = d
                break
        if not confirmed_domain and domains:
            confirmed_domain = domains[0]
        
        name_pattern = r'([^\\s\"\'<>\\(\\（）\\）]{5,30}(?:公司|集团|企业|医院|学校|研究院|研究所|中心|协会|委员会|办公室|局|部|厅|处|站|馆|院|所))'
        names = re.findall(name_pattern, r.text)
        confirmed_name = ""
        for n in names:
            if keyword[:4] in n or keyword[2:6] in n:
                confirmed_name = n
                break
        
        log(f"  → Bing发现: 域名={confirmed_domain}, 名称={confirmed_name}")
        return confirmed_domain, confirmed_name
    except Exception as e:
        log(f"  → Bing搜索失败: {e}")
        return "", ""

# ============== 模糊查询 ==============
def fuzzy_query(keyword: str) -> Dict:
    log(f"▶ 模糊查询: {keyword}")
    all_items = []
    confirmed = {'domains': set(), 'beians': set(), 'names': set()}
    
    # ========== 第1步：Bing搜索发现官网（优先执行）==========
    log(f"  → 第1步：Bing搜索发现官网...")
    bing_domain, bing_name = search_bing_domains(keyword)
    if bing_domain:
        confirmed['domains'].add(bing_domain)
        log(f"  → 发现域名: {bing_domain}")
    if bing_name:
        confirmed['names'].add(bing_name)
        log(f"  → 发现名称: {bing_name}")
    time.sleep(2)
    
    # ========== 第2步：用Bing发现的域名/名称查询本地备案系统 ==========
    if bing_domain or bing_name:
        log(f"  → 第2步：用Bing发现的信息查询本地备案系统...")
        search_keyword = bing_name if bing_name else bing_domain
        r = query_all_types(search_keyword)
        for items in r.values():
            all_items.extend(items)
        for item in r.get('web', []):
            if item.get('domain'):
                confirmed['domains'].add(item['domain'])
            if item.get('serviceLicence'):
                confirmed['beians'].add(item['serviceLicence'])
            if item.get('unitName'):
                confirmed['names'].add(item['unitName'])
        time.sleep(3)
    
    # ========== 第3步：域名查询 ==========
    for domain in list(confirmed['domains'])[:5]:
        log(f"  → 第3步：域名查询 {domain}")
        r = query_all_types(domain)
        for items in r.values():
            all_items.extend(items)
        for item in r.get('web', []):
            if item.get('serviceLicence'):
                confirmed['beians'].add(item['serviceLicence'])
            if item.get('unitName'):
                confirmed['names'].add(item['unitName'])
        time.sleep(3)
    
    # ========== 第4步：备案号查询 ==========
    beian_ok = False
    for beian in list(confirmed['beians'])[:3]:
        log(f"  → 第4步：备案号查询 {beian}")
        r = query_all_types(normalize_beian(beian))
        for items in r.values():
            if items:
                all_items.extend(items)
                beian_ok = True
        for item in r.get('web', []):
            if item.get('unitName'):
                confirmed['names'].add(item['unitName'])
        time.sleep(3)
    
    # ========== 第5步：用确认的名称复核 ==========
    for name in list(confirmed['names'])[:3]:
        log(f"  → 第5步：名称复核 {name}")
        r = query_all_types(name)
        for items in r.values():
            all_items.extend(items)
        time.sleep(3)
    
    log(f"  → 模糊查询完成，共获取{len(all_items)}条记录")
    return {'web': all_items, 'app': [], 'mapp': [], 'kapp': []}

# ============== Excel输出 ==============
def output_excel(target: str, results: Dict) -> str:
    try:
        from openpyxl import Workbook
    except:
        log("❌ openpyxl未安装")
        return ""
    
    out_dir = os.path.expanduser(f"~/桌面/work/cache/{target}/")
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
        ws.append([row-1, item.get('domain',''), item.get('unitName',''),
                   item.get('serviceLicence',''), item.get('natureName',''),
                   '', '', '', '', '', '', '', '', '', 'ICP备案查询系统'])
    
    for item in deduped.get('mapp', []):
        row += 1
        ws.append([row-1, '', '', '', '',
                   item.get('serviceName',''), item.get('unitName',''), item.get('serviceLicence',''),
                   '', '', '', '', '', '', 'ICP备案查询系统'])
    
    for item in deduped.get('app', []):
        row += 1
        ws.append([row-1, '', '', '', '',
                   '', '', '',
                   item.get('serviceName',''), item.get('unitName',''), item.get('serviceLicence',''),
                   '', '', '', 'ICP备案查询系统'])
    
    for item in deduped.get('kapp', []):
        row += 1
        ws.append([row-1, '', '', '', '',
                   '', '', '', '', '', '',
                   item.get('serviceName',''), item.get('unitName',''), item.get('serviceLicence',''),
                   'ICP备案查询系统'])
    
    wb.save(fpath)
    log(f"✅ Excel: {fpath}")
    return fpath

# ============== Phase 2对接 ==============
def export_domains(target: str, results: Dict) -> List[str]:
    domains = [item['domain'] for item in results.get('web', []) 
               if item.get('domain') and is_valid_domain(item['domain'])]
    
    fpath = os.path.expanduser(f"~/桌面/work/cache/{target}/domains.txt")
    with open(fpath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(domains))
    
    log(f"📤 主域列表: {fpath} ({len(domains)}个)")
    return domains

# ============== 主函数 ==============
def main(keyword: str) -> None:
    print(f"{'='*60}")
    print(f"备案查询 - {keyword}")
    print(f"{'='*60}")
    
    if not check_icp_system():
        return
    
    # 查询
    results = query_all_types(keyword)
    total = sum(len(v) for v in results.values())
    
    if total == 0:
        log("⚠️ 精确查询无结果，启动模糊查询")
        results = fuzzy_query(keyword)
    
    # 输出
    excel_file = output_excel(keyword, results)
    domains = export_domains(keyword, results)
    
    print(f"{'='*60}")
    print(f"✅ 完成!")
    print(f"   Excel: {excel_file}")
    print(f"   主域: {len(domains)}个")
    print(f"{'='*60}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        keyword = input("请输入目标名称: ")
        main(keyword)
```

---

## 字段映射

| 类型 | 唯一标识 | 名称 | 主办单位 | 备案号 | 单位性质 |
|------|----------|------|----------|--------|----------|
| 网站 | domain | - | unitName | serviceLicence | natureName |
| 小程序 | serviceName | serviceName | unitName | serviceLicence | - |
| APP | serviceName | serviceName | unitName | serviceLicence | - |
| 快应用 | serviceName | serviceName | unitName | serviceLicence | - |

---

## 异常处理

| 情况 | 处理 |
|------|------|
| 超时 | 重试3次，间隔3秒 |
| 限流(429) | 等待30秒×次数，最多5次 |
| 系统未运行 | 自动启动 |
| 全部失败 | 记录日志 |
