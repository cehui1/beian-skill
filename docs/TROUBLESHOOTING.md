# beian-skill 故障排查指南

## 一、快速诊断流程

```
遇到问题?
│
├─ 查询无结果
│   ├─ 关键词问题 → 见"二-1"
│   └─ 扩展问题 → 见"二-2"
│
├─ 服务启动失败
│   ├─ 端口占用 → 见"三-1"
│   └─ 依赖缺失 → 见"三-2"
│
├─ 被拦截/限流
│   └─ 见"四"
│
├─ 验证码失败
│   └─ 见"五"
│
└─ Excel导出失败
    └─ 见"六"
```

---

## 二、查询无结果

### 2.1 关键词问题

**症状:**
```
精确查询返回0条，模糊查询也返回0条
```

**排查步骤:**

```
Step 1: 检查关键词是否正确
├── 正确的完整名称: "天津市教育招生考试院"
├── 错误的简写: "天津考试院" (需模糊查询)
└── 检查是否有错别字

Step 2: 尝试直接查询工信部官网
├── 访问: https://beian.miit.gov.cn
├── 手动查询相同关键词
└── 确认工信部有数据

Step 3: 检查查询类型
├── 网站: 输入域名或单位名
├── APP: 输入应用名称
└── 小程序: 输入小程序名称
```

**解决方案:**

| 问题 | 解决方案 |
|------|----------|
| 关键词太短 | 尝试"天津考试院"→"天津市教育招生考试院" |
| 关键词有错别字 | 修正后重新查询 |
| 工信部无数据 | 确认该单位确实有备案 |

### 2.2 扩展问题

**症状:**
```
关键词"天津考试院"扩展后验证都返回0条
```

**排查步骤:**

```
Step 1: 查看扩展日志
├── 日志位置: output/{目标}/beian/query.log
├── 查找: "候选:" 或 "验证:"
└── 确认扩展出了哪些候选

Step 2: 手动验证扩展
├── 扩展结果: ["天津市教育招生考试院", "天津教育招生考试院", ...]
└── 逐个在工信部官网验证

Step 3: 检查扩展规则
├── 位置: ICP_query/config.yml
├── name_expansion.suffixes.exam
└── 确认包含"教育招生考试院"
```

**解决方案:**

```bash
# 1. 查看扩展结果
python3 -c "
import sys
sys.path.insert(0, 'scripts')
from beian_query_final import ConfigNameExpander, load_config
config = load_config()
e = ConfigNameExpander('天津考试院', config)
print(e.expand())
"

# 2. 手动验证某个扩展
curl "http://localhost:16181/query/web?search=天津市教育招生考试院&pageNum=1&pageSize=10"

# 3. 如扩展规则缺失，手动添加
# 编辑 ICP_query/config.yml
name_expansion:
  suffixes:
    exam:
      - 教育招生考试院  # 确认存在
```

---

## 三、服务启动失败

### 3.1 端口占用

**症状:**
```
ICP系统启动失败
错误: 端口 16181 已被占用
```

**排查步骤:**

```bash
# 1. 检查端口占用
lsof -i :16181

# 2. 查看占用进程
ps aux | grep icpApi

# 3. 检查是否有其他服务占用
netstat -tlnp | grep 16181
```

**解决方案:**

```bash
# 方法1: 终止旧进程
pkill -f icpApi.py
sleep 2

# 方法2: 更换端口
# 编辑 ICP_query/config.yml
system:
  port: 16182  # 改用其他端口

# 方法3: 杀死占用进程
kill -9 <PID>
```

### 3.2 依赖缺失

**症状:**
```
ModuleNotFoundError: No module named 'aiohttp'
ImportError: No module named 'yaml'
```

**排查步骤:**

```bash
# 1. 检查Python版本
python3 --version  # 需要 3.8+

# 2. 检查已安装的依赖
pip3 list | grep -E "aiohttp|yaml|jinja2"

# 3. 查看requirements.txt
cat ICP_query/requirements.txt
```

**解决方案:**

```bash
# 方法1: 自动安装
cd beian-skill
bash setup.sh

# 方法2: 手动安装
pip3 install -r ICP_query/requirements.txt

# 方法3: 逐个安装
pip3 install aiohttp aiohttp-jinja2 jinja2 PyYAML ujson requests openpyxl cachetools numpy Pillow
```

**requirements.txt内容:**
```
aiohttp>=3.8.0
aiohttp-jinja2>=0.15.0
jinja2>=3.0.0
PyYAML>=6.0
ujson>=5.0.0
requests>=2.27.0
openpyxl>=3.0.0
cachetools>=5.0.0
numpy>=1.21.0
Pillow>=9.0.0
```

---

## 四、被拦截/限流

### 4.1 创宇盾拦截

**症状:**
```
{"code": 500, "message": "当前访问疑似黑客攻击"}
```

**原因:**
- 同一IP请求过于频繁
- 数据中心IP被识别
- 请求模式异常

**解决方案:**

```bash
# 方案1: 等待恢复(5-30分钟)
echo "等待5-30分钟后重试"

# 方案2: 重启服务更换会话
pkill -f icpApi.py
cd ICP_query && python3 icpApi.py &

# 方案3: 使用代理
# 编辑 ICP_query/config.yml
proxy:
  tunnel:
    url: "http://your-proxy:port"

# 方案4: 使用IPv6(如果有)
proxy:
  local_ipv6_pool:
    enable: true
    pool_num: 88
```

### 4.2 限流(429)

