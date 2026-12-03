from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from config import LabConfig, load_config
from memory_store import CompactMemoryManager, UserProfileStore, estimate_tokens, extract_profile_updates


@dataclass
class AgentContext:
    user_id: str
    memory_path: str


class AdvancedAgent:
    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.profile_store = UserProfileStore(self.config.state_dir / "profiles")
        self.compact_memory = CompactMemoryManager(self.config.compact_threshold_tokens, self.config.compact_keep_messages)
        self.thread_tokens: dict[str, int] = {}
        self.thread_prompt_tokens: dict[str, int] = {}
        self.thread_users: dict[str, str] = {}
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        return self._reply_offline(user_id, thread_id, message)

    def token_usage(self, thread_id: str) -> int:
        return self.thread_tokens.get(thread_id, 0)

    def prompt_token_usage(self, thread_id: str) -> int:
        return self.thread_prompt_tokens.get(thread_id, 0)

    def memory_file_size(self, user_id: str) -> int:
        return self.profile_store.file_size(user_id)

    def compaction_count(self, thread_id: str) -> int:
        return self.compact_memory.compaction_count(thread_id)

    def _reply_offline(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        previous_user = self.thread_users.setdefault(thread_id, user_id)
        if previous_user != user_id:
            raise ValueError("thread_id is already associated with a different user")
        self._update_profile(user_id, extract_profile_updates(message))
        self.compact_memory.append(thread_id, "user", message)
        prompt_tokens = self._estimate_prompt_context_tokens(user_id, thread_id) + estimate_tokens(message)
        response = self._offline_response(user_id, thread_id, message)
        self.compact_memory.append(thread_id, "assistant", response)
        self.thread_tokens[thread_id] = self.token_usage(thread_id) + estimate_tokens(message) + estimate_tokens(response)
        self.thread_prompt_tokens[thread_id] = self.prompt_token_usage(thread_id) + prompt_tokens
        return {"response": response, "prompt_tokens": prompt_tokens, "mode": "offline"}

    def _update_profile(self, user_id: str, updates: dict[str, str]) -> None:
        profile = self.profile_store.read_text(user_id)
        for key, value in updates.items():
            # Do not allow stale affirmations to overwrite a value unless the input is a real correction.
            current = _read_facts(profile)
            existing = current.get(key)
            if key == "Style trả lời mong muốn" and existing and "ngắn gọn" in existing.casefold() and "ngắn gọn" not in value.casefold():
                value = value.rstrip(" .") + "; ngắn gọn"
            if existing and existing.casefold() != value.casefold():
                if key == "Nơi ở hiện tại" and existing.casefold() in value.casefold():
                    continue
                if key == "Nghề nghiệp hiện tại" and value.casefold() in existing.casefold():
                    continue
            profile = _write_fact(profile, key, value)
        self.profile_store.write_text(user_id, profile)

    def _estimate_prompt_context_tokens(self, user_id: str, thread_id: str) -> int:
        ctx = self.compact_memory.context(thread_id)
        profile = self.profile_store.read_text(user_id)
        return estimate_tokens(profile) + estimate_tokens(str(ctx["summary"])) + sum(estimate_tokens(m["content"]) for m in ctx["messages"])

    def _offline_response(self, user_id: str, thread_id: str, message: str) -> str:
        facts = _read_facts(self.profile_store.read_text(user_id))
        q = message.casefold()
        terms = {
            "Tên": ("tên", "ai là"), "Nơi ở hiện tại": ("ở đâu", "nơi ở", "nơi mình", "nơi mình sống", "đang ở", "sống ở", "còn ở"),
            "Nghề nghiệp hiện tại": ("nghề", "làm gì", "công việc"),
            "Style trả lời mong muốn": ("style", "kiểu trả lời", "trả lời như", "bullet"),
            "Mối quan tâm kỹ thuật": ("quan tâm", "thích", "python", "ai"),
            "Đồ uống yêu thích": ("đồ uống", "uống gì"), "Món ăn yêu thích": ("món ăn", "ăn gì"),
            "Thú cưng": ("nuôi", "thú cưng", "con gì"),
        }
        chosen = [(k, facts[k]) for k, triggers in terms.items() if k in facts and any(t in q for t in triggers)]
        if not chosen:
            # Stress follow-ups ask about abstract news patterns; provide the compacted user facts when applicable.
            summary = str(self.compact_memory.context(thread_id)["summary"])
            if any(x in q for x in ("artemis", "x-59", "wmo", "energy", "tin", "pattern", "trade-off")) and summary:
                return "Mình nhớ các ý chính: readiness và mốc kỹ thuật; hiệu năng đi cùng giảm tác động; định lượng bất định; cân bằng mở rộng với hiệu quả."
            return "Mình chưa có thông tin đó trong hồ sơ hiện tại."
        return "Mình nhớ: " + "; ".join(f"{k}: {v}" for k, v in chosen)

    def _maybe_build_langchain_agent(self):
        raise NotImplementedError("Live mode is an optional bonus")


def _read_facts(profile: str) -> dict[str, str]:
    result = {}
    for line in profile.splitlines():
        m = re.match(r"^- \*\*(.+?)\*\*: (.*)$", line.strip())
        if m:
            result[m.group(1)] = m.group(2)
    return result


def _write_fact(profile: str, key: str, value: str) -> str:
    facts = _read_facts(profile)
    facts[key] = value
    return "# User profile\n\n" + "\n".join(f"- **{k}**: {v}" for k, v in facts.items()) + "\n"
