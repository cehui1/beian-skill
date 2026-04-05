# ICP备案查询系统 API 参考

## 概述

本地 ICP 备案查询系统，基于 Python + aiohttp 构建，支持网站/APP/小程序/快应用四种类型。

## 启动方式

```bash
# 自动（推荐）：查询脚本会自动检测并启动
python3 scripts/beian_query.py 目标

# 手动
cd ICP_query && python3 icpApi.py
```

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `http://localhost:16181/` | GET | Web UI + 状态检查 |
| `/query/web?search=关键词` | GET | 网站备案查询 |
| `/query/app?search=关键词` | GET | APP备案查询 |
| `/query/mapp?search=关键词` | GET | 小程序备案查询 |
| `/query/kapp?search=关键词` | GET | 快应用查询 |

### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `search` | string | ✅ | 关键词（企业名/域名/备案号） |
| `pageNum` | int | ❌ | 页码，默认 1 |
| `pageSize` | int | ❌ | 每页条数，默认 40，最大 100 |

### 响应格式

```json
{
  "code": 200,
  "params": {
    "total": 100,
    "pages": 3,
    "pageNum": 1,
    "pageSize": 40,
    "list": [
      {
        "domain": "example.com",
        "unitName": "北京XX科技有限公司",
        "serviceLicence": "京ICP备XXXXXXXX号-1",
        "natureName": "企业",
        "mainLicence": "京ICP备XXXXXXXX号",
        "serviceName": "服务名称",
        "version": "版本号",
        "blackListLevel": 2
      }
    ]
  }
}
```

### 字段说明

| 字段 | 说明 |
|------|------|
| `domain` | 备案域名（web类型） |
| `unitName` | 主办单位名称 |
| `serviceLicence` | ICP备案服务许可证号 |
| `mainLicence` | ICP备案主体许可证号 |
| `natureName` | 主办单位性质（企业/个人/政府等） |
| `serviceName` | 服务名称（APP/小程序/快应用类型） |
| `version` | 服务版本号 |
| `blackListLevel` | 威胁等级（2=无违法违规） |

## 配置文件

`ICP_query/config.yml` 主要配置项：

```yaml
system:
  host: 0.0.0.0      # 监听地址
  port: 16181         # 监听端口
  web_ui: true        # 是否启用 Web UI
captcha:
  enable: true        # 验证码识别（依赖 model_data/）
  retry_times: 10     # 验证码重试次数
```
