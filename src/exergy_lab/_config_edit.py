"""Offset-based config edits preserve comments, formatting, and unowned values."""

from __future__ import annotations

import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import MCP_LAYERS


@dataclass
class _Value:
    start: int
    end: int
    value: Any
    members: dict[str, _Value] = field(default_factory=dict)
    trailing_comma: bool = False


def _reject_constant(text: str) -> None:
    raise ValueError(f"Invalid JSON constant {text}.")


class _JsonDocument:
    _trivia = re.compile(r"(?:[ \t\r\n]|//[^\r\n]*|/\*[\s\S]*?\*/)*")
    _comment = re.compile(r"//[^\r\n]*|/\*[\s\S]*?\*/")
    _spaces = re.compile(r"[ \t\r\n]*")
    _decoder = json.JSONDecoder(parse_constant=_reject_constant)

    def __init__(self, raw: str, *, jsonc: bool):
        self.raw = raw
        self.jsonc = jsonc
        self.pos = 0
        self.comments: list[tuple[int, int]] = []
        self.root = self._value()
        if self._peek():
            raise ValueError(f"Unexpected content at character {self.pos + 1}.")

    def _peek(self) -> str:
        trivia = self._trivia if self.jsonc else self._spaces
        end = trivia.match(self.raw, self.pos).end()
        if self.jsonc:
            self.comments.extend(
                match.span()
                for match in self._comment.finditer(self.raw, self.pos, end)
            )
        self.pos = end
        return self.raw[self.pos : self.pos + 1]

    def _eat(self, char: str) -> None:
        if self._peek() != char:
            raise ValueError(f"Expected {char!r} at character {self.pos + 1}.")
        self.pos += 1

    def _value(self) -> _Value:
        char = self._peek()
        start = self.pos
        if char not in {"{", "["}:
            value, self.pos = self._decoder.raw_decode(self.raw, self.pos)
            return _Value(start, self.pos, value)

        self.pos += 1
        close = "}" if char == "{" else "]"
        members = {}
        array = []
        trailing = False
        while self._peek() != close:
            if char == "{":
                if self._peek() != '"':
                    raise ValueError(
                        f"Expected a JSON property name at character {self.pos + 1}."
                    )
                key, self.pos = self._decoder.raw_decode(self.raw, self.pos)
                if key in members:
                    raise ValueError(
                        "Duplicate JSON property; resolve it before merging."
                    )
                self._eat(":")
                members[key] = self._value()
            else:
                array.append(self._value().value)
            if self._peek() != ",":
                break
            self.pos += 1
            if self._peek() == close:
                if not self.jsonc:
                    raise ValueError(f"Trailing comma at character {self.pos}.")
                trailing = True
                break
        self._eat(close)
        value = {k: v.value for k, v in members.items()} if char == "{" else array
        return _Value(start, self.pos, value, members, trailing_comma=trailing)


def _dump(value: Any) -> str:
    return json.dumps(value)


def _append_members(raw: str, node: _Value, entries: dict, eol: str) -> list:
    if not entries:
        return []
    close = node.end - 1
    line_start = raw.rfind("\n", 0, close) + 1
    line_prefix = raw[line_start:close]
    on_own_line = not line_prefix.strip() and line_start > node.start
    indent = line_prefix if on_own_line else ""
    offset = line_start if on_own_line else close
    delimiter = "," + eol
    block = delimiter.join(
        f"{indent}  {_dump(key)}: {_dump(value)}" for key, value in entries.items()
    )
    edits = []
    if node.members and not node.trailing_comma:
        last = next(reversed(node.members.values())).end
        edits.append((last, last, ","))
    edits.append((offset, offset, ("" if on_own_line else eol) + block + eol))
    return edits


def has_transport_conflict(entry: dict, *, expected_type: str) -> bool:
    alternate_fields = {"url", "httpUrl", "serverUrl", "sseUrl", "transport"}
    return bool(alternate_fields.intersection(entry)) or (
        "type" in entry and entry["type"] != expected_type
    )


_CACHE_BUCKET = re.compile(r"(?:archive|builds|environments|sdists)-v\d+(?:\.\d+)?$")


