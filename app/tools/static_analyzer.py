"""Deterministic static analyzer (AST + regex security rules) for Python code."""

from __future__ import annotations

import ast
import re
from typing import Any

SECRET_PATTERN = re.compile(
    r"""(?i)\b\w*(password|passwd|secret|api_key|token)\s*=\s*['"][^'"]{4,}['"]"""
)
SQL_FSTRING_PATTERN = re.compile(
    r"""(?i)f['"]\s*(select|insert|update|delete)\b.*\{.*\}"""
)
DANGEROUS_CALL_PATTERN = re.compile(r"""\b(eval|exec)\s*\(|subprocess\.\w+\(.*shell\s*=\s*True""")


def run_static_analysis(parsed_files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run fast deterministic checks on parsed diff files before invoking LLMs."""
    findings: list[dict[str, Any]] = []

    for f in parsed_files:
        filename = f.get("filename", "unknown")
        for item in f.get("added_lines", []):
            line_no = item["line"]
            content = item["content"]

            if SECRET_PATTERN.search(content):
                findings.append({
                    "severity": "P0",
                    "category": "static",
                    "filename": filename,
                    "line": line_no,
                    "title": "静态规则命中：疑似硬编码敏感凭证",
                    "description": f"第 {line_no} 行匹配硬编码密钥/密码模式。",
                    "suggestion": "改用环境变量或安全密钥管理服务注入。",
                })

            if SQL_FSTRING_PATTERN.search(content):
                findings.append({
                    "severity": "P0",
                    "category": "static",
                    "filename": filename,
                    "line": line_no,
                    "title": "静态规则命中：SQL f-string 拼接注入风险",
                    "description": f"第 {line_no} 行疑似通过 f-string 拼接 SQL 查询。",
                    "suggestion": "改用数据库驱动提供的参数化查询占位符。",
                })

            if DANGEROUS_CALL_PATTERN.search(content):
                findings.append({
                    "severity": "P0",
                    "category": "static",
                    "filename": filename,
                    "line": line_no,
                    "title": "静态规则命中：高危代码/命令执行调用",
                    "description": f"第 {line_no} 行存在 eval/exec 或 subprocess(shell=True) 调用。",
                    "suggestion": "避免动态执行不受信任输入，subprocess 使用参数列表并设置 shell=False。",
                })

    return findings


def verify_python_fix(fixed_code: str) -> tuple[bool, str]:
    """Verify generated Python fix has valid syntax and no remaining P0 static issues."""
    if not fixed_code.strip():
        return False, "生成的修复代码为空。"

    try:
        ast.parse(fixed_code)
    except SyntaxError as exc:
        return False, f"Python 语法校验失败（L{exc.lineno}）: {exc.msg}"

    if SECRET_PATTERN.search(fixed_code):
        return False, "修复后的代码仍包含硬编码敏感凭证。"
    if SQL_FSTRING_PATTERN.search(fixed_code):
        return False, "修复后的代码仍包含 SQL f-string 拼接注入风险。"
    if DANGEROUS_CALL_PATTERN.search(fixed_code):
        return False, "修复后的代码仍包含高危 eval/exec 或 shell=True 调用。"

    return True, ""
