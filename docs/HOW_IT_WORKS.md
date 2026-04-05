# beian-skill 工作原理详解

## 一、整体架构

```
┌─────────────────────────────────────────────────────────────────┐
│                           用户层                                  │
│                                                                 │
│   python3 scripts/beian_query_final.py "天津考试院"            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                        调用层 (beian_query_final.py)            │
│                                                                 │
│   1. 加载配置 (config.yml)                                      │
│   2. 启动/检测ICP服务                                            │
│   3. 精确查询 → 模糊查询 → 输出结果                              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  │ HTTP请求 (localhost:16181)
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                      服务层 (icpApi.py)                          │
│                                                                 │
│   Web框架: aiohttp                                             │
│   端口: 16181                                                  │
│   路由: /query/{type}                                          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                      核心层 (ymicp.py)                            │
│                                                                 │
│   beian类:                                                      │
│   ├── get_token()       获取API认证token                       │
│   ├── check_img()       验证码识别（可选）                      │
│   ├── getbeian()        调用工信部API                           │
│   └── 并发优化           连接池、IPv6轮询                         │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  │ HTTPS请求
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                     外部API (工信部备案系统)                       │
│                                                                 │
│   https://beian.miit.gov.cn                                     │
│   https://hlwicpfwc.miit.gov.cn/icpproject_query/              │
│                                                                 │
│   限制:                                                         │
│   ├── 需要token认证                                             │
│   ├── 有频率限制（被创宇盾拦截）                                 │
│   └── 仅支持精确查询                                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 二、数据流详解

### 2.1 精确查询流程

```
用户输入: "天津市教育招生考试院"

Step 1: 服务检查
├── 检查ICP服务是否运行（端口16181）
├── 未运行则自动启动
└── 等待服务就绪

Step 2: 构造请求
├── URL: http://localhost:16181/query/web?search=天津市教育招生考试院
├── 方法: GET
└── 参数: search(关键词), pageNum, pageSize

Step 3: 服务内部处理 (icpApi.py)
├── query_routes.py 接收请求
├── 获取认证token (get_token)
├── 验证码识别 (check_img) ← 可选，config控制
└── 调用工信部API (getbeian)

Step 4: 工信部API调用 (ymicp.py)
├── 构造请求体:
│   {
│     "unitName": "天津市教育招生考试院",
│     "serviceType": 1,  // 1=网站,6=APP,7=小程序,8=快应用
│     "pageNum": 1,
│     "pageSize": 100
│   }
├── POST到 https://hlwicpfwc.miit.gov.cn/icpproject_query/api/icpAbbreviateInfo/queryByCondition/
├── 附加认证头: token, sign
└── 解析返回JSON

Step 5: 返回结果
{
  "code": 200,
  "success": true,
  "params": {
    "total": 4,
    "list": [
      {
        "domain": "zhaokao.net",
        "unitName": "天津市教育招生考试院",
        "serviceLicence": "津ICP备10201494号-1",
        "natureName": "事业单位"
      },
      ...
    ]
  }
}
```

### 2.2 模糊查询流程

```
用户输入: "天津考试院"（工信部API精确查询返回0条）

Step 1: 判断是否需要模糊查询
├── 精确查询结果 = 0
└── 启动模糊查询

Step 2: 名称扩展 (ConfigNameExpander)
├── 分析输入: "天津考试院"
│   ├── 包含地名: "天津" ✓
│   ├── 包含后缀: "考试院" ✓
│   └── 提取主体: ""（空）
│
├── 从config.yml读取扩展规则:
│   ├── suffixes.exam: ["教育招生考试院", "教育考试院", ...]
│   ├── locations.municipalities: ["北京", "上海", "天津", "重庆"]
│   └── locations.provinces: ["河北", "山西", ...]
│
└── 生成候选:
    [
      "天津市教育招生考试院",
      "天津教育招生考试院",
      "北京教育招生考试院",
      "天津市教育考试院",
      "天津教育考试院",
      ...
    ]

