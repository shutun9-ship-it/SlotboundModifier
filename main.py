"""Slotbound (转运军团) 存档修改器 — Modern PyQt6 Desktop GUI."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from game_data import (
    BACKUP_DIR,
    DEFAULT_GAME_DIR,
    DEFAULT_LAUNCHER_EXE,
    DEFAULT_SAVE_DIR,
    DEFAULT_SAVE_FILE,
    DIFFICULTY_NAMES,
    GRADE_OPTIONS,
    KNOWN_UPGRADE_MAP,
    KNOWN_UPGRADES,
    STAGE_NAMES,
    SYMBOL_NAMES,
    SaveManager,
    is_game_running,
)
from live_memory import LiveGameState, LiveMemoryError, SlotboundLiveTrainer, find_slotbound_pid
from lua_codec import parse_lua_save, serialize_lua_save


DARK_QSS = """
QMainWindow, QWidget {
    background-color: #111520;
    color: #e6ecf5;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#HeaderBar {
    background-color: #171c2b;
    border-bottom: 1px solid #283148;
}
QFrame#StatCard {
    background-color: #192033;
    border: 1px solid #2a3450;
    border-radius: 10px;
}
QFrame#HeroCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #232b42, stop:1 #1a2136);
    border: 1px solid #d49b35;
    border-radius: 12px;
}
QGroupBox {
    background-color: #171c2b;
    border: 1px solid #283148;
    border-radius: 10px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: bold;
    color: #f5c35b;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
}
QTabWidget::pane {
    border: 1px solid #283148;
    border-radius: 8px;
    background-color: #141926;
    top: -1px;
}
QTabBar::tab {
    background-color: #181e2e;
    color: #9ba8c2;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border: 1px solid #263047;
    border-bottom: none;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #222b42;
    color: #f7c966;
    border-color: #d49b35;
}
QTabBar::tab:hover:!selected {
    background-color: #1e263a;
    color: #dce4f2;
}
QPushButton {
    background-color: #242d45;
    color: #eaf0fa;
    border: 1px solid #384669;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #2e3a59;
    border-color: #536694;
}
QPushButton:pressed {
    background-color: #1d2538;
}
QPushButton#PrimaryBtn {
    background-color: #d4942a;
    color: #10141e;
    border: 1px solid #f0b94f;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #e6a83a;
}
QPushButton#SuccessBtn {
    background-color: #1f8a70;
    color: #ffffff;
    border: 1px solid #2cb391;
    font-weight: 700;
}
QPushButton#SuccessBtn:hover {
    background-color: #26a385;
}
QPushButton#DangerBtn {
    background-color: #9c3442;
    color: #ffffff;
    border: 1px solid #c94b5c;
}
QPushButton#DangerBtn:hover {
    background-color: #b83d4d;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {
    background-color: #0e121c;
    color: #f0f4fc;
    border: 1px solid #303c59;
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: #d4942a;
    selection-color: #111520;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: #e6a83a;
}
QTableWidget, QListWidget {
    background-color: #0f1420;
    alternate-background-color: #151b2b;
    color: #e6ecf5;
    gridline-color: #232c42;
    border: 1px solid #283148;
    border-radius: 6px;
    selection-background-color: #2e3d63;
    selection-color: #ffffff;
}
QHeaderView::section {
    background-color: #1b2234;
    color: #f2c464;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #283148;
    border-bottom: 1px solid #283148;
    font-weight: bold;
}
QCheckBox {
    spacing: 6px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #48587d;
    background-color: #0e121c;
}
QCheckBox::indicator:checked {
    background-color: #d4942a;
    border-color: #f5c35b;
}
QStatusBar {
    background-color: #171c2b;
    color: #9eb0cf;
    border-top: 1px solid #283148;
}
QScrollBar:vertical {
    background: #111520;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2f3b57;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #46577d;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


def _make_stat_card(title: str, value: str = "—", accent: str = "#f5c35b") -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("StatCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(14, 10, 14, 10)
    layout.setSpacing(4)
    lbl_title = QLabel(title)
    lbl_title.setStyleSheet("color: #93a3c4; font-size: 12px; background: transparent;")
    lbl_val = QLabel(value)
    lbl_val.setStyleSheet(f"color: {accent}; font-size: 20px; font-weight: bold; background: transparent;")
    layout.addWidget(lbl_title)
    layout.addWidget(lbl_val)
    return card, lbl_val


class SlotboundModifierWindow(QMainWindow):
    def __init__(self, auto_attach: bool = True) -> None:
        super().__init__()
        self.setWindowTitle("转运军团 (Slotbound) 实时修改器 v2.0")
        self.resize(1200, 820)
        self.setMinimumSize(1000, 700)

        self.manager = SaveManager(DEFAULT_SAVE_FILE, BACKUP_DIR)
        self.live_trainer = SlotboundLiveTrainer()
        self._last_live_state = LiveGameState()
        self._live_suppress = False
        self._last_live_units_sig: tuple[Any, ...] = ()
        self._auto_attach_enabled = auto_attach

        self.dirty = False
        self._suppress_signals = False
        self._current_run_entries: list[tuple[str, Any, dict[Any, Any]]] = []

        self._build_ui()
        self._load_save_file(DEFAULT_SAVE_FILE, silent_if_missing=False)

        self.proc_timer = QTimer(self)
        self.proc_timer.timeout.connect(self._update_game_status)
        self.proc_timer.start(2500)

        self.live_timer = QTimer(self)
        self.live_timer.timeout.connect(self._on_live_tick)
        self.live_timer.start(400)

        self._update_game_status()
        if auto_attach:
            QTimer.singleShot(150, lambda: self._live_attach(silent=True))

    def closeEvent(self, event: Any) -> None:  # type: ignore[override]
        self.live_timer.stop()
        self.proc_timer.stop()
        self.live_trainer.close()
        super().closeEvent(event)

    # ------------------------------------------------------------------ UI setup

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header Bar
        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        lbl_app = QLabel("🎰 转运军团 (Slotbound) 实时修改器")
        lbl_app.setStyleSheet("font-size: 18px; font-weight: bold; color: #f7c966; background: transparent;")
        self.lbl_path = QLabel(f"离线存档路径: {self.manager.save_path}")
        self.lbl_path.setStyleSheet("font-size: 11px; color: #8c9bb8; background: transparent;")
        title_box.addWidget(lbl_app)
        title_box.addWidget(self.lbl_path)
        hl.addLayout(title_box, 1)

        self.lbl_game_status = QLabel("检查游戏状态...")
        self.lbl_game_status.setStyleSheet(
            "padding: 5px 10px; border-radius: 6px; font-weight: bold; background: #1e2638; color: #9eb0cf;"
        )
        hl.addWidget(self.lbl_game_status)

        btn_open = QPushButton("📂 选择存档")
        btn_open.clicked.connect(self._choose_save_file)
        hl.addWidget(btn_open)

        btn_reload = QPushButton("🔄 重读存档")
        btn_reload.clicked.connect(lambda: self._load_save_file(self.manager.save_path))
        hl.addWidget(btn_reload)

        btn_launch = QPushButton("▶ 启动游戏")
        btn_launch.setObjectName("SuccessBtn")
        btn_launch.clicked.connect(self._launch_game)
        hl.addWidget(btn_launch)

        self.btn_save = QPushButton("💾 保存离线存档")
        self.btn_save.setObjectName("PrimaryBtn")
        self.btn_save.setToolTip("仅用于保存“离线存档”各标签页的修改到 save_fallback.dat；【实时修改】标签页改动直接写入内存即时生效，无需点此保存。")
        self.btn_save.clicked.connect(self._save_changes)
        hl.addWidget(self.btn_save)

        main_layout.addWidget(header)

        # Main Tabs
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(14, 12, 14, 10)
        self.tabs = QTabWidget()
        body_layout.addWidget(self.tabs)
        main_layout.addWidget(body, 1)

        self._build_tab_live()
        self._build_tab_overview()
        self._build_tab_upgrades()
        self._build_tab_runs()
        self._build_tab_stages()
        self._build_tab_codex()
        self._build_tab_backups_raw()

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪 · 支持游戏运行中实时内存修改（零游戏文件改动），也支持离线存档编辑")

    def _build_tab_live(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Connection & Quick Actions banner
        banner = QFrame()
        banner.setObjectName("HeroCard")
        bl = QVBoxLayout(banner)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(8)

        b_top = QHBoxLayout()
        self.lbl_live_banner = QLabel("⚡ 未连接到游戏进程（请先运行《转运军团》，修改器会自动连接）")
        self.lbl_live_banner.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffd166; background: transparent;")
        b_top.addWidget(self.lbl_live_banner, 1)

        self.btn_live_attach = QPushButton("🔗 连接游戏进程")
        self.btn_live_attach.setObjectName("SuccessBtn")
        self.btn_live_attach.clicked.connect(lambda: self._live_attach(silent=False))
        b_top.addWidget(self.btn_live_attach)

        btn_live_refresh = QPushButton("🔄 立即读取")
        btn_live_refresh.clicked.connect(self._live_refresh_now)
        b_top.addWidget(btn_live_refresh)
        bl.addLayout(b_top)

        b_desc = QLabel(
            "实时内存修改模式：直接读写运行中 Slotbound.exe 的 LuaJIT 内存数值，修改后立刻在游戏内生效，无需保存存档或重启游戏，且不改动任何游戏文件（100% 不影响完整性）。"
            " 输入数值后按回车或点击上下箭头立即生效；勾选【🔒 锁定】可保持数值不减！"
        )
        b_desc.setWordWrap(True)
        b_desc.setStyleSheet("color: #cfd9ec; font-size: 12px; background: transparent;")
        bl.addWidget(b_desc)

        quick_row = QHBoxLayout()
        btn_live_super = QPushButton("💰 一键局内土豪资源（即时生效）")
        btn_live_super.setObjectName("PrimaryBtn")
        btn_live_super.setMinimumHeight(36)
        btn_live_super.clicked.connect(self._live_action_super_resources)
        quick_row.addWidget(btn_live_super)

        btn_live_god_army = QPushButton("⚔ 一键全军 3星棱镜神装（即时生效）")
        btn_live_god_army.setObjectName("SuccessBtn")
        btn_live_god_army.setMinimumHeight(36)
        btn_live_god_army.clicked.connect(self._live_action_buff_all_units)
        quick_row.addWidget(btn_live_god_army)

        btn_live_weaken = QPushButton("💥 敌方全体残血 (HP=1)")
        btn_live_weaken.setObjectName("DangerBtn")
        btn_live_weaken.setMinimumHeight(36)
        btn_live_weaken.clicked.connect(self._live_action_weaken_enemies)
        quick_row.addWidget(btn_live_weaken)

        self.chk_live_god_locks = QCheckBox("🔒 一键全锁（无限钱/精华/0费转盘/基地无敌）")
        self.chk_live_god_locks.setStyleSheet("font-weight: bold; color: #4ade80; background: transparent;")
        self.chk_live_god_locks.toggled.connect(self._live_toggle_all_locks)
        quick_row.addWidget(self.chk_live_god_locks)
        bl.addLayout(quick_row)
        layout.addWidget(banner)

        # Split upper resources & lower live units
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Upper: Scrollable Resource Controls
        res_scroll = QScrollArea()
        res_scroll.setWidgetResizable(True)
        res_scroll.setFrameShape(QFrame.Shape.NoFrame)
        res_container = QWidget()
        res_layout = QVBoxLayout(res_container)
        res_layout.setContentsMargins(0, 0, 0, 0)
        res_layout.setSpacing(10)

        def _make_live_spin(lo: int, hi: int, step: int = 1) -> QSpinBox:
            sb = QSpinBox()
            sb.setRange(lo, hi)
            sb.setSingleStep(step)
            sb.setKeyboardTracking(False)
            return sb

        # Group 1: Meta Originite
        grp_meta = QGroupBox("💎 局外资源 · 实时源石 (Originite)")
        ml = QHBoxLayout(grp_meta)
        ml.addWidget(QLabel("当前源石:"))
        self.live_originite = _make_live_spin(0, 99999999, 100)
        self.live_originite.valueChanged.connect(lambda v: self._live_write("originite", lambda: self.live_trainer.set_originite(v), f"实时源石已设为 {v:,}"))
        ml.addWidget(self.live_originite, 1)

        self.lock_originite = QCheckBox("🔒 锁定")
        ml.addWidget(self.lock_originite)

        for lbl, delta in [("+1,000", 1000), ("+10,000", 10000), ("设为 99,999", -99999)]:
            b = QPushButton(lbl)
            if delta < 0:
                b.clicked.connect(lambda _=False, val=-delta: self._live_set_spin_and_write(self.live_originite, val))
            else:
                b.clicked.connect(lambda _=False, d=delta: self._live_set_spin_and_write(self.live_originite, self.live_originite.value() + d))
            ml.addWidget(b)
        res_layout.addWidget(grp_meta)

        # Group 2: Live Run Economy & Battlefield
        grp_run = QGroupBox("💰 局内实时经济、转盘、基地与命运石（回车或改值立即生效）")
        rl = QGridLayout(grp_run)
        rl.setHorizontalSpacing(10)
        rl.setVerticalSpacing(8)

        self.live_coins = _make_live_spin(0, 99999999, 100)
        self.live_coins.valueChanged.connect(lambda v: self._live_write("coins", lambda: self.live_trainer.set_coins(v), f"实时金币已设为 {v:,}"))
        self.lock_coins = QCheckBox("🔒")

        self.live_jungsu = _make_live_spin(0, 9999999, 10)
        self.live_jungsu.valueChanged.connect(lambda v: self._live_write("jungsu", lambda: self.live_trainer.set_jungsu(v), f"实时精华已设为 {v:,}"))
        self.lock_jungsu = QCheckBox("🔒")

        self.live_spins = _make_live_spin(0, 99999, 1)
        self.live_spins.valueChanged.connect(lambda v: self._live_write("spins", lambda: self.live_trainer.set_spins_left(v), f"剩余转盘已设为 {v}"))
        self.lock_spins = QCheckBox("🔒")

        self.live_free_spins = _make_live_spin(0, 99999, 1)
        self.live_free_spins.valueChanged.connect(lambda v: self._live_write("free_spins", lambda: self.live_trainer.set_free_spins(v), f"免费转盘已设为 {v}"))
        self.lock_free_spins = QCheckBox("🔒")

        self.live_spin_cost = _make_live_spin(0, 99999, 50)
        self.live_spin_cost.valueChanged.connect(lambda v: self._live_write("spin_cost", lambda: self.live_trainer.set_spin_cost(v, also_zero_step=(v == 0)), f"单次转盘花费已设为 {v}"))
        self.lock_spin_cost = QCheckBox("🔒")

        self.live_core_rerolls = _make_live_spin(0, 9999, 1)
        self.live_core_rerolls.valueChanged.connect(lambda v: self._live_write("core_rerolls", lambda: self.live_trainer.set_core_rerolls(v), f"核心免费刷新已设为 {v}"))
        self.lock_core_rerolls = QCheckBox("🔒")

        self.live_base_hp = _make_live_spin(1, 99999, 1)
        self.live_base_hp.valueChanged.connect(lambda v: self._live_write("base_hp", lambda: self.live_trainer.set_base_hp(v), f"基地血量已设为 {v}"))
        self.lock_base_hp = QCheckBox("🔒")

        self.live_orig_pending = _make_live_spin(0, 999999, 100)
        self.live_orig_pending.valueChanged.connect(lambda v: self._live_write("orig_pending", lambda: self.live_trainer.set_originite_pending(v), f"本局待领源石已设为 {v:,}"))

        self.live_shop_cost = _make_live_spin(0, 9999, 1)
        self.live_shop_cost.valueChanged.connect(lambda v: self._live_write("shop_cost", lambda: self.live_trainer.set_shop_reroll_cost(v), f"商店刷新花费已设为 {v}"))
        self.lock_shop_free = QCheckBox("🔒 商店免费刷新")
        self.lock_shop_free.toggled.connect(lambda v: self._live_write("shop_free", lambda: self.live_trainer.set_shop_free_reroll(v), "已开启商店免费刷新" if v else "已取消锁定商店免费刷新"))

        self.live_stone1 = _make_live_spin(0, 999, 1)
        self.live_stone1.valueChanged.connect(lambda v: self._live_write("stone1", lambda: self.live_trainer.set_stone(1, v), f"命运石槽 1 已设为 {v}"))
        self.live_stone2 = _make_live_spin(0, 999, 1)
        self.live_stone2.valueChanged.connect(lambda v: self._live_write("stone2", lambda: self.live_trainer.set_stone(2, v), f"命运石槽 2 已设为 {v}"))
        self.live_stone3 = _make_live_spin(0, 999, 1)
        self.live_stone3.valueChanged.connect(lambda v: self._live_write("stone3", lambda: self.live_trainer.set_stone(3, v), f"命运石槽 3 已设为 {v}"))

        grid_items = [
            ("金币 (coins):", self.live_coins, self.lock_coins, 0, 0),
            ("精华 (jungsu):", self.live_jungsu, self.lock_jungsu, 0, 3),
            ("剩余转盘:", self.live_spins, self.lock_spins, 0, 6),
            ("免费转盘:", self.live_free_spins, self.lock_free_spins, 1, 0),
            ("转盘花费:", self.live_spin_cost, self.lock_spin_cost, 1, 3),
            ("核心刷新:", self.live_core_rerolls, self.lock_core_rerolls, 1, 6),
            ("基地血量:", self.live_base_hp, self.lock_base_hp, 2, 0),
            ("本局待领源石:", self.live_orig_pending, None, 2, 3),
            ("商店刷新费:", self.live_shop_cost, self.lock_shop_free, 2, 6),
            ("命运石槽 1:", self.live_stone1, None, 3, 0),
            ("命运石槽 2:", self.live_stone2, None, 3, 3),
            ("命运石槽 3:", self.live_stone3, None, 3, 6),
        ]
        for lbl, w, lock_chk, r, c in grid_items:
            rl.addWidget(QLabel(lbl), r, c)
            rl.addWidget(w, r, c + 1)
            if lock_chk is not None:
                lock_chk.setToolTip("勾选后每 0.4 秒自动维持此数值不变")
                rl.addWidget(lock_chk, r, c + 2)
        res_layout.addWidget(grp_run)
        res_scroll.setWidget(res_container)
        splitter.addWidget(res_scroll)

        # Lower: Live Roster Units Table
        units_box = QGroupBox("⚔ 场上实时军团单位（双击数值直接写入运行中游戏内存，战斗/准备阶段均可即时生效）")
        ul = QVBoxLayout(units_box)

        bulk_bar = QHBoxLayout()
        bulk_bar.addWidget(QLabel("批量实时强化 -> 攻击:"))
        self.live_bulk_atk = QSpinBox()
        self.live_bulk_atk.setRange(1, 9999999)
        self.live_bulk_atk.setValue(9999)
        bulk_bar.addWidget(self.live_bulk_atk)

        bulk_bar.addWidget(QLabel("血量:"))
        self.live_bulk_hp = QSpinBox()
        self.live_bulk_hp.setRange(1, 9999999)
        self.live_bulk_hp.setValue(99999)
        bulk_bar.addWidget(self.live_bulk_hp)

        bulk_bar.addWidget(QLabel("攻速:"))
        self.live_bulk_aspd = QDoubleSpinBox()
        self.live_bulk_aspd.setRange(0.1, 50.0)
        self.live_bulk_aspd.setSingleStep(0.5)
        self.live_bulk_aspd.setValue(5.0)
        bulk_bar.addWidget(self.live_bulk_aspd)

        bulk_bar.addWidget(QLabel("星级:"))
        self.live_bulk_rank = QSpinBox()
        self.live_bulk_rank.setRange(1, 10)
        self.live_bulk_rank.setValue(3)
        bulk_bar.addWidget(self.live_bulk_rank)

        bulk_bar.addWidget(QLabel("品质:"))
        self.live_bulk_grade = QComboBox()
        for code, label in GRADE_OPTIONS:
            if code != "special":
                self.live_bulk_grade.addItem(label, code)
        self.live_bulk_grade.setCurrentIndex(4)  # prism
        bulk_bar.addWidget(self.live_bulk_grade)

        btn_live_apply_bulk = QPushButton("⚡ 立即强化全军")
        btn_live_apply_bulk.setObjectName("PrimaryBtn")
        btn_live_apply_bulk.clicked.connect(self._live_action_custom_bulk_units)
        bulk_bar.addWidget(btn_live_apply_bulk)
        ul.addLayout(bulk_bar)

        self.tbl_live_units = QTableWidget(0, 9)
        self.tbl_live_units.setHorizontalHeaderLabels(
            ["#", "职业", "转职", "品质 (grade)", "星级 (rank)", "吸收等级", "攻击 (atk)", "血量 (hp)", "攻速 (aspd)"]
        )
        self.tbl_live_units.setAlternatingRowColors(True)
        self.tbl_live_units.verticalHeader().setVisible(False)
        luh = self.tbl_live_units.horizontalHeader()
        for i in range(8):
            luh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        luh.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        self.tbl_live_units.itemChanged.connect(self._on_live_unit_cell_changed)
        ul.addWidget(self.tbl_live_units)
        splitter.addWidget(units_box)
        splitter.setSizes([310, 260])

        layout.addWidget(splitter, 1)
        self.tabs.addTab(page, "⚡ 实时修改（无需保存）")

    def _build_tab_overview(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(14)

        # Stat Cards row
        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)
        c1, self.card_originite = _make_stat_card("当前源石 (Originite)", "0", "#f7c966")
        c2, self.card_upgrades = _make_stat_card("已点亮升级节点", "0", "#4ade80")
        c3, self.card_stages = _make_stat_card("已通关难度进度", "0 / 18", "#38bdf8")
        c4, self.card_runs = _make_stat_card("活跃局内存档", "0", "#c084fc")
        c5, self.card_codex = _make_stat_card("已解锁成就 / 图鉴", "0", "#fb923c")
        for c in (c1, c2, c3, c4, c5):
            cards_row.addWidget(c)
        layout.addLayout(cards_row)

        # Hero Card: One-Click All Upgrade Panels
        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero_l = QVBoxLayout(hero)
        hero_l.setContentsMargins(18, 16, 18, 16)
        hero_l.setSpacing(10)

        h_title = QLabel("✨ 一键点亮全部升级面板方案（安全无坏档）")
        h_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffd166; background: transparent;")
        h_desc = QLabel(
            "《转运军团》升级树共有 113 个节点，总计消耗约 6,990 源石，且部分分支需要通关指定关卡才会解锁前置。\n"
            "点击下方按钮将一键执行：① 源石设为 99,999  ② 解锁并通关全部 6 大关卡×3 难度  ③ 解锁完整二级升级树与图鉴  ④ 启用全部已知升级节点。\n"
            "保存后进入游戏打开【升级】界面，所有面板均已解除限制，可随心全部点亮！"
        )
        h_desc.setWordWrap(True)
        h_desc.setStyleSheet("color: #d6dfef; line-height: 1.5; background: transparent;")
        hero_l.addWidget(h_title)
        hero_l.addWidget(h_desc)

        hero_btns = QHBoxLayout()
        btn_all_panel = QPushButton("🚀 一键解锁全部升级面板前置 + 99,999 源石")
        btn_all_panel.setObjectName("PrimaryBtn")
        btn_all_panel.setMinimumHeight(40)
        btn_all_panel.clicked.connect(self._action_prepare_all_upgrades)
        hero_btns.addWidget(btn_all_panel)

        btn_unlock_known = QPushButton("⚡ 同步勾选全部已知升级节点")
        btn_unlock_known.setMinimumHeight(40)
        btn_unlock_known.clicked.connect(self._action_unlock_known_upgrades)
        hero_btns.addWidget(btn_unlock_known)

        btn_all_stages = QPushButton("🏆 一键全关卡全难度通关")
        btn_all_stages.setMinimumHeight(40)
        btn_all_stages.clicked.connect(self._action_unlock_all_stages)
        hero_btns.addWidget(btn_all_stages)
        hero_l.addLayout(hero_btns)
        layout.addWidget(hero)

        # Originite & Meta Stats Editor
        grid_row = QHBoxLayout()
        grid_row.setSpacing(14)

        grp_curr = QGroupBox("💎 局外货币 · 源石 (Originite)")
        cl = QGridLayout(grp_curr)
        cl.addWidget(QLabel("当前源石数量:"), 0, 0)
        self.spin_originite = QSpinBox()
        self.spin_originite.setRange(0, 99999999)
        self.spin_originite.setSingleStep(100)
        self.spin_originite.valueChanged.connect(self._on_originite_changed)
        cl.addWidget(self.spin_originite, 0, 1, 1, 2)

        for idx, (label, val) in enumerate([("+1,000", 1000), ("+10,000", 10000), ("设为 99,999", -99999)]):
            b = QPushButton(label)
            if val < 0:
                b.clicked.connect(lambda _=False, v=-val: self.spin_originite.setValue(v))
            else:
                b.clicked.connect(lambda _=False, v=val: self.spin_originite.setValue(self.spin_originite.value() + v))
            cl.addWidget(b, 1, idx)
        grid_row.addWidget(grp_curr, 1)

        grp_stats = QGroupBox("📊 生涯统计数据 (Achievements)")
        sl = QGridLayout(grp_stats)
        sl.addWidget(QLabel("总游玩局数 (runs):"), 0, 0)
        self.spin_runs = QSpinBox()
        self.spin_runs.setRange(0, 999999)
        self.spin_runs.valueChanged.connect(lambda v: self._set_nested(["achievements", "runs"], v))
        sl.addWidget(self.spin_runs, 0, 1)

        sl.addWidget(QLabel("击败 Boss 数 (bosses):"), 1, 0)
        self.spin_bosses = QSpinBox()
        self.spin_bosses.setRange(0, 999999)
        self.spin_bosses.valueChanged.connect(lambda v: self._set_nested(["achievements", "bosses"], v))
        sl.addWidget(self.spin_bosses, 1, 1)

        sl.addWidget(QLabel("累计游戏时长 (秒):"), 2, 0)
        self.spin_played = QSpinBox()
        self.spin_played.setRange(0, 999999999)
        self.spin_played.valueChanged.connect(lambda v: self._set_nested(["achievements", "played"], v))
        sl.addWidget(self.spin_played, 2, 1)
        grid_row.addWidget(grp_stats, 1)

        layout.addLayout(grid_row)

        # Usage tips
        grp_tips = QGroupBox("📌 使用说明与安全提示")
        tl = QVBoxLayout(grp_tips)
        lbl_tips = QLabel(
            "1. 修改存档前请先关闭正在运行的《转运军团》，否则游戏退出时会用内存中的旧数据覆盖你刚保存的修改。\n"
            "2. 每次点击右上角【保存修改到存档】时，本工具会自动先备份原存档到 backups/ 目录，并做完整性校验，随时可一键还原。\n"
            "3. 想修改正在进行中的战役/无尽对局（金币、精华、转盘次数、基地血量、单位攻击/血量/星级/棱镜品质），请先在游戏内返回主菜单触发局内保存，再切换到【局内存档与军团】标签页修改。"
        )
        lbl_tips.setWordWrap(True)
        lbl_tips.setStyleSheet("color: #b4c2dc; background: transparent;")
        tl.addWidget(lbl_tips)
        layout.addWidget(grp_tips)
        layout.addStretch(1)

        scroll.setWidget(page)
        self.tabs.addTab(scroll, "🏠 快捷修改 · 总览")

    def _build_tab_upgrades(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        top = QHBoxLayout()
        self.edit_upg_search = QLineEdit()
        self.edit_upg_search.setPlaceholderText("搜索升级 Key、名称或说明...")
        self.edit_upg_search.textChanged.connect(self._filter_upgrade_table)
        top.addWidget(self.edit_upg_search, 2)

        self.combo_upg_cat = QComboBox()
        self.combo_upg_cat.addItems(
            ["全部分类", "系统与面板", "人口与战力", "经济与补给", "转盘与品质", "命运石与研究", "核心与道具", "阵营解锁", "核心池解锁", "存档其他项"]
        )
        self.combo_upg_cat.currentTextChanged.connect(self._filter_upgrade_table)
        top.addWidget(self.combo_upg_cat, 1)

        btn_check_all = QPushButton("✅ 启用全部已知升级")
        btn_check_all.clicked.connect(self._action_unlock_known_upgrades)
        top.addWidget(btn_check_all)

        btn_add_key = QPushButton("➕ 添加自定义升级 Key")
        btn_add_key.clicked.connect(self._action_add_custom_upgrade)
        top.addWidget(btn_add_key)
        layout.addLayout(top)

        self.tbl_upgrades = QTableWidget(0, 5)
        self.tbl_upgrades.setHorizontalHeaderLabels(["已点亮", "升级 Key", "中文名称", "分类", "说明 / 值"])
        self.tbl_upgrades.setAlternatingRowColors(True)
        self.tbl_upgrades.verticalHeader().setVisible(False)
        hdr = self.tbl_upgrades.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl_upgrades.itemChanged.connect(self._on_upgrade_item_changed)
        layout.addWidget(self.tbl_upgrades, 1)

        self.tabs.addTab(page, "🌟 升级面板树")

    def _build_tab_runs(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Selector Row
        top = QHBoxLayout()
        top.addWidget(QLabel("选择活跃局内存档:"))
        self.combo_runs = QComboBox()
        self.combo_runs.currentIndexChanged.connect(self._populate_selected_run)
        top.addWidget(self.combo_runs, 2)

        btn_super_run = QPushButton("💰 一键局内土豪资源")
        btn_super_run.setObjectName("PrimaryBtn")
        btn_super_run.clicked.connect(self._action_super_run_resources)
        top.addWidget(btn_super_run)

        btn_buff_army = QPushButton("⚔ 一键强化全军为棱镜神装")
        btn_buff_army.setObjectName("SuccessBtn")
        btn_buff_army.clicked.connect(self._action_buff_all_units)
        top.addWidget(btn_buff_army)
        layout.addLayout(top)

        # Economy & Battlefield Group
        grp_eco = QGroupBox("💰 局内经济、转盘与基地数值")
        el = QGridLayout(grp_eco)

        self.run_coins = QSpinBox()
        self.run_coins.setRange(0, 99999999)
        self.run_coins.valueChanged.connect(lambda v: self._set_run_field(["economy", "coins"], v))

        self.run_jungsu = QSpinBox()
        self.run_jungsu.setRange(0, 9999999)
        self.run_jungsu.valueChanged.connect(lambda v: self._set_run_field(["economy", "jungsu"], v))

        self.run_spins = QSpinBox()
        self.run_spins.setRange(0, 99999)
        self.run_spins.valueChanged.connect(lambda v: self._set_run_field(["economy", "spinsLeft"], v))

        self.run_free_spins = QSpinBox()
        self.run_free_spins.setRange(0, 99999)
        self.run_free_spins.valueChanged.connect(lambda v: self._set_run_field(["economy", "freeSpinCredits"], v))

        self.run_spin_cost = QSpinBox()
        self.run_spin_cost.setRange(0, 99999)
        self.run_spin_cost.valueChanged.connect(lambda v: self._set_run_field(["economy", "spinCost"], v))

        self.run_core_rerolls = QSpinBox()
        self.run_core_rerolls.setRange(0, 9999)
        self.run_core_rerolls.valueChanged.connect(lambda v: self._set_run_field(["economy", "coreFreeRerollsRemaining"], v))

        self.run_base_hp = QSpinBox()
        self.run_base_hp.setRange(1, 99999)
        self.run_base_hp.valueChanged.connect(lambda v: self._set_run_field(["battlefield", "baseHP"], v))

        self.run_orig_pending = QSpinBox()
        self.run_orig_pending.setRange(0, 999999)
        self.run_orig_pending.valueChanged.connect(lambda v: self._set_run_field(["battlefield", "originitePending"], v))

        self.run_stone1 = QSpinBox()
        self.run_stone1.setRange(0, 999)
        self.run_stone1.valueChanged.connect(lambda v: self._set_run_stone(1, v))

        self.run_stone2 = QSpinBox()
        self.run_stone2.setRange(0, 999)
        self.run_stone2.valueChanged.connect(lambda v: self._set_run_stone(2, v))

        self.run_stone3 = QSpinBox()
        self.run_stone3.setRange(0, 999)
        self.run_stone3.valueChanged.connect(lambda v: self._set_run_stone(3, v))

        self.run_free_shop = QCheckBox("商店下次免费刷新")
        self.run_free_shop.toggled.connect(lambda v: self._set_run_field(["inventory", "freeRerollPending"], v))

        fields = [
            ("金币 (coins):", self.run_coins, 0, 0),
            ("精华 (jungsu):", self.run_jungsu, 0, 2),
            ("剩余转盘次数:", self.run_spins, 0, 4),
            ("免费转盘数:", self.run_free_spins, 1, 0),
            ("单次转盘花费:", self.run_spin_cost, 1, 2),
            ("核心免费刷新:", self.run_core_rerolls, 1, 4),
            ("基地血量 (baseHP):", self.run_base_hp, 2, 0),
            ("本局待领源石:", self.run_orig_pending, 2, 2),
            ("命运石槽 1:", self.run_stone1, 3, 0),
            ("命运石槽 2:", self.run_stone2, 3, 2),
            ("命运石槽 3:", self.run_stone3, 3, 4),
        ]
        for lbl, widget, r, c in fields:
            el.addWidget(QLabel(lbl), r, c)
            el.addWidget(widget, r, c + 1)
        el.addWidget(self.run_free_shop, 2, 4, 1, 2)
        layout.addWidget(grp_eco)

        # Units + Cores Splitter
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Units panel
        units_box = QGroupBox("⚔ 场上军团单位编辑（修改后自动同步到内存，支持双击数值修改）")
        ul = QVBoxLayout(units_box)

        buff_bar = QHBoxLayout()
        buff_bar.addWidget(QLabel("批量设定 -> 攻击:"))
        self.bulk_atk = QSpinBox()
        self.bulk_atk.setRange(1, 9999999)
        self.bulk_atk.setValue(9999)
        buff_bar.addWidget(self.bulk_atk)

        buff_bar.addWidget(QLabel("血量:"))
        self.bulk_hp = QSpinBox()
        self.bulk_hp.setRange(1, 9999999)
        self.bulk_hp.setValue(99999)
        buff_bar.addWidget(self.bulk_hp)

        buff_bar.addWidget(QLabel("攻速:"))
        self.bulk_aspd = QDoubleSpinBox()
        self.bulk_aspd.setRange(0.1, 50.0)
        self.bulk_aspd.setSingleStep(0.5)
        self.bulk_aspd.setValue(5.0)
        buff_bar.addWidget(self.bulk_aspd)

        buff_bar.addWidget(QLabel("星级:"))
        self.bulk_rank = QSpinBox()
        self.bulk_rank.setRange(1, 10)
        self.bulk_rank.setValue(3)
        buff_bar.addWidget(self.bulk_rank)

        buff_bar.addWidget(QLabel("品质:"))
        self.bulk_grade = QComboBox()
        for code, label in GRADE_OPTIONS:
            self.bulk_grade.addItem(label, code)
        self.bulk_grade.setCurrentIndex(4)  # prism
        buff_bar.addWidget(self.bulk_grade)

        btn_apply_bulk = QPushButton("应用到本局全部单位")
        btn_apply_bulk.clicked.connect(self._action_apply_custom_bulk_units)
        buff_bar.addWidget(btn_apply_bulk)
        ul.addLayout(buff_bar)

        self.tbl_units = QTableWidget(0, 9)
        self.tbl_units.setHorizontalHeaderLabels(
            ["#", "职业", "品质 (grade)", "星级 (rank)", "吸收等级", "攻击 (atk)", "血量 (hp)", "攻速 (aspd)", "射程 / 词条"]
        )
        self.tbl_units.setAlternatingRowColors(True)
        self.tbl_units.verticalHeader().setVisible(False)
        uh = self.tbl_units.horizontalHeader()
        for i in range(8):
            uh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        uh.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        self.tbl_units.itemChanged.connect(self._on_unit_cell_changed)
        ul.addWidget(self.tbl_units)
        splitter.addWidget(units_box)

        # Cores panel
        cores_box = QGroupBox("🔮 已装备核心层数 (Cores)")
        crl = QVBoxLayout(cores_box)
        self.tbl_cores = QTableWidget(0, 5)
        self.tbl_cores.setHorizontalHeaderLabels(["#", "核心 Key", "ID", "当前层数 (stacks)", "最大层数 (maxStacks)"])
        self.tbl_cores.setAlternatingRowColors(True)
        self.tbl_cores.verticalHeader().setVisible(False)
        ch = self.tbl_cores.horizontalHeader()
        for i in range(4):
            ch.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl_cores.itemChanged.connect(self._on_core_cell_changed)
        crl.addWidget(self.tbl_cores)
        splitter.addWidget(cores_box)
        splitter.setSizes([360, 140])

        layout.addWidget(splitter, 1)
        self.tabs.addTab(page, "⚔ 局内存档与军团")

    def _build_tab_stages(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        top = QHBoxLayout()
        lbl = QLabel("勾选或取消各关卡与难度的解锁/通关状态（通关全部关卡后，所有升级树分支都将解除锁定）")
        lbl.setStyleSheet("color: #b4c2dc;")
        top.addWidget(lbl, 1)

        btn_unlock_only = QPushButton("🔓 解锁全部关卡与难度")
        btn_unlock_only.clicked.connect(lambda: self._action_unlock_all_stages(mark_cleared=False))
        top.addWidget(btn_unlock_only)

        btn_clear_all = QPushButton("🏆 全部解锁并标记通关")
        btn_clear_all.setObjectName("PrimaryBtn")
        btn_clear_all.clicked.connect(lambda: self._action_unlock_all_stages(mark_cleared=True))
        top.addWidget(btn_clear_all)
        layout.addLayout(top)

        self.tbl_stages = QTableWidget(6, 8)
        self.tbl_stages.setHorizontalHeaderLabels(
            [
                "关卡",
                "关卡解锁",
                "简单 · 解锁",
                "简单 · 通关",
                "普通 · 解锁",
                "普通 · 通关",
                "困难 · 解锁",
                "困难 · 通关",
            ]
        )
        self.tbl_stages.setAlternatingRowColors(True)
        self.tbl_stages.verticalHeader().setVisible(False)
        sh = self.tbl_stages.horizontalHeader()
        sh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 8):
            sh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_stages.itemChanged.connect(self._on_stage_cell_changed)
        layout.addWidget(self.tbl_stages, 1)

        self.tabs.addTab(page, "🗺 关卡与难度")

    def _build_tab_codex(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        top = QHBoxLayout()
        self.lbl_codex_summary = QLabel("图鉴与成就统计")
        self.lbl_codex_summary.setStyleSheet("font-weight: bold; color: #f5c35b;")
        top.addWidget(self.lbl_codex_summary, 1)

        btn_add_codex = QPushButton("➕ 添加条目到当前分类")
        btn_add_codex.clicked.connect(self._action_add_codex_entry)
        top.addWidget(btn_add_codex)
        layout.addLayout(top)

        self.codex_tabs = QTabWidget()
        self.codex_lists: dict[str, QListWidget] = {}
        for key, label in [
            ("achievements", "🏆 成就 (achievements.unlocked)"),
            ("units", "🛡 单位图鉴 (discovery.units)"),
            ("enemies", "👹 敌人图鉴 (discovery.enemies)"),
            ("cores", "🔮 核心图鉴 (discovery.cores)"),
            ("items", "🎒 道具图鉴 (discovery.items)"),
        ]:
            lw = QListWidget()
            self.codex_lists[key] = lw
            self.codex_tabs.addTab(lw, label)
        layout.addWidget(self.codex_tabs, 1)

        self.tabs.addTab(page, "📖 图鉴与成就")

    def _build_tab_backups_raw(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Backups
        left = QGroupBox("🛡 自动备份与一键还原")
        ll = QVBoxLayout(left)
        self.list_backups = QListWidget()
        ll.addWidget(self.list_backups, 1)

        b_row1 = QHBoxLayout()
        btn_mk_bak = QPushButton("📦 立即备份当前存档")
        btn_mk_bak.clicked.connect(self._action_manual_backup)
        b_row1.addWidget(btn_mk_bak)

        btn_restore = QPushButton("⏪ 还原选中备份")
        btn_restore.setObjectName("DangerBtn")
        btn_restore.clicked.connect(self._action_restore_backup)
        b_row1.addWidget(btn_restore)
        ll.addLayout(b_row1)

        b_row2 = QHBoxLayout()
        btn_open_save_dir = QPushButton("📁 打开游戏存档文件夹")
        btn_open_save_dir.clicked.connect(lambda: self._open_folder(os.path.dirname(self.manager.save_path)))
        b_row2.addWidget(btn_open_save_dir)

        btn_open_bak_dir = QPushButton("📁 打开备份文件夹")
        btn_open_bak_dir.clicked.connect(lambda: self._open_folder(self.manager.backup_dir))
        b_row2.addWidget(btn_open_bak_dir)
        ll.addLayout(b_row2)
        splitter.addWidget(left)

        # Right: Raw Lua Inspector / Editor
        right = QGroupBox("🧾 Lua 原始存档预览与高级编辑")
        rl = QVBoxLayout(right)
        r_top = QHBoxLayout()
        self.edit_raw_find = QLineEdit()
        self.edit_raw_find.setPlaceholderText("输入关键词搜索 Lua 存档内容...")
        self.edit_raw_find.returnPressed.connect(self._find_in_raw_lua)
        r_top.addWidget(self.edit_raw_find, 1)

        btn_find = QPushButton("🔍 查找下一个")
        btn_find.clicked.connect(self._find_in_raw_lua)
        r_top.addWidget(btn_find)

        btn_refresh_raw = QPushButton("🔄 刷新预览")
        btn_refresh_raw.clicked.connect(self._refresh_raw_preview)
        r_top.addWidget(btn_refresh_raw)

        btn_apply_raw = QPushButton("✔ 应用源码修改")
        btn_apply_raw.setObjectName("PrimaryBtn")
        btn_apply_raw.clicked.connect(self._apply_raw_lua)
        r_top.addWidget(btn_apply_raw)
        rl.addLayout(r_top)

        self.txt_raw_lua = QPlainTextEdit()
        self.txt_raw_lua.setFont(QFont("Consolas", 10))
        rl.addWidget(self.txt_raw_lua, 1)
        splitter.addWidget(right)
        splitter.setSizes([360, 740])

        layout.addWidget(splitter, 1)
        self.tabs.addTab(page, "🛡 备份与源码")

    # ------------------------------------------------------------------ Loading & Refreshing

    def _mark_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        if dirty:
            self.btn_save.setText("💾 保存离线存档 *")
        else:
            self.btn_save.setText("💾 保存离线存档")

    def _update_game_status(self) -> None:
        if self.live_trainer.is_connected():
            self.lbl_game_status.setText(f"⚡ 实时已连接 (PID {self.live_trainer.pid})")
            self.lbl_game_status.setStyleSheet(
                "padding: 5px 10px; border-radius: 6px; font-weight: bold; background: #14332a; color: #4ade80; border: 1px solid #1f8a70;"
            )
            return
        running = is_game_running()
        if running:
            self.lbl_game_status.setText("🟡 检测到游戏运行 · 待连接实时修改")
            self.lbl_game_status.setStyleSheet(
                "padding: 5px 10px; border-radius: 6px; font-weight: bold; background: #3d3117; color: #ffd166; border: 1px solid #d4942a;"
            )
            if self._auto_attach_enabled:
                self._live_attach(silent=True)
        else:
            self.lbl_game_status.setText("● 游戏未运行 · 可编辑离线存档")
            self.lbl_game_status.setStyleSheet(
                "padding: 5px 10px; border-radius: 6px; font-weight: bold; background: #1e2638; color: #9eb0cf; border: 1px solid #303c59;"
            )

    # ------------------------------------------------------------------ Live Memory Trainer Logic

    def _live_attach(self, silent: bool = False) -> None:
        try:
            pid = self.live_trainer.attach()
        except Exception as exc:
            self._update_live_controls_enabled(False)
            self.lbl_live_banner.setText("⚡ 未连接到游戏进程（请先运行《转运军团》，然后点击【连接游戏进程】）")
            if not silent:
                QMessageBox.warning(self, "连接游戏失败", str(exc))
            return
        self._update_game_status()
        self._live_refresh_now()
        self.status_bar.showMessage(f"⚡ 已连接到运行中的 Slotbound.exe (PID {pid})，实时修改已就绪！")

    def _update_live_controls_enabled(self, connected: bool) -> None:
        for w in (
            self.live_originite,
            self.lock_originite,
            self.live_coins,
            self.lock_coins,
            self.live_jungsu,
            self.lock_jungsu,
            self.live_spins,
            self.lock_spins,
            self.live_free_spins,
            self.lock_free_spins,
            self.live_spin_cost,
            self.lock_spin_cost,
            self.live_core_rerolls,
            self.lock_core_rerolls,
            self.live_base_hp,
            self.lock_base_hp,
            self.live_orig_pending,
            self.live_shop_cost,
            self.lock_shop_free,
            self.live_stone1,
            self.live_stone2,
            self.live_stone3,
            self.chk_live_god_locks,
        ):
            w.setEnabled(connected)

    def _collect_active_locks(self) -> dict[str, Any]:
        locks: dict[str, Any] = {}
        if self.lock_originite.isChecked():
            locks["originite"] = self.live_originite.value()
        if self.lock_coins.isChecked():
            locks["coins"] = self.live_coins.value()
        if self.lock_jungsu.isChecked():
            locks["jungsu"] = self.live_jungsu.value()
        if self.lock_spins.isChecked():
            locks["spins_left"] = self.live_spins.value()
        if self.lock_free_spins.isChecked():
            locks["free_spins"] = self.live_free_spins.value()
        if self.lock_spin_cost.isChecked():
            locks["spin_cost"] = self.live_spin_cost.value()
        if self.lock_core_rerolls.isChecked():
            locks["core_rerolls"] = self.live_core_rerolls.value()
        if self.lock_base_hp.isChecked():
            locks["base_hp"] = self.live_base_hp.value()
        if self.lock_shop_free.isChecked():
            locks["shop_free"] = True
        return locks

    def _on_live_tick(self) -> None:
        if not self.live_trainer.is_connected():
            if self._last_live_state.connected:
                self._last_live_state = LiveGameState()
                self._last_live_units_sig = ()
                self._update_live_controls_enabled(False)
                self.lbl_live_banner.setText("⚡ 游戏已关闭或连接已断开（重新启动游戏后会自动重连）")
                self.tbl_live_units.setRowCount(0)
                self._update_game_status()
            return

        locks = self._collect_active_locks()
        if locks:
            self.live_trainer.apply_locks(locks)

        # Refresh UI values periodically when user is viewing Live tab (or immediately after attach)
        if self.tabs.currentIndex() == 0:
            self._live_refresh_now()

    def _live_refresh_now(self) -> None:
        st = self.live_trainer.read_state()
        self._last_live_state = st
        if not st.connected:
            self._update_live_controls_enabled(False)
            self.lbl_live_banner.setText("⚡ 未连接到游戏进程（请先启动《转运军团》，修改器会自动连接）")
            return

        self._update_live_controls_enabled(True)
        stage_label = STAGE_NAMES.get(st.stage, f"第{st.stage}关") if st.stage else "主菜单"
        diff_label = DIFFICULTY_NAMES.get(st.difficulty, f"难度{st.difficulty}") if st.difficulty else ""
        phase_map = {"spin": "转盘准备", "battle": "战斗中", "menu": "主菜单", "mainmenu": "主菜单"}
        phase_cn = phase_map.get(st.phase, st.phase or "待机")
        extra_enemy = f" | 场上敌人: {st.enemy_count}" if st.enemy_count > 0 else ""
        self.lbl_live_banner.setText(
            f"⚡ 实时已连接 (PID {st.pid}) · 状态: {phase_cn} · {stage_label} {diff_label} · 单位: {len(st.units)}{extra_enemy}"
        )

        self._live_suppress = True
        try:
            def _sync_spin(sb: QSpinBox, val: int, locked: bool = False) -> None:
                if not sb.hasFocus() and not locked:
                    sb.setValue(max(sb.minimum(), min(sb.maximum(), int(val))))

            if st.originite is not None:
                _sync_spin(self.live_originite, st.originite, self.lock_originite.isChecked())
            _sync_spin(self.live_coins, st.coins, self.lock_coins.isChecked())
            _sync_spin(self.live_jungsu, st.jungsu, self.lock_jungsu.isChecked())
            _sync_spin(self.live_spins, st.spins_left, self.lock_spins.isChecked())
            _sync_spin(self.live_free_spins, st.free_spins, self.lock_free_spins.isChecked())
            _sync_spin(self.live_spin_cost, st.spin_cost, self.lock_spin_cost.isChecked())
            _sync_spin(self.live_core_rerolls, st.core_free_rerolls, self.lock_core_rerolls.isChecked())
            _sync_spin(self.live_base_hp, st.base_hp, self.lock_base_hp.isChecked())
            _sync_spin(self.live_orig_pending, st.originite_pending)
            _sync_spin(self.live_shop_cost, st.shop_reroll_cost, self.lock_shop_free.isChecked())
            _sync_spin(self.live_stone1, st.stones.get(1, 0))
            _sync_spin(self.live_stone2, st.stones.get(2, 0))
            _sync_spin(self.live_stone3, st.stones.get(3, 0))

            # Update live units table only if not currently editing a cell and data changed
            if self.tbl_live_units.state() != QTableWidget.State.EditingState:
                sig = tuple(
                    (u.slot_index, u.sym, u.subclass, u.grade, u.rank, u.absorb_lv, u.atk, u.hp, u.aspd)
                    for u in st.units
                )
                if sig != self._last_live_units_sig:
                    self._last_live_units_sig = sig
                    self.tbl_live_units.setRowCount(len(st.units))
                    for r, u in enumerate(st.units):
                        vals = [
                            str(u.slot_index),
                            SYMBOL_NAMES.get(u.sym, u.sym),
                            u.subclass or "—",
                            u.grade,
                            str(u.rank),
                            str(u.absorb_lv),
                            str(u.atk),
                            str(u.hp),
                            str(u.aspd),
                        ]
                        for c, text in enumerate(vals):
                            it = QTableWidgetItem(text)
                            it.setData(Qt.ItemDataRole.UserRole, u.slot_index)
                            if c in (0, 1, 2):
                                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                            else:
                                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable)
                            self.tbl_live_units.setItem(r, c, it)
        finally:
            self._live_suppress = False

    def _live_set_spin_and_write(self, sb: QSpinBox, value: int) -> None:
        sb.setValue(max(sb.minimum(), min(sb.maximum(), int(value))))

    def _live_write(self, _tag: str, fn: Any, ok_msg: str) -> None:
        if self._live_suppress:
            return
        if not self.live_trainer.is_connected():
            self.status_bar.showMessage("未连接到游戏进程，请先启动游戏并点击【连接游戏进程】。")
            return
        try:
            ok = fn()
            if ok:
                self.status_bar.showMessage(f"⚡ {ok_msg}（已即时生效）")
            else:
                self.status_bar.showMessage("⚠ 当前阶段该字段尚未初始化（例如在主菜单时局内字段未创建）")
        except Exception as exc:
            self.status_bar.showMessage(f"实时写入失败: {exc}")

    def _live_toggle_all_locks(self, checked: bool) -> None:
        if checked and self.live_trainer.is_connected():
            self._live_suppress = True
            try:
                if self.live_coins.value() < 99999:
                    self.live_coins.setValue(999999)
                if self.live_jungsu.value() < 99:
                    self.live_jungsu.setValue(999)
                if self.live_spins.value() < 10:
                    self.live_spins.setValue(99)
                self.live_spin_cost.setValue(0)
                if self.live_base_hp.value() < 99:
                    self.live_base_hp.setValue(999)
            finally:
                self._live_suppress = False
        for chk in (
            self.lock_coins,
            self.lock_jungsu,
            self.lock_spins,
            self.lock_spin_cost,
            self.lock_base_hp,
            self.lock_shop_free,
        ):
            chk.setChecked(checked)
        if checked and self.live_trainer.is_connected():
            self.live_trainer.apply_locks(self._collect_active_locks())
            self.status_bar.showMessage("🔒 已开启全项实时锁定（无限金币/精华/0费转盘/基地无敌/免费刷新）！")
        elif not checked:
            self.status_bar.showMessage("🔓 已解除全部实时锁定。")

    def _live_action_super_resources(self) -> None:
        if not self.live_trainer.is_connected():
            QMessageBox.information(self, "未连接游戏", "请先启动《转运军团》并点击【连接游戏进程】。")
            return
        try:
            self.live_trainer.apply_super_resources()
            self._live_refresh_now()
            self.status_bar.showMessage("⚡ 已实时注入局内土豪资源（金币 999,999 / 精华 999 / 转盘 99 / 0花费 / 基地血量 999 / 命运石 99）！")
        except Exception as exc:
            QMessageBox.warning(self, "实时修改失败", str(exc))

    def _live_action_buff_all_units(self) -> None:
        if not self.live_trainer.is_connected():
            QMessageBox.information(self, "未连接游戏", "请先启动《转运军团》并点击【连接游戏进程】。")
            return
        try:
            cnt = self.live_trainer.buff_all_units(atk=9999, hp=99999, aspd=5.0, rank=3, absorb_lv=100, grade="prism")
            self._last_live_units_sig = ()
            self._live_refresh_now()
            if cnt > 0:
                self.status_bar.showMessage(f"⚡ 已实时将场上 {cnt} 个单位全部强化为 3星棱镜神装！")
            else:
                QMessageBox.information(self, "场上暂无单位", "当前场上还没有可强化的单位（请进入对局并召唤单位后再点）。")
        except Exception as exc:
            QMessageBox.warning(self, "实时强化失败", str(exc))

    def _live_action_custom_bulk_units(self) -> None:
        if not self.live_trainer.is_connected():
            QMessageBox.information(self, "未连接游戏", "请先启动《转运军团》并点击【连接游戏进程】。")
            return
        try:
            cnt = self.live_trainer.buff_all_units(
                atk=self.live_bulk_atk.value(),
                hp=self.live_bulk_hp.value(),
                aspd=self.live_bulk_aspd.value(),
                rank=self.live_bulk_rank.value(),
                grade=self.live_bulk_grade.currentData(),
            )
            self._last_live_units_sig = ()
            self._live_refresh_now()
            self.status_bar.showMessage(f"⚡ 已按自定义参数实时强化场上 {cnt} 个单位！")
        except Exception as exc:
            QMessageBox.warning(self, "实时强化失败", str(exc))

    def _live_action_weaken_enemies(self) -> None:
        if not self.live_trainer.is_connected():
            QMessageBox.information(self, "未连接游戏", "请先启动《转运军团》并点击【连接游戏进程】。")
            return
        try:
            cnt = self.live_trainer.weaken_all_enemies(target_hp=1.0)
            self._live_refresh_now()
            if cnt > 0:
                self.status_bar.showMessage(f"💥 已将场上 {cnt} 个敌人的血量实时削减至 1！")
            else:
                self.status_bar.showMessage("当前战斗场上没有存活的敌人（请在开战后敌人刷出时点击）。")
        except Exception as exc:
            QMessageBox.warning(self, "操作失败", str(exc))

    def _on_live_unit_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._live_suppress or not self.live_trainer.is_connected():
            return
        slot_idx = item.data(Qt.ItemDataRole.UserRole)
        if slot_idx is None:
            return
        col = item.column()
        txt = item.text().strip()
        try:
            kwargs: dict[str, Any] = {}
            if col == 3:
                kwargs["grade"] = txt
            elif col == 4:
                kwargs["rank"] = int(txt)
            elif col == 5:
                kwargs["absorb_lv"] = int(txt)
            elif col == 6:
                kwargs["atk"] = float(txt)
            elif col == 7:
                kwargs["hp"] = float(txt)
            elif col == 8:
                kwargs["aspd"] = float(txt)
            else:
                return
            ok = self.live_trainer.set_unit_fields(int(slot_idx), **kwargs)
            self._last_live_units_sig = ()
            if ok:
                self.status_bar.showMessage(f"⚡ 已实时更新单位 #{slot_idx} 的属性！")
            else:
                self.status_bar.showMessage(f"⚠ 未能更新单位 #{slot_idx}（请检查品质名是否为 normal/advanced/rare/legendary/prism）")
        except ValueError:
            QMessageBox.warning(self, "数值格式错误", f"无法将 {txt!r} 解析为有效数字。")
            self._last_live_units_sig = ()
            self._live_refresh_now()

    def _load_save_file(self, path: str, silent_if_missing: bool = False) -> None:
        if not os.path.exists(path):
            if not silent_if_missing:
                QMessageBox.warning(
                    self,
                    "未找到默认存档",
                    f"未找到存档文件:\n{path}\n\n请点击右上角【选择存档】手动定位 save_fallback.dat。",
                )
            return
        try:
            self.manager.load(path)
        except Exception as exc:
            QMessageBox.critical(self, "读取存档失败", f"解析存档时发生错误:\n{exc}")
            return

        self.lbl_path.setText(f"存档路径: {self.manager.save_path}")
        self._mark_dirty(False)
        self._refresh_all_views()
        self.status_bar.showMessage(f"已成功读取存档: {self.manager.save_path}")

    def _refresh_all_views(self) -> None:
        self._suppress_signals = True
        try:
            self._refresh_overview()
            self._refresh_upgrades_table()
            self._refresh_runs_dropdown()
            self._refresh_stages_table()
            self._refresh_codex()
            self._refresh_backups_list()
            self._refresh_raw_preview()
        finally:
            self._suppress_signals = False

    def _refresh_overview(self) -> None:
        d = self.manager.data
        orig = int(d.get("originite", 0) or 0)
        self.spin_originite.setValue(orig)
        self.card_originite.setText(f"{orig:,}")

        upgs = d.get("upgrades", {})
        enabled_upgs = sum(1 for k, v in upgs.items() if v is True and not str(k).startswith("__")) if isinstance(upgs, dict) else 0
        self.card_upgrades.setText(f"{enabled_upgs} 项")

        cleared = d.get("clearedDifficulties", {})
        cleared_cnt = 0
        if isinstance(cleared, dict):
            for st_id in range(1, 7):
                st_map = cleared.get(st_id, {})
                if isinstance(st_map, dict):
                    cleared_cnt += sum(1 for df in range(1, 4) if st_map.get(df))
        self.card_stages.setText(f"{cleared_cnt} / 18")

        runs = self.manager.get_run_saves()
        self.card_runs.setText(f"{len(runs)} 个")

        ach = d.get("achievements", {})
        ach_cnt = len(ach.get("unlocked", {})) if isinstance(ach, dict) and isinstance(ach.get("unlocked"), dict) else 0
        disc = d.get("discovery", {})
        disc_cnt = 0
        if isinstance(disc, dict):
            for k in ("units", "enemies", "cores", "items"):
                if isinstance(disc.get(k), dict):
                    disc_cnt += len(disc[k])
        self.card_codex.setText(f"{ach_cnt} / {disc_cnt}")

        if isinstance(ach, dict):
            self.spin_runs.setValue(int(ach.get("runs", 0) or 0))
            self.spin_bosses.setValue(int(ach.get("bosses", 0) or 0))
            self.spin_played.setValue(int(ach.get("played", 0) or 0))

    def _refresh_upgrades_table(self) -> None:
        upgs = self.manager.data.setdefault("upgrades", {})
        rows: list[tuple[str, str, str, str, Any]] = []
        seen: set[str] = set()
        for info in KNOWN_UPGRADES:
            seen.add(info.key)
            rows.append((info.key, info.name, info.category, info.desc, upgs.get(info.key, False)))
        for k, v in upgs.items():
            ks = str(k)
            if ks not in seen:
                rows.append((ks, f"存档自定义项 ({ks})", "存档其他项", f"当前值: {v!r}", v))

        self.tbl_upgrades.setRowCount(len(rows))
        for r, (key, name, cat, desc, val) in enumerate(rows):
            chk_item = QTableWidgetItem()
            if isinstance(val, bool) or val is None:
                chk_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                chk_item.setCheckState(Qt.CheckState.Checked if val else Qt.CheckState.Unchecked)
            else:
                chk_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                chk_item.setText(str(val))
            chk_item.setData(Qt.ItemDataRole.UserRole, key)
            self.tbl_upgrades.setItem(r, 0, chk_item)

            for c, text in enumerate((key, name, cat, desc), start=1):
                it = QTableWidgetItem(text)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if c == 1:
                    it.setForeground(QColor("#7dd3fc"))
                self.tbl_upgrades.setItem(r, c, it)

        self._filter_upgrade_table()

    def _filter_upgrade_table(self) -> None:
        query = self.edit_upg_search.text().strip().lower()
        cat = self.combo_upg_cat.currentText()
        for r in range(self.tbl_upgrades.rowCount()):
            key_txt = self.tbl_upgrades.item(r, 1).text().lower()
            name_txt = self.tbl_upgrades.item(r, 2).text().lower()
            cat_txt = self.tbl_upgrades.item(r, 3).text()
            desc_txt = self.tbl_upgrades.item(r, 4).text().lower()
            cat_ok = (cat == "全部分类") or (cat_txt == cat)
            q_ok = (not query) or (query in key_txt or query in name_txt or query in desc_txt)
            self.tbl_upgrades.setRowHidden(r, not (cat_ok and q_ok))

    def _refresh_runs_dropdown(self) -> None:
        prev_idx = self.combo_runs.currentIndex()
        self.combo_runs.clear()
        self._current_run_entries = self.manager.get_run_saves()
        if not self._current_run_entries:
            self.combo_runs.addItem("（当前无进行中的局内存档）")
            self._populate_selected_run()
            return
        for cat, key, run_obj in self._current_run_entries:
            stage = run_obj.get("stage", key)
            diff = run_obj.get("difficulty", 1)
            wave = run_obj.get("wave", 1)
            mode_cn = "无尽" if cat == "endless" else "战役"
            st_name = STAGE_NAMES.get(stage, f"第{stage}关")
            df_name = DIFFICULTY_NAMES.get(diff, f"难度{diff}")
            self.combo_runs.addItem(f"[{mode_cn}] {st_name} · {df_name} · 第{wave}波 (Key={key})")
        if 0 <= prev_idx < len(self._current_run_entries):
            self.combo_runs.setCurrentIndex(prev_idx)
        self._populate_selected_run()

    def _get_selected_run(self) -> dict[Any, Any] | None:
        idx = self.combo_runs.currentIndex()
        if idx < 0 or idx >= len(self._current_run_entries):
            return None
        return self._current_run_entries[idx][2]

    def _populate_selected_run(self) -> None:
        prev_sup = self._suppress_signals
        self._suppress_signals = True
        try:
            run_obj = self._get_selected_run()
            enabled = run_obj is not None
            for w in (
                self.run_coins,
                self.run_jungsu,
                self.run_spins,
                self.run_free_spins,
                self.run_spin_cost,
                self.run_core_rerolls,
                self.run_base_hp,
                self.run_orig_pending,
                self.run_stone1,
                self.run_stone2,
                self.run_stone3,
                self.run_free_shop,
            ):
                w.setEnabled(enabled)
            if not run_obj:
                self.tbl_units.setRowCount(0)
                self.tbl_cores.setRowCount(0)
                return

            state = run_obj.get("state", {})
            eco = state.get("economy", {})
            bf = state.get("battlefield", {})
            inv = state.get("inventory", {})

            self.run_coins.setValue(int(eco.get("coins", 0) or 0))
            self.run_jungsu.setValue(int(eco.get("jungsu", 0) or 0))
            self.run_spins.setValue(int(eco.get("spinsLeft", 0) or 0))
            self.run_free_spins.setValue(int(eco.get("freeSpinCredits", 0) or 0))
            self.run_spin_cost.setValue(int(eco.get("spinCost", 100) or 0))
            self.run_core_rerolls.setValue(int(eco.get("coreFreeRerollsRemaining", 0) or 0))
            self.run_base_hp.setValue(int(bf.get("baseHP", 6) or 6))
            self.run_orig_pending.setValue(int(bf.get("originitePending", 0) or 0))
            stones = inv.get("ownedStones", {}) if isinstance(inv, dict) else {}
            self.run_stone1.setValue(int(stones.get(1, 0) or 0))
            self.run_stone2.setValue(int(stones.get(2, 0) or 0))
            self.run_stone3.setValue(int(stones.get(3, 0) or 0))
            self.run_free_shop.setChecked(bool(inv.get("freeRerollPending", False)))

            # Units table
            units = bf.get("rosterUnits", {})
            unit_items = sorted(units.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 999) if isinstance(units, dict) else []
            self.tbl_units.setRowCount(len(unit_items))
            for r, (ukey, u) in enumerate(unit_items):
                if not isinstance(u, dict):
                    continue
                stats = u.get("stats", {}) if isinstance(u.get("stats"), dict) else {}
                sym = str(u.get("sym", "?"))
                ro = u.get("randomOption", {})
                ro_name = ro.get("name", "") if isinstance(ro, dict) else ""
                ro_val = ro.get("variant", {}).get("value", "") if isinstance(ro, dict) and isinstance(ro.get("variant"), dict) else ""
                extra = f"射程 {stats.get('distance', '')}" + (f" | 词条: {ro_name} {ro_val}" if ro_name else "")

                vals = [
                    str(ukey),
                    SYMBOL_NAMES.get(sym, sym),
                    str(u.get("grade", "normal")),
                    str(u.get("rank", 1)),
                    str(u.get("absorbLV", 1)),
                    str(stats.get("atk", 0)),
                    str(stats.get("hp", 0)),
                    str(stats.get("aspd", 1.0)),
                    extra,
                ]
                for c, text in enumerate(vals):
                    it = QTableWidgetItem(text)
                    it.setData(Qt.ItemDataRole.UserRole, ukey)
                    if c in (0, 1, 8):
                        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    else:
                        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable)
                    self.tbl_units.setItem(r, c, it)

            # Cores table
            cores = state.get("cores", {})
            core_items = sorted(cores.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 999) if isinstance(cores, dict) else []
            self.tbl_cores.setRowCount(len(core_items))
            for r, (ckey, core) in enumerate(core_items):
                if not isinstance(core, dict):
                    continue
                vals = [
                    str(ckey),
                    str(core.get("key", "")),
                    str(core.get("id", "")),
                    str(core.get("stacks", 0)),
                    str(core.get("maxStacks", 0)),
                ]
                for c, text in enumerate(vals):
                    it = QTableWidgetItem(text)
                    it.setData(Qt.ItemDataRole.UserRole, ckey)
                    if c in (3, 4):
                        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable)
                    else:
                        it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    self.tbl_cores.setItem(r, c, it)
        finally:
            self._suppress_signals = prev_sup

    def _refresh_stages_table(self) -> None:
        u_stages = self.manager.data.setdefault("unlockedStages", {})
        u_diff = self.manager.data.setdefault("unlockedDifficulties", {})
        c_diff = self.manager.data.setdefault("clearedDifficulties", {})

        for row, stage_id in enumerate(range(1, 7)):
            name_item = QTableWidgetItem(STAGE_NAMES.get(stage_id, f"第{stage_id}关"))
            name_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.tbl_stages.setItem(row, 0, name_item)

            st_item = QTableWidgetItem()
            st_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            st_item.setCheckState(Qt.CheckState.Checked if u_stages.get(stage_id) else Qt.CheckState.Unchecked)
            self.tbl_stages.setItem(row, 1, st_item)

            sd = u_diff.get(stage_id, {}) if isinstance(u_diff.get(stage_id), dict) else {}
            cd = c_diff.get(stage_id, {}) if isinstance(c_diff.get(stage_id), dict) else {}
            for diff_idx, diff_id in enumerate((1, 2, 3)):
                u_it = QTableWidgetItem()
                u_it.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                u_it.setCheckState(Qt.CheckState.Checked if sd.get(diff_id) else Qt.CheckState.Unchecked)
                self.tbl_stages.setItem(row, 2 + diff_idx * 2, u_it)

                c_it = QTableWidgetItem()
                c_it.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                c_it.setCheckState(Qt.CheckState.Checked if cd.get(diff_id) else Qt.CheckState.Unchecked)
                self.tbl_stages.setItem(row, 3 + diff_idx * 2, c_it)

    def _refresh_codex(self) -> None:
        d = self.manager.data
        ach = d.get("achievements", {}).get("unlocked", {})
        disc = d.get("discovery", {})

        mapping = {
            "achievements": ach if isinstance(ach, dict) else {},
            "units": disc.get("units", {}) if isinstance(disc, dict) else {},
            "enemies": disc.get("enemies", {}) if isinstance(disc, dict) else {},
            "cores": disc.get("cores", {}) if isinstance(disc, dict) else {},
            "items": disc.get("items", {}) if isinstance(disc, dict) else {},
        }
        counts = []
        for k, tbl in mapping.items():
            lw = self.codex_lists[k]
            lw.clear()
            for item_k in sorted(tbl.keys(), key=str):
                lw.addItem(f"{item_k}  =  {tbl[item_k]}")
            counts.append(f"{k}: {len(tbl)}")
        self.lbl_codex_summary.setText("当前已解锁统计 — " + "  |  ".join(counts))

    def _refresh_backups_list(self) -> None:
        self.list_backups.clear()
        for fn, fp, sz in self.manager.list_backups():
            it = QListWidgetItem(f"{fn}  ({sz:,} B)")
            it.setData(Qt.ItemDataRole.UserRole, fp)
            self.list_backups.addItem(it)

    def _refresh_raw_preview(self) -> None:
        if not self.manager.data:
            self.txt_raw_lua.setPlainText("")
            return
        self.txt_raw_lua.setPlainText(serialize_lua_save(self.manager.data, pretty=True))

    # ------------------------------------------------------------------ Mutators & Handlers

    def _on_originite_changed(self, value: int) -> None:
        if self._suppress_signals:
            return
        self.manager.data["originite"] = int(value)
        self.card_originite.setText(f"{value:,}")
        self._mark_dirty(True)

    def _set_nested(self, path: list[Any], value: Any) -> None:
        if self._suppress_signals:
            return
        cur = self.manager.data
        for k in path[:-1]:
            cur = cur.setdefault(k, {})
        cur[path[-1]] = value
        self._mark_dirty(True)

    def _set_run_field(self, path: list[Any], value: Any) -> None:
        if self._suppress_signals:
            return
        run_obj = self._get_selected_run()
        if not run_obj:
            return
        cur = run_obj.setdefault("state", {})
        for k in path[:-1]:
            cur = cur.setdefault(k, {})
        cur[path[-1]] = value
        self._mark_dirty(True)

    def _set_run_stone(self, slot_idx: int, value: int) -> None:
        if self._suppress_signals:
            return
        run_obj = self._get_selected_run()
        if not run_obj:
            return
        stones = run_obj.setdefault("state", {}).setdefault("inventory", {}).setdefault("ownedStones", {})
        stones[slot_idx] = int(value)
        self._mark_dirty(True)

    def _on_upgrade_item_changed(self, item: QTableWidgetItem) -> None:
        if self._suppress_signals or item.column() != 0:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        if not key:
            return
        upgs = self.manager.data.setdefault("upgrades", {})
        if item.checkState() == Qt.CheckState.Checked:
            upgs[key] = True
        else:
            upgs.pop(key, None)
        self._mark_dirty(True)
        self._refresh_overview()

    def _on_stage_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._suppress_signals or item.column() == 0:
            return
        stage_id = item.row() + 1
        checked = item.checkState() == Qt.CheckState.Checked
        col = item.column()
        if col == 1:
            self.manager.data.setdefault("unlockedStages", {})[stage_id] = checked
        else:
            diff_id = (col - 2) // 2 + 1
            is_clear = (col - 2) % 2 == 1
            target_key = "clearedDifficulties" if is_clear else "unlockedDifficulties"
            st_map = self.manager.data.setdefault(target_key, {}).setdefault(stage_id, {})
            if is_clear:
                if checked:
                    st_map[diff_id] = True
                else:
                    st_map.pop(diff_id, None)
            else:
                st_map[diff_id] = checked
        self._mark_dirty(True)
        self._refresh_overview()

    def _on_unit_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._suppress_signals:
            return
        run_obj = self._get_selected_run()
        if not run_obj:
            return
        ukey = item.data(Qt.ItemDataRole.UserRole)
        units = run_obj.get("state", {}).get("battlefield", {}).get("rosterUnits", {})
        unit = units.get(ukey)
        if not isinstance(unit, dict):
            return
        stats = unit.setdefault("stats", {})
        col = item.column()
        txt = item.text().strip()
        try:
            if col == 2:
                unit["grade"] = txt
            elif col == 3:
                unit["rank"] = int(txt)
            elif col == 4:
                lv = int(txt)
                unit["absorbLV"] = lv
                unit["_absorbLvApplied"] = lv
            elif col == 5:
                stats["atk"] = float(txt) if "." in txt else int(txt)
            elif col == 6:
                stats["hp"] = float(txt) if "." in txt else int(txt)
            elif col == 7:
                stats["aspd"] = float(txt)
            else:
                return
            self._mark_dirty(True)
        except ValueError:
            QMessageBox.warning(self, "数值格式错误", f"无法将 {txt!r} 解析为有效数字。")
            self._populate_selected_run()

    def _on_core_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._suppress_signals:
            return
        run_obj = self._get_selected_run()
        if not run_obj:
            return
        ckey = item.data(Qt.ItemDataRole.UserRole)
        cores = run_obj.get("state", {}).get("cores", {})
        core = cores.get(ckey)
        if not isinstance(core, dict):
            return
        txt = item.text().strip()
        try:
            val = int(txt)
            if item.column() == 3:
                core["stacks"] = val
            elif item.column() == 4:
                core["maxStacks"] = val
            else:
                return
            self._mark_dirty(True)
        except ValueError:
            QMessageBox.warning(self, "数值格式错误", f"请输入整数，当前输入: {txt!r}")
            self._populate_selected_run()

    # ------------------------------------------------------------------ Actions

    def _action_prepare_all_upgrades(self) -> None:
        self.manager.prepare_full_upgrade_tree(originite_amount=99999)
        added = self.manager.unlock_all_known_upgrades()
        self._mark_dirty(True)
        self._refresh_all_views()
        self.status_bar.showMessage(f"已就绪：源石 99,999 + 6大关卡全难度通关 + 额外启用 {added} 个已知升级项！请点击右上角【保存修改到存档】。")
        QMessageBox.information(
            self,
            "全升级面板已准备就绪",
            "已完成以下修改（尚未写入磁盘）：\n"
            "• 源石 (Originite) 设为 99,999（远超点亮全部 113 个节点所需的 6,990）\n"
            "• 全部 6 个关卡 × 3 个难度已解锁并标记通关（解除全部阶段锁）\n"
            "• 完整升级树与图鉴系统已开启，全部已知节点已启用\n\n"
            "请点击右上角【💾 保存修改到存档】，再启动游戏即可在升级面板中全部点亮！",
        )

    def _action_unlock_known_upgrades(self) -> None:
        added = self.manager.unlock_all_known_upgrades()
        self._mark_dirty(True)
        self._refresh_all_views()
        self.status_bar.showMessage(f"已启用全部已知升级项（本次新增 {added} 项），记得点击保存。")

    def _action_add_custom_upgrade(self) -> None:
        key, ok = QInputDialog.getText(self, "添加自定义升级 Key", "输入升级节点的内部 Key（如 unlock_core_40 或 stonebreeze）:")
        if not ok or not key.strip():
            return
        k = key.strip()
        self.manager.data.setdefault("upgrades", {})[k] = True
        self._mark_dirty(True)
        self._refresh_all_views()
        self.status_bar.showMessage(f"已添加并启用升级项: {k}")

    def _action_unlock_all_stages(self, mark_cleared: bool = True) -> None:
        self.manager.unlock_all_stages_and_difficulties(mark_cleared=mark_cleared)
        self._mark_dirty(True)
        self._refresh_all_views()
        msg = "已解锁并标记全部 6 关×3 难度通关" if mark_cleared else "已解锁全部 6 关×3 难度"
        self.status_bar.showMessage(msg + "，记得点击保存。")

    def _action_super_run_resources(self) -> None:
        run_obj = self._get_selected_run()
        if not run_obj:
            QMessageBox.information(self, "无活跃对局", "当前存档中没有进行中的局内存档。")
            return
        state = run_obj.setdefault("state", {})
        eco = state.setdefault("economy", {})
        bf = state.setdefault("battlefield", {})
        inv = state.setdefault("inventory", {})

        eco["coins"] = 999999
        eco["jungsu"] = 999
        eco["spinsLeft"] = 99
        eco["freeSpinCredits"] = 99
        eco["spinCost"] = 0
        eco["coreFreeRerollsRemaining"] = 99
        bf["baseHP"] = 999
        bf["originitePending"] = 9999
        inv["freeRerollPending"] = True
        stones = inv.setdefault("ownedStones", {})
        stones[1] = 99
        stones[2] = 99
        stones[3] = 99

        self._mark_dirty(True)
        self._populate_selected_run()
        self.status_bar.showMessage("已应用一键局内土豪资源！记得点击右上角保存。")

    def _action_buff_all_units(self) -> None:
        run_obj = self._get_selected_run()
        if not run_obj:
            QMessageBox.information(self, "无活跃对局", "当前存档中没有进行中的局内存档。")
            return
        cnt = self.manager.buff_all_units_in_run(
            run_obj,
            atk=9999,
            hp=99999,
            aspd=5.0,
            rank=3,
            absorb_lv=10,
            grade="prism",
        )
        self._mark_dirty(True)
        self._populate_selected_run()
        self.status_bar.showMessage(f"已将本局 {cnt} 个单位全部强化为 3星棱镜神装！")

    def _action_apply_custom_bulk_units(self) -> None:
        run_obj = self._get_selected_run()
        if not run_obj:
            QMessageBox.information(self, "无活跃对局", "当前存档中没有进行中的局内存档。")
            return
        cnt = self.manager.buff_all_units_in_run(
            run_obj,
            atk=self.bulk_atk.value(),
            hp=self.bulk_hp.value(),
            aspd=self.bulk_aspd.value(),
            rank=self.bulk_rank.value(),
            grade=self.bulk_grade.currentData(),
        )
        self._mark_dirty(True)
        self._populate_selected_run()
        self.status_bar.showMessage(f"已按自定义参数批量强化本局 {cnt} 个单位！")

    def _action_add_codex_entry(self) -> None:
        tab_idx = self.codex_tabs.currentIndex()
        keys = ["achievements", "units", "enemies", "cores", "items"]
        cat = keys[tab_idx]
        entry, ok = QInputDialog.getText(self, f"添加到 {cat}", "输入条目内部 ID / 名称:")
        if not ok or not entry.strip():
            return
        val_key = entry.strip()
        if cat == "achievements":
            import time

            self.manager.data.setdefault("achievements", {}).setdefault("unlocked", {})[val_key] = int(time.time())
        else:
            self.manager.data.setdefault("discovery", {}).setdefault(cat, {})[val_key] = True
        self._mark_dirty(True)
        self._refresh_all_views()

    def _action_manual_backup(self) -> None:
        if not os.path.exists(self.manager.save_path):
            QMessageBox.warning(self, "备份失败", "当前存档文件不存在。")
            return
        dst = self.manager.create_backup(tag="manual")
        self._refresh_backups_list()
        self.status_bar.showMessage(f"已创建手动备份: {os.path.basename(dst)}")

    def _action_restore_backup(self) -> None:
        it = self.list_backups.currentItem()
        if not it:
            QMessageBox.information(self, "请选择备份", "请先在左侧列表中选中一个备份文件。")
            return
        fp = it.data(Qt.ItemDataRole.UserRole)
        reply = QMessageBox.question(
            self,
            "确认还原备份",
            f"确定要用以下备份覆盖当前游戏存档吗？\n{os.path.basename(fp)}\n（还原前会自动备份当前存档）",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self.manager.restore_backup(fp)
            self._mark_dirty(False)
            self._refresh_all_views()
            self.status_bar.showMessage(f"已成功还原备份: {os.path.basename(fp)}")
        except Exception as exc:
            QMessageBox.critical(self, "还原失败", str(exc))

    def _find_in_raw_lua(self) -> None:
        q = self.edit_raw_find.text()
        if not q:
            return
        if not self.txt_raw_lua.find(q):
            cursor = self.txt_raw_lua.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.txt_raw_lua.setTextCursor(cursor)
            self.txt_raw_lua.find(q)

    def _apply_raw_lua(self) -> None:
        txt = self.txt_raw_lua.toPlainText()
        try:
            parsed = parse_lua_save(txt)
        except Exception as exc:
            QMessageBox.critical(self, "Lua 语法错误", f"无法解析你编辑的 Lua 内容:\n{exc}")
            return
        self.manager.data = parsed
        self._mark_dirty(True)
        self._refresh_all_views()
        self.status_bar.showMessage("已应用源码修改到内存，请点击右上角【保存修改到存档】生效。")

    def _choose_save_file(self) -> None:
        start_dir = os.path.dirname(self.manager.save_path) if os.path.exists(os.path.dirname(self.manager.save_path)) else DEFAULT_SAVE_DIR
        fp, _ = QFileDialog.getOpenFileName(
            self,
            "选择 Slotbound 存档文件（通常是 save_fallback.dat，请勿选择游戏目录的 Slotbound.dat）",
            start_dir,
            "Slotbound 存档 (save_fallback*.dat *.bak);;All Files (*)",
        )
        if fp:
            self._load_save_file(fp)

    def _save_changes(self) -> None:
        if not self.manager.data:
            QMessageBox.warning(self, "无数据", "尚未加载任何存档数据。")
            return
        if is_game_running():
            ans = QMessageBox.warning(
                self,
                "游戏正在运行",
                "检测到 Slotbound.exe 正在运行！\n如果在游戏打开时修改存档，游戏在退出或保存时会覆盖你的修改。\n\n仍要强制保存吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        try:
            bak = self.manager.save(create_backup=True, also_update_bak=True)
            self._mark_dirty(False)
            self._refresh_backups_list()
            self._refresh_raw_preview()
            self.status_bar.showMessage(f"保存成功！原存档已自动备份至: {os.path.basename(bak) if bak else '无'}")
            QMessageBox.information(
                self,
                "保存成功",
                f"修改已安全写入存档：\n{self.manager.save_path}\n\n"
                f"原存档备份：\n{bak or '无'}\n\n现在可以启动游戏体验修改效果！",
            )
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", f"写入存档时出错:\n{exc}")

    def _launch_game(self) -> None:
        exe = DEFAULT_LAUNCHER_EXE
        if not os.path.exists(exe):
            exe = os.path.join(DEFAULT_GAME_DIR, "Game", "Slotbound.exe")
        if not os.path.exists(exe):
            QMessageBox.warning(self, "未找到游戏启动程序", f"未找到:\n{DEFAULT_LAUNCHER_EXE}")
            return
        if self.dirty:
            ans = QMessageBox.question(
                self,
                "有未保存的修改",
                "你有尚未保存的修改，是否先保存再启动游戏？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
            )
            if ans == QMessageBox.StandardButton.Cancel:
                return
            if ans == QMessageBox.StandardButton.Yes:
                self._save_changes()
        try:
            subprocess.Popen([exe], cwd=os.path.dirname(exe))
            self.status_bar.showMessage(f"已启动游戏: {exe}")
        except Exception as exc:
            QMessageBox.critical(self, "启动失败", str(exc))

    def _open_folder(self, folder: str) -> None:
        if os.path.exists(folder):
            os.startfile(folder)  # type: ignore[attr-defined]
        else:
            QMessageBox.warning(self, "目录不存在", folder)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS)
    win = SlotboundModifierWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
