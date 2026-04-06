---
name: beian-skill
description: 对目标进行ICP备案查询，支持网站/APP/小程序/快应用四种类型。当用户要求"备案查询"、"查询ICP备案"、"beian"、"查备案"时触发。
metadata:
  version: "2.1"
  author: "Claw"
  tags: ["ICP", "备案", "域名", "测绘", "信息收集"]
  openclaw:
    emoji: "📋"
    requires:
      bins: ["python3"]
      pip: ["aiohttp", "aiohttp-jinja2", "jinja2", "cachetools", "numpy", "Pillow", "PyYAML", "ujson", "requests", "openpyxl"]
---

# beian-skill — ICP备案查询 v2.1

> 纯 Python 实现 · 零编译 · 全架构支持 · 开箱即用

## 快速开始

```bash
# 1. 安装依赖
cd beian-skill && bash setup.sh

# 2. 单目标查询
python3 scripts/beian_query.py "百度"
python3 scripts/beian_query.py "baidu.com"
python3 scripts/beian_query.py "北京XX考试院"

# 3. 批量查询
python3 scripts/beian_query.py targets.txt
python3 scripts/beian_query.py "目标1" "目标2" "目标3"
```

## 支持的查询方式

| 输入格式 | 示例 | 说明 |
|----------|------|------|
| 企业全称 | `北京百度网讯科技有限公司` | 最精确，直接返回备案数据 |
| 企业简称 | `百度`、`腾讯` | 可能直接命中或需模糊查询 |
| 域名 | `baidu.com` | 按域名反查备案信息 |
| 备案号 | `京ICP证030173号` | 按备案号反查 |
| 片段名称 | `北京XX考试院` | 自动扩展为完整名称 |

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

## 文件结构

```
beian-skill/
├── SKILL.md                    # 本文档
├── setup.sh                    # 安装脚本
│
├── lib/                        # 共享库（v7.0 新增）
│   ├── __init__.py
│   ├── config.py             # 统一配置管理
│   ├── icp_client.py         # ICP服务管理与查询
│   ├── name_expander.py      # 统一名称扩展器
│   ├── output.py             # 统一输出（Excel/域名）
│   └── logger.py             # 统一日志
│
├── ICP_query/                  # ICP查询系统
│   ├── icpApi.py             # Web服务入口
│   ├── ymicp.py              # 核心查询类
│   ├── config.yml            # 配置文件
│   └── model_data/           # ONNX模型（验证码）
│
├── scripts/                   # 查询脚本
│   ├── beian_query.py        # 主入口（v7.0 重构）
│   ├── beian_batch_query.py  # 批量查询（保留兼容）
│   └── org_naming_rules.py   # 命名规则参考
│
└── docs/                      # 详细文档
    ├── HOW_IT_WORKS.md
    ├── KNOWN_LIMITS.md
    ├── TROUBLESHOOTING.md
    ├── EXAMPLES.md
    └── ARCHITECTURE.md
```

## 配置说明 (config.yml)

```yaml
system:
  host: 0.0.0.0
  port: 16181
  http_client_timeout: 30
  web_ui: true
  detail_concurrency: 5

captcha:
  enable: true
  save_failed_img: false
  retry_times: 10

proxy:
  tunnel:
    url: null
  extra_api:
    url: null
  local_ipv6_pool:
    enable: false

name_expansion:
  request_interval: 1.5      # 请求间隔(秒)，范围 [0.5, 60]
  max_retries: 3             # 重试次数，范围 [1, 10]
  max_candidates: 20         # 模糊查询最大验证候选数
  verify_all_candidates: true
  batch_mode:
    enable: true
    intervals: [10, 15, 20, 25, 30]
    max_interval: 30
```

## 模糊查询流程

```
用户输入: "百度"（精确查询无结果）
│
├─ 第1步: 多引擎搜索
│   ├─ 百度搜索 "百度 ICP备案" / "百度 备案号"
│   └─ Bing搜索 "百度 ICP备案" / "百度 备案信息"
│   └→ 提取: 名称/域名/备案号
│
├─ 第2步: 域名反查
│   ├─ mi.com → ICP查询 → 主办单位: 小米科技有限责任公司
│   └→ 用主办单位查全类型备案
│
├─ 第3步: 备案号反查
│   ├─ 京ICP备10046444号 → ICP查询 → 主办单位: 小米科技
│   └→ 用主办单位查全类型备案
│
├─ 第4步: 名称复核
│   ├─ 过滤正式名称（含"有限/大学/中心"等关键词）
│   ├─ 逐个 ICP 精确查询验证
│   └→ 验证通过的名称查全类型
│
└─ 第5步: 回退 — 规则库扩展
    └─ 搜索无果 → 语义分类 + 优先级排序 + 逐个验证
```

## 执行流程

```
用户输入: "北京XX考试院"
│
├─ 1. 精确查询（四类并查）
│   └─ 无结果
│
└─ 2. 模糊查询
    ├─ 名称扩展 → ["北京XX考试院", "天津教育招生考试院", ...]
    ├─ 逐个 ICP 验证（最多20个候选）
    └─ 合并去重 → 输出 Excel + domains.txt
```

## API 接口

```bash
GET http://localhost:16181/query/{type}?search={keyword}&pageNum=1&pageSize=100
```

| type | 说明 |
|------|------|
| `web` | 网站备案 |
| `app` | APP备案 |
| `mapp` | 小程序备案 |
| `kapp` | 快应用备案 |

## 更新日志

### v7.0 (当前版本)
- **重大重构**：提取共享库 `lib/` 消除代码重复
- 统一配置管理、日志、输出格式
- 所有查询脚本统一重试机制
- 配置值验证（超范围自动修正）
- 清理 6 个冗余脚本为 1 个主入口

### v6.1
- 整合 org-naming-conventions 命名规则

### v6.0
- 扩展规则可配置化
- 智能重试机制
- 批量查询阶梯间隔

### v5.0
- 名称扩展模块重构

### v4.0
- 内置扩展替代搜索引擎

### v3.0
- Python 源码替代 Nuitka 编译
- 全架构支持
