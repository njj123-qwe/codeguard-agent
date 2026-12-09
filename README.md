# CodeGuard-Agent：基于 LangGraph 的自动化代码审查与修复助手

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-purple.svg)](https://github.com/langchain-ai/langgraph)
[![FastAPI](https://img.shields.io/badge/FastAPI-SSE-009688.svg)](https://fastapi.tiangolo.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B.svg)](https://streamlit.io/)

**CodeGuard-Agent** 是一个面向 DevOps / PR Review 场景的工程级 Multi-Agent 代码审查与自动修复系统。项目基于 **LangGraph** 状态机编排，完整实现了**静态预检 → 多维度并行审查（Fan-out / Fan-in）→ Pydantic 结构化定级 → 自动修复与 AST 反思自检循环 → Human-in-the-Loop 人工审批 → SQLite 持久化断点续传 → FastAPI SSE 流式输出 & Streamlit 工作台**。

---

## 一、系统架构（LangGraph 状态机）

```mermaid
flowchart TD
    START([开始: 输入 Git Diff]) --> parse_diff[parse_diff<br/>解析 Diff 与变更行]
    parse_diff --> static_check[static_check<br/>静态规则与正则预检]

    static_check --> sec[security_reviewer<br/>安全审查 Agent]
    static_check --> perf[performance_reviewer<br/>性能审查 Agent]
    static_check --> logic[logic_reviewer<br/>逻辑与规范审查 Agent]

    sec --> aggregate[aggregate_report<br/>Reducer 聚合 + 去重 + 风险评分]
    perf --> aggregate
    logic --> aggregate

    aggregate -->|无 P0/P1 高危问题| export_report[export_report<br/>生成最终报告]
    aggregate -->|存在 P0/P1 高危问题| gen_fix[generate_fix<br/>生成修复代码与 Unified Patch]

    gen_fix --> verify_fix[verify_fix<br/>反思节点: AST 语法 + 安全规则校验]
    verify_fix -->|校验不通过且重试 < 2| gen_fix
    verify_fix -->|校验通过或达重试上限| human_review[human_approval<br/>interrupt 人工审批]

    human_review -->|revise: 附意见打回重写| gen_fix
    human_review -->|approve / reject| export_report
    export_report --> END([结束])
```

---

## 二、核心技术亮点

1. **并行多专家审查（Fan-out / Fan-in + State Reducer）**
   - `static_check` 同时扇出到 `security_reviewer`、`performance_reviewer`、`logic_reviewer` 三个专业 Agent 并行执行，降低端到端延迟。
   - 状态字段 `raw_issues` 使用 `Annotated[list[dict], operator.add]` 作为 Reducer，保证并发节点安全追加结果而互不覆盖。
2. **结构化输出（Structured Output）**
   - 基于 Pydantic Schema（`CodeIssue`、`ReviewerOutput`、`FixProposal`）约束 LLM 输出，稳定产出严重度分级（P0/P1/P2）、行号、风险说明与修复建议。
3. **确定性工具 + 反思自检循环（Self-Correction）**
   - 审查前先走低延迟、零 Token 消耗的静态安全规则预检（硬编码凭证、SQL f-string 注入、`eval/exec`、`shell=True`）。
   - 自动生成修复代码后，通过 `verify_fix` 使用 `ast.parse` 与安全规则校验；若校验失败则携带具体报错打回 `generate_fix` 重试（内置 `max_retries` 防止死循环）。
4. **Human-in-the-Loop（人机协同审批）**
   - 在导出/应用高危修复 Patch 前，通过 LangGraph `interrupt()` 挂起执行，由人工在界面或 API 审核 Diff 后，通过 `Command(resume={"action": "approve|revise|reject", "feedback": "..."})` 恢复执行，支持**批准、附意见打回重写、拒绝**三种分支。
5. **持久化与断点续传（SQLite Checkpointer）**
   - 使用 `SqliteSaver` 按 `thread_id` 持久化每一步节点快照，服务重启后依然可以恢复挂起中的人工审批任务。
6. **工程化封装与零成本可测性**
   - 兼容 DeepSeek / 通义千问 DashScope / OpenAI 等任意 OpenAI 兼容接口；未配置 Key 时自动启用确定性 Mock 模式，方便本地学习与 CI 单元测试。
   - 提供 FastAPI SSE 实时进度流、Streamlit 可视化审查工作台、Pytest 单元测试和 Docker 部署配置。

---

## 三、快速开始

### 1. 安装依赖

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. 配置模型（可选）

复制 `.env.example` 为 `.env`，填入你的 DeepSeek / 通义千问 / OpenAI API Key（不配置也可直接用内置 Mock 模式体验完整流程）：

```env
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

### 3. 运行方式

- **方式 A：CLI 命令行演示（体验挂起与审批恢复）**
  ```bash
  python run_demo.py
  ```
- **方式 B：启动 Streamlit 交互式审查工作台**
  ```bash
  streamlit run ui/streamlit_app.py
  ```
- **方式 C：启动 FastAPI SSE 后端服务**
  ```bash
  uvicorn app.api.main:app --reload
  # 访问 Swagger 文档: http://127.0.0.1:8000/docs
  ```
- **运行单元测试**
  ```bash
  pytest -v
  ```

---

## 四、项目目录结构

```text
codeguard-agent/
├── app/
│   ├── config.py              # 环境变量与 OpenAI 兼容 LLM 工厂（DeepSeek/Qwen/Mock）
│   ├── schemas.py             # Pydantic 结构化输出模型
│   ├── tools/
│   │   ├── diff_parser.py     # Unified Git Diff 解析与本地 git diff 读取
│   │   └── static_analyzer.py # Python AST 语法校验与正则安全规则预检
│   ├── graph/
│   │   ├── state.py           # LangGraph State 与 Reducer 定义
│   │   ├── nodes.py           # 并行审查、汇总、修复、自检反思、interrupt 审批节点
│   │   └── builder.py         # StateGraph 编排、条件边与 SqliteSaver 编译
│   └── api/
│       └── main.py            # FastAPI 后端（SSE 流式进度、审批恢复、状态查询）
├── ui/
│   └── streamlit_app.py       # Streamlit 交互式代码审查与人工审批工作台
├── tests/
│   └── test_graph.py          # 覆盖图路由、自检重试、HITL 三分支与 API 的单元测试
├── examples/
│   └── sample_buggy.diff      # 内置含 SQL 注入/O(n^2)/除零异常的示例 Diff
├── run_demo.py                # 命令行端到端演示脚本
├── Dockerfile                 # 容器化部署配置
└── requirements.txt
```
