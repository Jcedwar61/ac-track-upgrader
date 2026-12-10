"""AC Track Upgrader: desktop app (pywebview + Edge WebView2) around upgrade.py."""
import json
import os
import re
import sys
import threading
import time

import webview

import packs
import upgrade as up

APP = "AC Track Upgrader"
VERSION = "2.6"
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ACTrackUpgrader")
SETTINGS = os.path.join(DATA_DIR, "settings.json")


def resource(*parts):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


# ---------------------------------------------------------------- discovery

SKIP_DIRS = {"windows", "$recycle.bin", "system volume information", "recovery", "msocache",
             "windowsapps", "winsxs", "node_modules", ".git", "__pycache__", "config.msi",
             "perflogs", "intel", "amd", "nvidia"}


def steam_roots():
    roots = [r"C:\Program Files (x86)\Steam"]
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for v in ("SteamPath", "InstallPath"):
                        try:
                            roots.append(winreg.QueryValueEx(k, v)[0])
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    return roots


def steam_installs():
    libs = set()
    for root in steam_roots():
        libs.add(os.path.normpath(root))
        try:
            with open(os.path.join(root, "steamapps", "libraryfolders.vdf"),
                      encoding="utf-8", errors="replace") as f:
                for p in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                    libs.add(os.path.normpath(p.replace("\\\\", "\\")))
        except OSError:
            pass
    return [os.path.join(l, "steamapps", "common", "assettocorsa") for l in sorted(libs)
            if is_ac_root(os.path.join(l, "steamapps", "common", "assettocorsa"))]


def fixed_drives():
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        return ["%s:\\" % chr(65 + i) for i in range(26) if mask & (1 << i)
                and ctypes.windll.kernel32.GetDriveTypeW("%s:\\" % chr(65 + i)) == 3]
    except Exception:  # noqa: BLE001
        return ["%s:\\" % c for c in "CDEFGH" if os.path.isdir("%s:\\" % c)]


def is_ac_root(path):
    if not os.path.isdir(os.path.join(path, "content", "tracks")):
        return False
    return os.path.isfile(os.path.join(path, "acs.exe")) or \
        os.path.isfile(os.path.join(path, "AssettoCorsa.exe")) or \
        os.path.basename(path).lower() == "assettocorsa"


def scan_pc(progress=None, cancel=None):
    """Walk every fixed drive for Assetto Corsa installs."""
    found, seen = [], set()
    stack = [(d, 0) for d in reversed(fixed_drives())]
    n = 0
    while stack:
        if cancel is not None and cancel.is_set():
            break
        path, depth = stack.pop()
        n += 1
        if progress and n % 500 == 0:
            progress(path)
        try:
            if is_ac_root(path):
                key = os.path.normcase(os.path.realpath(path))
                if key not in seen:
                    seen.add(key)
                    found.append(os.path.normpath(path))
                continue
            if depth >= 9:
                continue
            subs = []
            with os.scandir(path) as it:
                for e in it:
                    if not e.is_dir(follow_symlinks=False):
                        continue
                    low = e.name.lower()
                    if low in SKIP_DIRS or low.startswith("$"):
                        continue
                    subs.append((e.path, depth + 1))
            stack.extend(reversed(subs))
        except OSError:
            continue
    return found


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(**changes):
    """Merge changes into the saved settings."""
    s = load_settings()
    s.update(changes)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)


SCAN_EVERY = 7 * 24 * 3600  # full-drive scan at most weekly unless asked


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def library_label(ac):
    return re.split(r"\\steamapps\\", ac, flags=re.I)[0]


NAME_RE = re.compile(r'"name"\s*:\s*"((?:[^"\\]|\\.)*)"')


def track_meta(ac, tid):
    """(display name from the track's ui_track.json, folder creation time)."""
    tdir = os.path.join(ac, "content", "tracks", tid)
    ui = os.path.join(tdir, "ui")
    cands = [os.path.join(ui, "ui_track.json")]
    try:
        cands += [os.path.join(ui, d, "ui_track.json") for d in sorted(os.listdir(ui), key=str.lower)
                  if "." not in d]
    except OSError:
        pass
    name = ""
    for c in cands:
        try:
            with open(c, "rb") as f:
                raw = f.read(65536).decode("utf-8-sig", "replace")
        except OSError:
            continue
        m = NAME_RE.search(raw)
        if m:
            try:
                name = json.loads('"%s"' % m.group(1))
            except ValueError:
                name = m.group(1)
            name = " ".join(name.split())
            break
    try:
        added = os.stat(tdir).st_ctime
    except OSError:
        added = 0
    return name, added