**症状:**
```
{"code": 429, "message": "Too Many Requests"}
```

**解决方案:**

```bash
# 增加请求间隔
# 编辑 ICP_query/config.yml
name_expansion:
  request_interval: 3.0  # 从1.5增加到3.0
  max_retries: 5         # 增加重试次数

# 批量查询使用阶梯间隔
name_expansion:
  batch_mode:
    intervals: [15, 20, 25, 30, 30]  # 更保守的间隔
```

---

## 五、验证码失败

### 5.1 验证码识别超时

**症状:**
```
验证码处理超时
获取token失败
```

**排查步骤:**

```bash
# 1. 检查ONNX模型是否存在
ls -la ICP_query/model_data/

# 2. 检查模型文件
# isma.onnx - 滑块小图模型
# ibig.onnx - 背景大图模型

# 3. 测试验证码识别
python3 -c "
from ymicp import beian
import asyncio
b = beian()
success, msg = asyncio.run(b.check_img())
print(f'结果: {success}, {msg}')
"
```

**解决方案:**

```yaml
# 方案1: 关闭验证码(不推荐，成功率降低)
captcha:
  enable: false

# 方案2: 保存失败验证码分析
captcha:
  enable: true
  save_failed_img: true
  save_failed_img_path: ./failed_captcha

# 方案3: 增加重试次数
captcha:
  retry_times: 15  # 从10增加到15
```

### 5.2 滑块匹配失败

**症状:**
```
滑块匹配失败：未找到缺口
```

**原因:**
- 验证码图片变化
- 网络延迟导致超时
- ONNX模型版本过旧

**解决方案:**

```bash
# 1. 查看失败图片
ls -la failed_captcha/isma/
ls -la failed_captcha/ibig/

# 2. 手动分析失败原因
# isma = 滑块小图
# ibig = 背景大图

# 3. 更新模型(如果有新版本)
# 替换 ICP_query/model_data/ 下的 .onnx 文件
```

---

## 六、Excel导出失败

### 6.1 openpyxl未安装

**症状:**
```
ModuleNotFoundError: No module named 'openpyxl'
```

**解决方案:**

```bash
pip3 install openpyxl
```

### 6.2 文件权限问题

**症状:**
```
PermissionError: [Errno 13] Permission denied
```

**解决方案:**

```bash
# 检查目录权限
ls -la output/

# 修改权限
chmod 755 output/

# 或删除后重新创建
rm -rf output/{目标}
mkdir -p output/{目标}
```

### 6.3 路径过长

**症状:**
```
OSError: [Errno 36] File name too long
```

**原因:**
- 目标名称过长
- 导致文件路径超过系统限制

**解决方案:**

```python
# 在代码中使用简短路径
target_short = target[:50]  # 截断过长名称
```

---

## 七、网络问题

### 7.1 连接超时

**症状:**
```
requests.exceptions.ConnectionError: Connection refused
```

**排查步骤:**

```bash
# 1. 检查服务是否运行
ps aux | grep icpApi

# 2. 检查端口监听
netstat -tlnp | grep 16181

# 3. 检查防火墙
iptables -L -n
```

### 7.2 DNS解析失败

**症状:**
```
requests.exceptions.DNSError: Name or service not known
```

**解决方案:**

```bash
# 1. 检查DNS配置
cat /etc/resolv.conf

# 2. 使用IP直接访问
# 编辑 /etc/hosts
echo "127.0.0.1 localhost" >> /etc/hosts

# 3. 更换DNS服务器
echo "nameserver 8.8.8.8" >> /etc/resolv.conf
```

---

## 八、日志分析

### 8.1 服务日志

```bash
# 查看服务日志
tail -f ICP_query/logs/ymicp.log

# 或实时输出
cd ICP_query && python3 -u icpApi.py
```

### 8.2 查询日志

```bash
# 查询日志位置
cat output/{目标}/beian/query.log
```

### 8.3 日志级别

```yaml
# config.yml
log:
  output_console: true  # 输出到控制台
  save_log: true      # 保存到文件
  dir: logs           # 日志目录
  level: INFO         # DEBUG/INFO/WARNING/ERROR
```

---

## 九、常见错误代码

| 错误码 | 含义 | 解决方案 |
|--------|------|----------|
| 0 | 成功 | - |
| 102 | 不支持的查询类型 | 检查type参数 |
| 122 | 工信部服务器异常 | 等待后重试 |
| 200 | 成功 | - |
| 405 | 不允许的查询内容 | 检查prohibit_suffix |
| 429 | 请求过于频繁 | 增加间隔 |
| 500 | 服务器错误/拦截 | 等待5-30分钟 |

---

## 十、诊断命令汇总

```bash
# 1. 检查服务状态
ps aux | grep icpApi
curl http://localhost:16181/

# 2. 检查端口占用
lsof -i :16181
netstat -tlnp | grep 16181

# 3. 检查Python环境
python3 --version
pip3 list | grep -E "aiohttp|yaml|openpyxl"

# 4. 检查配置文件
cat ICP_query/config.yml | python3 -m yaml.safe_load

# 5. 检查日志
tail -50 ICP_query/logs/ymicp.log
cat output/{目标}/beian/query.log

# 6. 测试API
curl "http://localhost:16181/query/web?search=test&pageNum=1&pageSize=10"

# 7. 重启服务
pkill -f icpApi.py
sleep 2
cd ICP_query && python3 icpApi.py &

# 8. 完整重装
cd beian-skill
bash setup.sh
```
