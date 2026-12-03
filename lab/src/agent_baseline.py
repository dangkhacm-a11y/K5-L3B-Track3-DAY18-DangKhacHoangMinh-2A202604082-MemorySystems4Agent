from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config import LabConfig, load_config
from memory_store import estimate_tokens, extract_profile_updates


@dataclass
class SessionState:
    messages: list[dict[str, str]] = field(default_factory=list)
    token_usage: int = 0
    prompt_tokens_processed: int = 0


class BaselineAgent:
    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.sessions: dict[str, SessionState] = {}
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        return self._reply_offline(thread_id, message)

    def token_usage(self, thread_id: str) -> int:
        return self.sessions.get(thread_id, SessionState()).token_usage

    def prompt_token_usage(self, thread_id: str) -> int:
        return self.sessions.get(thread_id, SessionState()).prompt_tokens_processed

    def compaction_count(self, thread_id: str) -> int:
        return 0

    def memory_file_size(self, user_id: str) -> int:
        return 0

    def _reply_offline(self, thread_id: str, message: str) -> dict[str, Any]:
        state = self.sessions.setdefault(thread_id, SessionState())
        incoming = estimate_tokens(message)
        context = sum(estimate_tokens(m["content"]) for m in state.messages)
        state.prompt_tokens_processed += context + incoming
        updates = {}
        for prior in state.messages:
            if prior["role"] == "user":
                updates.update(extract_profile_updates(prior["content"]))
        response = _answer(message, updates)
        state.messages.extend(({"role": "user", "content": message}, {"role": "assistant", "content": response}))
        state.token_usage += incoming + estimate_tokens(response)
        return {"response": response, "prompt_tokens": context + incoming, "mode": "offline"}

    def _maybe_build_langchain_agent(self):
        raise NotImplementedError("Live mode is an optional bonus")


def _answer(message: str, facts: dict[str, str]) -> str:
    q = message.casefold()
    selected = []
    terms = {
        "Tên": ("tên", "ai là"), "Nơi ở hiện tại": ("ở đâu", "nơi ở", "nơi mình", "nơi mình sống", "đang ở", "sống ở", "còn ở"),
        "Nghề nghiệp hiện tại": ("nghề", "làm gì", "công việc"),
        "Style trả lời mong muốn": ("style", "kiểu trả lời", "trả lời như", "bullet"),
        "Mối quan tâm kỹ thuật": ("quan tâm", "thích", "python", "ai"),
        "Đồ uống yêu thích": ("đồ uống", "uống gì"), "Món ăn yêu thích": ("món ăn", "ăn gì"),
        "Thú cưng": ("nuôi", "thú cưng", "con gì"),
    }
    for key, triggers in terms.items():
        if key in facts and any(term in q for term in triggers):
            selected.append(f"{key}: {facts[key]}")
    return "Mình nhớ: " + "; ".join(selected) if selected else "Mình chưa có thông tin đó trong cuộc trò chuyện này."
