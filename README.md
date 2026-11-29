# 🌍 随机地球 · 每日国际新闻（Cloudflare Pages 零成本版）

一个 3D 地球随机降落坐标、阅读当地正在发生的新闻的网页。**完全静态、0 元公网部署**，
无需服务器、无需云数据库、无需密钥。

- **前端**：单页 `index.html`（three.js + globe.gl 3D 夜景地球）
- **数据**：GDELT 全球事件库（免费无密钥），由 GitHub Actions 每 30 分钟抓取 → 生成 `events.json` → 提交回仓库
- **托管**：Cloudflare Pages 监听仓库，数据一变就自动重新部署
- **费用**：GitHub、Cloudflare Pages 免费额度内 = **0 元/月**

---

## 一、这个版本和旧 Flask 原型有什么区别

| 项目 | 旧原型（Flask） | 本版（静态） |
|------|----------------|-------------|
| 运行方式 | 常驻 Python 服务，端口 8080 | 纯静态文件，无后端 |
| 数据抓取 | 进程内定时线程 | GitHub Actions 定时跑脚本 |
| 数据接口 | `/api/events`、`/api/daily` | 直接读 `events.json` |
| 今日坐标 | 后端按日期种子抽取 | 前端按日期种子抽取（效果一致） |
| 托管成本 | 需一台常 online 的机器 | Cloudflare Pages 免费 |
| 公网访问 | 需公网 IP / 内网穿透 | 自带 `*.pages.dev` 域名 |

功能（随机降落、飞行动画、光点着色、附近新闻聚合、浏览器端中文翻译）全部保留。

---

## 二、部署步骤（约 10 分钟）

### 前提
- 一个 **GitHub 账号**（免费）。若还没有：https://github.com/signup
- 一个 **Cloudflare 账号**（免费）：https://dash.cloudflare.com/sign-up

### 第 1 步：把项目推到 GitHub

```bash
# 1. 解压本 zip，进入目录
cd globe-news-static

# 2. 初始化并推送（把 <你的用户名> 换成自己的）
git init
git add .
git commit -m "init: 随机地球静态版"
git branch -M main
git remote add origin https://github.com/<你的用户名>/globe-news.git
git push -u origin main
```

> 提示：在 GitHub 网页上 `New repository` 建一个空仓库（不要勾选 README），
> 会得到上面这段带仓库地址的命令，直接照抄即可。

### 第 2 步：开启 GitHub Actions 写权限

1. 打开仓库 → **Settings** → 左侧 **Actions** → **General**
2. 找到 **Workflow permissions**，选 **Read and write permissions**
3. 勾选 **Allow GitHub Actions to create and approve pull requests**（可选）
4. **Save**

> 这一步必须做，否则脚本提交 events.json 会被拒绝（403）。

### 第 3 步：连接 Cloudflare Pages

1. Cloudflare 控制台 → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**
2. 选择 GitHub → 授权 → 选中刚才的 `globe-news` 仓库
3. 构建配置（**关键，照填**）：
   - **Framework preset**：`None`
   - **Build command**：留空
   - **Build output directory**：`/`（根目录，index.html 所在层）
   - **Root directory**：`/`
4. **Save and Deploy**，等约 1 分钟，得到网址 `https://globe-news-<随机>.pages.dev`

### 第 4 步：（可选）立即触发一次抓取

进入仓库 **Actions** 标签 → 左侧选「更新 GDELT 全球事件」→ **Run workflow**。
之后它会自动每 30 分钟跑一次，无需再管。

### 第 5 步：（可选）绑定自己的域名

Cloudflare Pages 项目 → **Custom domains** → **Set up a custom domain** →
填入你拥有的域名（在 Cloudflare 托管的域名可一键解析），HTTPS 证书自动签发。

---

## 三、文件说明

```
globe-news-static/
├── index.html                       # 前端单页（globe.gl 3D 地球 + 交互 + 翻译）
├── events.json                      # 数据文件（由脚本生成/更新，前端直接读取）
├── scripts/
│   └── fetch_events.py              # GDELT 抓取解析脚本（纯标准库，无依赖）
├── .github/
│   └── workflows/
│       └── update-events.yml        # 定时工作流：抓取 → 提交 events.json
└── README.md                        # 本文档
```

---

## 四、常见问题 / 调整

- **数据多久更新一次？** GDELT 本身约 15 分钟发布一批，且有 ~15–20 分钟延迟。
  Actions 每 30 分钟跑，页面数据实际延迟约 30–60 分钟。
- **想改更新频率**：编辑 `.github/workflows/update-events.yml` 里的 `cron`（如 `* * * * *` 每小时的整点写法请用 `'0 * * * *'`）。注意 GitHub 定时任务在整点高峰可能延迟数分钟。
- **想改保留事件上限**：改 `update-events.yml` 里的 `--max 8000`。
- **想改回看槽数**：改 `--slots 8`（每槽 15 分钟）。数值越大越能容忍漏跑，但每次下载越多。
- **国内访问偏慢**：`*.pages.dev` 在国内速度不稳定；绑定一个已备案的自有域名并走 Cloudflare 可改善，但仍受国际链路影响。若追求国内速度，需换成国内对象存储 + CDN（会产生少量费用），本方案主打零成本。
- **中文翻译**：在浏览器端调用 `translate.googleapis.com`，国内网络可能失败；失败时自动显示英文原文，不影响其他功能。
- **为什么看不到 dailyBtn / 数据？** 打开浏览器开发者工具（F12）看 Console 与 Network，确认 `events.json` 能加载；本地直接用 `file://` 打开会因跨域限制失败，请用 HTTP 方式预览：`python3 -m http.server` 后访问 `http://localhost:8000`。

---

## 五、费用说明

| 服务 | 免费额度 | 本项目用量 | 费用 |
|------|---------|-----------|------|
| GitHub Actions | 公开仓库 2000 分钟/月 | 约 48 次 × 1 分钟 ≈ 48 分钟 | 0 元 |
| Cloudflare Pages | 100 GB 流量/月、无限请求 | 个人访问量远低于限额 | 0 元 |
| GDELT 数据 | 完全免费、无需密钥 | — | 0 元 |

> 只要仓库保持公开（public），以上全部免费。私有仓库 Actions 也有 2000 分钟免费额度，同样够用。
