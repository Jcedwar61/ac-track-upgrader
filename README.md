# AC Track Upgrader

A Windows app that modernises the graphics of every Assetto Corsa track on your PC. It also keeps each install's graphics packs up to date: Custom Shaders Patch, Pure and post-processing filters. Every change it makes can be undone.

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

## Command line

```powershell
python upgrade.py "F:\Steam\steamapps\common\assettocorsa"                         # upgrade all tracks
python upgrade.py "F:\Steam\steamapps\common\assettocorsa" spa monza --dry-run      # preview
python upgrade.py "F:\Steam\steamapps\common\assettocorsa" spa --dry-run --report   # show how materials were classified
python upgrade.py "F:\Steam\steamapps\common\assettocorsa" --revert                 # undo everything
```

`kn5dump.py <file.kn5>` lists a model's materials, shaders and textures.

## Development

```powershell
python tests\run_tests.py
python -m PyInstaller --noconfirm --clean --windowed --name ACTrackUpgrader --icon app.ico --add-data "app.ico;." --add-data "ui;ui" --collect-all webview app.py
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

The installer is written to `installer-output\ACTrackUpgrader-Setup.exe`. It installs per user and needs no admin rights.
