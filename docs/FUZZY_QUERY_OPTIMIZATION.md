# Beian-Skill 模糊查询优化方案 v2.0

> 本文档记录了v6.1版本之前的优化过程，当前主脚本为 `beian_query.py`

## 优化历史

| 版本 | 主脚本 | 说明 |
|------|---------|------|
| v6.1 | beian_query.py | 整合org-naming-conventions规则 |
| v2.0 | beian_query_optimized.py | 多引擎并行+评分（已废弃） |
| v1.0 | beian_query.py | 原始版本（已废弃） |

---

## 一、优化版本对比

| 版本 | 脚本 | 特点 |
|------|------|------|
| v6.1 | beian_query.py | **当前版本**，整合命名规则 |
| v2.0 | beian_query_optimized.py | 多引擎并行（已整合到v6.1） |

---

## 二、v6.1 新增功能

### 整合org-naming-conventions命名规则

基于组织命名四段式结构 `[行政区划]+[字号]+[行业]+[组织形式]` 自动扩展：

```
输入: "XX考试院"
输出: ["北京XX考试院", "天津XX教育考试院", "上海XX招生考试院", ...]
```

---

## 三、使用当前版本

```bash
# 主脚本
python3 scripts/beian_query.py "关键词"

# 批量脚本
python3 scripts/beian_batch_query.py targets.txt

# 测试扩展规则
python3 scripts/rules/naming.py
```

---

## 四、文件结构

```
scripts/
├── beian_query.py          # 主脚本（v6.1）
├── beian_batch_query.py     # 批量脚本
└── rules/
    └── naming.py          # 命名规则库
```
