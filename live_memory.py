"""Real-time external memory trainer for Slotbound (LuaJIT 2.1 GC64 on Windows x64).

Reads and writes live LuaJIT TValues directly in Slotbound.exe RAM using Win32
ReadProcessMemory / WriteProcessMemory. Zero game files are modified and zero
code/DLL injection is performed, keeping game integrity 100% intact.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import struct
import subprocess
from dataclasses import dataclass, field
from typing import Any

# Win32 constants
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_ACCESS = PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION

MEM_COMMIT = 0x1000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READWRITE = 0x40
STILL_ACTIVE = 259

# LuaJIT 2.1 GC64 TValue tags (top 17 bits)
# Numbers are IEEE-754 doubles whose top 17 bits < LJ_TISNUM_HI17 (0x1FFF2)
LJ_TISNUM_HI17 = 0x1FFF2
LJ_TAG_NIL = 0
LJ_TAG_FALSE = 1
LJ_TAG_TRUE = 2
LJ_TAG_STR = 4
LJ_TAG_UPVAL = 5
LJ_TAG_FUNC = 8
LJ_TAG_TAB = 11

TVAL_FALSE = ((0x1FFFF - LJ_TAG_FALSE) << 47)
TVAL_TRUE = ((0x1FFFF - LJ_TAG_TRUE) << 47)
TVAL_STR_PREFIX = ((0x1FFFF - LJ_TAG_STR) << 47)
PTR_MASK_47 = (1 << 47) - 1


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wt.DWORD),
        ("PartitionId", wt.WORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wt.DWORD),
        ("Protect", wt.DWORD),
        ("Type", wt.DWORD),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_kernel32.OpenProcess.restype = wt.HANDLE
_kernel32.CloseHandle.argtypes = [wt.HANDLE]
_kernel32.CloseHandle.restype = wt.BOOL
_kernel32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
_kernel32.GetExitCodeProcess.restype = wt.BOOL
_kernel32.VirtualQueryEx.argtypes = [
    wt.HANDLE,
    ctypes.c_void_p,
    ctypes.POINTER(MEMORY_BASIC_INFORMATION),
    ctypes.c_size_t,
]
_kernel32.VirtualQueryEx.restype = ctypes.c_size_t
_kernel32.ReadProcessMemory.argtypes = [
    wt.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
_kernel32.ReadProcessMemory.restype = wt.BOOL
_kernel32.WriteProcessMemory.argtypes = [
    wt.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
_kernel32.WriteProcessMemory.restype = wt.BOOL


def encode_number_tval(value: float) -> bytes:
    """Encode a Python float/int as an 8-byte LuaJIT GC64 numeric TValue."""
    val = float(value)
    if math.isnan(val) or math.isinf(val):
        raise ValueError(f"Invalid Lua number: {value!r}")
    raw = struct.pack("<d", val)
    u64 = struct.unpack("<Q", raw)[0]
    if (u64 >> 47) >= LJ_TISNUM_HI17:
        raise ValueError(f"Number collides with NaN-tag range: {value!r}")
    return raw


def encode_bool_tval(value: bool) -> bytes:
    return struct.pack("<Q", TVAL_TRUE if value else TVAL_FALSE)


def encode_str_tval(gcstr_ptr: int) -> bytes:
    return struct.pack("<Q", TVAL_STR_PREFIX | (gcstr_ptr & PTR_MASK_47))


def decode_tval_header(u64: int) -> tuple[str, Any]:
    """Decode type and raw payload (double, bool, or 47-bit GC pointer) from a 64-bit TValue."""
    hi17 = u64 >> 47
    if hi17 < LJ_TISNUM_HI17:
        return ("num", struct.unpack("<d", struct.pack("<Q", u64))[0])
    tag = 0x1FFFF - hi17
    ptr = u64 & PTR_MASK_47
    if tag == LJ_TAG_NIL:
        return ("nil", None)
    if tag == LJ_TAG_FALSE:
        return ("bool", False)
    if tag == LJ_TAG_TRUE:
        return ("bool", True)
    if tag == LJ_TAG_STR:
        return ("str_ptr", ptr)
    if tag == LJ_TAG_TAB:
        return ("tab", ptr)
    if tag == LJ_TAG_FUNC:
        return ("func", ptr)
    return (f"tag{tag}", ptr)


def find_slotbound_pid() -> int | None:
    """Return PID of running Slotbound.exe, or None if not running."""
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq Slotbound.exe", "/FO", "CSV", "/NH"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            text=True,
            errors="ignore",
        )
        for line in out.strip().splitlines():
            parts = [p.strip().strip('"') for p in line.split(",")]
            if len(parts) >= 2 and parts[0].lower() == "slotbound.exe" and parts[1].isdigit():
                return int(parts[1])
    except Exception:
        pass
    return None


@dataclass
class LiveUnitInfo:
    slot_index: int
    tab_addr: int
    stats_addr: int
    ally_ref_addr: int
    sym: str
    subclass: str
    grade: str
    rank: int
    absorb_lv: int
    atk: float
    hp: float
    aspd: float
    distance: float


@dataclass
class LiveGameState:
    connected: bool = False
    pid: int = 0
    phase: str = ""
    stage: int = 0
    difficulty: int = 0
    wave_id: int = 0
    in_run: bool = False
    originite: int | None = None
    coins: int = 0
    jungsu: int = 0
    spins_left: int = 0
    free_spins: int = 0
    spin_cost: int = 0
    spin_cost_step: int = 0
    core_free_rerolls: int = 0
    base_hp: int = 0
    originite_pending: int = 0
    shop_free_reroll: bool = False
    shop_reroll_cost: int = 0
    stones: dict[int, int] = field(default_factory=lambda: {1: 0, 2: 0, 3: 0})
    units: list[LiveUnitInfo] = field(default_factory=list)
    enemy_count: int = 0


class LiveMemoryError(RuntimeError):
    pass


class SlotboundLiveTrainer:
    """Attach to running Slotbound.exe and read/write live LuaJIT tables safely."""

    def __init__(self) -> None:
        self.pid: int = 0
        self.handle: int = 0
        self.g_addr: int = 0
        self.loaded_addr: int = 0
        self.originite_uv_addr: int = 0
        self.grade_gcstr_ptrs: dict[str, int] = {}

    def close(self) -> None:
        if self.handle:
            try:
                _kernel32.CloseHandle(self.handle)
            except Exception:
                pass
        self.handle = 0
        self.pid = 0
        self.g_addr = 0
        self.loaded_addr = 0
        self.originite_uv_addr = 0
        self.grade_gcstr_ptrs.clear()

    def is_connected(self) -> bool:
        if not self.handle or not self.pid or not self.g_addr:
            return False
        code = wt.DWORD(0)
        if not _kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code)):
            self.close()
            return False
        if code.value != STILL_ACTIVE:
            self.close()
            return False
        # Verify _G header is still a valid Lua table
        hdr = self._read_mem(self.g_addr, 16)
        if not hdr or hdr[9] != LJ_TAG_TAB:
            self.close()
            return False
        return True

    # ------------------------------------------------------------------ Low-level memory ops

    def _read_mem(self, addr: int, size: int) -> bytes | None:
        if not self.handle or addr <= 0x10000 or size <= 0:
            return None
        buf = (ctypes.c_char * size)()
        rd = ctypes.c_size_t(0)
        if _kernel32.ReadProcessMemory(self.handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(rd)) and rd.value == size:
            return bytes(buf)
        return None

    def _write_mem(self, addr: int, payload: bytes) -> bool:
        if not self.handle or addr <= 0x10000 or not payload:
            return False
        buf = ctypes.create_string_buffer(payload, len(payload))
        wr = ctypes.c_size_t(0)
        ok = _kernel32.WriteProcessMemory(
            self.handle,
            ctypes.c_void_p(addr),
            buf,
            len(payload),
            ctypes.byref(wr),
        )
        return bool(ok and wr.value == len(payload))

    def _read_gcstr(self, ptr: int, max_len: int = 128) -> str | None:
        hdr = self._read_mem(ptr, 24)
        if not hdr or hdr[9] != LJ_TAG_STR:
            return None
        slen = struct.unpack_from("<I", hdr, 20)[0]
        if slen > max_len:
            return None
        if slen == 0:
            return ""
        raw = self._read_mem(ptr + 24, slen)
        if raw is None:
            return None
        return raw.decode("utf-8", errors="replace")

    def _decode_tval(self, u64: int) -> tuple[str, Any]:
        typ, val = decode_tval_header(u64)
        if typ == "str_ptr":
            s = self._read_gcstr(val)
            return ("str", s if s is not None else f"<str@{hex(val)}>")
        return (typ, val)

    def _read_gctab(self, tab_addr: int, include_array: bool = False) -> dict[Any, tuple[str, Any, int]] | None:
        """Read a LuaJIT GC64 GCtab into {key: (type, value, val_slot_addr)}."""
        hdr = self._read_mem(tab_addr, 64)
        if not hdr or hdr[9] != LJ_TAG_TAB:
            return None
        arr_ptr, _gclist, _meta, node_ptr = struct.unpack_from("<QQQQ", hdr, 16)
        asize, hmask = struct.unpack_from("<II", hdr, 48)
        result: dict[Any, tuple[str, Any, int]] = {}
        if include_array and 0 < asize < 4096 and arr_ptr > 0x10000:
            araw = self._read_mem(arr_ptr, asize * 8)
            if araw:
                for i in range(asize):
                    u64 = struct.unpack_from("<Q", araw, i * 8)[0]
                    vt, vv = self._decode_tval(u64)
                    if vt != "nil":
                        result[i] = (vt, vv, arr_ptr + i * 8)
        if 0 < hmask < 65536 and node_ptr > 0x10000:
            raw = self._read_mem(node_ptr, (hmask + 1) * 24)
            if raw:
                for i in range(hmask + 1):
                    val_u64, key_u64 = struct.unpack_from("<QQ", raw, i * 24)
                    kt, kv = self._decode_tval(key_u64)
                    if kt == "nil":
                        continue
                    vt, vv = self._decode_tval(val_u64)
                    if vt != "nil":
                        result[kv] = (vt, vv, node_ptr + i * 24)
        return result

    def _read_func_upvalues(self, func_addr: int) -> list[tuple[int, str, Any, int]]:
        """Read closed/open upvalues of a LuaJIT GC64 GCfuncL -> [(idx, type, val, tval_addr)]."""
        hdr = self._read_mem(func_addr, 40)
        if not hdr or hdr[9] != LJ_TAG_FUNC:
            return []
        ffid, nuv = hdr[10], hdr[11]
        if ffid != 0 or nuv == 0 or nuv > 64:
            return []
        uv_raw = self._read_mem(func_addr + 40, nuv * 8)
        if not uv_raw:
            return []
        out: list[tuple[int, str, Any, int]] = []
        for i in range(nuv):
            uv_ptr = struct.unpack_from("<Q", uv_raw, i * 8)[0]
            uv = self._read_mem(uv_ptr, 48)
            if not uv or uv[9] != LJ_TAG_UPVAL:
                continue
            v_ptr = struct.unpack_from("<Q", uv, 32)[0]
            tv_raw = self._read_mem(v_ptr, 8)
            if tv_raw:
                vt, vv = self._decode_tval(struct.unpack("<Q", tv_raw)[0])
                out.append((i, vt, vv, v_ptr))
        return out

    # ------------------------------------------------------------------ Attach & Discovery

    def attach(self) -> int:
        """Attach to running Slotbound.exe and locate _G, package.loaded, and originite upvalue."""
        pid = find_slotbound_pid()
        if not pid:
            self.close()
            raise LiveMemoryError("未检测到正在运行的 Slotbound.exe 进程，请先启动游戏。")

        if self.is_connected() and self.pid == pid:
            return pid

        self.close()
        handle = _kernel32.OpenProcess(PROCESS_ACCESS, False, pid)
        if not handle:
            err = ctypes.get_last_error()
            raise LiveMemoryError(f"无法打开游戏进程 (PID={pid}, WinError={err})，请尝试以管理员身份运行修改器。")

        self.handle = handle
        self.pid = pid

        try:
            # Snapshot RW committed memory regions to locate _G once
            regions: list[tuple[int, bytes]] = []
            addr = 0
            mbi = MEMORY_BASIC_INFORMATION()
            while _kernel32.VirtualQueryEx(handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
                base = mbi.BaseAddress or 0
                size = mbi.RegionSize
                if (
                    mbi.State == MEM_COMMIT
                    and mbi.Protect in (PAGE_READWRITE, PAGE_EXECUTE_READWRITE)
                    and 0 < size <= 128 * 1024 * 1024
                ):
                    data = self._read_mem(base, size)
                    if data:
                        regions.append((base, data))
                next_addr = base + size
                if next_addr <= addr or next_addr >= 0x7FFFFFFFFFFF:
                    break
                addr = next_addr

            # Find interned GCstr("_G")
            sp_g = 0
            needle = b"_G\x00"
            for base, data in regions:
                idx = 0
                while True:
                    pos = data.find(needle, idx)
                    if pos == -1:
                        break
                    idx = pos + 1
                    if pos >= 24 and data[pos - 15] == LJ_TAG_STR and struct.unpack_from("<I", data, pos - 4)[0] == 2:
                        sp_g = base + pos - 24
                        break
                if sp_g:
                    break

            if not sp_g:
                raise LiveMemoryError("未能在进程内存中找到 LuaJIT 环境（游戏可能尚未初始化完成，请稍后重试）。")

            # Find _G table via Node where key == "_G" and val == _G table
            key_g_bytes = encode_str_tval(sp_g)
            g_addr = 0
            g_dict: dict[Any, tuple[str, Any, int]] | None = None
            for base, data in regions:
                idx = 0
                while True:
                    pos = data.find(key_g_bytes, idx)
                    if pos == -1:
                        break
                    idx = pos + 8
                    if pos >= 8:
                        val_u64 = struct.unpack_from("<Q", data, pos - 8)[0]
                        vt, vv = decode_tval_header(val_u64)
                        if vt == "tab":
                            cand = self._read_gctab(vv)
                            if cand and "package" in cand and "love" in cand:
                                g_addr = vv
                                g_dict = cand
                                break
                if g_addr:
                    break

            if not g_addr or not g_dict:
                raise LiveMemoryError("已找到 LuaJIT 字符串但未定位到全局表 _G，请进入主菜单或对局后重试。")

            self.g_addr = g_addr

            # Locate package.loaded
            pkg_entry = g_dict.get("package")
            if pkg_entry and pkg_entry[0] == "tab":
                pkg_tab = self._read_gctab(pkg_entry[1]) or {}
                loaded_entry = pkg_tab.get("loaded")
                if loaded_entry and loaded_entry[0] == "tab":
                    self.loaded_addr = loaded_entry[1]

            self._resolve_static_helpers()
            return pid
        except Exception:
            self.close()
            raise

    def _resolve_static_helpers(self) -> None:
        """Resolve mainmenu originite upvalue address and permanent interned unit grade GCstr pointers."""
        if not self.loaded_addr:
            return
        loaded = self._read_gctab(self.loaded_addr) or {}

        # 1. Originite upvalue from src.ui.mainmenu.getOriginiteAmount / setOriginiteAmount
        mm_entry = loaded.get("src.ui.mainmenu")
        if mm_entry and mm_entry[0] == "tab":
            mm = self._read_gctab(mm_entry[1]) or {}
            for fn_name in ("getOriginiteAmount", "setOriginiteAmount", "addOriginite"):
                fn_entry = mm.get(fn_name)
                if fn_entry and fn_entry[0] == "func":
                    uvs = self._read_func_upvalues(fn_entry[1])
                    for _idx, vt, _vv, vp in uvs:
                        if vt == "num":
                            self.originite_uv_addr = vp
                            break
                if self.originite_uv_addr:
                    break

        # 2. Interned unit grade GCstr pointers from src.data.constants.unitGrades.order
        consts_entry = loaded.get("src.data.constants")
        if consts_entry and consts_entry[0] == "tab":
            consts = self._read_gctab(consts_entry[1]) or {}
            ug_entry = consts.get("unitGrades")
            if ug_entry and ug_entry[0] == "tab":
                ug = self._read_gctab(ug_entry[1]) or {}
                order_entry = ug.get("order")
                if order_entry and order_entry[0] == "tab":
                    hdr = self._read_mem(order_entry[1], 64)
                    if hdr and hdr[9] == LJ_TAG_TAB:
                        arr_ptr = struct.unpack_from("<Q", hdr, 16)[0]
                        asize = struct.unpack_from("<I", hdr, 48)[0]
                        if 0 < asize < 32 and arr_ptr > 0x10000:
                            araw = self._read_mem(arr_ptr, asize * 8)
                            if araw:
                                for i in range(asize):
                                    u64 = struct.unpack_from("<Q", araw, i * 8)[0]
                                    typ, ptr = decode_tval_header(u64)
                                    if typ == "str_ptr":
                                        s = self._read_gcstr(ptr)
                                        if s:
                                            self.grade_gcstr_ptrs[s] = ptr

    # ------------------------------------------------------------------ Safe typed write helpers

    def _safe_write_tab_number(self, tab_dict: dict[Any, tuple[str, Any, int]] | None, key: Any, value: float) -> bool:
        if not tab_dict or key not in tab_dict:
            return False
        vt, _vv, slot_addr = tab_dict[key]
        if vt != "num":
            return False
        # Re-verify slot still holds a number right before writing
        cur = self._read_mem(slot_addr, 8)
        if not cur:
            return False
        cur_t, _ = decode_tval_header(struct.unpack("<Q", cur)[0])
        if cur_t != "num":
            return False
        return self._write_mem(slot_addr, encode_number_tval(value))

    def _safe_write_tab_bool(self, tab_dict: dict[Any, tuple[str, Any, int]] | None, key: Any, value: bool) -> bool:
        if not tab_dict or key not in tab_dict:
            return False
        vt, _vv, slot_addr = tab_dict[key]
        if vt != "bool":
            return False
        cur = self._read_mem(slot_addr, 8)
        if not cur:
            return False
        cur_t, _ = decode_tval_header(struct.unpack("<Q", cur)[0])
        if cur_t != "bool":
            return False
        return self._write_mem(slot_addr, encode_bool_tval(value))

    def _safe_write_tab_grade(self, tab_dict: dict[Any, tuple[str, Any, int]] | None, key: Any, grade: str) -> bool:
        if not tab_dict or key not in tab_dict:
            return False
        gcstr_ptr = self.grade_gcstr_ptrs.get(grade)
        if not gcstr_ptr:
            return False
        vt, _vv, slot_addr = tab_dict[key]
        if vt != "str":
            return False
        cur = self._read_mem(slot_addr, 8)
        if not cur:
            return False
        cur_t, _ = decode_tval_header(struct.unpack("<Q", cur)[0])
        if cur_t != "str_ptr":
            return False
        return self._write_mem(slot_addr, encode_str_tval(gcstr_ptr))

    def _get_live_roots(self) -> tuple[dict[Any, Any], dict[Any, Any] | None, dict[Any, Any] | None]:
        """Return (_G dict, ui dict, battlefield dict)."""
        if not self.is_connected():
            raise LiveMemoryError("未连接到 Slotbound.exe")
        g = self._read_gctab(self.g_addr)
        if not g:
            self.close()
            raise LiveMemoryError("读取全局表 _G 失败，请重新连接游戏。")
        ui_tab = self._read_gctab(g["ui"][1]) if "ui" in g and g["ui"][0] == "tab" else None
        bf_tab = self._read_gctab(g["battlefield"][1]) if "battlefield" in g and g["battlefield"][0] == "tab" else None
        return g, ui_tab, bf_tab

    # ------------------------------------------------------------------ Live State Snapshot

    def read_state(self) -> LiveGameState:
        """Read full live game state in ~2-5ms."""
        st = LiveGameState()
        if not self.is_connected():
            return st
        try:
            g, ui_tab, bf_tab = self._get_live_roots()
        except LiveMemoryError:
            return st

        st.connected = True
        st.pid = self.pid

        def _num(d: dict[Any, Any] | None, k: Any, default: float = 0.0) -> float:
            if d and k in d and d[k][0] == "num":
                return float(d[k][1])
            return default

        def _bool(d: dict[Any, Any] | None, k: Any, default: bool = False) -> bool:
            if d and k in d and d[k][0] == "bool":
                return bool(d[k][1])
            return default

        def _str(d: dict[Any, Any] | None, k: Any, default: str = "") -> str:
            if d and k in d and d[k][0] == "str":
                return str(d[k][1])
            return default

        st.phase = _str(g, "phase", "")
        st.stage = int(_num(bf_tab, "currentStage", _num(g, "CurrentStage", 0)))
        st.difficulty = int(_num(bf_tab, "difficulty", 0))
        st.wave_id = int(_num(bf_tab, "waveId", 0))
        st.in_run = bf_tab is not None and st.phase not in ("", "menu", "mainmenu")

        # Live originite from mainmenu upvalue
        if self.originite_uv_addr:
            raw = self._read_mem(self.originite_uv_addr, 8)
            if raw:
                typ, val = decode_tval_header(struct.unpack("<Q", raw)[0])
                if typ == "num":
                    st.originite = int(round(val))

        # Economy
        st.coins = int(round(_num(g, "coins", 0)))
        st.jungsu = int(round(_num(g, "jungsu", 0)))
        st.spins_left = int(round(_num(g, "spinsLeft", 0)))
        st.free_spins = int(round(_num(g, "freeSpinCredits", 0)))
        st.spin_cost = int(round(_num(g, "spinCost", 0)))
        st.spin_cost_step = int(round(_num(g, "spinCostStep", 0)))
        st.core_free_rerolls = int(round(_num(g, "coreFreeRerollsRemaining", 0)))

        # UI shop & stones
        if ui_tab:
            st.shop_free_reroll = _bool(ui_tab, "_freeRerollPending", False)
            st.shop_reroll_cost = int(round(_num(ui_tab, "_itemRerollCost", 0)))
            if "_ownedStones" in ui_tab and ui_tab["_ownedStones"][0] == "tab":
                stones_tab = self._read_gctab(ui_tab["_ownedStones"][1], include_array=True) or {}
                for slot in (1, 2, 3):
                    st.stones[slot] = int(round(_num(stones_tab, slot, 0)))

        # Battlefield, units, enemies
        if bf_tab:
            st.base_hp = int(round(_num(bf_tab, "baseHP", 0)))
            st.originite_pending = int(round(_num(bf_tab, "originitePending", 0)))

            if "enemies" in bf_tab and bf_tab["enemies"][0] == "tab":
                enemies_tab = self._read_gctab(bf_tab["enemies"][1], include_array=True) or {}
                alive = 0
                for k, (vt, vv, _) in enemies_tab.items():
                    if isinstance(k, int) and vt == "tab":
                        et = self._read_gctab(vv)
                        if et and _num(et, "hp", 0) > 0:
                            alive += 1
                st.enemy_count = alive

            if "rosterUnits" in bf_tab and bf_tab["rosterUnits"][0] == "tab":
                ru_tab = self._read_gctab(bf_tab["rosterUnits"][1], include_array=True) or {}
                for k in sorted((ik for ik in ru_tab.keys() if isinstance(ik, int))):
                    vt, u_addr, _ = ru_tab[k]
                    if vt != "tab":
                        continue
                    u = self._read_gctab(u_addr)
                    if not u:
                        continue
                    stats_addr = u["stats"][1] if "stats" in u and u["stats"][0] == "tab" else 0
                    stats = self._read_gctab(stats_addr) if stats_addr else {}
                    ally_addr = u["allyRef"][1] if "allyRef" in u and u["allyRef"][0] == "tab" else 0
                    st.units.append(
                        LiveUnitInfo(
                            slot_index=k,
                            tab_addr=u_addr,
                            stats_addr=stats_addr,
                            ally_ref_addr=ally_addr,
                            sym=_str(u, "sym", "?"),
                            subclass=_str(u, "subclass", _str(u, "subclassName", "")),
                            grade=_str(u, "grade", "normal"),
                            rank=int(round(_num(u, "rank", 1))),
                            absorb_lv=int(round(_num(u, "absorbLV", 0))),
                            atk=round(_num(stats, "atk", 0), 2),
                            hp=round(_num(stats, "hp", 0), 2),
                            aspd=round(_num(stats, "aspd", 1.0), 3),
                            distance=round(_num(stats, "distance", _num(u, "distance", 0)), 1),
                        )
                    )
        return st

    # ------------------------------------------------------------------ Live Writers

    def set_originite(self, value: int) -> bool:
        if not self.is_connected() or not self.originite_uv_addr:
            return False
        cur = self._read_mem(self.originite_uv_addr, 8)
        if not cur:
            return False
        typ, _ = decode_tval_header(struct.unpack("<Q", cur)[0])
        if typ != "num":
            return False
        return self._write_mem(self.originite_uv_addr, encode_number_tval(max(0, int(value))))

    def set_coins(self, value: int) -> bool:
        g, ui_tab, _ = self._get_live_roots()
        v = max(0, int(value))
        ok = self._safe_write_tab_number(g, "coins", v)
        self._safe_write_tab_number(g, "displayCoins", v)
        if ui_tab:
            self._safe_write_tab_number(ui_tab, "goldBalance", v)
            self._safe_write_tab_number(ui_tab, "coinsBalanceTarget", v)
        return ok

    def set_jungsu(self, value: int) -> bool:
        g, ui_tab, _ = self._get_live_roots()
        v = max(0, int(value))
        ok = self._safe_write_tab_number(g, "jungsu", v)
        self._safe_write_tab_number(g, "displayJungsu", v)
        if ui_tab:
            self._safe_write_tab_number(ui_tab, "jungsuBalance", v)
            self._safe_write_tab_number(ui_tab, "jungsuBalanceTarget", v)
        return ok

    def set_spins_left(self, value: int) -> bool:
        g, _, _ = self._get_live_roots()
        return self._safe_write_tab_number(g, "spinsLeft", max(0, int(value)))

    def set_free_spins(self, value: int) -> bool:
        g, _, _ = self._get_live_roots()
        return self._safe_write_tab_number(g, "freeSpinCredits", max(0, int(value)))

    def set_spin_cost(self, value: int, also_zero_step: bool = False) -> bool:
        g, _, _ = self._get_live_roots()
        v = max(0, int(value))
        ok = self._safe_write_tab_number(g, "spinCost", v)
        if also_zero_step or v == 0:
            self._safe_write_tab_number(g, "spinCostStep", 0)
        return ok

    def set_core_rerolls(self, value: int) -> bool:
        g, _, _ = self._get_live_roots()
        return self._safe_write_tab_number(g, "coreFreeRerollsRemaining", max(0, int(value)))

    def set_base_hp(self, value: int) -> bool:
        _, _, bf_tab = self._get_live_roots()
        v = max(1, int(value))
        ok = self._safe_write_tab_number(bf_tab, "baseHP", v)
        self._safe_write_tab_number(bf_tab, "_prevBaseHP", v)
        return ok

    def set_originite_pending(self, value: int) -> bool:
        _, _, bf_tab = self._get_live_roots()
        v = max(0, int(value))
        ok = self._safe_write_tab_number(bf_tab, "originitePending", v)
        self._safe_write_tab_number(bf_tab, "originiteEarnedThisRun", v)
        return ok

    def set_shop_free_reroll(self, enabled: bool) -> bool:
        _, ui_tab, _ = self._get_live_roots()
        ok = self._safe_write_tab_bool(ui_tab, "_freeRerollPending", bool(enabled))
        if enabled:
            self._safe_write_tab_number(ui_tab, "_itemRerollCost", 0)
        return ok

    def set_shop_reroll_cost(self, cost: int) -> bool:
        _, ui_tab, _ = self._get_live_roots()
        return self._safe_write_tab_number(ui_tab, "_itemRerollCost", max(0, int(cost)))

    def set_stone(self, slot_idx: int, value: int) -> bool:
        _, ui_tab, _ = self._get_live_roots()
        if not ui_tab or "_ownedStones" not in ui_tab or ui_tab["_ownedStones"][0] != "tab":
            return False
        stones_tab = self._read_gctab(ui_tab["_ownedStones"][1], include_array=True)
        return self._safe_write_tab_number(stones_tab, int(slot_idx), max(0, int(value)))

    def _sync_ally_entity(self, ally_addr: int, atk: float | None = None, hp: float | None = None, aspd: float | None = None) -> None:
        if not ally_addr:
            return
        ar = self._read_gctab(ally_addr)
        if not ar:
            return
        if atk is not None:
            for k in ("atk", "baseAtk", "damage"):
                self._safe_write_tab_number(ar, k, atk)
        if hp is not None:
            for k in ("hp", "maxHp", "maxHP", "baseHp"):
                self._safe_write_tab_number(ar, k, hp)
        if aspd is not None:
            for k in ("aspd", "baseAspd", "attackSpeed"):
                self._safe_write_tab_number(ar, k, aspd)
        if "stats" in ar and ar["stats"][0] == "tab":
            st = self._read_gctab(ar["stats"][1])
            if atk is not None:
                self._safe_write_tab_number(st, "atk", atk)
            if hp is not None:
                self._safe_write_tab_number(st, "hp", hp)
            if aspd is not None:
                self._safe_write_tab_number(st, "aspd", aspd)

    def set_unit_fields(
        self,
        slot_index: int,
        atk: float | None = None,
        hp: float | None = None,
        aspd: float | None = None,
        rank: int | None = None,
        absorb_lv: int | None = None,
        grade: str | None = None,
    ) -> bool:
        _, _, bf_tab = self._get_live_roots()
        if not bf_tab or "rosterUnits" not in bf_tab or bf_tab["rosterUnits"][0] != "tab":
            return False
        ru_tab = self._read_gctab(bf_tab["rosterUnits"][1], include_array=True) or {}
        u_entry = ru_tab.get(int(slot_index))
        if not u_entry or u_entry[0] != "tab":
            return False
        u = self._read_gctab(u_entry[1])
        if not u:
            return False

        changed = False
        stats_tab = self._read_gctab(u["stats"][1]) if "stats" in u and u["stats"][0] == "tab" else None
        if stats_tab:
            if atk is not None:
                changed |= self._safe_write_tab_number(stats_tab, "atk", float(atk))
            if hp is not None:
                changed |= self._safe_write_tab_number(stats_tab, "hp", float(hp))
            if aspd is not None:
                changed |= self._safe_write_tab_number(stats_tab, "aspd", float(aspd))
        if rank is not None:
            changed |= self._safe_write_tab_number(u, "rank", int(rank))
        if absorb_lv is not None:
            changed |= self._safe_write_tab_number(u, "absorbLV", int(absorb_lv))
            self._safe_write_tab_number(u, "_absorbLvApplied", int(absorb_lv))
        if grade is not None:
            # Normalize legacy alias 'legend' -> 'legendary'
            norm_grade = "legendary" if grade == "legend" else grade
            changed |= self._safe_write_tab_grade(u, "grade", norm_grade)
            self._safe_write_tab_grade(u, "_gradeStartApplied", norm_grade)

        if "allyRef" in u and u["allyRef"][0] == "tab":
            self._sync_ally_entity(u["allyRef"][1], atk=atk, hp=hp, aspd=aspd)
        return changed

    def buff_all_units(
        self,
        atk: float | None = None,
        hp: float | None = None,
        aspd: float | None = None,
        rank: int | None = None,
        absorb_lv: int | None = None,
        grade: str | None = None,
    ) -> int:
        _, _, bf_tab = self._get_live_roots()
        if not bf_tab or "rosterUnits" not in bf_tab or bf_tab["rosterUnits"][0] != "tab":
            return 0
        ru_tab = self._read_gctab(bf_tab["rosterUnits"][1], include_array=True) or {}
        count = 0
        for k in sorted((ik for ik in ru_tab.keys() if isinstance(ik, int))):
            if self.set_unit_fields(k, atk=atk, hp=hp, aspd=aspd, rank=rank, absorb_lv=absorb_lv, grade=grade):
                count += 1
        # Also buff currently active combat allies table if in battle
        if "allies" in bf_tab and bf_tab["allies"][0] == "tab":
            allies = self._read_gctab(bf_tab["allies"][1], include_array=True) or {}
            for k, (vt, vv, _) in allies.items():
                if isinstance(k, int) and vt == "tab":
                    self._sync_ally_entity(vv, atk=atk, hp=hp, aspd=aspd)
        return count

    def weaken_all_enemies(self, target_hp: float = 1.0) -> int:
        """Set all currently spawned enemies' HP to 1 so the next hit cleanly triggers kills/rewards."""
        _, _, bf_tab = self._get_live_roots()
        if not bf_tab or "enemies" not in bf_tab or bf_tab["enemies"][0] != "tab":
            return 0
        enemies = self._read_gctab(bf_tab["enemies"][1], include_array=True) or {}
        count = 0
        for k, (vt, vv, _) in enemies.items():
            if isinstance(k, int) and vt == "tab":
                et = self._read_gctab(vv)
                if et and "hp" in et and et["hp"][0] == "num" and et["hp"][1] > target_hp:
                    if self._safe_write_tab_number(et, "hp", target_hp):
                        count += 1
        return count

    def apply_super_resources(self) -> None:
        """Instantly grant rich in-run resources in live RAM."""
        self.set_coins(999999)
        self.set_jungsu(999)
        self.set_spins_left(99)
        self.set_free_spins(99)
        self.set_spin_cost(0, also_zero_step=True)
        self.set_core_rerolls(99)
        self.set_base_hp(999)
        self.set_originite_pending(9999)
        self.set_shop_free_reroll(True)
        self.set_shop_reroll_cost(0)
        for slot in (1, 2, 3):
            self.set_stone(slot, 99)

    def apply_locks(self, locks: dict[str, Any]) -> None:
        """Enforce active freeze/lock targets (called periodically by UI timer)."""
        if not locks or not self.is_connected():
            return
        try:
            if "originite" in locks:
                self.set_originite(int(locks["originite"]))
            if "coins" in locks:
                self.set_coins(int(locks["coins"]))
            if "jungsu" in locks:
                self.set_jungsu(int(locks["jungsu"]))
            if "spins_left" in locks:
                self.set_spins_left(int(locks["spins_left"]))
            if "free_spins" in locks:
                self.set_free_spins(int(locks["free_spins"]))
            if "spin_cost" in locks:
                self.set_spin_cost(int(locks["spin_cost"]), also_zero_step=(int(locks["spin_cost"]) == 0))
            if "core_rerolls" in locks:
                self.set_core_rerolls(int(locks["core_rerolls"]))
            if "base_hp" in locks:
                self.set_base_hp(int(locks["base_hp"]))
            if "shop_free" in locks and locks["shop_free"]:
                self.set_shop_free_reroll(True)
                self.set_shop_reroll_cost(0)
        except LiveMemoryError:
            pass