# ---------------------------------------------------------------- window chrome

def _taskbar(hwnd, state, pct=None):
    """Taskbar button progress (ITaskbarList3). state: 0 off, 2 normal."""
    import ctypes
    import uuid
    from ctypes import POINTER, WINFUNCTYPE, byref, c_int, c_ulonglong, c_void_p, wintypes
    ole = ctypes.windll.ole32
    ole.CoInitializeEx(None, 2)
    clsid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("56FDF344-FD6D-11d0-958A-006097C9A090").bytes_le)
    iid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF").bytes_le)
    p = c_void_p()
    if ole.CoCreateInstance(byref(clsid), None, 1, byref(iid), byref(p)) != 0 or not p.value:
        return
    vt = ctypes.cast(p, POINTER(POINTER(c_void_p))).contents
    hr = ctypes.c_long
    try:
        WINFUNCTYPE(hr, c_void_p)(vt[3])(p)  # HrInit
        if pct is not None:
            WINFUNCTYPE(hr, c_void_p, wintypes.HWND, c_ulonglong, c_ulonglong)(vt[9])(p, hwnd, int(pct), 100)
        WINFUNCTYPE(hr, c_void_p, wintypes.HWND, c_int)(vt[10])(p, hwnd, state)
    finally:
        WINFUNCTYPE(ctypes.c_ulong, c_void_p)(vt[2])(p)  # Release


