---
name: beian-skill
description: 对目标进行ICP备案查询，支持网站/APP/小程序/快应用四种类型。当用户要求"备案查询"、"查询ICP备案"、"beian"、"查备案"时触发。
metadata:
  version: "6.1"
  author: "Claw"
  tags: ["ICP", "备案", "域名", "测绘", "信息收集"]
  openclaw:
    emoji: "📋"
    requires:
      bins: ["python3"]
      pip: ["aiohttp>=3.8.0", "aiohttp-jinja2>=0.15.0", "jinja2>=3.0.0", "cachetools>=5.0.0", "numpy>=1.21.0", "Pillow>=9.0.0", "PyYAML>=6.0", "ujson>=5.0.0", "requests>=2.27.0", "openpyxl>=3.0.0"]
---

# beian-skill — ICP备案查询 v6.1

> 纯 Python 实现 · 零编译 · 全架构支持 · 开箱即用

## 快速开始

```bash
# 1. 安装依赖
cd beian-skill && bash setup.sh

# 2. 单目标查询（推荐）
python3 scripts/beian_query.py "北京XX科技有限公司"
python3 scripts/beian_query.py "example.com"

# 3. 批量查询
python3 scripts/beian_batch_query.py targets.txt
python3 scripts/beian_batch_query.py "目标1" "目标2" "目标3"
```

## 支持的查询方式

| 输入格式 | 示例 | 说明 |
|----------|------|------|
| 企业全称 | `北京XX科技有限公司` | 最精确，直接返回备案数据 |
| 企业简称 | `XX考试院`、`XX科技` | 可能直接命中或需模糊查询 |
| 域名 | `baidu.com` | 按域名反查备案信息 |
| 备案号 | `京ICP证030173号` | 按备案号反查 |
| 片段名称 | `XX考试院` | 自动扩展为完整名称 |

## 查询类型

| 类型 | 说明 | 返回字段 |
|------|------|----------|
| 网站备案 | 传统网站域名备案 | domain, unitName, serviceLicence |
| APP备案 | 移动应用备案 | serviceName, unitName |
| 小程序备案 | 微信/支付宝小程序 | serviceName, unitName |
| 快应用备案 | 华为/小米快应用 | serviceName, unitName |

## 输出文件

```
output/{目标名称}/
├── {目标}单位信息收集.xlsx   # Excel报表
├── domains.txt              # 域名列表
└── beian/
    └── query.log            # 查询日志
```

---

## 核心优化 (v6.1)

### 1. 整合org-naming-conventions命名规则

基于组织命名规范（四段式结构）进行智能扩展：

```
[行政区划] + [字号] + [行业特点] + [组织形式]
```

示例扩展：

| 用户输入 | 扩展候选 |
|----------|----------|
| `XX考试院` | 北京XX考试院、天津XX教育考试院、上海XX招生考试院... |
| `XX科技` | 北京XX科技有限公司、杭州XX科技股份有限公司... |
| `XX教育` | 北京XX教育科技有限公司、天津XX教育咨询有限公司... |

### 2. 扩展规则可配置

编辑 `config.yml` 即可自定义扩展规则：

```yaml
name_expansion:
  suffixes:
    exam:           # 考试院后缀
      - 教育招生考试院
      - 教育考试院
      - 招生考试院
    univ:           # 大学后缀
      - 大学
      - 学院
    company:         # 公司后缀
      - 有限公司
      - 股份有限公司
  locations:        # 地名前缀
    municipalities:  # 直辖市
      - 北京
      - 上海
      - 天津
      - 重庆
    major_cities:
      - 深圳
      - 广州
      - ...
```

### 3. 智能重试机制

- API请求失败自动重试（最多3次）
- 被创宇盾拦截时自动等待后重试
- 限流时自动退避

### 4. 批量查询阶梯间隔

```yaml
name_expansion:
  batch_mode:
    enable: true
    intervals: [10, 15, 20, 25, 30]  # 查询1-5次的间隔
    max_interval: 30
```

---

## 完整文档

详细说明请阅读以下文档：

| 文档 | 内容 |
|------|------|
| [工作原理](docs/HOW_IT_WORKS.md) | 系统架构、数据流、模块详解 |
| [已知限制](docs/KNOWN_LIMITS.md) | API限制、扩展限制、数据质量 |
| [故障排查](docs/TROUBLESHOOTING.md) | 常见问题及解决方案 |
| [使用案例](docs/EXAMPLES.md) | 成功/失败案例、性能参考 |
| [架构设计](docs/ARCHITECTURE.md) | 设计目标、模块设计、安全机制 |

---

## 配置说明

### 完整配置项 (config.yml)

```yaml
# 系统配置
system:
  host: 0.0.0.0
  port: 16181
  http_client_timeout: 30
  web_ui: true
  detail_concurrency: 5

# 验证码配置
captcha:
  enable: true
  save_failed_img: false
  retry_times: 10

# 代理配置
proxy:
  tunnel:
    url: null  # "http://your-proxy:port"
  extra_api:
    url: null

# 名称扩展配置
name_expansion:
  request_interval: 1.5
  max_retries: 3
  verify_all_candidates: true
  batch_mode:
    enable: true
    intervals: [10, 15, 20, 25, 30]
    max_interval: 30
```

