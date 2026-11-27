"""Graphics packs: detect CSP / Pure / Sol / filters on every AC install and
bring older installs up to the newest versions already on this PC.

Nothing is downloaded: packs are copied between installs on this PC, and
newer public releases are only reported (with links to the official pages).
Every sync is recorded in <ac>/.ac-track-upgrader/sync-*.json; a failed or
stopped sync rolls itself back, and a finished one can be restored exactly.
"""
import configparser
import datetime
import fnmatch
import json
import os
import re
import shutil
import urllib.request

CSP_PAGE = "https://acstuff.club/patch/"
PURE_PAGE = "https://www.patreon.com/cw/peterboese"
SOL_PAGE = "https://www.overtake.gg/downloads/sol.24914/"
PURE_LATEST_KNOWN = "3.59"  # fallback when the Patreon page can't be read (July 2026)

PURE_DIRS = ["extension/weather/pure", "extension/weather/Pure LCS",
             "extension/weather-controllers/pureCtrl",
             "apps/lua/PureConfig", "apps/lua/PurePlanner", "apps/lua/PurePP"]
PURE_FILTERS = ["pure*.ini", "pure_scripts", "purelcs_scripts"]
STATE_DIR = ".ac-track-upgrader"


def _p(ac, rel):
    return os.path.join(ac, *rel.split("/"))


def _ini(path):
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            cp.read_string("[__root__]\n" + f.read())
    except (OSError, configparser.Error):
        return None
    return cp


def _ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4]) or (0,)


def _manifest_version(folder):
    cp = _ini(os.path.join(folder, "manifest.ini"))
    if not cp:
        return None
    for sec in cp.sections():
        for k in ("VERSION", "version"):
            if cp.has_option(sec, k):
                return cp.get(sec, k).strip()
    return None


def csp_info(ac):
    cp = _ini(_p(ac, "extension/config/data_manifest.ini"))
    if not cp or not os.path.isfile(_p(ac, "dwrite.dll")):
        return None
    ver = build = None
    for sec in cp.sections():
        if cp.has_option(sec, "SHADERS_PATCH"):
            ver = cp.get(sec, "SHADERS_PATCH").strip()
        if cp.has_option(sec, "SHADERS_PATCH_BUILD"):
            build = int(re.sub(r"\D", "", cp.get(sec, "SHADERS_PATCH_BUILD")) or 0)
    return {"version": ver, "build": build or 0} if ver else None


def filters(ac):
    d = _p(ac, "system/cfg/ppfilters")
    try:
        return sorted(os.listdir(d), key=str.lower)
    except OSError:
        return []


def inventory(ac):
    w = lambda name: _manifest_version(_p(ac, "extension/weather/" + name))  # noqa: E731
    c = lambda name: _manifest_version(_p(ac, "extension/weather-controllers/" + name))  # noqa: E731
    fl = filters(ac)
    return {
        "path": ac,
        "csp": csp_info(ac),
        "pure": w("pure"), "pure_lcs": w("Pure LCS"), "pure_ctrl": c("pureCtrl"),
        "sol": w("sol"), "sol_ctrl": c("sol2"),
        "filters": [f[:-4] for f in fl if f.lower().endswith(".ini")],
        "vao": len(os.listdir(_p(ac, "extension/vao-patches"))) if os.path.isdir(_p(ac, "extension/vao-patches")) else 0,
        "acs_running": acs_running(ac),
        "backups": list_syncs(ac),
    }


def latest_csp_online():
    """(latest, recommended) from the official CSP page, or (None, None)."""
    try:
        req = urllib.request.Request(CSP_PAGE, headers={"User-Agent": "ac-track-upgrader"})
        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None, None
    latest = re.search(r"v(\d+\.\d+\.\d+)\s*\(latest version\)", html)
    rec = re.search(r"v(\d+\.\d+\.\d+)\s*\(recommended", html)
    return (latest.group(1) if latest else None), (rec.group(1) if rec else None)