Step 3: 逐个验证ICP
├── for candidate in candidates:
│   ├── query_type(candidate, "web")  → 可能返回4条
│   ├── query_type(candidate, "app")  → 可能返回1条
│   ├── query_type(candidate, "mapp") → 可能返回2条
│   ├── query_type(candidate, "kapp") → 可能返回0条
│   └── 间隔1.5秒，避免被拦截
│
└── 直到找到结果或验证完所有候选

Step 4: 合并去重
├── 根据 domain + serviceLicence + serviceName 去重
├── 避免同一家公司的重复记录
└── 合并WEB/APP/小程序/快应用

Step 5: 输出结果
├── Excel: {目标}单位信息收集.xlsx
├── domains.txt: 主域列表
└── query.log: 过程日志
```

---

## 三、核心模块详解

### 3.1 名称扩展器 (ConfigNameExpander)

#### 为什么需要名称扩展？

工信部ICP备案查询API**只支持精确查询**，要求输入的主办单位名称与备案系统中的名称完全一致。

例如：
| 用户输入 | 实际备案名称 | 能否查到 |
|---------|--------------|---------|
| 天津市教育招生考试院 | 天津市教育招生考试院 | ✅ 可以 |
| 天津考试院 | 天津市教育招生考试院 | ❌ 不可以 |

因此需要将"天津考试院"扩展为可能的完整名称，再逐个验证。

#### 扩展规则设计

```yaml
# config.yml
name_expansion:
  suffixes:
    exam:      # 考试院类后缀
      - 教育招生考试院    # 最完整形式
      - 教育考试院      # 简化形式
      - 招生考试院      # 简化形式
      - 自学考试办公室  # 特殊形式
      - 考试院          # 最简形式
    univ:        # 大学类后缀
      - 大学
      - 学院
    company:     # 公司类后缀
      - 有限公司
      - 股份有限公司
```

#### 扩展算法

```
输入: "天津考试院"

1. 识别类型
   ├── 包含"考试院" → 类型=exam
   └── 提取结果: location="天津", suffix="考试院", body=""

2. 生成前缀变体
   location="天津" → ["天津", "天津市", "天津省"]

3. 组合候选
   for prefix in ["天津", "天津市", "天津省"]:
       for suffix in ["教育招生考试院", "教育考试院", "招生考试院", "自学考试办公室"]:
           candidate = prefix + suffix
           # "天津市教育招生考试院"
           # "天津教育招生考试院"
           # ...

4. 验证去重
   ├── 候选A: "天津市教育招生考试院" → ICP返回4条结果 ✓
   ├── 候选B: "天津教育招生考试院" → ICP返回0条
   └── 使用A的结果，B的结果与A重复
```

### 3.2 ICP服务 (icpApi.py)

#### 为什么需要独立服务？

1. **会话管理**: 维持与工信部API的认证会话
2. **性能优化**: 连接池复用，减少握手时间
3. **验证码处理**: 处理工信部的滑块验证码
4. **频率控制**: 避免触发限流

#### token认证机制

```python
# ymicp.py 中的 get_token()
def get_token(self):
    """
    工信部API使用Token认证机制
    
    流程:
    1. 发送authKey + timeStamp
    2. 服务器返回bussiness token
    3. 后续请求携带token
    
    Token有效期: 约30分钟
    过期后需要重新获取
    """
    authSecret = "testtest" + str(timestamp)
    authKey = md5(authSecret)
    
    # POST到 /api/auth
    # 获取返回的 token 和 expire
```

#### 验证码处理 (可选)

```yaml
# config.yml
captcha:
  enable: true  # 是否启用验证码识别
```

当`enable: true`时：
1. 获取验证码图片（大图+小滑块）
2. 使用ONNX模型识别滑块缺口位置
3. 提交验证结果获取sign
4. 携带sign调用查询API

当`enable: false`时：
1. 使用预设的sign直接调用
2. 成功率较低但速度更快

### 3.3 频率控制与反拦截

#### 创宇盾机制

工信部API使用创宇盾(CloudWAF)进行反爬：

```
触发条件:
├── 同一IP短时间内大量请求
├── 请求模式异常（缺少正常浏览器特征）
└── 短时间内相同关键词多次查询

