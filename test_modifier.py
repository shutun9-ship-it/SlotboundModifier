"""Automated verification tests for Slotbound Modifier (parser, save manager, and PyQt6 GUI)."""

from __future__ import annotations

import os
import shutil
import tempfile

from game_data import DEFAULT_SAVE_FILE, SaveManager
from lua_codec import parse_lua_save, serialize_lua_save


def test_real_save_roundtrip() -> None:
    assert os.path.exists(DEFAULT_SAVE_FILE), f"Missing real save: {DEFAULT_SAVE_FILE}"
    with open(DEFAULT_SAVE_FILE, "r", encoding="utf-8") as fh:
        raw = fh.read()
    parsed = parse_lua_save(raw)
    serialized = serialize_lua_save(parsed, pretty=False)
    assert raw == serialized, "Byte-for-byte round-trip failed!"
    pretty = serialize_lua_save(parsed, pretty=True)
    assert parse_lua_save(pretty) == parsed, "Pretty-print round-trip failed!"
    print("[PASS] Real save byte-for-byte & pretty round-trip")


def test_mutations_and_backup_restore() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        save_copy = os.path.join(tmp, "save_fallback.dat")
        bak_dir = os.path.join(tmp, "backups")
        shutil.copy2(DEFAULT_SAVE_FILE, save_copy)

        sm = SaveManager(save_copy, bak_dir)
        sm.load()
        orig_originite = sm.data["originite"]

        sm.prepare_full_upgrade_tree(99999)
        sm.unlock_all_known_upgrades()
        runs = sm.get_run_saves()
        assert len(runs) >= 1
        buffed = sm.buff_all_units_in_run(runs[0][2], atk=9999, hp=99999, aspd=5.0, rank=3, absorb_lv=10, grade="prism")
        assert buffed >= 1

        bak_file = sm.save(create_backup=True, also_update_bak=True)
        assert bak_file and os.path.exists(bak_file)
        assert os.path.exists(os.path.join(tmp, "save_fallback.bak"))

        # Reload and verify persisted modifications
        sm2 = SaveManager(save_copy, bak_dir)
        sm2.load()
        assert sm2.data["originite"] == 99999
        assert sm2.data["clearedDifficulties"][6][3] is True
        assert sm2.data["unlockedDifficulties"][6][3] is True
        first_run_units = sm2.get_run_saves()[0][2]["state"]["battlefield"]["rosterUnits"]
        first_unit = next(iter(first_run_units.values()))
        assert first_unit["stats"]["atk"] == 9999
        assert first_unit["grade"] == "prism"

        # Restore backup and verify original state returns
        sm2.restore_backup(bak_file)
        assert sm2.data["originite"] == orig_originite
        print("[PASS] Mutations, persistence, and backup/restore")


def test_live_memory_codec_and_attach() -> None:
    import struct
    from live_memory import (
        SlotboundLiveTrainer,
        decode_tval_header,
        encode_bool_tval,
        encode_number_tval,
        encode_str_tval,
        find_slotbound_pid,
    )

    for v in (0.0, 1.0, 99999.0, 1.375, -42.5):
        raw = encode_number_tval(v)
        typ, dec = decode_tval_header(struct.unpack("<Q", raw)[0])
        assert typ == "num" and abs(dec - v) < 1e-12

    for b in (True, False):
        raw = encode_bool_tval(b)
        typ, dec = decode_tval_header(struct.unpack("<Q", raw)[0])
        assert typ == "bool" and dec is b

    fake_ptr = 0x294AFD2C1B8
    raw_s = encode_str_tval(fake_ptr)
    typ, dec = decode_tval_header(struct.unpack("<Q", raw_s)[0])
    assert typ == "str_ptr" and dec == fake_ptr

    pid = find_slotbound_pid()
    if pid:
        trainer = SlotboundLiveTrainer()
        try:
            attached_pid = trainer.attach()
            assert attached_pid == pid
            st = trainer.read_state()
            assert st.connected and st.pid == pid
            assert trainer.originite_uv_addr > 0
            assert "prism" in trainer.grade_gcstr_ptrs and "legendary" in trainer.grade_gcstr_ptrs
            # Non-destructive write permission check: write exact current values back unchanged
            if st.originite is not None:
                assert trainer.set_originite(st.originite) is True
            assert trainer.set_coins(st.coins) is True
            print(
                f"[PASS] Live memory attach & read/write-check on Slotbound.exe (PID={pid}, "
                f"phase={st.phase}, originite={st.originite}, coins={st.coins}, units={len(st.units)})"
            )
        finally:
            trainer.close()
    else:
        print("[PASS] Live memory TValue codec (Slotbound.exe not running, skipped live attach)")


