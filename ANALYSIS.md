# beian-skill 代码审查与优化报告

## 一、整体评价

这是一个功能完整的 ICP 备案查询工具，支持网站/APP/小程序/快应用四种类型查询，
具备名称模糊扩展、验证码自动识别、代理池等高级功能。架构设计有想法，但在代码组织、
一致性和健壮性方面存在较多可改进空间。

## 二、发现的问题

### 🔴 严重问题

#### 1. 大量代码重复（最严重）
- **6个查询脚本** (`beian_query.py`, `beian_query_final.py`, `beian_query_optimized.py`, `beian_query_smart.py`, `beian_query_v61.py`, `beian_batch_query.py`) 共享约 80% 相同代码
- `check_icp_system()`, `start_icp_system()`, `kill_existing_icp()`, `load_config()`, `log()` 等函数在 6 个文件中完全复制粘贴
- `ConfigNameExpander` 类在 `beian_query_final.py` 和 `NameExpander` 在 `beian_batch_query.py` 功能几乎相同但实现不一致
- **影响**: 修改一个 bug 需要改 6 个文件，维护成本极高

#### 2. 硬编码的签名值
- `ymicp.py` 第 73 行: `self.sign = "eyJ0eXBlIjozLC..."` — 一个硬编码的 token
- 该 token 有过期时间，过期后可能导致查询失败（尽管 `captcha.enable=false` 时有 fallback）

#### 3. 异常处理不完善
- `beian_query_final.py` 的 `query_type_with_retry()` 只在 `beian_query_final.py` 中有重试逻辑
- `beian_query_v61.py` 的 `query_type()` 无任何重试，单次失败直接返回空
- `beian_batch_query.py` 的 `query_type()` 同样无重试
- 多个 bare `except:` 捕获所有异常但不记录，导致问题难以排查

#### 4. 验证码逻辑依赖 ONNX 模型
- 滑块验证码匹配使用 numpy + Pillow + ONNX 模型，但 `requirements.txt` 中没有 `onnxruntime`
- 如果模型文件缺失（`isma.onnx`, `ibig.onnx`），captcha.enable=true 时会直接崩溃

### 🟡 中等问题

#### 5. 配置管理混乱
- `config.yml` 中的配置项在不同脚本中读取方式不一致
- `beian_query_final.py` 使用 `config.get('name_expansion', {}).get('max_retries', 3)`
- `ymicp.py` 使用 `config.system.http_client_timeout` (DotDict 风格)
- `beian_query_v61.py` 完全忽略 config.yml，使用硬编码常量

#### 6. 输出格式不统一
- `beian_query_final.py` 的 Excel 有 15 列
- `beian_query_v61.py` 的 Excel 只有 9 列
- `beian_batch_query.py` 的 Excel 有 7 列
- 同一个 skill 输出格式应该统一

#### 7. 废旧脚本未清理
- `beian_query.py` (v1, 435行) — 已被 final/v61 取代
- `beian_query_optimized.py` (757行) — 已被 final 取代
- `beian_query_smart.py` (644行) — 已被 final 取代
- `alias_expander.py` (209行) — 功能已整合到名称扩展器
- `name_discoverer.py` (225行) — 功能已整合
- 这些文件增加了理解成本和维护负担

#### 8. 命名不一致
- 有的文件用 `beian_query_final.py`，有的用 `beian_query_v61.py`
- SKILL.md 说 v6.1 是最新版，但文档中推荐使用 `beian_query_final.py`
- `org_naming_rules.py` 被 SKILL.md 列为核心模块，但 v61 脚本并没有 import 它

### 🟢 轻微问题

#### 9. 文档与代码不一致
- SKILL.md 声称 v6.1 整合了 org-naming-conventions，但 `beian_query_v61.py` 使用的是硬编码常量而非 `org_naming_rules.py`
- 文件结构图中列出 `beian_query_v61.py` 为"主查询脚本"，但 SKILL.md 快速开始部分推荐的是 `beian_query_final.py`

#### 10. 日志管理
- 多个脚本各自定义 `log()` 函数
- 没有使用 Python 标准 logging 模块
- 日志格式在不同脚本中略有差异

#### 11. 缺少类型注解完整性
- 部分函数有类型注解，部分没有
- 返回类型不一致（有的返回 `List[Dict]`，有的返回 `Dict[str, List]`）

#### 12. setup.sh 的问题
- `--quiet` 模式下安装失败不会显示错误信息
- 没有检查磁盘空间
- 没有验证 ONNX 模型文件是否存在

## 三、优化方案

### 3.1 提取公共模块
创建 `lib/` 目录，提取所有共享代码：
- `lib/icp_client.py` — ICP 服务管理（启动、检查、重试）
- `lib/config.py` — 统一配置加载
- `lib/name_expander.py` — 统一名称扩展器
- `lib/output.py` — 统一输出（Excel、domains.txt）
- `lib/logger.py` — 统一日志

### 3.2 清理废旧脚本
- 保留: `beian_query.py`（主入口，调用 lib）, `beian_batch_query.py`（批量入口）
- 删除: `beian_query_final.py`, `beian_query_optimized.py`, `beian_query_smart.py`, `beian_query_v61.py`, `alias_expander.py`, `name_discoverer.py`
- 保留: `org_naming_rules.py`（作为命名规则参考文档）

### 3.3 统一错误处理
- 所有 API 调用使用统一的重试装饰器
- 区分可重试错误（网络超时、限流）和不可重试错误（参数错误）
- 所有异常都记录到日志

### 3.4 配置验证
- 启动时验证 config.yml 的必要字段
- 对超出范围的配置值给出警告并使用默认值

## 四、已实施的优化

### 4.1 代码架构重构（v7.0）
- 提取 `lib/` 共享库，消除 6 个脚本的代码重复
- 统一配置管理、日志、输出格式、错误处理

### 4.2 模糊查询优化（核心改进）
**问题**: 短名称（如"百度"）扩展出 168 个候选，全是全国各地考试院名称，20 个验证名额全部浪费。

**修复**: 
- 语义分类：识别公司/考试院/大学类型
- 优先级排序：公司后缀(p1) > 中间词+后缀(p2) > 考试院/大学(p3)
- 早停机制：连续 5 个无结果则提前停止

**效果对比**:
| 关键词 | 优化前候选 | 优化后候选 | 验证前20中的有效候选 |
|--------|-----------|-----------|-------------------|
| 百度 | 168(全考试院) | 67(全公司) | 16个公司名 ✅ |
| 腾讯 | 168(全考试院) | 67(全公司) | 16个公司名 ✅ |
| 阿里云 | 168(全考试院) | 16(全公司) | 16个公司名 ✅ |
| 清华大学 | 1(仅自身) | 15(加城市) | 14个大学名 ✅ |
| 北京XX考试院 | 9 | 120(换地名+后缀) | 全部考试院 ✅ |

## 五、优先级排序

| 优先级 | 问题 | 工作量 |
|--------|------|--------|
| P0 | 提取公共模块消除重复 | 大 |
| P0 | 统一错误处理和重试机制 | 中 |
| P1 | 清理废旧脚本 | 小 |
| P1 | 统一输出格式 | 小 |
| P2 | 配置验证 | 小 |
| P2 | 文档与代码同步 | 小 |
| P3 | 完善类型注解 | 小 |