触发后的响应:
{
  "code": 500,
  "message": "当前访问疑似黑客攻击"
}

恢复方式:
├── 等待5分钟自动恢复
├── 更换IP地址
└── 使用代理
```

#### 内置防护机制

```python
# ymicp.py 中的IPv6轮询
class beian:
    def __init__(self):
        self._blocked_ip_cache = TTLCache(maxsize=1000, ttl=300)
        self._ipv6_lock = threading.Lock()
        
    def _get_next_ipv6(self):
        """自动跳过被拦截的IPv6地址"""
        while attempts < max_attempts:
            ipv6 = self.local_ipv6_addresses[self.ipv6_index]
            self.ipv6_index = (self.ipv6_index + 1) % len(self.local_ipv6_addresses)
            
            if ipv6 not in self._blocked_ip_cache:
                return ipv6  # 可用
            
            # 被拦截，尝试下一个
        return None  # 全部被拦截

# beian_query_final.py 中的重试机制
def query_type_with_retry(keyword, type_id, config):
    max_retries = config.get('max_retries', 3)
    
    for attempt in range(max_retries):
        response = requests.get(url, timeout=30)
        
        if '创宇盾' in response.message:
            wait_time = 60 * (attempt + 1)  # 递增等待
            time.sleep(wait_time)
            continue  # 重试
        
        if response.code == 200:
            return response.data
```

---

## 四、查询类型详解

### 4.1 四类备案

| 类型 | serviceType | 说明 | 典型字段 |
|------|-------------|------|----------|
| 网站备案 | 1 | 传统网站域名备案 | domain, unitName, serviceLicence |
| APP备案 | 6 | 移动应用备案 | serviceName, unitName |
| 小程序备案 | 7 | 微信/支付宝小程序 | serviceName, unitName |
| 快应用备案 | 8 | 华为/小米快应用 | serviceName, unitName |

### 4.2 查询字段对照

```python
# 网站备案返回字段
{
    "domain": "zhaokao.net",           # 主域名
    "unitName": "天津市教育招生考试院",  # 主办单位
    "serviceLicence": "津ICP备xxx号",  # 备案号
    "natureName": "事业单位",          # 单位性质
}

# APP/小程序/快应用返回字段
{
    "serviceName": "天津高考体检",      # 应用名称
    "unitName": "天津市教育招生考试院",  # 主办单位
    "serviceLicence": "津ICP备xxx号",  # 备案号
    "serviceType": 6,                   # 6=APP, 7=小程序, 8=快应用
}
```

---

## 五、数据处理流程

### 5.1 去重算法

```python
def deduplicate(items: List[Dict]) -> List[Dict]:
    """
    三层去重:
    1. 域名去重（不同备案号可能绑定同一域名）
    2. 备案号去重（主域名+备案号组合）
    3. 应用去重（APP/小程序名称去重）
    """
    seen = set()
    result = []
    
    for item in items:
        domain = item.get('domain', '')
        licence = normalize_beian(item.get('serviceLicence', ''))
        service_name = item.get('serviceName', '')
        
        # 组合键去重
        key = f"{domain}|{licence}|{service_name}"
        
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    
    return result
```

### 5.2 域名提取

```python
def export_domains(target: str, results: Dict) -> List[str]:
    """
    只提取有效域名:
    1. 必须是网站备案(domain字段非空)
    2. 必须符合域名格式
    3. 去掉无效字符
    """
    domains = []
    for item in results.get('web', []):
        domain = item.get('domain', '')
        
        # 验证域名格式
        if not re.match(r'^[a-zA-Z0-9][-a-zA-Z0-9]*(\.[a-zA-Z0-9][-a-zA-Z0-9]*)+$', domain):
            continue
        
        domains.append(domain)
    
    return domains
