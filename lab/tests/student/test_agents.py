from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import CompactMemoryManager, UserProfileStore


def make_config(tmp_path: Path):
    base = load_config(Path(__file__).resolve().parents[3])
    return replace(base, state_dir=tmp_path / "state", compact_threshold_tokens=100, compact_keep_messages=2)


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path / "profiles")
    assert store.read_text("alice") == ""
    path = store.write_text("alice", "# User\n\nNơi ở: Huế")
    assert path.exists() and store.read_text("alice").endswith("Huế")
    assert store.edit_text("alice", "Huế", "Đà Lạt")
    assert "Đà Lạt" in store.read_text("alice") and "Huế" not in store.read_text("alice")
    assert not store.edit_text("alice", "không có", "x")
    assert store.read_text("bob") == ""


def test_compact_trigger(tmp_path: Path) -> None:
    manager = CompactMemoryManager(threshold_tokens=80, keep_messages=2)
    manager.append("a", "user", "Fact bảo toàn: Ngọc An. " + "chi tiết " * 35)
    manager.append("a", "assistant", "Đã ghi nhận. " * 20)
    manager.append("a", "user", "tin gần đây một")
    manager.append("a", "assistant", "tin gần đây hai")
    context = manager.context("a")
    assert context["compactions"] > 0
    assert len(context["messages"]) <= 2
    assert "Ngọc An" in context["summary"]
    assert manager.compaction_count("b") == 0


def test_cross_session_recall(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    advanced = AdvancedAgent(config, force_offline=True)
    advanced.reply("alice", "learn", "Mình tên là Lan Anh. Mình đang sống ở Nha Trang.")
    restarted = AdvancedAgent(config, force_offline=True)
    result = restarted.reply("alice", "fresh", "Tên mình và nơi mình đang sống là gì?")["response"].casefold()
    assert "lan anh" in result and "nha trang" in result
    baseline = BaselineAgent(config, force_offline=True)
    baseline.reply("alice", "learn", "Mình tên là Lan Anh.")
    assert "lan anh" not in baseline.reply("alice", "fresh", "Mình tên gì?")["response"].casefold()


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    for index in range(30):
        text = ("Bối cảnh phần mềm dài dùng để đo tải prompt. " * 12) + str(index)
        baseline.reply("reader", "long", text)
        advanced.reply("reader", "long", text)
    assert advanced.compaction_count("long") > 0
    assert advanced.prompt_token_usage("long") < baseline.prompt_token_usage("long")
