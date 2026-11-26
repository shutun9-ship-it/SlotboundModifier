"""Lossless Lua table parser and serializer tailored for Slotbound save_fallback.dat."""

from __future__ import annotations
from typing import Any


class LuaParseError(ValueError):
    pass


class LuaParser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.n = len(text)
        self.pos = 0

    def _skip_ws_and_comments(self) -> None:
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch in " \t\r\n":
                self.pos += 1
            elif ch == "-" and self.pos + 1 < self.n and self.text[self.pos + 1] == "-":
                # Line comment
                self.pos += 2
                while self.pos < self.n and self.text[self.pos] != "\n":
                    self.pos += 1
            else:
                break

    def _peek(self) -> str:
        self._skip_ws_and_comments()
        if self.pos >= self.n:
            return ""
        return self.text[self.pos]

    def _expect(self, s: str) -> None:
        self._skip_ws_and_comments()
        if not self.text.startswith(s, self.pos):
            snippet = self.text[self.pos : self.pos + 30]
            raise LuaParseError(f"Expected {s!r} at pos {self.pos}, got {snippet!r}")
        self.pos += len(s)

    def parse_document(self) -> Any:
        self._skip_ws_and_comments()
        if self.text.startswith("return", self.pos):
            end = self.pos + 6
            if end >= self.n or not (self.text[end].isalnum() or self.text[end] == "_"):
                self.pos = end
        val = self.parse_value()
        self._skip_ws_and_comments()
        if self.pos < self.n and self.text[self.pos] == ";":
            self.pos += 1
            self._skip_ws_and_comments()
        if self.pos != self.n:
            snippet = self.text[self.pos : self.pos + 30]
            raise LuaParseError(f"Trailing content at pos {self.pos}: {snippet!r}")
        return val

    def parse_value(self) -> Any:
        ch = self._peek()
        if not ch:
            raise LuaParseError(f"Unexpected EOF at pos {self.pos}")
        if ch == "{":
            return self.parse_table()
        if ch in ('"', "'"):
            return self.parse_string()
        if ch == "-" or ch.isdigit() or (ch == "." and self.pos + 1 < self.n and self.text[self.pos + 1].isdigit()):
            return self.parse_number()
        if self.text.startswith("true", self.pos) and self._is_word_boundary(self.pos + 4):
            self.pos += 4
            return True
        if self.text.startswith("false", self.pos) and self._is_word_boundary(self.pos + 5):
            self.pos += 5
            return False
        if self.text.startswith("nil", self.pos) and self._is_word_boundary(self.pos + 3):
            self.pos += 3
            return None
        snippet = self.text[self.pos : self.pos + 30]
        raise LuaParseError(f"Unexpected token at pos {self.pos}: {snippet!r}")

    def _is_word_boundary(self, idx: int) -> bool:
        if idx >= self.n:
            return True
        c = self.text[idx]
        return not (c.isalnum() or c == "_")

    def parse_string(self) -> str:
        self._skip_ws_and_comments()
        quote = self.text[self.pos]
        self.pos += 1
        out: list[str] = []
        while self.pos < self.n:
            ch = self.text[self.pos]
            if ch == quote:
                self.pos += 1
                return "".join(out)
            if ch == "\\":
                self.pos += 1
                if self.pos >= self.n:
                    raise LuaParseError("Unterminated escape sequence")
                esc = self.text[self.pos]
                self.pos += 1
                if esc == "n":
                    out.append("\n")
                elif esc == "r":
                    out.append("\r")
                elif esc == "t":
                    out.append("\t")
                elif esc == "a":
                    out.append("\a")
                elif esc == "b":
                    out.append("\b")
                elif esc == "f":
                    out.append("\f")
                elif esc == "v":
                    out.append("\v")
                elif esc in ("\\", '"', "'", "\n"):
                    out.append(esc)
                elif esc.isdigit():
                    digits = esc
                    for _ in range(2):
                        if self.pos < self.n and self.text[self.pos].isdigit():
                            digits += self.text[self.pos]
                            self.pos += 1
                        else:
                            break
                    out.append(chr(int(digits)))
                else:
                    out.append(esc)
            else:
                out.append(ch)
                self.pos += 1
        raise LuaParseError("Unterminated string literal")

    def parse_number(self) -> int | float:
        self._skip_ws_and_comments()
        start = self.pos
        if self.pos < self.n and self.text[self.pos] == "-":
            self.pos += 1
        is_float = False
        while self.pos < self.n and self.text[self.pos].isdigit():
            self.pos += 1
        if self.pos < self.n and self.text[self.pos] == ".":
            is_float = True
            self.pos += 1
            while self.pos < self.n and self.text[self.pos].isdigit():
                self.pos += 1
        if self.pos < self.n and self.text[self.pos] in ("e", "E"):
            is_float = True
            self.pos += 1
            if self.pos < self.n and self.text[self.pos] in ("+", "-"):
                self.pos += 1
            while self.pos < self.n and self.text[self.pos].isdigit():
                self.pos += 1
        raw = self.text[start : self.pos]
        try:
            return float(raw) if is_float else int(raw)
        except ValueError as exc:
            raise LuaParseError(f"Invalid number {raw!r} at pos {start}") from exc

    def parse_table(self) -> dict[Any, Any]:
        self._expect("{")
        table: dict[Any, Any] = {}
        auto_idx = 1
        while True:
            ch = self._peek()
            if ch == "}":
                self.pos += 1
                return table
            if ch == "[":
                self.pos += 1
                key = self.parse_value()
                self._expect("]")
                self._expect("=")
                val = self.parse_value()
                table[key] = val
            else:
                # Could be bare identifier key `foo = val` or positional array item
                saved = self.pos
                if ch.isalpha() or ch == "_":
                    end = self.pos + 1
                    while end < self.n and (self.text[end].isalnum() or self.text[end] == "_"):
                        end += 1
                    ident = self.text[self.pos : end]
                    self.pos = end
                    if self._peek() == "=" and not self.text.startswith("==", self.pos):
                        self.pos += 1
                        val = self.parse_value()
                        table[ident] = val
                    else:
                        self.pos = saved
                        val = self.parse_value()
                        table[auto_idx] = val
                        auto_idx += 1
                else:
                    val = self.parse_value()
                    table[auto_idx] = val
                    auto_idx += 1

            sep = self._peek()
            if sep in (",", ";"):
                self.pos += 1
            elif sep == "}":
                continue
            else:
                snippet = self.text[self.pos : self.pos + 25]
                raise LuaParseError(f"Expected ',' or '}}' at pos {self.pos}, got {snippet!r}")


