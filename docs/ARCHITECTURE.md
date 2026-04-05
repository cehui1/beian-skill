# beian-skill 架构设计文档

## 一、设计目标

### 1.1 核心目标

| 目标 | 描述 | 优先级 |
|------|------|--------|
| 功能完整性 | 支持网站/APP/小程序/快应用四类备案查询 | P0 |
| 准确性 | 名称扩展准确，减少误扩展 | P0 |
| 稳定性 | 处理创宇盾拦截、频率限制 | P0 |
| 可配置性 | 扩展规则可自定义 | P1 |
| 可扩展性 | 易于对接下游skill | P1 |

### 1.2 非功能目标

| 目标 | 描述 |
|------|------|
| 性能 | 单次查询<60秒 |
| 易用性 | 一行命令即可使用 |
| 可维护性 | 模块化设计，代码清晰 |
| 兼容性 | Python 3.8+，跨平台 |

---

## 二、系统架构

### 2.1 分层架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        用户层 (User Layer)                      │
│                                                                 │
│   python3 scripts/beian_query_final.py "关键词"                   │
│                                                                 │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      调用层 (Invocation Layer)                    │
│                                                                 │
│   beian_query_final.py                                           │
│   ├── main()                  # 入口函数                         │
│   ├── load_config()           # 配置加载                         │
│   ├── check_icp_system()     # 服务检查                         │
│   ├── query_all_types()      # 精确查询                         │
│   ├── fuzzy_query()          # 模糊查询                         │
│   ├── deduplicate()          # 结果去重                         │
│   ├── output_excel()         # Excel输出                        │
│   └── export_domains()       # 域名导出                         │
│                                                                 │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │           ConfigNameExpander (名称扩展器)                │   │
│   │                                                          │   │
│   │   输入: "天津考试院"                                    │   │
│   │   输出: ["天津市教育招生考试院", "天津教育招生考试院", ...] │   │
│   │                                                          │   │
│   │   规则来源: config.yml                                  │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                 │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              │ HTTP请求 (localhost:16181)
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      服务层 (Service Layer)                     │
│                                                                 │
│   icpApi.py                                                   │
│   ├── Web框架: aiohttp                                         │
│   ├── 路由: /query/{type}                                      │
│   └── 中间件: CORS、请求日志                                    │
│                                                                 │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      核心层 (Core Layer)                          │
│                                                                 │
│   ymicp.py (beian类)                                           │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                    Token管理                            │   │
│   │   ├── get_token()      获取认证token                   │   │
│   │   └── token缓存        避免频繁刷新                     │   │
│   └─────────────────────────────────────────────────────────┘   │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                    验证码处理                           │   │
│   │   ├── check_img()     获取验证码图片                   │   │
│   │   ├── match_slider_offset()  滑块缺口识别               │   │
│   │   └── ONNX模型         model_data/isma.onnx            │   │
│   └─────────────────────────────────────────────────────────┘   │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │                    备案查询                            │   │
│   │   ├── getbeian()     正常备案查询                       │   │
│   │   ├── getblackbeian() 违法违规查询                     │   │
│   │   └── 并发优化        连接池、IPv6轮询                  │   │
│   └─────────────────────────────────────────────────────────┘   │
│                                                                 │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              │ HTTPS请求
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     外部API (External API)                        │
│                                                                 │
│   工信部ICP备案系统                                             │
│   https://beian.miit.gov.cn                                     │
│   https://hlwicpfwc.miit.gov.cn                                │
│                                                                 │
│   认证: Token + Sign                                            │
│   限制: 频率限制、创宇盾拦截                                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 二、模块设计

### 2.1 调用层模块

#### 2.1.1 beian_query_final.py

**职责:** 用户入口，编排查询流程

**核心函数:**

```python
def main(keyword: str) -> int:
    """
    主流程:
    1. 加载配置
    2. 检查ICP服务
    3. 精确查询
    4. 如无结果，启动模糊查询
    5. 输出结果
    """
    config = load_config()
    if not check_icp_system():
        return 1
    
    results = query_all_types(keyword, config)
    if sum(len(v) for v in results.values()) == 0:
        results = fuzzy_query(keyword, config)
    
    output_excel(keyword, results)
    export_domains(keyword, results)
    return 0
```

#### 2.1.2 ConfigNameExpander

**职责:** 根据配置规则扩展名称

**设计原则:**
- 规则从配置文件读取，不写死
- 支持多种类型（考试院、大学、公司）
- 扩展结果去重

**核心算法:**

```python
class ConfigNameExpander:
    def expand(self) -> List[str]:
        """
        扩展算法:
        1. 识别输入类型（考试院/大学/公司/通用）
        2. 提取地名前缀
        3. 提取主体名称
        4. 提取后缀
        5. 组合生成候选
        """
        if is_exam_office(self.keyword):
            return self._expand_exam_office()
        elif is_university(self.keyword):
            return [self.keyword]  # 大学无需扩展
        else:
            return self._expand_short()
```

### 2.2 服务层模块