def latest_pure_online():
    """Newest Pure version named on the author's Patreon page, or None."""
    try:
        req = urllib.request.Request(PURE_PAGE, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None
    found = re.findall(r"Pure[ -]v?(\d+\.\d+)", html)
    return max(found, key=_ver_tuple) if found else None


def acs_paths():
    """Full paths of running acs.exe processes."""
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        arr = (wintypes.DWORD * 4096)()
        needed = wintypes.DWORD()
        psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed))
        out = []
        for pid in arr[:needed.value // 4]:
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                continue
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                if os.path.basename(buf.value).lower() == "acs.exe":
                    out.append(buf.value)
            k32.CloseHandle(h)
        return out
    except Exception:  # noqa: BLE001
        return []


def acs_running(ac=None):
    """Is Assetto Corsa running (from this install, when ac is given)?"""
    paths = acs_paths()
    if ac is None:
        return bool(paths)
    root = os.path.normcase(os.path.realpath(ac))
    return any(os.path.normcase(os.path.realpath(os.path.dirname(p))) == root for p in paths)


# ---------------------------------------------------------------- planning

SOL_FILTERS = ["__sol*", "sol_*", "sol_custom_configs"]


def missing_filters(ac, all_filters, has_sol):
    """Filters other installs have that this one lacks. Pure's own filters come
    with the Pure update; Sol's are only useful where Sol is installed."""
    have = {f.lower() for f in filters(ac)}
    out = []
    for f in all_filters:
        low = f.lower()
        if low in have or any(fnmatch.fnmatch(low, p) for p in PURE_FILTERS):
            continue
        if not has_sol and any(fnmatch.fnmatch(low, p) for p in SOL_FILTERS):
            continue
        out.append(f)
    return out


def plan(installs):
    """For each install, what it would get and from where."""
    inv = {ac: inventory(ac) for ac in installs}
    best_csp = max((a for a in installs if inv[a]["csp"]), default=None,
                   key=lambda a: (inv[a]["csp"]["build"], _ver_tuple(inv[a]["csp"]["version"])))
    best_pure = max((a for a in installs if inv[a]["pure"]), default=None,
                    key=lambda a: _ver_tuple(inv[a]["pure"]))
    all_filters = {}
    for a in installs:
        for f in filters(a):
            all_filters.setdefault(f, a)
    out = {}
    for a in installs:
        steps = []
        me = inv[a]
        if best_csp and best_csp != a and (not me["csp"] or inv[best_csp]["csp"]["build"] > me["csp"]["build"]):
            steps.append({"kind": "csp", "from": best_csp,
                          "text": "Custom Shaders Patch %s → %s" % (
                              me["csp"]["version"] if me["csp"] else "none",
                              inv[best_csp]["csp"]["version"])})
        if best_pure and best_pure != a and _ver_tuple(inv[best_pure]["pure"]) > _ver_tuple(me["pure"]):
            steps.append({"kind": "pure", "from": best_pure,
                          "text": "Pure %s → %s" % (me["pure"] or "none", inv[best_pure]["pure"])})
        missing = missing_filters(a, all_filters, bool(me["sol"]))
        me["filters_missing"] = len(missing)
        if missing:
            steps.append({"kind": "filters", "items": [(f, all_filters[f]) for f in missing],
                          "text": "%d post-processing filter%s from your other installs" % (
                              len(missing), "" if len(missing) == 1 else "s")})
        out[a] = steps
    return inv, out


# ---------------------------------------------------------------- sync

class Journal:
    """Records every change so a sync can be undone exactly."""

    def __init__(self, ac):
        self.ac = ac
        self.stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.ops = []  # ("moved", original, backup) | ("added", path)

    def move_aside(self, path):
        """Move path into <ac>/.ac-track-upgrader/backup/<stamp>/<same relative path>,
        where neither AC nor CSP looks (a sibling copy could load as a duplicate
        app, weather style or filter)."""
        if not os.path.exists(path):
            return None
        rel = os.path.relpath(path, self.ac)
        bk = os.path.join(self.ac, STATE_DIR, "backup", self.stamp, rel)
        os.makedirs(os.path.dirname(bk), exist_ok=True)
        os.replace(path, bk)
        self.ops.append(["moved", path, bk])
        return bk

    def added(self, path):
        self.ops.append(["added", path])

    def save(self, summary):
        d = os.path.join(self.ac, STATE_DIR)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "sync-%s.json" % self.stamp), "w", encoding="utf-8") as f:
            json.dump({"stamp": self.stamp, "summary": summary, "ops": self.ops}, f, indent=1)


