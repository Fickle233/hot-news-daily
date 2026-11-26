# 全球热点日报 · hotnews

每天早上，把微博、X、国际媒体、科技社区的当日热点抓到一处，交叉去重、分级排序，
生成一份 3 分钟读完的中文日报，自动推送到企业微信（微信里直接能看）。

不是「标题堆砌器」——它做的是**跨源共识判断**：一条新闻在几个平台同时出现，
权重就比某个野榜的第一名高；同一件事的多个说法会合并成一条，而不是刷屏三遍。

```
$ python main.py
[weibo]     抓到 10 条
[cn-news]   抓到 16 条
[x-trends]  抓到 10 条
[world-rss] 抓到 16 条
[hn]        抓到 8 条
原始条目 60 条
去重后 52 条，过滤掉 3 条
已生成 md    2026-11-27-热点日报.md（8.6 KB）
已生成 html  2026-11-27-热点日报.html（17.0 KB）
已生成 wecom 2026-11-27-企业微信版.md（7.6 KB）
推送完成 1/1 段
```

## 输出长什么样

三份文件，因为场景不同：

| 文件 | 用途 | 特点 |
|---|---|---|
| `output/日期-热点日报.md` | 存档 / 二次编辑 | 完整版，允许表格 |
| `output/日期-热点日报.html` | 阅读 / 打印 | 单文件，无外部依赖，条目可点击 |
| `output/日期-企业微信版.md` | 推送 | 禁表格、禁行首 `#`、自动分段 |

日报结构：**今日必看 10 条**（每条带原文链接）→ 国内热点 → 海外局势 →
X 全球趋势 → 科技与 AI → 市场行情 → 一句话总结，共 35～40 条。

样例见 [examples/](examples/)。

## 快速开始

需要 Python 3.10+（用到 `zoneinfo`）。

```bash
git clone https://github.com/Fickle233/hot-news-daily.git
cd hot-news-daily

python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 先不推送，只看看效果
python main.py --dry-run
```

打开 `output/` 下的 HTML 就是完整效果。

### 配推送

两条通路，任选其一，都走环境变量（模板见 `.env.example`）：

**A. 群机器人 webhook**（最省事，适合放到 CI）

```bash
export WECOM_WEBHOOK_URL="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."
python main.py --via webhook
```

在企业微信群里「群设置 → 群机器人 → 添加」即可拿到地址。

**B. wecom-cli 单聊**（本地已授权时，发给自己）

```bash
export WECOM_CHAT_ID="你的 userid"   # 不填则自动取 wecom-cli identity whoami
python main.py --via cli
```

> 个人微信没有开放的机器人接口。所谓「推到微信」，实际是推到企业微信，
> 消息会同步出现在微信里——这是唯一合规可行的通道。

### 配点评（可选）

