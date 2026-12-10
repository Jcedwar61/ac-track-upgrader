"""Test suite for AC Track Upgrader. Run: python tests/run_tests.py

Uses only temporary mock files; never touches a real Assetto Corsa install.
"""
import hashlib
import os
import shutil
import sys
import tempfile
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import packs  # noqa: E402
import upgrade as u  # noqa: E402

BLOCK = "[WIND]\nDYNAMIC_FLAGS = AUTO\n"
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def body(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8", "replace")


def write(p, text, mode="w"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, mode, newline="") as f:
        f.write(text)


class Tmp:
    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="actu-")
        return self.root

    def __exit__(self, *a):
        shutil.rmtree(self.root, ignore_errors=True)


# ---------------------------------------------------------------- track configs

@test
def rerun_keeps_mod_update():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        write(ini, "[ABOUT]\nVERSION = 1 ; v1\n")
        u.write_block(ini, BLOCK)
        write(ini, "[ABOUT]\nVERSION = 2 ; v2 from mod update\n")
        u.write_block(ini, BLOCK)
        assert "v2 from mod update" in body(ini) and "; v1" not in body(ini)
        assert u.BEGIN in body(ini)
        # the backup follows the newest original
        assert "v2 from mod update" in body(ini + u.BACKUP_SUFFIX)


@test
def rerun_and_undo_keep_user_edits():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        write(ini, "[ABOUT]\nVERSION = 1\n")
        u.write_block(ini, BLOCK)
        write(ini, body(ini).replace("VERSION = 1", "VERSION = 1\nMY_EDIT = 1"))
        u.write_block(ini, BLOCK)
        assert "MY_EDIT" in body(ini)
        assert u.revert(ini) == "stripped"
        assert "MY_EDIT" in body(ini) and u.BEGIN not in body(ini)


@test
def undo_restores_original_bytes():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        original = b"\xef\xbb\xbf[ABOUT]\r\nAUTHOR = Caf\xe9 ; latin-1 byte\r\n\r\n"
        os.makedirs(os.path.dirname(ini))
        open(ini, "wb").write(original)
        u.write_block(ini, BLOCK)
        u.write_block(ini, BLOCK)  # re-run
        assert open(ini, "rb").read().startswith(original.rstrip())
        assert u.revert(ini) == "restored"
        assert open(ini, "rb").read() == original


@test
def undo_never_deletes_a_mod_config_that_replaced_ours():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        u.write_block(ini, BLOCK)  # created by us
        assert os.path.exists(ini + u.CREATED_MARK)
        write(ini, "[ABOUT]\nAUTHOR = real author\n")  # mod update
        assert u.revert(ini) is None
        assert "real author" in body(ini)
        assert not os.path.exists(ini + u.CREATED_MARK)


@test
def rerun_after_mod_config_unmarks_it():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        u.write_block(ini, BLOCK)
        write(ini, "[ABOUT]\nAUTHOR = real author\n")
        u.write_block(ini, BLOCK)
        assert not os.path.exists(ini + u.CREATED_MARK)
        assert u.revert(ini) == "restored"
        assert body(ini) == "[ABOUT]\nAUTHOR = real author\n"


@test
def created_file_is_removed_on_undo():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        u.write_block(ini, BLOCK)
        u.write_block(ini, BLOCK)
        assert u.revert(ini) == "removed"
        assert not os.path.exists(ini) and not os.path.exists(os.path.dirname(ini))


@test
def text_added_to_created_file_is_kept():
    with Tmp() as r:
        ini = os.path.join(r, "extension", "ext_config.ini")
        u.write_block(ini, BLOCK)
        write(ini, "[MINE]\nX = 1\n\n" + body(ini))
        assert u.revert(ini) in ("stripped", "restored")
        assert "[MINE]" in body(ini) and u.BEGIN not in body(ini)


@test
def catch_all_does_not_count_as_configured():
    _, pats = u.config_facts("[SHADER_REPLACEMENT_0]\nMATERIALS = ?\nX=1\n"
                             "[SHADER_REPLACEMENT_1]\nMATERIALS = tree?, bush1\n")
    assert not u.covered("grass", pats)
    assert u.covered("tree_big", pats) and u.covered("bush1", pats)