```

### 5.3 Excel输出

```python
"""
Excel结构设计:

Row 1: 表头
├── 序号、主域、主办单位、备案号、单位性质
├── 小程序、小程序主办、小程序备案
├── APP、APP主办、APP备案
├── 快应用、快应用主办、快应用备案
└── 来源

Row 2+: 数据行
├── 网站备案: 主域、主办单位、备案号、单位性质 填充
├── 小程序备案: 小程序、小程序主办、小程序备案 填充
├── APP备案: APP、APP主办、APP备案 填充
└── 快应用备案: 快应用、快应用主办、快应用备案 填充
```

---

## 六、配置文件作用

### 6.1 config.yml 完整结构

```yaml
# 系统配置
system:
  host: 0.0.0.0              # 监听地址
  port: 16181                # 监听端口
  http_client_timeout: 30    # HTTP超时
  web_ui: true               # 是否启用Web界面
  detail_concurrency: 5     # 详情并发数

# 验证码配置
captcha:
  enable: true               # 是否启用验证码识别
  save_failed_img: false     # 是否保存失败验证码
  retry_times: 10           # 重试次数

# 代理配置
proxy:
  local_ipv6_pool:
    enable: false           # 是否启用本地IPv6池
    pool_num: 88            # IPv6地址数量
  tunnel:
    url: null               # 隧道代理地址
  extra_api:
    url: null               # 代理API地址

# 名称扩展配置
name_expansion:
  suffixes:
    exam: [...]            # 考试院后缀
    univ: [...]             # 大学后缀
    company: [...]          # 公司后缀
  locations:
    municipalities: [...]   # 直辖市
    major_cities: [...]    # 主要城市
    provinces: [...]        # 省份
  request_interval: 1.5     # 单次查询间隔
  max_retries: 3            # 最大重试次数
  verify_all_candidates: true # 是否验证所有候选

# 风险规避
risk_avoidance:
  allow_type: [web, app, mapp, kapp]  # 允许的查询类型

# 日志配置
log:
  dir: logs                 # 日志目录
  save_log: false           # 是否保存日志

# 历史记录
history:
  save_query_history: false # 是否保存查询历史
```

---

## 七、调用链路总结

```
┌─────────────────────────────────────────────────────────────────┐
│ beian_query_final.py (用户入口)                                 │
│                                                                 │
│ main()                                                          │
│  ├─ load_config() → 加载config.yml                            │
│  ├─ check_icp_system() → 确保服务运行                          │
│  ├─ query_all_types() → 精确查询                               │
│  │    └─ query_type_with_retry() → 带重试的HTTP请求            │
│  │         └─ requests.get() → HTTP调用                         │
│  │                                                              │
│  ├─ fuzzy_query() → 模糊查询（精确无果时）                      │
│  │    ├─ ConfigNameExpander.expand() → 名称扩展                │
│  │    └─ query_type_with_retry() → 逐个验证                    │
│  │                                                              │
│  ├─ deduplicate() → 合并去重                                   │
│  ├─ output_excel() → 输出Excel                                 │
│  └─ export_domains() → 导出域名列表                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│ icpApi.py (Web服务)                                             │
│                                                                 │
│ create_app()                                                    │
│  ├─ 创建aiohttp应用                                            │
│  ├─ 初始化ymicp.beian实例                                       │
│  ├─ 配置路由                                                    │
│  └─ web.run_app() → 监听16181端口                             │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│ ymicp.py (核心逻辑)                                             │
│                                                                 │
│ class beian:                                                    │
│  ├─ __init__() → 初始化连接池、token                           │
│  ├─ get_token() → 获取/刷新认证token                           │
│  ├─ check_img() → 验证码识别（可选）                           │
│  ├─ getbeian() → 调用工信部API                                 │
│  │    ├─ 获取token                                             │
│  │    ├─ 验证码处理（可选）                                     │
│  │    └─ POST查询请求                                          │
│  └─ getblackbeian() → 违法违规查询                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│ 工信部ICP备案系统                                               │
│                                                                 │
│ API端点: https://hlwicpfwc.miit.gov.cn/icpproject_query/      │
│                                                                 │
│ 接口:                                                            │
│  ├─ /api/auth → 认证                                           │
│  ├─ /api/image/getCheckImage → 获取验证码                     │
│  ├─ /api/image/checkImage → 验证验证码                        │
│  └─ /api/icpAbbreviateInfo/queryByCondition → 备案查询        │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```
