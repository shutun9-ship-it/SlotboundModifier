"""Slotbound (转运军团) game metadata, save manager, and modification helpers."""

from __future__ import annotations

import copy
import datetime
import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any

from lua_codec import parse_lua_save, serialize_lua_save


DEFAULT_SAVE_DIR = os.path.join(os.environ.get("APPDATA", ""), "slotbound_full")
DEFAULT_SAVE_FILE = os.path.join(DEFAULT_SAVE_DIR, "save_fallback.dat")
DEFAULT_GAME_DIR = os.path.join(os.path.expanduser("~"), "Desktop", "转运军团")
DEFAULT_LAUNCHER_EXE = os.path.join(DEFAULT_GAME_DIR, "steamclient_loader_x64.exe")
BACKUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backups")


STAGE_NAMES: dict[int, str] = {
    1: "第1关 · 旷野森林 (Open Forest)",
    2: "第2关 · 深邃洞窟 (Deep Cave)",
    3: "第3关 · 荒芜废土 (Wasteland)",
    4: "第4关 · 失落遗迹 (Lost Ruins)",
    5: "第5关 · 猩红地狱 (Crimson Hell)",
    6: "第6关 · 裂隙空间 (Split Space)",
}

DIFFICULTY_NAMES: dict[int, str] = {
    1: "简单",
    2: "普通",
    3: "困难",
}

GRADE_OPTIONS: list[tuple[str, str]] = [
    ("normal", "普通 (normal)"),
    ("advanced", "进阶 (advanced)"),
    ("rare", "稀有 (rare)"),
    ("legendary", "传说 (legendary)"),
    ("prism", "棱镜 (prism)"),
    ("special", "特殊 (special)"),
]

SYMBOL_NAMES: dict[str, str] = {
    "W": "W · 战士",
    "A": "A · 弓手",
    "M": "M · 法师",
    "D": "D · 盾卫",
    "S": "S · 枪兵",
    "H": "H · 骑兵",
    "Joker": "Joker · 小丑",
}


@dataclass(frozen=True)
class UpgradeInfo:
    key: str
    name: str
    category: str
    desc: str