@test
def community_configs_are_undone():
    with Tmp() as ac:
        cfg = os.path.join(ac, "extension", "config", "tracks")
        write(os.path.join(cfg, "mytrack.ini"), "x")
        write(os.path.join(cfg, "mytrack__extras.kn5"), "y")
        u.record_community(ac, "mytrack", ["mytrack.ini", "mytrack__extras.kn5"])
        assert u.revert_track(ac, "mytrack") == "community"
        assert not os.listdir(cfg)


@test
def unchanged_tracks_are_skipped_changed_ones_are_not():
    with Tmp() as ac:
        tdir = os.path.join(ac, "content", "tracks", "t1")
        write(os.path.join(tdir, "t1.kn5"), "not really a model")
        cache = {"t1": u.fingerprint(ac, "t1")}
        assert u.apply(ac, "t1", cache=cache).get("skipped")
        # a config change, a model change or force all mean: do it again
        write(os.path.join(ac, "extension", "config", "tracks", "t1.ini"), "[GRASS_FX]\n")
        assert u.fingerprint(ac, "t1") != cache["t1"]
        cache["t1"] = u.fingerprint(ac, "t1")
        write(os.path.join(tdir, "t1.kn5"), "a newer, bigger model file")
        assert u.fingerprint(ac, "t1") != cache["t1"]
        cache["t1"] = u.fingerprint(ac, "t1")
        assert not u.apply(ac, "t1", cache=cache, force=True).get("skipped")


# ---------------------------------------------------------------- app helpers

@test
def track_names_come_from_ui_json():
    import app
    with Tmp() as ac:
        t = os.path.join(ac, "content", "tracks")
        os.makedirs(os.path.join(t, "one", "ui"))
        with open(os.path.join(t, "one", "ui", "ui_track.json"), "wb") as f:  # UTF-8 with BOM, like many mods
            f.write('﻿{"name": "Caf\\u00e9  Ring", "x": 1}'.encode("utf-8"))
        write(os.path.join(t, "two", "ui", "layout_gp", "ui_track.json"), '{"description": "a", "name": "Two GP"}')
        os.makedirs(os.path.join(t, "three", "ui"))
        assert app.track_meta(ac, "one")[0] == "Café Ring"
        assert app.track_meta(ac, "two")[0] == "Two GP"
        assert app.track_meta(ac, "three")[0] == ""
        assert app.track_meta(ac, "three")[1] > 0


@test
def version_compare():
    import app
    assert app.newer("2.6", "2.5") and app.newer("2.10", "2.9")
    assert not app.newer("2.5.0", "2.5") and not app.newer("2.4", "2.5") and not app.newer(None, "2.5")


# ---------------------------------------------------------------- graphics packs

def make_ac(root, name, csp, build, pure, extra):
    ac = os.path.join(root, name, "assettocorsa")
    os.makedirs(os.path.join(ac, "content", "tracks", "t1"))
    files = {
        "dwrite.dll": "dll " + csp,
        "extension/config/data_manifest.ini": "[VERSION]\nSHADERS_PATCH=%s\nSHADERS_PATCH_BUILD=%d\n" % (csp, build),
        "extension/shaders/a.fx": "shader " + csp,
        "extension/weather/pure/manifest.ini": "[ABOUT]\nVERSION = %s\n" % pure,
        "extension/weather/Pure LCS/manifest.ini": "[ABOUT]\nVERSION = %s\n" % pure,
        "extension/weather-controllers/pureCtrl/manifest.ini": "[ABOUT]\nVERSION = 1\n",
        "apps/lua/PureConfig/x.lua": "pure app " + pure,
        "system/cfg/ppfilters/pure.ini": "pure filter " + pure,
        "system/cfg/ppfilters/default.ini": "default",
    }
    files.update(extra)
    for rel, text in files.items():
        write(os.path.join(ac, *rel.split("/")), text)
    return ac


def snapshot(ac):
    out = {}
    for r, ds, fs in os.walk(ac):
        if packs.STATE_DIR in r:
            continue
        for f in fs:
            p = os.path.join(r, f)
            out[os.path.relpath(p, ac)] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return out


