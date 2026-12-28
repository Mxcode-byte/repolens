# RepoLens：开源软件仓库演化分析与工程质量审计工具

RepoLens 以 git 仓库为输入，自动完成**提交历史采集 → 演化指标计算 → Python 代码静态审计 → 图表与报告生成 → 网页复核**的完整流程。工具的实现方式取自大连理工大学《开源软件基础》课程讲义（[`zhileiren/open-lecture-notes`](https://github.com/zhileiren/open-lecture-notes)）讲授的 Git、requests 与 BeautifulSoup、sqlite3 与 CSV/JSON、pandas 与 matplotlib、ast 与 libcst、Flask 等知识点；默认实证对象为 [`pallets/flask`](https://github.com/pallets/flask)。

## 研究问题

| 编号 | 问题 | 对应指标 |
| --- | --- | --- |
| RQ1 | 仓库的提交活动呈现怎样的时间节律？ | 月度提交数、累计净增源码行、活跃月比例、星期×小时分布、月份分布 |
| RQ2 | 变更量真实落在人工维护的源文件上，还是落在构建产物上？ | 文件五分类（源文件/示例数据/构建产物/媒体资产/其他）、体积占比、变更触碰占比、逐年构成 |
| RQ3 | 提交信息与作者归属的质量如何？ | 信息长度、单词型比例、语义类别、词汇熵、身份归一化、巴士因子、基尼系数 |
| RQ4 | 维护重心与代码资产处于什么水平？ | 变更热点、单元生命周期、圈复杂度、风险写法、第三方开源库覆盖、发版节律与渠道一致性 |

## 主要功能

- **数据采集**：调用 git 原生命令读取提交元数据、逐文件增删行数（`--numstat`）与 HEAD 文件清单，二进制文件单独标记；`git for-each-ref` 读取版本标签。
- **持久化**：SQLite 三表（`commits` / `changes` / `files`），支持重复查询与标注类别。
- **演化指标**：月度/年度活动、作者归属、文件五分类、变更热点、时间节律、提交信息质量、单元生命周期、源码规模增长、发版节律。
- **发布渠道核对**：用 requests + BeautifulSoup 抓取 PyPI simple 索引页，与版本标签比对，给出标签覆盖率与索引覆盖率，并缓存为 `pypi_index.json`。
- **代码审计**：基于标准库 `ast` 计算 McCabe 圈复杂度；基于 `libcst` 检测裸 `except`、通配符导入、可变默认参数、`eval/exec`、`os.system`、TODO 残留；按本地模块与标准库清单区分第三方依赖。
- **结果呈现**：10 张 matplotlib 图表、单文件 HTML 仪表盘、Markdown 摘要、JSON 指标、CSV 明细，以及 Flask 复核看板。

## 安装

```powershell
python -m pip install -r requirements.txt
# 或安装为可执行包
python -m pip install -e .
```

依赖：Python ≥ 3.10、flask、requests、beautifulsoup4、libcst、matplotlib、numpy、pandas；测试另需 pytest、pytest-cov。

## 快速开始

```powershell
# 采集仓库并生成全套结果（--pypi 触发一次索引页核对，缺省不联网）
python -m repolens scan --repo D:\repos\flask --out docs\analysis --pypi flask

# 只对 Python 代码做静态审计
python -m repolens audit --repo D:\repos\flask

# 启动复核看板（默认 127.0.0.1:5000）
python -m repolens serve --out docs\analysis --port 5000
```

未安装为包时，先设置源码路径：PowerShell 用 `$env:PYTHONPATH="$PWD\src"`，Linux Shell 用 `export PYTHONPATH=$PWD/src`。

## 输出目录

```
docs/analysis/
├── metrics.json        # 全部演化指标（含 releases 与 pypi 两组）
├── code_audit.json     # 逐文件代码审计结果
├── summary.md          # 关键结论摘要
├── dashboard.html      # 单文件仪表盘
├── repolens.sqlite     # 采集结果数据库
├── pypi_index.json     # 索引页缓存（--pypi 时生成）
├── data/               # commits.csv / changes.csv / files.csv / monthly.csv
└── figures/            # fig01 ~ fig10
```

## 指标定义

| 指标 | 定义 |
| --- | --- |
| 活跃月比例 | 有提交的月份数 / 首末提交覆盖的自然月数 |
| 变更触碰次数 | 某文件在多少个“提交-文件”记录中出现，反映维护频率而非体量 |
| 构建产物变更占比 | 类别为 derived 的触碰次数 / 全部触碰次数 |
| 身份归一化 | 以邮箱小写为主键合并姓名变体，避免把同一个人算成多个贡献者 |
| 巴士因子 | 按提交量降序累计到 50% 所需的作者数，衡量关键人依赖 |
| 基尼系数 | 作者提交量分布的不均衡程度，0 为完全均衡 |
| 词汇熵 | 提交信息词元的香农熵，越低表示用词越单一 |
| 圈复杂度 | 判定节点数 + 1（McCabe），阈值 5 标记需要关注的函数 |
| 标签覆盖率 | 版本标签中能在索引页找到的比例 |
| 索引覆盖率 | 索引页版本中能在标签里找到的比例 |

文件五分类规则见 `src/repolens/taxonomy.py`：路径模式优先于扩展名，`__pycache__`、`htmlcov`、锁文件（`*.lock`）等统一记为构建产物；`slides*.pdf` 视为产物，其他 PDF 视为外部资料资产。

## 目录结构

```
repolens/
├── src/repolens/
│   ├── taxonomy.py    # 文件分类与重命名路径展开
│   ├── gitdata.py     # git 采集
│   ├── store.py       # SQLite 持久层
│   ├── metrics.py     # 演化指标
│   ├── codeaudit.py   # ast + libcst 代码审计
│   ├── releases.py    # 版本标签与发版节律
│   ├── netdata.py     # 索引页抓取与渠道核对
│   ├── framing.py     # pandas 汇总与 CSV 导出
│   ├── charts.py      # 图表
│   ├── report.py      # Markdown / HTML 报告
│   ├── webapp.py      # Flask 复核看板
│   └── cli.py         # 命令行入口
├── tests/             # 43 个单元与集成测试
├── docs/analysis/     # 对 pallets/flask 的实测输出
├── docs/figures/      # 架构图
└── pyproject.toml
```

## 测试

```powershell
python -m pytest -q --cov=repolens
```

当前 43 个用例全部通过，语句覆盖率 91%（1403 条语句、遗漏 130 条）。测试用 `tests/conftest.py` 中的夹具构造临时 git 仓库，覆盖采集、分类、指标、审计、发版、渠道、存储、出图与看板全链路，不依赖网络。

## 实测结果摘要（pallets/flask，末次提交 2026-10-30）

| 指标 | 数值 |
| --- | --- |
| 提交数 / 时间跨度 | 5566 / 16.57 年（2010-04-06 至 2026-10-30） |
| 活跃月份 | 195 / 199，活跃月均 28.54 次提交 |
| 受控文件 / 源文件 | 236 / 225 |
| 源文件触碰占比 / 体积占比 | 97.89% / 65.27% |
| 作者 | 897 个姓名串 → 873 个邮箱身份，前二 54.87%，巴士因子 2，基尼 0.8227 |
| 提交信息 | 均长 41.75 字符，单词型 0.4%，词汇熵 8.748 bit |
| Python 代码 | 83 个文件、18392 行、1462 个函数，最大圈复杂度 27 |
| 发版 | 60 个标签，中位间隔 28.8 天，标签覆盖率 100% |

## 团队与分工

| 姓名 | 学号 | 角色 | 分工 |
| --- | --- | --- | --- |
| 肖明希 | 待填 | 组长 | 架构、采集、指标、报告全文 |
| 待填 | 待填 | 组员 | 静态审计与测试用例 |
| 待填 | 待填 | 组员 | 发布渠道与网页呈现 |
| 待填 | 待填 | 组员 | 数据处理与文档 |

## 参考文献

- McCabe T J. A complexity measure[J]. IEEE Transactions on Software Engineering, 1976, SE-2(4): 308-320.
- Kalliamvakou E, Gousios G, Blincoe K, et al. The promises and perils of mining GitHub[C]//Proceedings of the 11th Working Conference on Mining Software Repositories. 2014: 92-101.
- Semantic Versioning 2.0.0. https://semver.org/
- libcst 文档. https://libcst.readthedocs.io/
- Python 3 文档：ast 模块. https://docs.python.org/3/library/ast.html

## 许可

MIT License，见 `LICENSE`。