# Known upgrade keys observed in Slotbound saves and wiki
KNOWN_UPGRADES: list[UpgradeInfo] = [
    # 系统与树解锁
    UpgradeInfo("__tree2", "第二阶段升级树解锁", "系统与面板", "开启完整/进阶升级面板树"),
    UpgradeInfo("__codex", "图鉴系统标志", "系统与面板", "内部图鉴面板解锁标记"),
    UpgradeInfo("codex", "图鉴面板", "系统与面板", "解锁游戏内图鉴功能"),
    UpgradeInfo("blastmachine", "爆破机台解锁", "系统与面板", "解锁爆破老虎机台"),
    # 人口与战力
    UpgradeInfo("maxunit", "指挥上限 I", "人口与战力", "提升场上最大单位数 (+1)"),
    UpgradeInfo("maxunit2", "指挥上限 II", "人口与战力", "进一步提升场上最大单位数 (+1)"),
    UpgradeInfo("maxunit3", "指挥上限 III", "人口与战力", "大幅提升场上最大单位数 (+1)"),
    UpgradeInfo("maxhp", "基地生命提升", "人口与战力", "提升基地最大生命值"),
    UpgradeInfo("noviceshield", "新手护盾", "人口与战力", "前期提供额外基地防护"),
    UpgradeInfo("dormantpower", "沉睡之力", "人口与战力", "强化单位潜能/成长"),
    UpgradeInfo("factionsynergy", "阵营羁绊", "人口与战力", "激活并强化阵营协同效果"),
    # 经济与补给
    UpgradeInfo("startgold", "初始金币 I", "经济与补给", "提升开局初始金币"),
    UpgradeInfo("startgold2", "初始金币 II", "经济与补给", "进一步提升开局初始金币"),
    UpgradeInfo("wingold", "胜利赏金", "经济与补给", "战斗胜利获得额外金币"),
    UpgradeInfo("interest", "金币利息", "经济与补给", "每波根据持币获得利息"),
    UpgradeInfo("comebackgold", "绝境补贴", "经济与补给", "受挫时提供额外金币补给"),
    UpgradeInfo("comebackspin", "绝境转盘", "经济与补给", "受挫时获得保底/额外转盘"),
    UpgradeInfo("itemrefund", "道具返利", "经济与补给", "道具相关退款/返利效果"),
    UpgradeInfo("shopreroll", "商店刷新", "经济与补给", "提升商店刷新能力"),
    UpgradeInfo("startingmerccontract", "初始雇佣契约", "经济与补给", "开局自带雇佣契约核心"),
    UpgradeInfo("mercextend", "雇佣延期", "经济与补给", "延长雇佣/契约效果"),
    # 转盘与品质概率
    UpgradeInfo("slotnudge", "转盘微调 (Nudge)", "转盘与品质", "解锁或强化转盘微调机制"),
    UpgradeInfo("slotodds", "转盘中奖概率", "转盘与品质", "提升老虎机中奖率"),
    UpgradeInfo("slotadvanced", "进阶品质解锁 I", "转盘与品质", "解锁/提升进阶单位出现率"),
    UpgradeInfo("slotadvanced2", "进阶品质提升 II", "转盘与品质", "进一步提升进阶单位出现率"),
    UpgradeInfo("slotadvanced3", "进阶品质提升 III", "转盘与品质", "大幅提升进阶单位出现率"),
    UpgradeInfo("slotrare", "稀有品质解锁 I", "转盘与品质", "解锁/提升稀有单位出现率"),
    UpgradeInfo("slotrare2", "稀有品质提升 II", "转盘与品质", "进一步提升稀有单位出现率"),
    UpgradeInfo("slotrare3", "稀有品质提升 III", "转盘与品质", "大幅提升稀有单位出现率"),
    UpgradeInfo("slotlegend", "传说品质解锁 I", "转盘与品质", "解锁/提升传说单位出现率"),
    UpgradeInfo("slotlegend2", "传说品质提升 II", "转盘与品质", "进一步提升传说单位出现率"),
    UpgradeInfo("slotprism", "棱镜品质解锁", "转盘与品质", "解锁最高阶棱镜单位掉落"),
    # 命运石与研究
    UpgradeInfo("fatestone", "命运石系统解锁", "命运石与研究", "开启命运石系统"),
    UpgradeInfo("stonetwin", "双子命运石", "命运石与研究", "解锁双子石加入卡池"),
    UpgradeInfo("stonespecial", "特殊命运石", "命运石与研究", "解锁特殊石加入卡池"),
    UpgradeInfo("questreroll", "任务刷新", "命运石与研究", "允许刷新命运石任务"),
    # 核心机制
    UpgradeInfo("corereroll", "核心刷新 I", "核心与道具", "增加核心选择免费刷新次数"),
    UpgradeInfo("corereroll2", "核心刷新 II", "核心与道具", "进一步增加核心免费刷新次数"),
    UpgradeInfo("firstcorespin", "首核心转盘优化", "核心与道具", "加快首个核心获取节奏"),
    UpgradeInfo("firstcoreuncommon", "首核心品质提升", "核心与道具", "提升首个核心稀有度"),
    UpgradeInfo("secondcoreuncommon", "次核心品质提升", "核心与道具", "提升第二个核心稀有度"),
    UpgradeInfo("unlock_item_07", "解锁道具 #07", "核心与道具", "将道具 07 加入全局商店池"),
    UpgradeInfo("unlock_item_08", "解锁道具 #08", "核心与道具", "将道具 08 加入全局商店池"),
    UpgradeInfo("unlock_trait_23", "解锁词条 #23", "核心与道具", "将随机词条 23 加入词条池"),
    # 阵营解锁
    UpgradeInfo("unlock_faction_abyss", "解锁深渊阵营", "阵营解锁", "解锁深渊阵营单位"),
    UpgradeInfo("unlock_faction_arcane", "解锁奥术阵营", "阵营解锁", "解锁奥术阵营单位"),
    UpgradeInfo("unlock_faction_undead", "解锁亡灵阵营", "阵营解锁", "解锁亡灵阵营单位"),
    # 核心池解锁
    UpgradeInfo("unlock_core_19", "解锁核心 #19", "核心池解锁", "解锁核心 19"),
    UpgradeInfo("unlock_core_20", "解锁核心 #20", "核心池解锁", "解锁核心 20"),
    UpgradeInfo("unlock_core_21", "解锁核心 #21", "核心池解锁", "解锁核心 21"),
    UpgradeInfo("unlock_core_22", "解锁核心 #22", "核心池解锁", "解锁核心 22"),
    UpgradeInfo("unlock_core_23", "解锁核心 #23", "核心池解锁", "解锁核心 23"),
    UpgradeInfo("unlock_core_27", "解锁核心 #27", "核心池解锁", "解锁核心 27"),
    UpgradeInfo("unlock_core_28", "解锁核心 #28", "核心池解锁", "解锁核心 28"),
    UpgradeInfo("unlock_core_29", "解锁核心 #29", "核心池解锁", "解锁核心 29"),
    UpgradeInfo("unlock_core_31", "解锁核心 #31", "核心池解锁", "解锁核心 31"),
    UpgradeInfo("unlock_core_35", "解锁核心 #35", "核心池解锁", "解锁核心 35"),
    UpgradeInfo("unlock_core_36", "解锁核心 #36", "核心池解锁", "解锁核心 36"),
    UpgradeInfo("unlock_core_37", "解锁核心 #37", "核心池解锁", "解锁核心 37"),
    UpgradeInfo("unlock_core_38", "解锁核心 #38", "核心池解锁", "解锁核心 38"),
    UpgradeInfo("unlock_core_39", "解锁核心 #39", "核心池解锁", "解锁核心 39"),
]