def _basename(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def is_cache_path(path: str | Path) -> bool:
    """A launcher recorded inside a uv cache bucket disappears when the cache clears."""
    return any(
        _CACHE_BUCKET.fullmatch(part.lower())
        for part in str(path).replace("\\", "/").split("/")
    )


def _is_own_requirement(spec: Any, layer: Any) -> bool:
    if not isinstance(spec, str):
        return False
    name = re.match(r"[A-Za-z0-9._-]+", spec.strip())
    return bool(name) and name.group(0).lower() == layer.pypi.lower()


def _is_vmcp_tail(args: list[Any]) -> bool:
    return not args or (
        len(args) == 2
        and args[0] in {"--profile", "--manifest"}
        and isinstance(args[1], str)
    )


def _known_launch(key: str, old_command: Any, old_args: Any) -> bool:
    if not isinstance(old_command, str) or not isinstance(old_args, list):
        return False
    name = _basename(old_command)
    if key == "exergy-lab-vmcp":
        if name == "exergy-lab-vmcp":
            return _is_vmcp_tail(old_args) or is_cache_path(old_command)
        if name != "uvx":
            return False
        args = (
            old_args[2:]
            if len(old_args) >= 5 and old_args[0] == "--python"
            else old_args
        )
        return (
            len(args) >= 3
            and args[0] == "--from"
            and isinstance(args[1], str)
            and bool(re.match(r"exergy-lab\b", args[1].strip(), re.IGNORECASE))
            and args[2] == "exergy-lab-vmcp"
            and _is_vmcp_tail(args[3:])
        )
    layer = next((layer for layer in MCP_LAYERS if layer.mcp_server_key == key), None)
    if layer is None:
        return False
    if name == layer.mcp_command:
        # Our console script: no arguments, or a location that cannot outlive a cache.
        return not old_args or is_cache_path(old_command)
    if name != "uvx":
        return False
    if len(old_args) == 5 and old_args[0] == "--python":
        old_args = old_args[2:]
    return (
        len(old_args) == 3
        and old_args[0] == "--from"
        and _is_own_requirement(old_args[1], layer)
        and old_args[2] == layer.mcp_command
    )


def _launcher_fields(
    key: str, old: _Value, incoming: dict, config_format: str
) -> tuple[dict, str | None]:
    expected_type = "local" if config_format == "opencode" else "stdio"
    entry = old.value
    if not isinstance(entry, dict) or has_transport_conflict(
        entry, expected_type=expected_type
    ):
        return {}, "Existing entry uses a conflicting transport or shape."
    if expected_type == "local":
        command = entry.get("command")
        if (
            isinstance(command, list)
            and command
            and _known_launch(key, command[0], command[1:])
        ):
            return {"type": "local", "command": incoming["command"]}, None
    elif _known_launch(key, entry.get("command"), entry.get("args", [])):
        return incoming, None
    return {}, "Existing command or arguments are customized; update them manually."


def edit_json_config(
    raw: str, root_key: str, incoming: dict, *, config_format: str
) -> tuple[str, list[str], dict[str, str], int]:
    if not raw.strip():
        return (
            json.dumps({root_key: incoming}, indent=2) + "\n",
            list(incoming),
            {},
            len(incoming),
        )
    jsonc = config_format in {"vscode", "opencode"}
    doc = _JsonDocument(raw, jsonc=jsonc)
    if not isinstance(doc.root.value, dict):
        raise ValueError("Expected a JSON object at the config root.")
    section = doc.root.members.get(root_key)
    eol = "\r\n" if "\r\n" in raw else "\n"
    conflicts = {}
    changed = []
    edits = []
    additions = {}
    if section is None:
        edits = _append_members(raw, doc.root, {root_key: incoming}, eol)
        changed = list(incoming)
    else:
        if not isinstance(section.value, dict):
            raise ValueError(f"Expected a JSON object at {root_key!r}.")
        for key, entry in incoming.items():
            old = section.members.get(key)
            if old is None:
                additions[key] = entry
                changed.append(key)
                continue
            fields, conflict = _launcher_fields(key, old, entry, config_format)
            if conflict:
                conflicts[key] = conflict
                continue
            missing = {}
            previous_count = len(edits)
            for name, value in fields.items():
                previous = old.members.get(name)
                if previous is None:
                    missing[name] = value
                elif previous.value != value:
                    comments = "".join(
                        raw[start:end] + eol
                        for start, end in doc.comments
                        if previous.start < start < previous.end
                    )
                    edits.append(
                        (previous.start, previous.end, comments + _dump(value))
                    )
            edits.extend(_append_members(raw, old, missing, eol))
            if previous_count != len(edits):
                changed.append(key)
        edits.extend(_append_members(raw, section, additions, eol))
    rendered = raw
    for start, end, value in reversed(sorted(edits, key=lambda edit: edit[:2])):
        rendered = rendered[:start] + value + rendered[end:]
    if edits:
        _JsonDocument(rendered, jsonc=jsonc)
    total = len(incoming) if section is None else len(section.members) + len(additions)
    return rendered, changed, conflicts, total


def atomic_write(path: Path, content: bytes, original: bytes | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".exergy-lab-", delete=False
    ) as temp:
        temp_path = Path(temp.name)
    try:
        with temp_path.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if (
            path.is_symlink()
            or (path.read_bytes() if path.exists() else None) != original
        ):
            raise ValueError(
                "Config changed while preparing the update; rerun after reviewing it."
            )
        if original is None:
            # Creating a hard link is atomic and cannot overwrite a newly created config.
            os.link(temp_path, path)
        else:
            temp_path.chmod(stat.S_IMODE(path.stat().st_mode))
            os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)
