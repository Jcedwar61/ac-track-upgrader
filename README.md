# AC Track Upgrader

A Windows app that modernises the graphics of every Assetto Corsa track on your PC. It also keeps each install's graphics packs up to date: Custom Shaders Patch, Pure and post-processing filters. Every change it makes can be undone.

## Install

1. Download `ACTrackUpgrader-Setup-<version>.exe` from [Releases](https://github.com/Jcedwar61/ac-track-upgrader/releases/latest).
2. Run it. It installs for your user only and needs no admin rights. You get a Start menu entry and, if you tick the box, a desktop icon.
3. **To uninstall,** use *Settings → Apps → AC Track Upgrader*, or *Uninstall AC Track Upgrader* in the Start menu. Uninstalling removes the app and its settings, but leaves your tracks as they are. To put them back first, use **Undo all** on the Tracks page and **Restore previous** on the Graphics packs page.

**Requirements:** Windows 10 or 11 (64-bit), with Assetto Corsa and [Custom Shaders Patch](https://acstuff.club/patch/) installed. The app's window uses Microsoft Edge WebView2, which Windows 11 already includes.

The installer isn't code-signed, so Windows SmartScreen may show "Windows protected your PC" the first time. Click *More info → Run anyway*. Each release lists the installer's SHA-256 checksum so you can check the download.

## Track upgrades

The app reads each track's `.kn5` models and every Custom Shaders Patch (CSP) config that already applies to the track. That includes CSP's downloaded config, the track's own `ext_config.ini` and anything those include. It then adds only what's missing:

| Asset | What it gets |
|---|---|
| Grass | 3D GrassFX (only when no config sets up GrassFX) |
| Roads, paint lines, curbs | Rain effects: puddles, soaking surfaces, wet paint lines (only when no config sets up rain) |
| Trees and bushes | The `ksTree` shader, solid alpha, and less ambient glow where it was too high |
| Crowds | Shading in line with what track authors use |
| Grandstands and buildings | Less flat ambient glow, no plastic shine, solid shadows |
| Billboards | A matte look, softly floodlit at night |
| LED screens | A pixel-matrix display, unless the author already scripted the displays |
| Water | CSP's animated lake, sea or pool water |
| Sand, gravel, dirt, rocks, walls | No wet-looking shine when dry; 3D relief only where the normal map's alpha is a real height map (checked pixel by pixel) |
| Tyre walls, fences, glass, horizon, hay bales | Matte rubber, see-through fences with shadows, glass without solid shadows, distant scenery that blends with fog, 3D straw |

Settings follow what track authors use in around 400 hand-tuned configs. A material that an existing config already names is left alone. A catch-all `MATERIALS = ?` line doesn't count as naming it.

### Where changes go, and Undo

The additions go in one marked block at the end of `content/tracks/<id>/extension/ext_config.ini`. CSP merges that file with its global config.

- **Everything outside the block is kept byte for byte.** That includes the author's config, a newer one from a mod update, and your own edits, even when you upgrade again.
- **Before the first change**, a copy of the original is saved as `ext_config.ini.pre-upgrade`. The copy is refreshed whenever the file has no block of ours, for example after a mod update.
- **Undo removes only the block.** If nothing else in the file has changed, the original comes back byte for byte.
- **Files the app created** for tracks with no config are marked with `ext_config.ini.created-by-upgrade`. Undo deletes such a file only while it still contains nothing but our block.
- **Community configs** downloaded with "Get community configs" are recorded in `<ac>/.ac-track-upgrader/community.json`. Undo on that track removes them.

## Graphics packs

For each install, the Graphics packs page shows the versions of these packs:
- Custom Shaders Patch
- Pure and Pure LCS
- the weather controllers
- post-processing filters
- VAO patches
- Sol

It can bring an older install up to the best version already on your PC. It copies the newer CSP, Pure and missing filters. The install keeps its own track and car configs, VAO patches, settings and weather styles, such as Sol.

- **Backups:** the old files are moved to `<ac>/.ac-track-upgrader/backup/<time>/`, where neither AC nor CSP looks. **Restore previous** puts them back exactly.
- **Failed or stopped updates roll back automatically.** If an update fails or you press Stop, the install is put back as it was.
- **A running game blocks its own install only.** An install whose game is running is never touched, but others still can be.
- **Nothing is downloaded.** Newer public releases are only reported, with links: CSP from acstuff.club, Pure from its author's Patreon page. Pure is a paid mod, so the app never fetches it.

## Libraries

Steam libraries are checked every time the app starts. Every fixed drive is scanned once a week, and whenever you click **Scan PC**.

## Finding your way around

- **Track names:** tracks are listed by their real names, from each track's `ui_track.json`, with the folder name underneath. Search matches either.
- **Sort and filter:** sort by name, recently added or library, and show one library at a time. The app remembers your page, filter and sort.
- **New tracks:** tracks installed since the last run are listed in a banner with an **Upgrade them** button, so you don't need **Upgrade all**.
- **Right-click a track** to preview, upgrade, undo, open its folder or config file, or copy its folder name. With several tracks selected, the menu acts on all of them.
- **Keyboard and mouse:** Ctrl+F searches, Ctrl+1–5 switches pages, Ctrl+A selects every listed track, Shift+click selects a range, and Esc closes menus or clears the selection.
- **While a job runs:** progress shows in the window title and on the taskbar button, which flashes when the job finishes while you're in another window. Closing the app asks first, then stops after the current track and closes by itself.
- **Updates:** the sidebar says when a newer version is published on GitHub.

## Command line

```powershell
python upgrade.py "F:\Steam\steamapps\common\assettocorsa"                         # upgrade all tracks
python upgrade.py "F:\Steam\steamapps\common\assettocorsa" spa monza --dry-run      # preview
python upgrade.py "F:\Steam\steamapps\common\assettocorsa" spa --dry-run --report   # show how materials were classified
python upgrade.py "F:\Steam\steamapps\common\assettocorsa" --revert                 # undo everything
```

`kn5dump.py <file.kn5>` lists a model's materials, shaders and textures.

## Development

You need Python 3.12 or newer, plus `pip install pywebview pyinstaller` and [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The build script runs the tests, builds `dist\ACTrackUpgrader\ACTrackUpgrader.exe`, and then builds `installer-output\ACTrackUpgrader-Setup-<version>.exe` along with its `.sha256` file. The version comes from `VERSION` in `app.py`; keep `version_info.txt` in step with it.

## License

MIT. See [LICENSE](LICENSE).