KNOWN_UPGRADE_MAP: dict[str, UpgradeInfo] = {u.key: u for u in KNOWN_UPGRADES}


def is_game_running() -> bool:
    """Return True if Slotbound.exe is currently running on Windows."""
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq Slotbound.exe", "/NH"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            text=True,
            errors="ignore",
        )
        return "Slotbound.exe" in out
    except Exception:
        return False


MAX_SAVE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB (real Lua saves are typically < 1 MB)
_FORBIDDEN_SAVE_FILENAMES = {"slotbound.dat", "slotbound.bak", "slotbound.exe"}
_GAME_INSTALL_MARKERS = ("Slotbound.exe", "love.dll", "steamclient_loader_x64.exe")
_BINARY_MAGIC_PREFIXES = (b"SBDAT", b"MZ", b"PK\x03\x04", b"\x7fELF")


def validate_save_file_path(path: str, check_game_dir: bool = True) -> None:
    """Reject game resource archives (e.g. Game/Slotbound.dat) and binary files before load/save."""
    abs_path = os.path.abspath(path)
    base_lower = os.path.basename(abs_path).lower()
    if base_lower in _FORBIDDEN_SAVE_FILENAMES:
        raise ValueError(
            f"禁止将游戏本体/资源包文件作为存档读写：\n{abs_path}\n\n"
            f"Slotbound.dat 是游戏本体的资源数据文件，修改它会导致游戏完整性校验失败！\n"
            f"正确的存档路径为：\n{DEFAULT_SAVE_FILE}"
        )

    if check_game_dir:
        parent_dir = os.path.dirname(abs_path)
        if parent_dir and os.path.isdir(parent_dir):
            for marker in _GAME_INSTALL_MARKERS:
                if os.path.exists(os.path.join(parent_dir, marker)):
                    raise ValueError(
                        f"检测到目标文件位于游戏安装目录内：\n{abs_path}\n\n"
                        f"为保护游戏文件完整性，禁止读写游戏安装目录中的文件。\n"
                        f"正确的存档路径为：\n{DEFAULT_SAVE_FILE}"
                    )

    if os.path.exists(abs_path):
        size = os.path.getsize(abs_path)
        if size > MAX_SAVE_SIZE_BYTES:
            raise ValueError(
                f"目标文件体积过大（{size / (1024 * 1024):.1f} MB），不是有效的 Lua 存档文件：\n{abs_path}\n\n"
                f"正确的存档路径为：\n{DEFAULT_SAVE_FILE}"
            )
        with open(abs_path, "rb") as fh:
            head = fh.read(4096)
        if head.startswith(_BINARY_MAGIC_PREFIXES) or b"\x00" in head:
            raise ValueError(
                f"检测到二进制文件/游戏资源包文件头，禁止作为存档读写：\n{abs_path}\n\n"
                f"正确的存档路径为：\n{DEFAULT_SAVE_FILE}"
            )