### 查询参数

```yaml
name_expansion:
  request_interval: 1.5    # 每次请求间隔(秒)
  max_retries: 3           # 失败重试次数
  verify_all_candidates: true  # 是否验证所有候选
```

---

## 执行流程

```
用户输入: "北京XX考试院"
│
├─ 1. 精确查询（四类并查）
│   ├─ web: 0条
│   ├─ app: 0条
│   ├─ mapp: 0条
│   └─ kapp: 0条
│
└─ 2. 精确无果 → 模糊查询
    │
    ├─ 名称扩展
    │   "北京XX考试院" → [
    │     "北京XX考试院",
    │     "天津XX教育考试院",
    │     "北京教育考试院",
    │     ...
    │   ]
    │
    ├─ 逐个ICP验证
    │   "北京XX考试院" → 4条 ✓
    │   "天津XX教育考试院" → 0条
    │   ...
    │
    └─ 合并去重 → 输出
```

---

## 代理配置

### 方式1: 隧道代理

```yaml
proxy:
  tunnel:
    url: "http://your-proxy:port"
```

### 方式2: 代理API

```yaml
proxy:
  extra_api:
    url: "http://api.proxy.com/get_proxy"
    auto_maintenace: true
```

### 方式3: 本地IPv6池

```yaml
proxy:
  local_ipv6_pool:
    enable: true
    pool_num: 88
```

---

## 环境要求

| 项目 | 要求 |
|------|------|
| Python | 3.8+ |
| 依赖 | aiohttp, openpyxl, requests, PyYAML 等(见requirements.txt) |
| 端口 | 16181（本地，自动管理） |

---

## API接口

### HTTP API

```bash
GET http://localhost:16181/query/{type}?search={keyword}&pageNum=1&pageSize=100
```

| type | 说明 |
|------|------|
| `web` | 网站备案 |
| `app` | APP备案 |
| `mapp` | 小程序备案 |
| `kapp` | 快应用备案 |

### Python API

```python
from scripts.beian_query import query_all, fuzzy_query

# 精确查询
results = query_all_types("清华大学", config)
# {'web': [...], 'app': [...], 'mapp': [...], 'kapp': [...]}

# 模糊查询
results = fuzzy_query("北京XX考试院", config)
```

---

## 对接下游

```
beian-skill 
    │
    └── output/{目标}/
          ├── domains.txt      # 域名列表
          └── *.xlsx          # Excel报表
          
# 下一个skill可以使用domains.txt作为输入
```

---

## 故障排查

| 问题 | 解决方案 |
|------|----------|
| ICP系统启动失败 | 检查端口16181：`lsof -i :16181` |
| pip安装失败 | `pip3 install -r ICP_query/requirements.txt` |
| 查询被拦截 | 增大`request_interval`，或使用代理 |
| 验证码失败 | 检查`model_data/`下的ONNX模型 |
| 扩展结果不对 | 检查`config.yml`中`name_expansion`配置 |

详细排查步骤见 [故障排查指南](docs/TROUBLESHOOTING.md)

---

## 文件结构

```
beian-skill/
├── SKILL.md                    # 本文档
├── setup.sh                    # 安装脚本
├── requirements.txt           # Python依赖
│
├── ICP_query/                  # ICP查询系统
│   ├── icpApi.py             # Web服务入口
│   ├── ymicp.py              # 核心查询类
│   ├── config.yml            # 配置文件
│   ├── model_data/           # ONNX模型
│   │   ├── isma.onnx        # 滑块模型
│   │   └── ibig.onnx        # 背景模型
│   └── routes/               # API路由
│
├── scripts/                   # 查询脚本
│   ├── beian_query.py           # 主查询脚本(推荐)
│   ├── beian_batch_query.py   # 批量查询脚本
│   ├── rules/                  # 规则库
│   │   └── naming.py          # 组织命名规则
│   └── batch_targets_example.txt
│
└── docs/                      # 详细文档
    ├── HOW_IT_WORKS.md      # 工作原理
    ├── KNOWN_LIMITS.md      # 已知限制
    ├── TROUBLESHOOTING.md    # 故障排查
    ├── EXAMPLES.md          # 使用案例
    └── ARCHITECTURE.md      # 架构设计
```

---

## 更新日志

### v6.1 (当前版本)
- **整合org-naming-conventions命名规则**，四段式结构扩展更精准
- 基于组织命名规范自动生成候选全称

### v6.0
- 扩展规则可配置化（通过config.yml）
- 增加智能重试机制
- 验证所有候选不提前停止
- 请求间隔可配置
- 批量查询阶梯间隔模式

### v5.0
- 名称扩展模块重构
- 配置与代码分离

### v4.0
- 内置扩展替代搜索引擎

### v3.0
- Python源码替代Nuitka编译
- 全架构支持
- 服务自动检测与拉起

---

## 注意事项

1. **频率限制**: 避免短时间内大量查询，可能触发创宇盾拦截
2. **数据延迟**: 工信部数据更新有1-7天延迟
3. **验证码**: captcha.enable=true时成功率更高，但处理较慢
4. **扩展规则**: 请根据实际查询需求调整config.yml

---

## 联系方式与支持

- 问题反馈: https://github.com/...
- 文档更新: 请阅读docs/目录下的详细文档