def two_installs(root):
    old = make_ac(root, "D", "0.2.8", 3335, "1.15", {
        "extension/weather/sol/manifest.ini": "[A]\nVERSION=2.2.9\n",
        "extension/config/tracks/mytrack.ini": "mine",
        "extension/config/cars/mycar.ini": "car",
        "extension/vao-patches/old.vao-patch": "vao",
        "extension/lua/tools/oldtool/stale.lua": "stale CSP file",
        "extension/config/old_default.ini": "stale CSP default",
    })
    new = make_ac(root, "F", "0.3.1", 4302, "3.27", {
        "system/cfg/ppfilters/Photoreal.ini": "photoreal",
        "extension/shaders/only_new.fx": "new only",
    })
    return old, new


@test
def sync_then_restore_is_exact():
    with Tmp() as root:
        old, new = two_installs(root)
        before = snapshot(old)
        _, pl = packs.plan([old, new])
        assert [s["kind"] for s in pl[old]] == ["csp", "pure", "filters"], pl[old]
        assert pl[new] == []
        packs.sync_install(old, pl[old])
        i = packs.inventory(old)
        assert i["csp"]["version"] == "0.3.1" and i["pure"] == "3.27" and i["sol"] == "2.2.9"
        e = os.path.join(old, "extension")
        assert body(os.path.join(e, "config", "tracks", "mytrack.ini")) == "mine"
        assert body(os.path.join(e, "config", "cars", "mycar.ini")) == "car"
        assert os.path.exists(os.path.join(e, "vao-patches", "old.vao-patch"))
        # stale CSP code from the old version is not carried over
        assert not os.path.exists(os.path.join(e, "lua", "tools", "oldtool", "stale.lua"))
        assert not os.path.exists(os.path.join(e, "config", "old_default.ini"))
        assert os.path.exists(os.path.join(old, "system", "cfg", "ppfilters", "Photoreal.ini"))
        # backups are out of the way of AC/CSP
        assert not [n for n in os.listdir(os.path.join(old, "apps", "lua")) if "pre-sync" in n]
        assert packs.plan([old, new])[1][old] == []
        assert packs.restore(old)
        assert snapshot(old) == before


@test
def failed_sync_rolls_back():
    with Tmp() as root:
        old, new = two_installs(root)
        before = snapshot(old)
        _, pl = packs.plan([old, new])
        real = shutil.copy2
        calls = {"n": 0}

        def flaky(src, dst, *a, **k):
            calls["n"] += 1
            if calls["n"] == 4:
                raise OSError(28, "No space left on device")
            return real(src, dst, *a, **k)
        shutil.copy2 = flaky
        try:
            try:
                packs.sync_install(old, pl[old])
                raise AssertionError("sync should have failed")
            except RuntimeError as e:
                assert "Nothing was changed" in str(e), e
        finally:
            shutil.copy2 = real
        assert snapshot(old) == before
        assert packs.list_syncs(old) == []


@test
def stop_rolls_back():
    with Tmp() as root:
        old, new = two_installs(root)
        before = snapshot(old)
        _, pl = packs.plan([old, new])
        cancel = threading.Event()
        cancel.set()
        try:
            packs.sync_install(old, pl[old], cancel=cancel)
            raise AssertionError("sync should have stopped")
        except RuntimeError as e:
            assert "Stopped" in str(e), e
        assert snapshot(old) == before


@test
def sol_filters_only_where_sol_is():
    with Tmp() as root:
        old, new = two_installs(root)
        write(os.path.join(old, "system", "cfg", "ppfilters", "__Sol.ini"), "sol filter")
        _, pl = packs.plan([old, new])
        assert not any(s["kind"] == "filters" for s in pl[new])


def main():
    failed = 0
    for t in TESTS:
        try:
            t()
            print("PASS", t.__name__)
        except Exception:  # noqa: BLE001
            failed += 1
            print("FAIL", t.__name__)
            traceback.print_exc()
    print("\n%d passed, %d failed" % (len(TESTS) - failed, failed))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