def _flash(hwnd):
    """Flash the taskbar button until the window is focused (only if it isn't)."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    if not hwnd or u.GetForegroundWindow() == hwnd:
        return

    class FLASHWINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                    ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
    fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 3 | 12, 0, 0)  # FLASHW_ALL | FLASHW_TIMERNOFG
    u.FlashWindowEx(ctypes.byref(fi))


REPO = "Jcedwar61/ac-track-upgrader"


def latest_release():
    """(version, page url) of the newest published release, or (None, None)."""
    import urllib.request
    try:
        req = urllib.request.Request("https://api.github.com/repos/%s/releases/latest" % REPO,
                                     headers={"User-Agent": "ac-track-upgrader",
                                              "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r)
        return d.get("tag_name", "").lstrip("vV") or None, d.get("html_url")
    except Exception:  # noqa: BLE001
        return None, None


def newer(a, b):
    """True if version string a is newer than b."""
    def parts(v):
        p = [int(x) for x in re.findall(r"\d+", v or "")]
        while p and p[-1] == 0:
            p.pop()
        return p
    return parts(a) > parts(b)


# ---------------------------------------------------------------- API for the UI

class Api:
    def __init__(self):
        s = load_settings()
        self._installs = [p for p in s.get("installs", []) if os.path.isdir(p)]
        for p in steam_installs():
            if not any(same(p, q) for q in self._installs):
                self._installs.append(p)
        self._window = None
        self._busy = False
        self._scanning = False
        self._cancel = threading.Event()
        self._last = {}
        self._online = {}
        self._meta = {}
        self._hwnd = 0
        self._pct = None
        self._closing = False
        self._update = None
        save_settings(installs=self._installs)

    # -- events to the page
    def _emit(self, kind, **data):
        if kind == "job":
            self._chrome(data)
        if self._window:
            payload = json.dumps(dict(kind=kind, **data))
            try:
                self._window.evaluate_js("window.onEvent && window.onEvent(%s)" % payload)
            except Exception:  # noqa: BLE001
                pass

    def _chrome(self, ev):
        """Job progress in the window title and on the taskbar button."""
        try:
            st = ev.get("status")
            if st == "progress" and ev.get("total"):
                pct = int(ev.get("done", 0) * 100 / ev["total"])
                if pct != self._pct:
                    self._pct = pct
                    self._window.set_title("%d%% · %s" % (pct, APP))
                    _taskbar(self._hwnd, 2, max(pct, 1))
            elif st == "done":
                self._pct = None
                self._window.set_title(APP)
                _taskbar(self._hwnd, 0)
                _flash(self._hwnd)
        except Exception:  # noqa: BLE001
            pass

    def _on_closing(self):
        """Closing while a job runs: offer to stop it safely first. The window
        stays open (and responsive) until the job has stopped, then closes."""
        if self._closing == "now":
            return True
        if self._closing:
            return False  # already stopping; the window closes when the job ends
        if not self._busy:
            return True
        import ctypes
        r = ctypes.windll.user32.MessageBoxW(
            self._hwnd, "A job is still running.\n\nStop it and close? Finished tracks are kept, "
            "and a graphics pack update that is stopped is rolled back.", APP, 0x4 | 0x30 | 0x100)
        if r != 6:  # IDYES
            return False
        self._closing = True
        self._cancel.set()

        def close_when_stopped():  # off the window's thread: it may call into the page
            self._emit("job", status="stopping", closing=True)
            end = time.time() + 600
            while self._busy and time.time() < end:
                time.sleep(0.1)
            self._closing = "now"
            self._window.destroy()
        threading.Thread(target=close_when_stopped, daemon=True).start()
        return False

    # -- reads
    def version(self):
        return VERSION

    def check_update(self):
        """{"version", "url"} if a newer release is published, else {}."""
        if self._update is None:
            v, url = latest_release()
            self._update = {"version": v, "url": url} if v and url and newer(v, VERSION) else {}
        return self._update

    def _meta_for(self, ac, t):
        key = ac + "|" + t
        m = self._meta.get(key)
        if m is None:
            m = self._meta[key] = track_meta(ac, t)
        return m

    def _track_row(self, ac, t, community=None, seen=None):
        st = up.track_state(ac, t)
        has_cfg = up.has_any_config(ac, t)
        if st == "new" and has_cfg:
            st = "upgraded"  # CSP's own config exists; we only added a local file
        if community is None:
            community = up._load_community(ac)
        if seen is None:
            seen = t in up.load_fingerprints(ac)
        name, added = self._meta_for(ac, t)
        return {
            "id": ac + "|" + t, "ac": ac, "tid": t, "lib": library_label(ac),
            "name": name, "added": added, "seen": bool(seen),
            "config": has_cfg, "state": st,
            "upgrades": up.applied_summary(ac, t) if st else [],
            "community": t in community,
            "last": self._last.get(ac + "|" + t, ""),
        }

    def state(self):
        tracks = []
        for ac in self._installs:
            community = up._load_community(ac)
            fps = up.load_fingerprints(ac)
            for t in up.list_tracks(ac):
                tracks.append(self._track_row(ac, t, community, t in fps))
        installs = [{"path": p, "lib": library_label(p),
                     "tracks": sum(1 for x in tracks if x["ac"] == p),
                     "upgraded": sum(1 for x in tracks if x["ac"] == p and x["state"])}
                    for p in self._installs]
        return {"tracks": tracks, "installs": installs, "busy": self._busy,
                "scanning": self._scanning}

    def preview(self, ac, tid):
        r = up.analyze(ac, tid)
        return {"ok": r["ok"], "did": r["did"], "block": r["block"], "errors": r["errors"],
                "path": up.local_ini_path(ac, tid)}

    # -- installs
    def add_install(self):
        res = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        if not res:
            return {"ok": False}
        d = os.path.normpath(res[0] if isinstance(res, (list, tuple)) else res)
        if not os.path.isdir(os.path.join(d, "content", "tracks")):
            return {"ok": False, "error": "That folder has no content\\tracks. Pick the folder "
                                          "named assettocorsa."}
        if not any(same(d, p) for p in self._installs):
            self._installs.append(d)
            save_settings(installs=self._installs)
        return {"ok": True}

    def remove_install(self, path):
        self._installs = [p for p in self._installs if not same(p, path)]
        save_settings(installs=self._installs)
        return True

    def scan(self, force=True):
        if self._scanning:
            return False
        if not force and time.time() - load_settings().get("last_scan", 0) < SCAN_EVERY:
            return False
        self._scanning = True
        self._emit("scan", status="start")

        def work():
            found = steam_installs() + scan_pc(
                progress=lambda p: self._emit("scan", status="progress", path=p))
            new = []
            for p in found:
                if not any(same(p, q) for q in self._installs):
                    self._installs.append(p)
                    new.append(p)
            save_settings(installs=self._installs, last_scan=time.time())
            self._scanning = False
            self._emit("scan", status="done", new=new, total=len(self._installs))
        threading.Thread(target=work, daemon=True).start()
        return True

    # -- jobs
    def run(self, job, ids, force=False):
        """Start a track job. Returns quickly; progress arrives as events.
        force=True re-processes tracks even if they haven't changed."""
        if self._busy:
            return False
        if job not in ("apply", "revert", "community"):
            return False
        known = {}
        for ac in self._installs:
            known[os.path.normcase(os.path.realpath(ac))] = (ac, set(up.list_tracks(ac)))
        rows = []
        for i in ids:
            ac, _, tid = i.partition("|")
            hit = known.get(os.path.normcase(os.path.realpath(ac)))
            if hit and tid in hit[1]:
                rows.append((hit[0], tid))
        if not rows:
            return False
        self._busy = True
        self._cancel.clear()
        threading.Thread(target=self._worker, args=(job, rows, force), daemon=True).start()
        return True

    def stop(self):
        self._cancel.set()
        return True

    def _worker(self, job, rows, force=False):
        counts = {}
        index = None
        caches = {}
        try:
            if job == "community":
                self._emit("job", status="start", job=job, total=len(rows))
                self._emit("job", status="log", text="Checking CSP's community config library…")
                try:
                    index = up.community_index()
                except Exception as e:  # noqa: BLE001
                    self._emit("job", status="log", text="Couldn't reach GitHub: %s" % e)
                    return
                rows = [r for r in rows if not up.has_any_config(*r)]
            total = len(rows)
            self._emit("job", status="start", job=job, total=total)
            for i, (ac, tid) in enumerate(rows):
                if self._cancel.is_set():
                    self._emit("job", status="log", text="Stopped after %d of %d tracks." % (i, total))
                    counts["stopped"] = 1
                    break
                self._emit("job", status="progress", done=i, total=total, track=tid)
                cache = caches.get(ac)
                if cache is None and job in ("apply", "revert"):
                    cache = caches[ac] = up.load_fingerprints(ac)
                try:
                    if job == "apply":
                        r = up.apply(ac, tid, cache=cache, force=force)
                        if r.get("skipped"):
                            msg, k = "", "already up to date"
                        elif not r["ok"]:
                            msg, k = "Models can't be read (protected track)", "unreadable"
                        elif r["did"]:
                            msg, k = "Added " + ", ".join(r["did"]), "upgraded"
                        else:
                            msg, k = "Already complete", "complete"
                    elif job == "revert":
                        res = up.revert_track(ac, tid, cache=cache)
                        msg = {"removed": "Removed generated config",
                               "restored": "Original config restored",
                               "stripped": "Upgrade removed",
                               "community": "Removed community config"}.get(res, "")
                        k = "reverted" if res else "untouched"
                    else:
                        files = up.install_community(ac, tid, index)
                        msg = ("Installed community config" if files else "")
                        k = "installed" if files else "none available"
                except Exception as e:  # noqa: BLE001
                    msg, k = "Error: %s" % e, "errors"
                counts[k] = counts.get(k, 0) + 1
                if msg:
                    self._last[ac + "|" + tid] = msg
                    self._emit("job", status="log", text="%s: %s" % (tid, msg))
                    try:
                        self._emit("track", row=self._track_row(
                            ac, tid, seen=(tid in cache) if cache is not None else None))
                    except Exception:  # noqa: BLE001
                        pass
                if cache is not None and i % 25 == 24:
                    up.save_fingerprints(ac, cache)
            self._emit("job", status="progress", done=total, total=total, track="")
        finally:
            for ac, cache in caches.items():
                try:
                    up.save_fingerprints(ac, cache)
                except OSError:
                    pass
            self._busy = False
            self._emit("job", status="done", job=job, counts=counts)

    # -- graphics packs
    def packs_state(self, online=False):
        inv, plan = packs.plan(self._installs)
        if online and "csp" not in self._online:
            self._online["csp"] = packs.latest_csp_online()
            self._online["pure"] = packs.latest_pure_online()
        latest, rec = self._online.get("csp") or (None, None)
        return {
            "installs": [dict(inv[a], lib=library_label(a),
                              steps=[{"kind": s["kind"], "text": s["text"]} for s in plan[a]])
                         for a in self._installs],
            "csp_latest": latest, "csp_recommended": rec,
            "pure_latest": self._online.get("pure") or packs.PURE_LATEST_KNOWN,
            "links": {"csp": packs.CSP_PAGE, "pure": packs.PURE_PAGE, "sol": packs.SOL_PAGE},
        }

    def packs_sync(self, targets):
        if self._busy:
            return False
        self._busy = True
        self._cancel.clear()

        def work():
            done_all = {}
            try:
                _, plan = packs.plan(self._installs)
                todo = [a for a in self._installs if any(same(a, t) for t in targets) and plan[a]]
                self._emit("job", status="start", job="sync", total=100)
                for n, a in enumerate(todo):
                    lib = library_label(a)

                    def prog(i, total, n=n):
                        pct = (n + (i / total if total else 1)) / len(todo) * 100
                        self._emit("job", status="progress", done=int(pct), total=100,
                                   track="%s · %s of %s files" % (lib, f"{i:,}", f"{total:,}"))
                    try:
                        done = packs.sync_install(a, plan[a], progress=prog,
                                                  log=lambda t: self._emit("job", status="log", text=t),
                                                  cancel=self._cancel)
                        done_all[lib] = done
                        self._emit("job", status="log", text="%s updated: %s" % (lib, "; ".join(done)))
                    except Exception as e:  # noqa: BLE001
                        self._emit("job", status="log", text="%s: %s" % (lib, e))
                        done_all[lib] = ["error"]
            finally:
                self._busy = False
                self._emit("job", status="done", job="sync",
                           counts={"updated": sum(1 for v in done_all.values() if v and v != ["error"]),
                                   "errors": sum(1 for v in done_all.values() if v == ["error"])})
        threading.Thread(target=work, daemon=True).start()
        return True

    def packs_restore(self, ac):
        if self._busy:
            return False
        if not any(same(ac, q) for q in self._installs):
            return False
        self._busy = True

        def work():
            counts = {}
            try:
                self._emit("job", status="start", job="restore", total=1)
                self._emit("job", status="progress", done=0, total=1, track=library_label(ac))
                if packs.restore(ac, log=lambda t: None):
                    counts["restored"] = 1
                    self._emit("job", status="log", text="%s restored to before its last update" % library_label(ac))
                else:
                    counts["nothing to restore"] = 1
            except Exception as e:  # noqa: BLE001
                counts["errors"] = 1
                self._emit("job", status="log", text="%s: %s" % (library_label(ac), e))
            finally:
                self._busy = False
                self._emit("job", status="done", job="restore", counts=counts)
        threading.Thread(target=work, daemon=True).start()
        return True

    def open_url(self, url):
        if url.startswith(("https://acstuff.club/", "https://www.patreon.com/", "https://www.overtake.gg/",
                           "https://github.com/%s/" % REPO)):
            os.startfile(url)
            return True
        return False

    # -- shell
    def open_config(self, ac, tid):
        p = up.local_ini_path(ac, tid)
        if os.path.isfile(p):
            os.startfile(p)
            return True
        return False

    def open_folder(self, path):
        if os.path.isdir(path):
            os.startfile(path)
            return True
        return False

    def open_track(self, ac, tid):
        return self.open_folder(os.path.join(ac, "content", "tracks", tid))

    def rescan_names(self):
        self._meta.clear()
        return True


