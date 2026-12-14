# Contributing / 参与贡献

欢迎贡献！最有价值的贡献是**新增或修复数据源**——资讯源的页面结构经常变，某个板块扒不到时，修好它就是大功一件。

Contributions are welcome. The most valuable ones are **new or fixed
data sources**: source pages change often, and repairing a broken
section helps every user.

## 怎么贡献 / How

1. Fork 本仓库，在分支上改。/ Fork and branch.
2. 新增数据源：写一个 `xxx(limit)` 函数返回条目列表，再写一个
   `_xxx_section(lines)` 把条目拼进 digest，最后挂到对应的
   `digest_*` 函数里。参考现有的 `_weibo_section`。
   Add a source: an `xxx(limit)` fetcher, an `_xxx_section(lines)`
   renderer, and hook it into a `digest_*` function. See
   `_weibo_section` for the pattern.
3. 单个数据源失败不能拖垮整份 digest：section 函数内部自己
   try/except，失败时静默跳过或留一句提示。
   A failing source must never break the whole digest: catch
   exceptions inside the section renderer.
4. 不要把任何 token、私人配置、个人数据提交进仓库。
   Never commit tokens, private config, or personal data.
5. 提交前跑 `python3 -m py_compile bot.py` 确认语法通过。
   Run `python3 -m py_compile bot.py` before submitting.
6. 开 Pull Request，说明改了什么、怎么验证的。
   Open a PR describing the change and how you verified it.

## 报告问题 / Reporting issues

数据源失效、翻译异常、部署问题都可以开 Issue，请附上 bot 日志里
相关的一行（注意先抹掉任何 token）。