class SaveManager:
    def __init__(self, save_path: str = DEFAULT_SAVE_FILE, backup_dir: str = BACKUP_DIR) -> None:
        self.save_path = save_path
        self.backup_dir = backup_dir
        self.data: dict[Any, Any] = {}
        self.raw_text: str = ""
        os.makedirs(self.backup_dir, exist_ok=True)

    def load(self, path: str | None = None) -> dict[Any, Any]:
        target_path = path if path else self.save_path
        validate_save_file_path(target_path, check_game_dir=True)
        with open(target_path, "r", encoding="utf-8") as fh:
            raw_text = fh.read()
        parsed_data = parse_lua_save(raw_text)
        # Only update state after validation and parsing fully succeed
        self.save_path = target_path
        self.raw_text = raw_text
        self.data = parsed_data
        return self.data

    def create_backup(self, tag: str = "auto") -> str:
        os.makedirs(self.backup_dir, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"save_fallback_{ts}_{tag}.dat"
        dst = os.path.join(self.backup_dir, name)
        if os.path.exists(self.save_path):
            shutil.copy2(self.save_path, dst)
        return dst

    def list_backups(self) -> list[tuple[str, str, int]]:
        """Return list of (filename, fullpath, size_bytes) newest first."""
        os.makedirs(self.backup_dir, exist_ok=True)
        items: list[tuple[float, str, str, int]] = []
        for fn in os.listdir(self.backup_dir):
            fp = os.path.join(self.backup_dir, fn)
            if os.path.isfile(fp) and fn.endswith(".dat"):
                st = os.stat(fp)
                if st.st_size > MAX_SAVE_SIZE_BYTES:
                    continue
                items.append((st.st_mtime, fn, fp, st.st_size))
        items.sort(reverse=True)
        return [(fn, fp, sz) for _, fn, fp, sz in items]

    def restore_backup(self, backup_path: str) -> dict[Any, Any]:
        validate_save_file_path(backup_path, check_game_dir=False)
        validate_save_file_path(self.save_path, check_game_dir=True)
        with open(backup_path, "r", encoding="utf-8") as fh:
            parse_lua_save(fh.read())
        self.create_backup(tag="before_restore")
        shutil.copy2(backup_path, self.save_path)
        return self.load()

    def save(self, create_backup: bool = True, also_update_bak: bool = False) -> str | None:
        validate_save_file_path(self.save_path, check_game_dir=True)
        backup_file = None
        if create_backup and os.path.exists(self.save_path):
            backup_file = self.create_backup(tag="auto")
        serialized = serialize_lua_save(self.data, pretty=False)
        # Validate round-trip before writing!
        parse_lua_save(serialized)
        tmp_path = self.save_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(serialized)
        os.replace(tmp_path, self.save_path)
        if also_update_bak:
            bak_path = os.path.splitext(self.save_path)[0] + ".bak"
            validate_save_file_path(bak_path, check_game_dir=True)
            shutil.copy2(self.save_path, bak_path)
        self.raw_text = serialized
        return backup_file

    # --- High-level modification helpers ---

    def unlock_all_stages_and_difficulties(self, mark_cleared: bool = True) -> None:
        stages = self.data.setdefault("unlockedStages", {})
        u_diff = self.data.setdefault("unlockedDifficulties", {})
        c_diff = self.data.setdefault("clearedDifficulties", {})
        for stage_id in range(1, 7):
            stages[stage_id] = True
            sd = u_diff.setdefault(stage_id, {})
            cd = c_diff.setdefault(stage_id, {})
            for diff_id in range(1, 4):
                sd[diff_id] = True
                if mark_cleared:
                    cd[diff_id] = True

    def prepare_full_upgrade_tree(self, originite_amount: int = 99999) -> None:
        """Give ample Originite and unlock/clear all stages so every single one of the 113 upgrade nodes can be lit up."""
        self.data["originite"] = max(int(originite_amount), int(self.data.get("originite", 0)))
        self.unlock_all_stages_and_difficulties(mark_cleared=True)
        upgrades = self.data.setdefault("upgrades", {})
        upgrades["__tree2"] = True
        upgrades["__codex"] = True
        upgrades["codex"] = True

    def unlock_all_known_upgrades(self) -> int:
        upgrades = self.data.setdefault("upgrades", {})
        added = 0
        for u in KNOWN_UPGRADES:
            if not upgrades.get(u.key):
                upgrades[u.key] = True
                added += 1
        return added

    def get_run_saves(self) -> list[tuple[str, Any, dict[Any, Any]]]:
        """Return list of (category, key, run_dict) for campaign and endless runSaves."""
        runs: list[tuple[str, Any, dict[Any, Any]]] = []
        campaign_runs = self.data.get("runSaves")
        if isinstance(campaign_runs, dict):
            for k, v in campaign_runs.items():
                if isinstance(v, dict) and isinstance(v.get("state"), dict):
                    runs.append(("campaign", k, v))
        endless = self.data.get("endless")
        if isinstance(endless, dict):
            e_runs = endless.get("runSaves")
            if isinstance(e_runs, dict):
                for k, v in e_runs.items():
                    if isinstance(v, dict) and isinstance(v.get("state"), dict):
                        runs.append(("endless", k, v))
        return runs

    def buff_all_units_in_run(
        self,
        run_obj: dict[Any, Any],
        atk: int | float | None = None,
        hp: int | float | None = None,
        aspd: float | None = None,
        rank: int | None = None,
        absorb_lv: int | None = None,
        grade: str | None = None,
    ) -> int:
        state = run_obj.get("state", {})
        bf = state.get("battlefield", {})
        units = bf.get("rosterUnits", {})
        if not isinstance(units, dict):
            return 0
        count = 0
        for unit in units.values():
            if not isinstance(unit, dict):
                continue
            stats = unit.setdefault("stats", {})
            if atk is not None:
                stats["atk"] = atk
            if hp is not None:
                stats["hp"] = hp
            if aspd is not None:
                stats["aspd"] = round(float(aspd), 3)
            if rank is not None:
                unit["rank"] = int(rank)
            if absorb_lv is not None:
                unit["absorbLV"] = int(absorb_lv)
                unit["_absorbLvApplied"] = int(absorb_lv)
            if grade is not None:
                unit["grade"] = grade
            count += 1
        return count

    def clone_data(self) -> dict[Any, Any]:
        return copy.deepcopy(self.data)
