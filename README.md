# cn-news-digest-bot · 中文资讯聚合 Telegram Bot

一个自托管的 Telegram 资讯机器人：发一个中文口令，它现扒现发一份
全中文资讯精选。英文标题自动翻译成中文，单个数据源挂掉不影响整份
digest。主人锁定模式——只有你能用，陌生人发消息一律无视。

A self-hosted Telegram news bot: send a Chinese keyword and get a
fresh, all-Chinese news digest. English headlines are auto-translated,
and a failing source never breaks the whole digest. Owner-locked:
only you can use it; strangers are ignored.

## 功能 / Features

- 🌍 国际大事：BBC / 半岛电视台 / 德国之声 RSS，交错去重、标题译中文
- 🐙 GitHub 趋势：今日 / 本周 / 本月榜，含语言与新增 star 数
- 🤖 AI 板块：Hacker News AI 热帖、Hugging Face 今日论文与热门模型
- 🐦 X 热议：美国区趋势话题
- 🔥 全网热榜：微博热搜、百度热搜、B站热门视频、V2EX 热门
- 🏙️ 天气：你配置城市的 3 天预报（Open-Meteo，免 key）
- 🔒 主人锁定：首个 `/start` 绑定主人（或用 `OWNER_CHAT_ID` 指定）
- 🛡️ 健壮：轮询指数退避重试、401 自动退出、守护脚本 5 秒拉起、
  token 绝不进日志、翻译结果本地缓存

## 口令 / Commands

| 口令 | 内容 |
|---|---|
| `新闻` | 全份精选：国际大事 + GitHub 日/周榜 + X 热议 + 微博热搜 + AI + 科技头条 + V2EX |
| `国际` | 国际大事（BBC / 半岛电视台 / 德国之声） |
| `GitHub` | GitHub 趋势日 / 周 / 月榜 |
| `AI` | AI 热帖 + 今日论文 + 热门模型 |
| `X` | X 美国区趋势话题 |
| `热榜` | 微博热搜 + 百度热搜 + B站热门 + V2EX |
| `天气` | 配置城市 3 天天气 |

## 快速开始 / Quick start

1. 在 Telegram 找 [@BotFather](https://t.me/BotFather)，发 `/newbot`
   建一个 bot，拿到 token。
2. 安装依赖并配置：

```bash
git clone https://github.com/zhoushuren2186/cn-news-digest-bot.git
cd cn-news-digest-bot
pip install -r requirements.txt
cp .env.example .env   # 编辑 .env，填入 TELEGRAM_BOT_TOKEN
set -a; source .env; set +a
python3 bot.py
```

3. 在 Telegram 打开你的 bot，发 `/start` 绑定主人，再发「新闻」
   试试。

> 注意：bot 需要能访问 Telegram API 以及各数据源站点；在中国大陆
> 部署通常需要代理出网。

## 配置 / Configuration

全部走环境变量，见 [.env.example](.env.example)：

| 变量 | 说明 |
|---|---|
| `TELEGRAM_BOT_TOKEN` | 必填，BotFather 给的 token |
| `OWNER_CHAT_ID` | 可选。你的 chat id；不填则首个 `/start` 的人成为主人 |
| `CITY_NAME` / `CITY_LAT` / `CITY_LON` / `CITY_TZ` | 天气城市（默认杭州） |
| `DATA_DIR` | 状态与翻译缓存目录（默认 `./data`） |

## 数据源 / Data sources

| 板块 | 来源 |
|---|---|
| 国际大事 | BBC、Al Jazeera、DW 的公开 RSS |
| GitHub 趋势 | github.com/trending 页面 |
| AI 热帖 / 科技头条 | Hacker News 官方 API |
| AI 论文 / 热门模型 | Hugging Face 公开 API |
| X 热议 | getdaytrends.com 美国区趋势页 |
| 微博 / 百度热搜 | 各自公开热搜接口 |
| B站热门 | Bilibili 公开 API |
| V2EX 热门 | V2EX 公开 API |
| 天气 | Open-Meteo 免费 API |
| 英译中 | Google Translate 公开端点（带本地缓存） |

所有数据源均为公开页面/接口，抓取频率为「用户发口令时才抓一次」，
不对源站造成持续压力。请遵守各源站的使用条款。

## 部署 / Deployment

守护脚本（崩溃 5 秒自动重启，单例防重复）：

```bash
set -a; source .env; set +a
nohup bash run_bot.sh > supervisor.log 2>&1 &
```

或用 systemd（`/etc/systemd/system/cn-news-digest-bot.service`）：

```ini
[Unit]
Description=cn-news-digest-bot
After=network-online.target

[Service]
WorkingDirectory=/opt/cn-news-digest-bot
EnvironmentFile=/opt/cn-news-digest-bot/.env
ExecStart=/usr/bin/python3 bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

## FAQ

**陌生人能用我的 bot 吗？** 不能。主人锁定后，其他人发任何消息
都不会有回复。建议在 BotFather 里把 bot 设为不加入群组。

**某个板块突然没了？** 数据源页面改版时该板块会静默跳过，其余
板块照常。欢迎开 Issue 或 PR 修数据源，见
[CONTRIBUTING.md](CONTRIBUTING.md)。

**翻译准吗？** 机器翻译，只求看懂大意；每条都附原文链接，点进去
看原文。

**token 安全吗？** token 只从环境变量读取，日志里做脱敏处理，
状态文件只存 chat id 与消息 offset。切勿把 `.env` 提交到仓库。

## 贡献 / Contributing

见 [CONTRIBUTING.md](CONTRIBUTING.md)。最欢迎的是新增/修复数据源。

## License

[MIT](LICENSE)