def test_gui_offscreen() -> None:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    import main as app_main

    app = QApplication.instance() or QApplication([])
    win = app_main.SlotboundModifierWindow(auto_attach=False)
    assert win.tabs.count() == 7
    assert "实时修改" in win.tabs.tabText(0)
    assert win.manager.data.get("originite") is not None
    assert win.tbl_upgrades.rowCount() >= 60
    assert win.tbl_stages.rowCount() == 6
    assert win.combo_runs.count() >= 1
    assert win.tbl_units.rowCount() >= 1

    # Test filter and in-memory mutations (do NOT save to real file)
    win.edit_upg_search.setText("prism")
    win.edit_upg_search.setText("")
    win.spin_originite.setValue(88888)
    assert win.manager.data["originite"] == 88888
    assert win.dirty is True

    win.close()
    print("[PASS] PyQt6 GUI offscreen load & interaction test")


def test_safety_guards_reject_game_archive() -> None:
    """Ensure selecting Game/Slotbound.dat or invalid file never changes save_path or overwrites game files."""
    with tempfile.TemporaryDirectory() as tmp:
        save_copy = os.path.join(tmp, "save_fallback.dat")
        bak_dir = os.path.join(tmp, "backups")
        shutil.copy2(DEFAULT_SAVE_FILE, save_copy)

        game_dir = os.path.join(tmp, "Game")
        os.makedirs(game_dir)
        fake_exe = os.path.join(game_dir, "Slotbound.exe")
        fake_archive = os.path.join(game_dir, "Slotbound.dat")
        with open(fake_exe, "wb") as fh:
            fh.write(b"MZ" + b"\x00" * 64)
        archive_bytes = b"SBDAT008\x00\x88\t\x00\x00\x00\x00\x00" + b"\xab" * 1024
        with open(fake_archive, "wb") as fh:
            fh.write(archive_bytes)

        bad_lua = os.path.join(tmp, "corrupt.dat")
        with open(bad_lua, "wb") as fh:
            fh.write(b"\xff\xfenot valid utf8")

        sm = SaveManager(save_copy, bak_dir)
        sm.load()
        orig_path = sm.save_path
        orig_data = sm.clone_data()

        # 1. Loading Game/Slotbound.dat must fail and NOT change save_path
        for bad_target in (fake_archive, bad_lua):
            failed = False
            try:
                sm.load(bad_target)
            except Exception:
                failed = True
            assert failed, f"Expected load({bad_target}) to fail"
            assert sm.save_path == orig_path, "save_path must not change after failed load!"
            assert sm.data == orig_data, "data must not change after failed load!"

        # 2. Saving afterwards must still write to save_copy and never touch fake_archive
        sm.data["originite"] = 12345
        sm.save(create_backup=True, also_update_bak=True)
        with open(fake_archive, "rb") as fh:
            assert fh.read() == archive_bytes, "Game archive must remain untouched!"
        assert not os.path.exists(os.path.join(game_dir, "Slotbound.bak"))

        # 3. Direct save() if save_path is forced to fake_archive must also be blocked
        sm.save_path = fake_archive
        blocked = False
        try:
            sm.save()
        except ValueError:
            blocked = True
        assert blocked, "Expected save() to block writing to Slotbound.dat"
        with open(fake_archive, "rb") as fh:
            assert fh.read() == archive_bytes
        print("[PASS] Safety guards block Game/Slotbound.dat & preserve save_path on load failure")


if __name__ == "__main__":
    test_real_save_roundtrip()
    test_mutations_and_backup_restore()
    test_safety_guards_reject_game_archive()
    test_live_memory_codec_and_attach()
    test_gui_offscreen()
    print("ALL TESTS PASSED!")
