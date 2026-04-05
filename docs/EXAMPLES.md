# beian-skill 使用案例

## 一、成功案例

### 案例1: 完整名称查询

**场景:** 已知目标的全称

```bash
# 查询"天津市教育招生考试院"
python3 scripts/beian_query_final.py "天津市教育招生考试院"
```

**输出:**
```
[09:30:00] ▶ 查询网站: 天津市教育招生考试院
[09:30:01]   → 网站: 4条
[09:30:02] ▶ 查询APP: 天津市教育招生考试院
[09:30:03]   → APP: 1条
[09:30:04] ▶ 查询小程序: 天津市教育招生考试院
[09:30:05]   → 小程序: 2条
[09:30:06] ▶ 查询快应用: 天津市教育招生考试院
[09:30:07]   → 快应用: 0条
[09:30:08] ✅ 精确查询命中 7 条
```

**Excel结果:**
| 序号 | 主域 | 主办单位 | 备案号 | 单位性质 |
|------|------|----------|--------|----------|
| 1 | zhaokao.net | 天津市教育招生考试院 | 津ICP备10201494号-1 | 事业单位 |
| 2 | ksyj.cn | 天津市教育招生考试院 | 津ICP备10201494号-2 | 事业单位 |
| 3 | 考试研究.中国 | 天津市教育招生考试院 | 津ICP备10201494号-2 | 事业单位 |
| 4 | zhaokaonet.cn | 天津市教育招生考试院 | 津ICP备10201494号-6 | 事业单位 |

---

### 案例2: 片段名称查询

**场景:** 用户只知道部分名称"天津考试院"

```bash
python3 scripts/beian_query_final.py "天津考试院"
```

**内部流程:**
```
Step 1: 精确查询"天津考试院"
├── 网站: 0条
├── APP: 0条
├── 小程序: 0条
└── 快应用: 0条

Step 2: 启动模糊查询
├── 名称扩展: "天津考试院" 
│   └── 扩展为: ["天津市教育招生考试院", "天津教育招生考试院", ...]
│
└── 逐个验证扩展:
    ├── "天津市教育招生考试院" → 4条 ✓ (命中)
    ├── "天津教育招生考试院" → 0条
    ├── "北京教育招生考试院" → 0条
    └── ...

Step 3: 合并去重输出
```

**domains.txt内容:**
```
zhaokao.net
ksyj.cn
zhaokaonet.cn
```

---

### 案例3: 域名反查

**场景:** 已知域名，不知道主办单位

```bash
python3 scripts/beian_query_final.py "zhaokao.net"
```

**工作原理:**
1. 域名不是单位名，直接进入精确查询
2. 工信部API支持按域名反查
3. 返回该域名关联的备案信息

**输出:**
```
▶ 查询网站: zhaokao.net → 1条
✅ 精确查询命中 1 条
```

---

### 案例4: 大学查询

**场景:** 查询"清华大学"

```bash
python3 scripts/beian_query_final.py "清华大学"
```

**特点:**
- "清华大学"是完整名称，无需扩展
- 直接精确查询即可
- 验证所有类型(网站/APP/小程序/快应用)

---

### 案例5: 公司查询

**场景:** 查询"华为技术有限公司"

```bash
python3 scripts/beian_query_final.py "华为技术有限公司"
```

**特点:**
- 公司名称通常较完整
- 可能关联多个域名/APP/小程序
- 建议使用完整名称提高准确性

---

## 二、失败案例

### 案例1: 简称过于通用

**场景:** 输入"教育考试院"

```bash
python3 scripts/beian_query_final.py "教育考试院"
```

**问题:**
```
精确查询: 0条
模糊查询扩展:
├── "北京教育考试院" → 0条
├── "天津教育考试院" → 0条
├── "上海教育考试院" → 0条
├── "河北教育考试院" → 0条
└── ... (全国几十个省市区，无法确定)
```

**原因:**
- "教育考试院"前面缺少地名
- 无法确定是哪个省市的
- 扩展会生成几十个候选，都验证会触发拦截

**解决方案:**
```bash
# 使用更完整的名称
python3 scripts/beian_query_final.py "北京教育考试院"
python3 scripts/beian_query_final.py "河北省教育考试院"
```

---

### 案例2: 无备案实体

**场景:** 查询不存在的单位

```bash
python3 scripts/beian_query_final.py "一个不存在的公司12345"
```

**预期结果:**
```
精确查询: 0条
模糊查询: 0条
✅ 完成! (但无数据)
```

**说明:**
- 这是正常行为，不是bug
- 工信部确实没有这个备案

---

### 案例3: 境外/特殊备案

**场景:** 查询境外注册的公司

```bash
python3 scripts/beian_query_final.py "Google LLC"
```