def _count_files(path):
    if os.path.isfile(path):
        return 1
    return sum(len(fs) for _, _, fs in os.walk(path))


class Cancelled(Exception):
    pass


def _copy_tree(src, dst, progress, merge_only_missing=False, cancel=None):
    """Copy src into dst. With merge_only_missing, never overwrite."""
    if os.path.isfile(src):
        if merge_only_missing and os.path.exists(dst):
            return
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        progress(1)
        return
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target_dir = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(target_dir, exist_ok=True)
        for fn in files:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            t = os.path.join(target_dir, fn)
            if merge_only_missing and os.path.exists(t):
                continue
            shutil.copy2(os.path.join(root, fn), t)
            progress(1)


# What an install keeps from its old extension folder when it gets a newer
# CSP: its own configs, VAO patches and settings file by file, and whole
# weather styles / controllers the newer install doesn't have (e.g. Sol).
# Everything else is CSP's own code and comes only from the newer version.
KEEP_FILES = ("config/tracks/", "config/cars/", "config-ext/", "vao-patches/", "vao-patches-cars/")
KEEP_DIRS = ("weather/", "weather-controllers/")


def _merge_user_content(old_ext, new_ext):
    kept = 0
    for root, dirs, files in os.walk(old_ext):
        rel_root = os.path.relpath(root, old_ext).replace(os.sep, "/")
        rel_root = "" if rel_root == "." else rel_root + "/"
        if rel_root in KEEP_DIRS:
            for d in dirs:
                if not os.path.exists(os.path.join(new_ext, rel_root, d)):
                    _copy_tree(os.path.join(root, d), os.path.join(new_ext, rel_root, d), lambda k=1: None)
                    kept += 1
        for fn in files:
            rel = rel_root + fn
            if rel.lower().startswith(KEEP_FILES):
                t = os.path.join(new_ext, *rel.split("/"))
                if not os.path.exists(t):
                    os.makedirs(os.path.dirname(t), exist_ok=True)
                    shutil.copy2(os.path.join(root, fn), t)
                    kept += 1
    return kept