def main():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ACTrackUpgrader.App")
    except Exception:  # noqa: BLE001
        pass
    api = Api()
    win = webview.create_window(APP, resource("ui", "index.html"), js_api=api,
                                width=1320, height=860, min_size=(1040, 680),
                                background_color="#0B0D12")
    api._window = win
    win.events.closing += api._on_closing

    def dark_titlebar():
        """Dark caption to match the app; retried until the native window exists."""
        import ctypes
        import time
        u, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        pid = os.getpid()
        for _ in range(100):
            time.sleep(0.15)
            hwnd = u.FindWindowW(None, APP)
            owner = ctypes.c_ulong()
            if hwnd:
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if not hwnd or owner.value != pid or not u.IsWindowVisible(hwnd):
                continue
            api._hwnd = hwnd
            v = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v), 4)
            color = ctypes.c_int(0x00110C0A)  # caption colour, BGR of #0A0C11
            dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), 4)
            u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)  # redraw frame
            return
    threading.Thread(target=dark_titlebar, daemon=True).start()
    os.makedirs(DATA_DIR, exist_ok=True)
    webview.start(gui="edgechromium", icon=resource("app.ico"),
                  storage_path=os.path.join(DATA_DIR, "webview"), private_mode=False)


if __name__ == "__main__":
    main()