**问题:**
```
精确查询: 0条
模糊查询: 0条
```

**原因:**
- 境外公司不在中国大陆备案系统
- 需要使用境外备案查询工具

---

## 三、批量查询案例

### 案例1: 从文件批量查询

**准备目标文件:**
```bash
cat > targets.txt << EOF
天津市教育招生考试院
清华大学
腾讯
北京考试院
EOF
```

**执行批量查询:**
```bash
python3 scripts/beian_batch_query.py targets.txt
```

**输出:**
```
============================================================
📋 批量ICP备案查询 - 4个目标
============================================================

[1/4] 处理: 天津市教育招生考试院
  ⏱️  等待 10 秒...
▶ 查询目标: 天津市教育招生考试院 → 7条

[2/4] 处理: 清华大学
  ⏱️  等待 15 秒...
▶ 查询目标: 清华大学 → 12条

[3/4] 处理: 腾讯
  ⏱️  等待 20 秒...
▶ 查询目标: 腾讯 → 5条

[4/4] 处理: 北京考试院
  ⏱️  等待 25 秒...
▶ 查询目标: 北京考试院 → 3条

✅ 批量查询完成
📤 Excel已保存: output/batch_query/批量备案查询结果.xlsx
📤 域名已保存: output/batch_query/all_domains.txt
```

---

### 案例2: 命令行批量指定

```bash
python3 scripts/beian_batch_query.py "天津考试院" "清华大学" "腾讯"
```

---

## 四、高级用法

### 案例1: 自定义扩展规则

**场景:** 需要查询"行政审批局"类型的单位

```yaml
# 编辑 ICP_query/config.yml
name_expansion:
  suffixes:
    exam:
      - 教育招生考试院
      - 教育考试院
      - 招生考试院
      - 行政审批局    # 新增
      - 政务服务中心  # 新增
```

**效果:**
```
输入: "天津行政审批局"
扩展: ["天津市行政审批局", "天津行政审批局", ...]
```

---

### 案例2: 调整查询间隔

**场景:** 网络较慢或需要更稳定

```yaml
# 编辑 ICP_query/config.yml
name_expansion:
  request_interval: 3.0    # 从1.5增加到3.0
  max_retries: 5          # 从3增加到5
```

---

### 案例3: 批量模式保守配置

**场景:** 大批量查询(>20个目标)

```yaml
# 编辑 ICP_query/config.yml
name_expansion:
  batch_mode:
    intervals: [20, 30, 40, 50, 60]  # 更长的间隔
    max_interval: 60
```

---

## 五、数据对接案例

### 案例1: 对接domain-skill

```bash
# 1. 先用beian-skill查询
python3 scripts/beian_query_final.py "天津市教育招生考试院"

# 2. 获取domains.txt
cat output/天津市教育招生考试院/domains.txt
# zhaokao.net
# ksyj.cn
# zhaokaonet.cn

# 3. 将domains.txt作为下游skill的输入
python3 scripts/domain_query.py output/天津市教育招生考试院/domains.txt
```

### 案例2: 批量导出后手动分析

```bash
# 1. 批量查询
python3 scripts/beian_batch_query.py targets.txt

# 2. 查看Excel
# output/batch_query/批量备案查询结果.xlsx

# 3. 查看域名列表
# output/batch_query/all_domains.txt

# 4. 复制到分析工具
cp output/batch_query/all_domains.txt /path/to/analysis/
```

---

## 六、性能参考

### 查询时间参考

| 场景 | 耗时 | 说明 |
|------|------|------|
| 精确查询(单目标) | 5-10秒 | 四类并查 |
| 模糊查询(单目标) | 20-60秒 | 扩展+验证 |
| 批量查询(10个) | 3-5分钟 | 含间隔时间 |
| 批量查询(20个) | 8-15分钟 | 含间隔时间 |

### 成功率参考

| 场景 | 成功率 | 说明 |
|------|--------|------|
| 完整名称查询 | ~95% | 直接命中 |
| 常见简称查询 | ~70% | 可扩展 |
| 特殊简称查询 | ~30% | 扩展规则不覆盖 |
| 域名反查 | ~90% | 直接命中 |

---

## 七、常见问题自检

```bash
# 1. 服务是否正常?
curl http://localhost:16181/

# 2. 配置文件是否正确?
python3 -c "import yaml; print(yaml.safe_load(open('ICP_query/config.yml')))"

# 3. 扩展是否正常?
python3 -c "
import sys
sys.path.insert(0, 'scripts')
from beian_query_final import ConfigNameExpander, load_config
config = load_config()
e = ConfigNameExpander('天津考试院', config)
print('扩展结果:', e.expand()[:5])
"

# 4. API是否可用?
curl "http://localhost:16181/query/web?search=test&pageNum=1&pageSize=5"
```