不配也能跑，只是「今日必看」没有一句话点评、X 趋势栏保留原始热词。
配了任意 OpenAI 兼容端点，`interpret.enrich` 会补上这些编辑工作：

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.openai.com/v1"   # 可选
export OPENAI_MODEL="gpt-4o-mini"                    # 可选
python main.py
```

## 命令

```bash
python main.py                    # 抓取 -> 生成 -> 推送
python main.py --dry-run          # 只生成，不推送
python main.py --only weibo,hn    # 只跑指定源（调试用）
python main.py --date 2026-11-28  # 指定归档日期
python main.py --via webhook      # 强制走 webhook
python main.py --no-enrich        # 关掉 LLM 增强
python main.py -v                 # 详细日志（含被剔除的条目标题）
```

## 五个数据源

| # | 源 | 覆盖 | 抓取方式 | 权重 |
|---|---|---|---|---|
| 1 | 微博热搜 | 国内舆论场 | 聚合站 HTML（无官方免费 API） | 1.1 |
| 2 | 知乎 / 百度 / 新浪 / 头条 | 国内第二圈视角 | 逐平台独立页（服务端渲染） | 1.0 |
| 3 | X 全球趋势 | 海外社交温度 | 第三方镜像的 JSON-LD | 0.6 |
| 4 | BBC / Al Jazeera / WSJ / NYT | 国际硬新闻 | 官方 RSS | 1.3 |
| 5 | Hacker News | 科技 / AI | 官方页面，免鉴权 | 1.0 |

**为什么是这五个。** 微博给国内体感，国内综合榜补第二圈视角，X 给海外社交温度，
国际 RSS 给硬新闻骨架，HN 给科技线。再加源收益递减，只会拉长运行时间。

**为什么国际新闻走 RSS 而不是抓路透首页。** 路透社对无头请求返回 401，
首页方案在生产环境根本跑不动。RSS 是媒体自己提供的结构化出口，字段稳定、
不随改版失效。这是「能长期跑」而不是「能跑一次」的选择。

**为什么爬虫不写成一整块。** 每个源一个文件、独立失败。某个站改版只会让那一栏
为空，日报照常出——`fetchers/base.py` 的 `run()` 兜住了所有异常。

## 目录结构

```
热点新闻汇总/
├── main.py                      一键入口
├── config/
│   ├── sources.json             数据源、栏目条数、时区
│   └── filters.json             排除规则、加权规则、去重停用词
├── hotnews/
│   ├── models.py                NewsItem / Report
│   ├── net.py                   HTTP 封装（UA、重试、编码）
│   ├── fetchers/                五个数据源，一个源一个文件
│   ├── pipeline.py              去重 / 过滤 / 打分 / 分栏（纯函数，可单测）
│   ├── interpret.py             可选 LLM 增强
│   ├── render/                  markdown / html / wecom 三种渲染
│   ├── push/wecom.py            企业微信推送（webhook 或 CLI）
│   └── cli.py                   参数与编排
├── tests/                       33 个单测，不联网
├── docs/ARCHITECTURE.md         数据流、算法细节、扩展指南
├── examples/                    样例日报
└── .github/workflows/daily.yml  GitHub Actions 定时运行
```

## 配置

### `config/sources.json`

| 字段 | 说明 |
|---|---|
| `timezone` | 归档与触发时区，默认 `Pacific/Auckland`（GMT+13） |
| `sources[]` | 每个源一段；`enabled: false` 可临时停用 |
| `sources[].primary` / `fallback` | 主地址失败自动切备用 |
| `output.limits` | 各栏目条数上限 |
| `output.limits.mustknow_per_platform` | 「今日必看」单平台最多占几条，默认 3 |

### `config/filters.json`

| 字段 | 说明 |
|---|---|
| `exclude[]` | 命中即剔除，正则 + 原因（原因只进日志，不写进日报） |
| `exclude_exceptions[]` | 优先于 `exclude`，比如「国家队」相关保留 |
| `boost[]` | 事件类型加权，**支持负权重**压掉宣传类通稿 |
| `market_pattern` | 判定是否进「市场行情」栏 |
| `dedupe_stopwords` | 去重时额外排除的高频词，会与内置表合并 |

调筛选规则不用改代码，改 JSON 即可。想只盯 AI 和出海，把 `boost` 里 AI 的
权重调高、给其它类型写负权重就行。

## 设计取舍

**去重为什么这么保守。** 中文标题同一件事能写出四种样子，「武大教师被免职」和
「遭举报的武大女教授已被免职」字面相似度只有 0.15。所以判据是三条并列：
字面相似、字符二元组 Dice、共享稀有片段。但阈值压得很紧——把两条无关新闻合成
一条，读者会看到逻辑不通的「必看」，伤害比漏合并大得多。完整分析见
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

**去重解决不了的事要认。** 语义级重复（完全换一套说法）规则引擎认不出来，
那是 LLM 的活（`interpret.enrich`）。硬塞进正则只会越来越脆。

**企业微信 markdown 是阉割版，有三个坑。** 不支持表格（显示成竖线）、
**行首 `#` 会被当成标题导致整行消失**、单条上限 20480 字节。第三个坑真踩过：
X 趋势栏的 `#SPOMUN` 曾让整栏空白。现在 `sanitize()` 负责清洗、`validate()`
负责发送前自检，不通过就**拒绝推送**而不是发半截。

**链接标签里的 `#` 不转义。** `[#tag](url)` 不会变标题，包了反引号反而让链接失效。
这个边界被单测锁住了。

**排序是启发式的，会漏。** 规则打分能保证「热门 + 多源 + 高影响」排在前面，
但认不出「点赞长春大冬会」这类宣传口吻（已用负权重压，仍未清零）。
要真正精确，得靠 LLM 精排或人工过一遍——这是规则引擎的能力边界，
写在这里而不是藏起来。

## 定时运行

**方式一：系统 cron**（本机 / 服务器）

```cron
# 每天 09:00（机器本地时区）
0 9 * * * cd /path/to/热点新闻汇总 && /path/to/python main.py >> run.log 2>&1
```

**方式二：GitHub Actions**（已内置 `.github/workflows/daily.yml`）

在仓库 Settings → Secrets 里加 `WECOM_WEBHOOK_URL`，即可每天自动跑。
注意 cron 是 UTC：`0 20 * * *` = 新西兰夏令时 09:00；新西兰转冬令时后会变成
当地 08:00，要固定本地 9 点请用系统 cron。

**方式三：WorkBuddy 自动化**（本项目最初就是长这样）

用 Agent 的定时任务直接编排整条链路，把「必看条目必须回源核日期」这类
编辑校验也交给模型——那是纯代码做不到的部分。

## 已知限制

1. **个人微信不能直接被机器人推送**，只能走企业微信。
2. **微博无官方免费热搜 API**，靠聚合站抓取；页面改版会导致当日该源为空，
   配置里已带备用地址。聚合站的汇总页是前端渲染的，所以按平台逐页抓。
3. **X 官方 API 已收费**，用第三方镜像，数据延迟数小时，且只给「词」不给事件。
4. **语义去重做不到**，需要 LLM 或人工。
5. **规则排序会漏**，宣传通稿、标题党仍可能混入。
6. **抓取依赖对方页面结构**，这是所有爬虫类项目的固有风险，
   不过 `fetchers/` 里每个源都能被单独替换。

## 开发

```bash
# 单测（33 个，不联网，可用于 CI）
python -m unittest discover -s tests -t .

# 只看某个源的原始数据
python main.py --only hn -v --dry-run
```

加一个新数据源只要三步：新建 `fetchers/xxx.py`、类上打 `@register`、
在 `config/sources.json` 加配置。pipeline 和 render 一行都不用改，
详见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 许可

MIT，见 [LICENSE](LICENSE)。
