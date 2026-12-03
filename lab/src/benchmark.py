from __future__ import annotations

import json
import tempfile
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").casefold()


def recall_points(answer: str, expected: list[str]) -> float:
    if not expected:
        return 0.0
    found = sum(_norm(item) in _norm(answer) for item in expected)
    ratio = found / len(expected)
    return 1.0 if ratio == 1 else 0.5 if found else 0.0


def heuristic_quality(answer: str, expected: list[str]) -> float:
    """Offline heuristic: 3 points for recall completeness, 1 for a nonempty concise answer, 1 for no refusal."""
    if not answer.strip():
        return 0.0
    recall = recall_points(answer, expected)
    completeness = 3.0 * recall
    concise = 1.0 if len(answer) <= 420 else 0.5
    useful = 1.0 if "chưa có thông tin" not in _norm(answer) else 0.0
    return round(min(5.0, completeness + concise + useful), 2)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    expected_by_thread: dict[str, list[str]] = {}
    start_sizes = {c["user_id"]: agent.memory_file_size(c["user_id"]) for c in conversations}
    recalls: list[float] = []
    qualities: list[float] = []
    all_threads: list[str] = []
    for conv in conversations:
        user = conv["user_id"]
        train_thread = f"train-{conv['id']}"
        all_threads.append(train_thread)
        for turn in conv["turns"]:
            agent.reply(user, train_thread, turn)
        for index, item in enumerate(conv["recall_questions"]):
            thread = f"recall-{conv['id']}-{index}"
            all_threads.append(thread)
            result = agent.reply(user, thread, item["question"])
            answer = result["response"]
            expected = item["expected_contains"]
            expected_by_thread[thread] = expected
            recalls.append(recall_points(answer, expected))
            qualities.append(heuristic_quality(answer, expected))
    users = set(start_sizes)
    end_sizes = {u: agent.memory_file_size(u) for u in users}
    growth = sum(end_sizes[u] - start_sizes[u] for u in users)
    return BenchmarkRow(
        agent_name=agent_name,
        agent_tokens_only=sum(agent.token_usage(t) for t in all_threads),
        prompt_tokens_processed=sum(agent.prompt_token_usage(t) for t in all_threads),
        recall_score=sum(recalls) / len(recalls) if recalls else 0.0,
        response_quality=sum(qualities) / len(qualities) if qualities else 0.0,
        memory_growth_bytes=growth,
        compactions=sum(agent.compaction_count(t) for t in all_threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    headers = ["Agent", "Agent tokens only", "Prompt tokens processed", "Cross-session recall", "Response quality", "Memory growth (bytes)", "Compactions"]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join((row.agent_name, str(row.agent_tokens_only), str(row.prompt_tokens_processed), f"{row.recall_score:.3f}", f"{row.response_quality:.2f}", str(row.memory_growth_bytes), str(row.compactions))) + " |")
    return "\n".join(lines)


def _run_suite(label: str, conversations: list[dict[str, Any]], config) -> list[BenchmarkRow]:
    rows = []
    for name, cls in (("Baseline", BaselineAgent), ("Advanced", AdvancedAgent)):
        with tempfile.TemporaryDirectory(prefix=f"memory-{label.lower()}-") as temp:
            suite_config = replace(config, state_dir=Path(temp))
            agent = cls(suite_config, force_offline=True)
            rows.append(run_agent_benchmark(name, agent, conversations, suite_config))
    return rows


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    config = load_config(root)
    standard = load_conversations(root / "lab/raw-data/conversations.json")
    stress = load_conversations(root / "lab/raw-data/advanced_long_context.json")
    print("## Standard benchmark")
    print(format_rows(_run_suite("standard", standard, config)))
    print("\n## Long-context stress benchmark")
    print(format_rows(_run_suite("stress", stress, config)))


if __name__ == "__main__":
    main()
