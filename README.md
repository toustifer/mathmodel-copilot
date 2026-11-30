# mathmodel-copilot

装在 Codex 或 Claude Code 上的数学建模竞赛助手。它陪队伍走完审题、选模型、求解、检验和写论文，并用一个小工具保证**论文里的每个数字和图都能追到实际跑过的代码和数据**。

> 状态：早期版本。证据链工具有单元测试。[examples/cumcm2023-c](examples/cumcm2023-c/) 是一次真实运行的完整产物（2023 年国赛 C 题前两问，约 60 分钟，约 0.11 美元），连同做得不好的地方一起保留。

## 它和“一键出论文”有什么不同

- **关键判断由队员做。** 审题理解、模型选择都先给候选和理由，等队员确认，并记入 `decisions.md`。
- **不编造结果。** 数值在草稿里只写占位符 `{{ev:q1.rmse}}`，必须先由实际运行的脚本登记，才能渲染进终稿。
- **改了代码就知道哪些结论过期。** 工具记录脚本、数据和图的哈希，登记后被改动的结果在检查时会报错。
- **写完请另一个会话来挑错。** 数字和脚本对得上，不等于脚本算得对。终稿出来后由一个没参与求解的会话读代码、从原始数据重算，报告交队员逐条决定。一次实测的结果（找到了什么、漏了什么、误报了什么、花了多少）见 [review-experiment](examples/cumcm2023-c/review-experiment/)。

## 安装

需要 Python 3.9 及以上，以及 Codex 或 Claude Code。

```bash
git clone https://github.com/toustifer/mathmodel-copilot.git
```

把 `skills/mathmodel-copilot` 整个目录复制到：

| 工具 | 目录 |
|---|---|
| Claude Code | `~/.claude/skills/mathmodel-copilot` |
| Codex | `~/.codex/skills/mathmodel-copilot` |

Windows 上 `~` 是 `C:\Users\<用户名>`。模型接入见 [docs/model-access.md](docs/model-access.md)。

## 使用

在一个空目录里打开 Codex 或 Claude Code，把赛题和数据放进去，然后说：

```text
用 mathmodel-copilot 帮我们做这道题，先从审题开始。
```

助手会创建如下工作区，并按阶段推进，每个阶段结束时等你确认：

```text
problem/      赛题原文与审题分析
data/         附件数据
code/         一问一个脚本
results/      中间结果
figures/      图表
paper/        论文草稿，终稿输出到 paper/build/
evidence.json 结果登记簿
decisions.md  队员的决策记录
```

## 证据链工具

也可以脱离助手单独使用，只依赖 Python 标准库：

```bash
python skills/mathmodel-copilot/scripts/evidence.py init my-contest
cd my-contest

# 脚本跑通后登记结果和图
python ../skills/mathmodel-copilot/scripts/evidence.py record q1.rmse --from results/q1.json --field rmse --format .3f --source code/q1.py --input data/a.csv
python ../skills/mathmodel-copilot/scripts/evidence.py record q1.fig_fit --file figures/q1_fit.png --source code/q1.py

# 检查论文，再生成终稿
python ../skills/mathmodel-copilot/scripts/evidence.py check
python ../skills/mathmodel-copilot/scripts/evidence.py render
```

`check` 会在这些情况下报错：论文引用了未登记的结果、引用了没有来源的图、结果登记后脚本、数据、结果文件或图被改过。

## 关于竞赛规则

各赛事对 AI 工具的规定不同，且可能逐年调整。请查看当届官方通知，并按要求披露使用情况。本项目提供[使用说明模板](skills/mathmodel-copilot/references/ai-disclosure.md)，不对任何用法是否合规作判断，也不承诺获奖。

## 开发

```bash
python -m unittest discover -s tests
```

## 许可证

[MIT](LICENSE)
