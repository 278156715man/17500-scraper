# 17500 论坛推荐抓取（福彩3D 百位）

抓取乐彩论坛两位楼主的福彩3D 百位推荐，并把结果汇总成 CSV / JSON，可由 GitHub Actions 定时自动运行并提交回仓库。

## 抓取对象

| 作者 | 类型 | 帖子 tid | 说明 |
| --- | --- | --- | --- |
| 小乖鱼 | 百位杀三码 | 12308979 | 每期排除百位 3 个号码 |
| 一帆顺风 | 百位五胆 | 10840942 | 每期给出百位 5 个胆码 |

## 输出文件

- `data/recommend.csv`：明细汇总表（UTF-8-SIG，Excel 直接打开不乱码），含百位、是否命中、判定
- `data/backtest.csv`：命中率回测汇总（已开奖期数 / 命中 / 错误 / 命中率）
- `data/recommend.json`：结构化数据（明细 + 回测汇总）

字段（明细）：`期号 / 作者 / 类型 / 推荐号 / 开奖号 / 百位 / 是否命中 / 判定 / 帖子tid`

## 命中判定口径

- **杀三码**：开奖百位不在被杀的 3 个号码里 → 命中（对）
- **五胆**：开奖百位在给出的 5 个胆码里 → 命中（对）
- 未开奖期号不计入命中率统计。

## 本地运行

```bash
pip install -r requirements.txt
python scraper.py
```

## 部署到 GitHub

### 1. 新建仓库
在 GitHub 新建一个仓库（公开或私有均可），假设仓库地址：
`https://github.com/<你的用户名>/17500-scraper.git`

### 2. 本地初始化并推送

```bash
cd 17500-scraper

git init
git add .
git commit -m "feat: 抓取两位楼主百位推荐"

git branch -M main
git remote add origin https://github.com/<你的用户名>/17500-scraper.git
git push -u origin main
```

> 推送私有仓库时，GitHub 已不支持账号密码，需用 **Personal Access Token (PAT)** 作为密码；或使用 SSH 远程地址。

### 3. 定时自动运行
推送后，`.github/workflows/scrape.yml` 会被识别：

- 默认每天 UTC `1:10`、`13:10`（即北京时间 09:10、21:10）各跑一次；
- 也可在仓库 **Actions** 页面手动点击 **Run workflow** 触发；
- 运行后自动把更新的 `data/` 提交回仓库。

### 4. 调整定时频率
编辑 `.github/workflows/scrape.yml` 里的 `cron`（UTC 时间）。例如每天北京时间 20:00 跑一次，对应 UTC 12:00：

```yaml
- cron: "0 12 * * *"
```

## 抓取要点（实现说明）

- 页面编码为 **GBK**，脚本按 GBK 解码。
- 五胆号码中夹有 `<font color="Red">` 标签，先去标签再提取数字。
- 未开奖期号开奖号留空。
- 空响应 / 被限流时自动重试 3 次。

## DNS 绕过说明（重要）

在 GitHub Actions 云端 Runner 上，`bbs.17500.cn` 会被 DNS 污染解析到 `127.0.0.1`，导致连接被拒。脚本通过打补丁 `socket.getaddrinfo`，把域名固定直连到真实服务器 IP（`scraper.py` 里的 `HOST_IP`），TLS 的 Host/SNI 仍用原域名。

- 若站点更换服务器 IP，只需更新 `scraper.py` 中的 `HOST_IP`。
- 该直连方式下已关闭证书校验（`verify=False`），仅用于抓取公开页面。

## 免责声明

本项目仅用于个人数据分析与技术练习。彩票为随机事件，历史推荐记录不代表任何预测能力，**不构成购彩建议**，请理性对待。