#### 2.2.1 icpApi.py

**职责:** 提供HTTP API服务

**架构:**

```python
def create_app():
    """创建aiohttp应用"""
    app = web.Application()
    
    # 初始化查询处理器
    app['appth'] = {
        "web": myicp.ymWeb,
        "app": myicp.ymApp,
        "mapp": myicp.ymMiniApp,
        "kapp": myicp.ymKuaiApp,
    }
    
    # 设置路由
    setup_routes(app)
    
    # 添加中间件
    app.middlewares.append(options_middleware)
    
    return app
```

### 2.3 核心层模块

#### 2.3.1 ymicp.py (beian类)

**职责:** 封装与工信部API的交互

**关键设计:**

```python
class beian:
    def __init__(self):
        # 连接池配置
        self.connector_config = {
            'limit': 100,           # 总连接数
            'limit_per_host': 30,  # 单host连接数
            'ttl_dns_cache': 300,  # DNS缓存
        }
        
        # IPv6轮询（防拦截）
        self.local_ipv6_addresses = get_local_ipv6_addresses()
        self.ipv6_index = 0
        self._ipv6_lock = threading.Lock()
        
        # 被拦截IP缓存（5分钟过期）
        self._blocked_ip_cache = TTLCache(maxsize=1000, ttl=300)
    
    def _get_next_ipv6(self):
        """线程安全的IPv6轮询"""
        with self._ipv6_lock:
            while attempts < max_attempts:
                ipv6 = self.local_ipv6_addresses[self.ipv6_index]
                self.ipv6_index = (self.ipv6_index + 1) % len(self.local_ipv6_addresses)
                
                if ipv6 not in self._blocked_ip_cache:
                    return ipv6  # 可用
            return None  # 全部被拦截
```

---

## 三、数据流

### 3.1 查询数据流

```
用户输入: "天津考试院"
         │
         ▼
┌─────────────────┐
│ beian_query_    │
│ final.py        │
│                 │
│ fuzzy_query()   │
│   │             │
│   ├── expand()  │ 扩展: ["天津市教育招生考试院", ...]
│   │             │
│   └── for each │ 逐个验证
│         candidate│
└────────┬────────┘
         │ HTTP GET /query/web?search=候选名称
         ▼
┌─────────────────┐
│ icpApi.py       │
│                 │
│ query_routes.py│
│   │             │
│   └── appth.web│ 调用ymicp
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ ymicp.py        │
│                 │
│ getbeian()     │
│   │             │
│   ├── token    │ 获取认证
│   │             │
│   └── POST API  │ 调用工信部
└────────┬────────┘
         │ HTTPS POST
         ▼
┌─────────────────┐
│ 工信部API       │
│                 │
│ 返回JSON:       │
│ {               │
│   "code": 200, │
│   "params": {   │
│     "list": [...]│
│   }             │
│ }               │
└────────┬────────┘
         │
         ▼
      结果合并、去重、输出
```

### 3.2 验证码数据流

```
工信部返回验证码挑战
         │
         ▼
┌─────────────────┐
│ getCheckImage   │ 获取验证码图片
│ (base64)       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ match_slider    │
│ _offset()       │
│                 │
│ isma.onnx      │ 滑块小图
│ ibig.onnx      │ 背景大图
│                 │
│ 计算缺口位置x    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ checkImage      │ 提交验证
│                 │
│ 返回sign        │
└────────┬────────┘
         │
         ▼
    携带sign查询备案
```

---

## 四、配置设计

### 4.1 配置层次

```
config.yml
├── system          # 系统配置
├── captcha         # 验证码配置
├── proxy          # 代理配置
├── name_expansion # 名称扩展配置  ← 可自定义
├── risk_avoidance # 风险规避
├── log            # 日志配置
└── history        # 历史记录
```

### 4.2 扩展规则配置

```yaml
name_expansion:
  suffixes:           # 后缀规则
    exam:            # 考试院类
      - 教育招生考试院
      - 教育考试院
    univ:            # 大学类
      - 大学
    company:          # 公司类
      - 有限公司
  
  locations:          # 地名前缀
    municipalities:   # 直辖市
      - 北京
      - 上海
    major_cities:     # 主要城市
      - 深圳
    provinces:        # 省份
      - 河北
  
  request_interval: 1.5    # 请求间隔
  max_retries: 3            # 重试次数
  verify_all_candidates: true
```

---

## 五、安全设计

### 5.1 频率控制

```python
# 每请求间隔
name_expansion:
  request_interval: 1.5  # 秒

# 批量模式阶梯间隔
name_expansion:
  batch_mode:
    intervals: [10, 15, 20, 25, 30]  # 秒
```

### 5.2 IP轮询

```python
class beian:
    def _get_next_ipv6(self):
        """自动跳过被拦截的IPv6"""
        for ipv6 in self.local_ipv6_addresses:
            if ipv6 not in self._blocked_ip_cache:
                return ipv6
        return None
```

### 5.3 Token缓存