def sync_install(ac, steps, progress=None, log=None, cancel=None):
    """Apply planned steps to one install. Returns summary text list."""
    progress = progress or (lambda *a: None)
    log = log or (lambda *a: None)
    if acs_running(ac):
        raise RuntimeError("Assetto Corsa is running from this install. Close it first.")
    j = Journal(ac)
    done = []
    total = 0
    for s in steps:
        if s["kind"] == "csp":
            total += _count_files(_p(s["from"], "extension")) + 1
        elif s["kind"] == "pure":
            total += sum(_count_files(_p(s["from"], d)) for d in PURE_DIRS if os.path.exists(_p(s["from"], d)))
        elif s["kind"] == "filters":
            total += sum(_count_files(_p(src, "system/cfg/ppfilters/" + f)) for f, src in s["items"])
    state = {"n": 0}

    def tick(k=1):
        state["n"] += k
        if state["n"] % 200 == 0 or state["n"] == total:
            progress(state["n"], total)

    try:
        for s in steps:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if s["kind"] == "csp":
                src = s["from"]
                log("Copying Custom Shaders Patch from %s…" % src)
                j.move_aside(_p(ac, "dwrite.dll"))
                j.added(_p(ac, "dwrite.dll"))
                shutil.copy2(_p(src, "dwrite.dll"), _p(ac, "dwrite.dll"))
                tick()
                old = j.move_aside(_p(ac, "extension"))
                j.added(_p(ac, "extension"))
                _copy_tree(_p(src, "extension"), _p(ac, "extension"), tick, cancel=cancel)
                if old:
                    log("Keeping this install's own track configs, VAO patches, settings and weather…")
                    _merge_user_content(old, _p(ac, "extension"))
                done.append(s["text"])
            elif s["kind"] == "pure":
                src = s["from"]
                log("Copying Pure from %s…" % src)
                for d in PURE_DIRS:
                    if not os.path.exists(_p(src, d)):
                        continue
                    if os.path.exists(_p(ac, d)) and not any(op[0] == "added" and _p(ac, d).startswith(op[1] + os.sep)
                                                             for op in j.ops):
                        j.move_aside(_p(ac, d))
                    elif os.path.exists(_p(ac, d)):
                        shutil.rmtree(_p(ac, d))  # inside a freshly copied extension
                    j.added(_p(ac, d))
                    _copy_tree(_p(src, d), _p(ac, d), tick, cancel=cancel)
                fdir = _p(ac, "system/cfg/ppfilters")
                for f in filters(src):
                    if any(fnmatch.fnmatch(f.lower(), p) for p in PURE_FILTERS):
                        t = os.path.join(fdir, f)
                        j.move_aside(t)
                        j.added(t)
                        _copy_tree(os.path.join(_p(src, "system/cfg/ppfilters"), f), t, tick, cancel=cancel)
                done.append(s["text"])
            elif s["kind"] == "filters":
                for f, src in s["items"]:
                    t = _p(ac, "system/cfg/ppfilters/" + f)
                    if os.path.exists(t):
                        continue
                    j.added(t)
                    _copy_tree(_p(src, "system/cfg/ppfilters/" + f), t, tick, cancel=cancel)
                done.append(s["text"])
    except BaseException as e:
        # Anything going wrong (disk full, locked file, Stop pressed) puts the
        # install back exactly as it was instead of leaving it half copied.
        j.save(done)
        log("Rolling back %s…" % ac)
        try:
            restore(ac, j.stamp)
        except Exception as e2:  # noqa: BLE001
            raise RuntimeError("Update failed (%s) and the automatic rollback failed too (%s). "
                               "Use Restore previous." % (e, e2)) from e
        if isinstance(e, Cancelled):
            raise RuntimeError("Stopped. Nothing was changed.") from None
        raise RuntimeError("Update failed (%s). Nothing was changed." % e) from e
    j.save(done)
    progress(total, total)
    return done


def list_syncs(ac):
    d = os.path.join(ac, STATE_DIR)
    out = []
    try:
        for fn in sorted(os.listdir(d), reverse=True):
            if fn.startswith("sync-") and fn.endswith(".json"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    j = json.load(f)
                out.append({"stamp": j["stamp"], "summary": j.get("summary", []), "file": fn})
    except (OSError, ValueError):
        pass
    return out


def restore(ac, stamp=None, log=None):
    """Undo a sync (the latest by default): remove what it added, put back what it moved."""
    log = log or (lambda *a: None)
    if acs_running(ac):
        raise RuntimeError("Assetto Corsa is running from this install. Close it first.")
    syncs = list_syncs(ac)
    if not syncs:
        return False
    rec = next((s for s in syncs if s["stamp"] == stamp), None) if stamp else syncs[0]
    if rec is None:
        return False
    path = os.path.join(ac, STATE_DIR, rec["file"])
    with open(path, encoding="utf-8") as f:
        ops = json.load(f)["ops"]
    for op in reversed(ops):
        if op[0] == "added" and os.path.exists(op[1]):
            moved_back = any(o[0] == "moved" and o[1] == op[1] for o in ops)
            if os.path.isdir(op[1]):
                shutil.rmtree(op[1])
            else:
                os.remove(op[1])
            log("Removed %s" % op[1] if not moved_back else "Replacing %s" % op[1])
        elif op[0] == "moved" and os.path.exists(op[2]):
            if os.path.exists(op[1]):
                if os.path.isdir(op[1]):
                    shutil.rmtree(op[1])
                else:
                    os.remove(op[1])
            os.replace(op[2], op[1])
            log("Restored %s" % op[1])
    os.replace(path, path + ".restored")
    return True
