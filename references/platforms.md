# beian-skill 平台详细步骤

## 企查查 (qcc.com)
⚠️ 需要登录

1. 打开 `https://www.qcc.com/`
2. 搜索框填入目标名称/域名
3. 点击搜索
4. 查找"ICP备案"字段
5. 截图保存

## 爱企查 (aiqicha.baidu.com)
⚠️ 需要登录

1. 打开 `https://aiqicha.baidu.com/`
2. 搜索框填入目标名称/域名
3. 点击搜索
4. ⚠️ 需要登录才能查看详情
5. 截图保存

## 天眼查 (tianyancha.com)
⚠️ 需要登录

1. 打开 `https://www.tianyancha.com/`
2. 搜索框填入目标名称/域名
3. 点击搜索
4. 查找"ICP备案"字段
5. 截图保存

## ICP备案官网 (beian.gov.cn)
✅ 无需登录

1. 打开 `https://beian.gov.cn/`
2. 选择"域名查询"或"主办单位查询"
3. 填入目标信息
4. 输入验证码
5. 提交查询
6. 截图保存结果

## 百度搜索语法
✅ 无需登录

```
site:beian.gov.cn+目标名称
site:beian.gov.cn+目标域名
```

示例：`site:beian.gov.cn+baidu.com`

## 截图命名规范

```
/tmp/openclaw/{日期}_beian_{平台}.png
```

示例：`/tmp/openclaw/2026-04-02_beian_企查查.png`

⚠️ 注意：必须保存到 `/tmp/openclaw/` 才能通过飞书发送

## 完整自动化命令（无头模式）

```bash
# 启动 xvfb 虚拟显示器
pkill -9 -f "Xvfb :99" 2>/dev/null
Xvfb :99 -screen 0 1920x1080x24 > /dev/null 2>&1 &
sleep 1

# 使用Chrome无头模式截图
google-chrome --headless --disable-gpu --no-sandbox \
  --screenshot=/tmp/openclaw/$(date +%Y-%m-%d)_beian_企查查.png \
  "https://www.qcc.com/"

# 等待10秒
sleep 10

# 爱企查
google-chrome --headless --disable-gpu --no-sandbox \
  --screenshot=/tmp/openclaw/$(date +%Y-%m-%d)_beian_爱企查.png \
  "https://aiqicha.baidu.com/"

# 关闭xvfb
pkill -9 -f "Xvfb :99"
```
