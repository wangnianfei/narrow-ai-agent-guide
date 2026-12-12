#!/usr/bin/env python3
"""
最小化控制变量对照实验复现脚本：
固定相同的两份测试文件 (scores.csv + calc.py) 与完全一致的 Prompt，
分别复制到独立隔离目录中，用于对比不同智能体 Harness 的真实输出与架构差异。

用法示例：
  python3 demo/harness_bench/run_bench.py --prepare ./tmp_bench
  # 然后可分别在不同目录运行（需本机已安装对应 CLI）：
  #   Pi:          pi -p --mode json --no-session --model deepseek/deepseek-flash --thinking off "<PROMPT>"
  #   OpenClaw:    openclaw agent exec --cwd <dir> --model deepseek/deepseek-flash --thinking off --json "<PROMPT>"
  #   Claude Code: claude -p --output-format stream-json --verbose --permission-mode acceptEdits -- "<PROMPT>"
  #   Codex:       codex exec --skip-git-repo-check --ephemeral --approve-for-me --json "<PROMPT>"
  #   Antigravity: agy --output-format stream-json --mode auto -p="<PROMPT>"
"""

import argparse
import shutil
from pathlib import Path

PROMPT = (
    "请检查当前目录下的 scores.csv 和 calc.py，找出并修复 calc.py 里的计算 bug，"
    "运行验证后用中文给我一份简洁的修复结论（包含正确结果）。"
)

AGENTS = ["pi", "openclaw", "claude", "codex", "agy"]


def prepare(out_dir: Path) -> None:
    here = Path(__file__).resolve().parent
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    for agent in AGENTS:
        d = out_dir / agent
        d.mkdir()
        shutil.copy2(here / "scores.csv", d / "scores.csv")
        shutil.copy2(here / "calc.py", d / "calc.py")
    print(f"已准备 5 个完全一致的隔离测试目录：{out_dir}")
    print(f"统一测试 Prompt：\n  {PROMPT}")


def main() -> None:
    parser = argparse.ArgumentParser(description="准备多智能体同输入控制变量实验目录")
    parser.add_argument("--prepare", type=Path, default=Path("/tmp/narrow_agent_harness_bench"))
    args = parser.parse_args()
    prepare(args.prepare)


if __name__ == "__main__":
    main()
