"""Order-preserving Valve VDF (KeyValues) reader/writer.

Steam localconfig.vdf, libraryfolders.vdf, and appmanifest_*.acf files are
all VDF. This module never uses eval, and it will not drop keys when a
single LaunchOptions value is updated.

Serialization normalizes whitespace to Steam's usual tab style. Apply()
always snapshots the original bytes first, so Restore is byte-for-byte
identical to the pre-apply file even when the writer normalizes layout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Sequence, Union


VDFValue = Union[str, "VDFObject"]


class VDFError(ValueError):
    """Raised when a VDF document cannot be parsed or updated."""


@dataclass
class VDFObject:
    """An ordered list of key/value pairs. Duplicate keys are preserved."""

    items: list[tuple[str, VDFValue]] = field(default_factory=list)

    def __iter__(self) -> Iterator[tuple[str, VDFValue]]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        return self.get(key) is not None or any(
            _key_eq(k, key) for k, _ in self.items
        )

    def keys(self) -> list[str]:
        return [k for k, _ in self.items]

    def get(self, key: str, default: VDFValue | None = None, *, ignore_case: bool = True) -> VDFValue | None:
        for k, v in self.items:
            if _key_eq(k, key) if ignore_case else k == key:
                return v
        return default

    def get_str(self, key: str, default: str = "", *, ignore_case: bool = True) -> str:
        value = self.get(key, default=None, ignore_case=ignore_case)
        return value if isinstance(value, str) else default

    def child(self, key: str, *, ignore_case: bool = True) -> "VDFObject | None":
        value = self.get(key, ignore_case=ignore_case)
        return value if isinstance(value, VDFObject) else None

    def set(self, key: str, value: VDFValue, *, ignore_case: bool = True) -> None:
        for i, (k, _) in enumerate(self.items):
            if _key_eq(k, key) if ignore_case else k == key:
                self.items[i] = (k, value)  # keep original spelling
                return
        self.items.append((key, value))

    def ensure_child(self, key: str, *, ignore_case: bool = True) -> "VDFObject":
        existing = self.child(key, ignore_case=ignore_case)
        if existing is not None:
            return existing
        child = VDFObject()
        self.set(key, child, ignore_case=ignore_case)
        found = self.child(key, ignore_case=ignore_case)
        assert found is not None
        return found

    def path_get(self, *keys: str, ignore_case: bool = True) -> VDFValue | None:
        node: VDFValue = self
        for key in keys:
            if not isinstance(node, VDFObject):
                return None
            node_value = node.get(key, ignore_case=ignore_case)
            if node_value is None:
                return None
            node = node_value
        return node

    def path_get_str(self, *keys: str, default: str = "", ignore_case: bool = True) -> str:
        value = self.path_get(*keys, ignore_case=ignore_case)
        return value if isinstance(value, str) else default

    def path_set(self, keys: Sequence[str], value: VDFValue, *, ignore_case: bool = True) -> None:
        if not keys:
            raise VDFError("path_set requires at least one key")
        node = self
        for key in keys[:-1]:
            node = node.ensure_child(key, ignore_case=ignore_case)
        node.set(keys[-1], value, ignore_case=ignore_case)


def _key_eq(left: str, right: str) -> bool:
    return left.lower() == right.lower()


def loads(text: str) -> VDFObject:
    return _Parser(text).parse_document()


def load(path: str | Path) -> VDFObject:
    return loads(Path(path).read_text(encoding="utf-8", errors="surrogateescape"))


def dumps(obj: VDFObject) -> str:
    return _dump_object(obj, indent=0)


def dump(obj: VDFObject, path: str | Path) -> None:
    Path(path).write_text(dumps(obj), encoding="utf-8", errors="surrogateescape")


def _dump_object(obj: VDFObject, indent: int) -> str:
    parts: list[str] = []
    for key, value in obj.items:
        parts.append(_dump_pair(key, value, indent))
    return "".join(parts)


def _dump_pair(key: str, value: VDFValue, indent: int) -> str:
    pad = "\t" * indent
    quoted_key = _quote(key)
    if isinstance(value, VDFObject):
        body = _dump_object(value, indent + 1)
        return f"{pad}{quoted_key}\n{pad}{{\n{body}{pad}}}\n"
    return f"{pad}{quoted_key}\t\t{_quote(value)}\n"


def _quote(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace("\"", "\\\"")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )
    return f"\"{escaped}\""


class _Parser:
    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0
        self.n = len(text)

    def parse_document(self) -> VDFObject:
        items: list[tuple[str, VDFValue]] = []
        while True:
            self._skip()
            if self.i >= self.n:
                break
            key = self._parse_string()
            value = self._parse_value()
            items.append((key, value))
        return VDFObject(items)

    def _parse_value(self) -> VDFValue:
        self._skip()
        if self.i >= self.n:
            raise VDFError(f"unexpected end of file at position {self.i}")
        if self.s[self.i] == "{":
            return self._parse_object()
        return self._parse_string()

    def _parse_object(self) -> VDFObject:
        self._expect("{")
        items: list[tuple[str, VDFValue]] = []
        while True:
            self._skip()
            if self.i >= self.n:
                raise VDFError("unclosed VDF object")
            if self.s[self.i] == "}":
                self.i += 1
                break
            key = self._parse_string()
            value = self._parse_value()
            items.append((key, value))
        return VDFObject(items)

    def _parse_string(self) -> str:
        self._skip()
        if self.i >= self.n:
            raise VDFError("expected string, reached end of file")
        if self.s[self.i] == "\"":
            return self._parse_quoted()
        return self._parse_unquoted()

    def _parse_quoted(self) -> str:
        self.i += 1
        out: list[str] = []
        while self.i < self.n:
            ch = self.s[self.i]
            if ch == "\"":
                self.i += 1
                return "".join(out)
            if ch == "\\" and self.i + 1 < self.n:
                nxt = self.s[self.i + 1]
                out.append({
                    "n": "\n",
                    "t": "\t",
                    "r": "\r",
                    "\\": "\\",
                    "\"": "\"",
                }.get(nxt, nxt))
                self.i += 2
                continue
            out.append(ch)
            self.i += 1
        raise VDFError("unterminated quoted string")

    def _parse_unquoted(self) -> str:
        start = self.i
        while self.i < self.n and not self.s[self.i].isspace() and self.s[self.i] not in "{}":
            self.i += 1
        if start == self.i:
            raise VDFError(f"expected string at position {self.i}")
        return self.s[start:self.i]

    def _expect(self, token: str) -> None:
        self._skip()
        if self.s[self.i:self.i + len(token)] != token:
            raise VDFError(f"expected {token!r} at position {self.i}")
        self.i += len(token)

    def _skip(self) -> None:
        while self.i < self.n:
            ch = self.s[self.i]
            if ch.isspace():
                self.i += 1
                continue
            if ch == "/" and self.i + 1 < self.n and self.s[self.i + 1] == "/":
                while self.i < self.n and self.s[self.i] != "\n":
                    self.i += 1
                continue
            break