```python
class beian:
    def __init__(self):
        self.token = ""
        self.token_expire = 0  # 毫秒时间戳
    
    async def get_token(self):
        """Token未过期则直接返回"""
        if self.token_expire > current_time_ms():
            return True, self.token
        # 否则刷新token
```

---

## 六、扩展设计

### 6.1 下游对接

```
beian-skill
    │
    └── output/
          └── {目标}/
                ├── domains.txt     # 域名列表
                ├── *.xlsx         # Excel报表
                └── beian/
                      └── query.log

    下一个skill可以使用domains.txt作为输入
```

### 6.2 数据格式

```python
# domains.txt格式
zhaokao.net
ksyj.cn
zhaokaonet.cn

# Excel格式
Row: {
    "domain": "zhaokao.net",
    "unitName": "天津市教育招生考试院",
    "serviceLicence": "津ICP备10201494号-1",
    "natureName": "事业单位",
    "_source": "ICP备案查询"
}
```

---

## 七、错误处理

### 7.1 错误分类

| 错误类型 | 处理方式 | 重试策略 |
|---------|---------|----------|
| 网络超时 | 重试3次 | 间隔1.5秒 |
| 创宇盾拦截 | 重试5次 | 间隔递增 |
| 限流429 | 重试3次 | 间隔30秒 |
| 服务未启动 | 自动启动 | - |
| 验证码失败 | 换算法或跳过 | - |

### 7.2 降级策略

```python
def query_with_fallback(keyword):
    # 策略1: 精确查询
    results = exact_query(keyword)
    if results:
        return results
    
    # 策略2: 模糊查询
    results = fuzzy_query(keyword)
    if results:
        return results
    
    # 策略3: 返回空（不抛异常）
    return {'web': [], 'app': [], 'mapp': [], 'kapp': []}
```

---

## 八、部署架构

### 8.1 单机部署

```
┌─────────────────────────┐
│ 服务器                   │
│                          │
│ ┌─────────────────────┐ │
│ │ beian_query_final.py │ │ ← 调用层
│ └──────────┬──────────┘ │
│            │             │
│ ┌──────────▼──────────┐ │
│ │ icpApi.py:16181    │ │ ← 服务层
│ └──────────┬──────────┘ │
│            │             │
│ ┌──────────▼──────────┐ │
│ │ ymicp.py            │ │ ← 核心层
│ └──────────┬──────────┘ │
│            │             │
└────────────┼─────────────┘
             │
             ▼
┌─────────────────────────┐
│ 工信部API               │
│ beian.miit.gov.cn       │
└─────────────────────────┘
```

### 8.2 分布式部署(可选)

```
                    ┌─────────────────┐
                    │  负载均衡器      │
                    └────────┬────────┘
                             │
          ┌──────────────────┼──────────────────┐
          │                  │                  │
          ▼                  ▼                  ▼
    ┌───────────┐     ┌───────────┐     ┌───────────┐
    │ 服务节点1 │     │ 服务节点2 │     │ 服务节点3 │
    │ icpApi    │     │ icpApi    │     │ icpApi    │
    │ 端口16181 │     │ 端口16181 │     │ 端口16181 │
    └─────┬─────┘     └─────┬─────┘     └─────┬─────┘
          │                  │                  │
          └──────────────────┼──────────────────┘
                              │
                              ▼
                       ┌───────────┐
                       │ 工信部API │
                       └───────────┘
```

---

## 九、版本演进

### 9.1 版本历史

| 版本 | 主要变化 |
|------|---------|
| v1.0 | 基础查询功能 |
| v2.0 | 增加APP/小程序/快应用 |
| v3.0 | Python源码替代二进制 |
| v4.0 | 内置扩展替代搜索引擎 |
| v5.0 | 可配置化 |
| v6.0 | 智能重试、批量模式 |

### 9.2 未来规划

| 版本 | 计划功能 |
|------|---------|
| v6.1 | 智能间隔算法 |
| v6.2 | 自动规则学习 |
| v7.0 | 企查查/天眼查对接 |
| v7.1 | 分布式部署支持 |

---

## 十、代码规范

### 10.1 模块导入顺序

```python
# 1. 标准库
import os
import sys
import time

# 2. 第三方库
import requests
import yaml

# 3. 本地模块
from .config import load_config
from .ymicp import beian
```

### 10.2 函数注释规范

```python
def query_type(keyword: str, type_id: str) -> List[Dict]:
    """
    查询单个类型的备案信息
    
    Args:
        keyword: 查询关键词
        type_id: 查询类型 (web/app/mapp/kapp)
    
    Returns:
        备案信息列表
    
    Raises:
        requests.exceptions.ConnectionError: 服务未启动
        requests.exceptions.Timeout: 请求超时
    
    Example:
        >>> query_type("清华大学", "web")
        [{'domain': 'tsinghua.edu.cn', ...}]
    """
    pass
```

### 10.3 错误码规范

```python
class ErrorCode:
    SUCCESS = 0
    NOT_FOUND = 102
    RATE_LIMIT = 429
    BLOCKED = 500
    TIMEOUT = 122
```
