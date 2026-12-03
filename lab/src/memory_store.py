from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from vi_text import find_known_locations, normalize_text, split_sentences

PROFILE_FIELDS = {
    "name": "Tên", "location": "Nơi ở hiện tại", "profession": "Nghề nghiệp hiện tại",
    "response_style": "Style trả lời mong muốn", "interests": "Mối quan tâm kỹ thuật",
    "favorite_drink": "Đồ uống yêu thích", "favorite_food": "Món ăn yêu thích", "pet": "Thú cưng",
}


def estimate_tokens(text: str) -> int:
    text = (text or "").strip()
    return 0 if not text else max(1, (len(text) + 3) // 4)


@dataclass
class UserProfileStore:
    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        raw = str(user_id or "").strip()
        if not raw or raw in {".", ".."} or "/" in raw or "\\" in raw or ":" in raw or "\x00" in raw:
            raise ValueError("unsafe user id")
        slug = re.sub(r"[^\w.-]+", "_", raw, flags=re.UNICODE).strip("._")
        if not slug:
            raise ValueError("unsafe user id")
        root = self.root_dir.resolve()
        path = (root / slug / "User.md").resolve()
        if not path.is_relative_to(root):
            raise ValueError("user path escapes profile root")
        return path

    def read_text(self, user_id: str) -> str:
        path = self.path_for(user_id)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        content = self.read_text(user_id)
        if not search_text or search_text not in content:
            return False
        self.write_text(user_id, content.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        path = self.path_for(user_id)
        return path.stat().st_size if path.exists() else 0


def _profile_items(profile: str) -> dict[str, str]:
    result = {}
    for line in profile.splitlines():
        match = re.match(r"^- \*\*(.+?)\*\*: (.*)$", line.strip())
        if match:
            result[match.group(1)] = match.group(2)
    return result


def _upsert(profile: str, key: str, value: str) -> str:
    items = _profile_items(profile)
    items[key] = value
    return "# User profile\n\n" + "\n".join(f"- **{k}**: {v}" for k, v in items.items()) + "\n"


def extract_profile_updates(message: str) -> dict[str, str]:
    text = normalize_text(message)
    low = text.casefold()
    # Negated or hypothetical claims are not updates; parse explicit correction clauses below.
    if "chỉ là câu đùa" in low or "chỉ là nơi đi họp" in low or "chỉ là nơi" in low:
        if "nghề" in low or "product manager" in low:
            # Retain only the explicitly affirmed current profession, if present.
            m = re.search(r"nghề (?:của mình )?(?:vẫn là|là) ([\w -]+?)(?:[,.]|$)", text, re.I)
            return {"Nghề nghiệp hiện tại": m.group(1).strip()} if m else {}
        return {}
    if "?" in text:
        return {}
    updates: dict[str, str] = {}

    # Name
    m = re.search(r"\b(?:mình|tôi) tên là ([\wÀ-ỹ][\wÀ-ỹ .'-]*?)(?:[,.!]|$)", text, re.I)
    if m:
        updates["Tên"] = m.group(1).strip()

    # Current location, using the affirmed location in correction phrases.
    locations = find_known_locations(text)
    if locations:
        correction = re.search(r"(?:giờ|hiện (?:tại )?|thực ra|chuyển sang)\s+(?:mình\s+)?(?:đang\s+)?(?:sống|ở|làm việc ở)\s+(?:tại\s+)?([^,.]+)", text, re.I)
        negated = re.search(r"(?:không còn|chứ không còn)\s+(?:ở|sống ở)\s+([^,.]+)", text, re.I)
        if correction:
            found = find_known_locations(correction.group(1))
            if found:
                updates["Nơi ở hiện tại"] = found[0][0]
        elif negated and len(locations) > 1:
            old = normalize_text(negated.group(1)).casefold()
            updates["Nơi ở hiện tại"] = next((loc for loc, _ in locations if loc.casefold() not in old), locations[0][0])
        elif re.search(r"(?:mình ở|đang ở|sống ở|đang sống ở|hiện ở)\s+", text, re.I):
            updates["Nơi ở hiện tại"] = locations[0][0]

    # Profession; ignore jocular/hypothetical alternatives and accept explicit present-tense claims.
    if not ("chỉ là câu đùa" in low or "hay là chuyển sang" in low):
        m = re.search(r"(?:đang làm|làm nghề|nghề nghiệp(?: thì)?(?: của mình)?(?: vẫn là| là)|nghề(?: của mình)?(?: vẫn là| là)|(?:giờ|hiện tại)\s+(?:mình\s+)?chuyển sang)\s+(?:là\s+)?([\w][\w .+/-]*?)(?:\s+(?:cho|tại|với|và|còn)|[,.!]|$)", text, re.I)
        if m:
            candidate = m.group(1).strip()
            if re.search(r"\b(engineer|developer|manager|designer|analyst|teacher|researcher|student|nurse|doctor|architect)\b", candidate, re.I):
                updates["Nghề nghiệp hiện tại"] = candidate

    # Stable preferences and interests, with cues that distinguish profile facts from transient plans.
    patterns = [
        ("Style trả lời mong muốn", r"(?:trả lời|giải thích)[^.!?]{0,80}(?:ngắn gọn|3 bullet|bullet ngắn)[^.!?]*"),
        ("Mối quan tâm kỹ thuật", r"(?:quan tâm(?: nhiều)? đến|thích)\s+([^.!?]*(?:Python|AI|MLOps|RAG)[^.!?]*)"),
        ("Đồ uống yêu thích", r"(?:đồ uống yêu thích là|vẫn uống|thích uống)\s+([^,.!?]+)"),
        ("Món ăn yêu thích", r"(?:món ăn yêu thích là|món ruột là|thích ăn)\s+([^,.!?]+)"),
        ("Thú cưng", r"(?:nuôi (?:một bé|một con|bé)?\s*|con)\s*(corgi|mèo|chó)\b[^,.!?]*"),
    ]
    for key, pattern in patterns:
        m = re.search(pattern, text, re.I)
        if m:
            updates[key] = normalize_text(m.group(0) if key == "Style trả lời mong muốn" else m.group(1) if m.lastindex else m.group(0))
    return updates


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    items = []
    for message in messages:
        content = normalize_text(message.get("content", ""))
        if not content:
            continue
        # Preserve informative statements, truncate each to avoid summary growth.
        content = content[:240]
        item = f"{message.get('role', 'user')}: {content}"
        if item not in items:
            items.append(item)
    return "\n".join(items[-max_items:])


@dataclass
class CompactMemoryManager:
    threshold_tokens: int
    keep_messages: int
    state: dict[str, dict[str, object]] = field(default_factory=dict)

    def append(self, thread_id: str, role: str, content: str) -> None:
        state = self.state.setdefault(thread_id, {"messages": [], "summary": "", "compactions": 0})
        messages = state["messages"]
        messages.append({"role": role, "content": content})
        full = str(state["summary"]) + "\n" + "\n".join(m["content"] for m in messages)
        if estimate_tokens(full) > self.threshold_tokens and len(messages) > self.keep_messages:
            split = max(1, len(messages) - max(0, self.keep_messages))
            old, recent = messages[:split], messages[split:]
            previous = str(state["summary"])
            new_summary = summarize_messages(old, max_items=6)
            summary_items = [x for x in (previous + "\n" + new_summary).splitlines() if x.strip()]
            # Keep the earliest note (often a stable fact) plus the latest five notes.
            if len(summary_items) > 6:
                summary_items = [summary_items[0], *summary_items[-5:]]
            state["summary"] = "\n".join(summary_items)
            state["messages"] = recent
            state["compactions"] = int(state["compactions"]) + 1

    def context(self, thread_id: str) -> dict[str, object]:
        state = self.state.get(thread_id, {"messages": [], "summary": "", "compactions": 0})
        return {"messages": [dict(m) for m in state["messages"]], "summary": str(state["summary"]), "compactions": int(state["compactions"])}

    def compaction_count(self, thread_id: str) -> int:
        return int(self.state.get(thread_id, {}).get("compactions", 0))