def parse_lua_save(text: str) -> dict[Any, Any]:
    """Parse a Slotbound save_fallback.dat Lua string into a Python dict."""
    result = LuaParser(text).parse_document()
    if not isinstance(result, dict):
        raise LuaParseError("Root Lua value is not a table")
    return result


def _escape_lua_string(s: str) -> str:
    out: list[str] = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _format_number(val: int | float) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if val.is_integer() and abs(val) < 1e15:
            # Keep float formatting clean if needed, Lua handles both 1 and 1.0 identically
            return str(int(val))
        return repr(val)
    raise TypeError(f"Not a number: {val!r}")


def _serialize_value(val: Any, pretty: bool = False, indent: int = 0) -> str:
    if val is None:
        return "nil"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return _format_number(val)
    if isinstance(val, str):
        return _escape_lua_string(val)
    if isinstance(val, dict):
        if not val:
            return "{}"
        parts: list[str] = []
        pad = "  " * (indent + 1)
        close_pad = "  " * indent
        for k, v in val.items():
            if isinstance(k, str):
                k_str = f"[{_escape_lua_string(k)}]"
            elif isinstance(k, (int, float)) and not isinstance(k, bool):
                k_str = f"[{_format_number(k)}]"
            else:
                k_str = f"[{_serialize_value(k)}]"
            v_str = _serialize_value(v, pretty=pretty, indent=indent + 1)
            if pretty:
                parts.append(f"{pad}{k_str} = {v_str},")
            else:
                parts.append(f"{k_str}={v_str},")
        if pretty:
            return "{\n" + "\n".join(parts) + f"\n{close_pad}}}"
        return "{" + "".join(parts) + "}"
    if isinstance(val, list):
        as_dict = {i + 1: item for i, item in enumerate(val)}
        return _serialize_value(as_dict, pretty=pretty, indent=indent)
    raise TypeError(f"Unsupported value type for Lua serialization: {type(val)}")


def serialize_lua_save(data: dict[Any, Any], pretty: bool = False) -> str:
    """Serialize a Python dict back to Slotbound's Lua `return {...}` format."""
    return "return " + _serialize_value(data, pretty=pretty, indent=0)
