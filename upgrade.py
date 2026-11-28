"""Upgrade Assetto Corsa track visuals with Custom Shaders Patch config.

Usage:
  python upgrade.py <ac_root> [track_id ...] [--dry-run] [--report]
  python upgrade.py <ac_root> --revert [track_id ...]

For each track (all tracks when none are named) this reads the materials
in every .kn5 the track's layouts use, reads every CSP config that already
applies to the track (global, auto-downloaded, the track's own
ext_config.ini, and the files those INCLUDE), and adds only what is missing:

  * GrassFX on grass materials, if no config sets up GrassFX
  * RainFX surface types (puddles, soaking, paint lines, wet metal), if no
    config sets up RainFX
  * Tree fix (ksTree shader, alpha test, no flat ambient glow) for tree
    materials no config mentions
  * Fence fix (alpha test, shadows) for see-through fences no config mentions
  * Glass casts no solid shadow, for glass no config mentions
  * For tracks with no config at all: dynamic flags, bounced light and a
    shadow-acne fix as well

Additions go in a marked block at the end of
content/tracks/<id>/extension/ext_config.ini. Everything outside the block
(the author's config, later mod updates, your own edits) is kept byte for
byte. A copy of the original is kept as ext_config.ini.pre-upgrade (or a
.created-by-upgrade marker if there was no file). Running again replaces the
block; --revert removes it, and brings back the original exactly when the
rest of the file hasn't changed.
"""
import configparser
import fnmatch
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kn5dump import parse, read_texture, sample_rgba  # noqa: E402

BEGIN = "; >>> ac-track-upgrade BEGIN (generated; delete this block to undo)"
END = "; <<< ac-track-upgrade END"
BACKUP_SUFFIX = ".pre-upgrade"
CREATED_MARK = ".created-by-upgrade"

# ---------------------------------------------------------------- classify

def tokens(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Za-z])(\d)", r"\1 \2", s)
    s = re.sub(r"(\d)([A-Za-z])", r"\1 \2", s)
    return [t for t in re.split(r"[^a-z0-9]+", s.lower()) if t]


def kw(exact, prefix=()):
    exact = set(exact.split())
    prefix = tuple(prefix.split()) if isinstance(prefix, str) else prefix
    return lambda t: t in exact or (prefix and t.startswith(prefix))


SKIP = kw("sky skybox skydome cloud clouds car cars vehicle vehicles truck trucks bus van "
          "lorry trailer flag flags text number numbers font light lights lamp lamps "
          "streetlight streetlamp emissive glow blimp jet plane heli helicopter section decal "
          "decals driver face suit helmet cone cones bench bin camera cam crane forklift "
          "tent tents marquee portaloo fx shadow shadows dummy collision physics phys "
          "invisible hidden cherrypick tanker cabin portacabin prop props semaforo semafori "
          "puddle puddles bottle bottles")
# Scenery classes checked before SKIP
CROWD = kw("crowd crowds people spectator spectators public publico fans audience tifosi "
           "spettatori zuschauer spectateurs", "crowd spectat")
BILLBOARD = kw("billboard billboards banner banners advert adverts advertising adv ads ad "
               "sponsor sponsors logo logos hoarding hoardings publicity pub adboard adboards "
               "sign signs signage", "billboard banner advert sponsor hoarding")
SCREEN = kw("screen screens videowall videoscreen jumbotron ledwall bigscreen tvscreen display "
            "displays monitor monitors tv", "videowall jumbotron")
WATER = kw("water lake lakes river rivers sea ocean pond ponds pool pools canal harbour "
           "harbor acqua agua wasser eau mare lago", "water")
HORIZON = kw("horizon horizont horizonte backdrop background backgrounds panorama distant "
             "skyline mountains far", "horizon backdrop panoram")
BALE = kw("bale bales hay straw paglia balle heu", "hay")
STAND = kw("stand stands grandstand grandstands gstand tribune tribunes tribuna tribune "
           "tribuene bleacher bleachers seat seats seating", "grandstand gstand tribun bleacher")
ROCK = kw("rock rocks cliff cliffs stone stones boulder boulders roccia rocce fels felsen "
          "roche basalt granite sandstone limestone", "rock cliff boulder")
WALL = kw("wall walls concrete cement jersey retaining muro muri mauer mur blockwall",
          "concrete cement")
TYRE = kw("tyre tyres tire tires tyrewall tirewall tirestack tyrestack gomme reifen pneus")
BUILDING = kw("building buildings build bld house houses garage garages pitbox pitboxes "
              "pitbuilding roof roofs facade brick bricks tower towers office offices hotel "
              "apartment apartments apartement shed sheds hut huts warehouse hangar paddock "
              "hospitality church castle barn farm factory skyscraper highrise residential "
              "home homes villa casa edificio gebaeude batiment", "build apartm skyscrap highrise "
              "residen warehouse")
TREE = kw("tree trees treeline treewall leaf leaves foliage pine pines palm palms bush "
          "bushes hedge hedges shrub shrubs conifer conifers branch branches oak birch "
          "cypress fir spruce poplar willow sapin sapins arbre arbres baum baume veg "
          "vegetation plant plants ivy flower flowers forest albero alberi arbol arboles "
          "cespuglio cespugli siepe", "tree foliage conifer vegetat")
TREE_IF_ALPHA = kw("ash lime elm maple beech cedar eucalyptus broad oak larch alder")
FENCE = kw("fence fences catchfence wirefence net netting chainlink chain wire grillage "
           "zaun recinzione rete debris", "fence chainlink")
GLASS = kw("glass glasses window windows windscreen vetro vetri vitre glas fenster",
           "glass window")
CURB = kw("curb curbs kerb kerbs rumble rumbles rmbl rmbla cordolo cordoli vibreur "
          "bordure sausage", "kerb curb rumbl")
LINES = kw("line lines whiteline yellowline paint marking markings stripe stripes zebra "
           "startline pitline", "whiteline yellowline marking")
ROAD = kw("asphalt asph asp ashpalt tarmac road roads pitlane pitroad runoff apron "
          "bitume piste pista asfalto asfalt groove skid skids street track",
          "asphalt tarmac roada roadb roadc asph")
GRAVEL = kw("gravel sand dirt ghiaia kies grava soil mud earth dust trap grvl",
            "gravel")
GRASS = kw("grass gras lawn turf meadow field fields verge erba herbe pelouse prato "
           "cesped hierba moss", "grass erba")
METAL = kw("armco guardrail rail rails railing barrier barriers metal steel alu "
           "aluminio iron pole poles post posts gantry truss scaffold chrome pitwall",
           "armco guardrail metal")

GENERIC = kw("material materials mat default lambert standard multi multimaterial obj object "
             "mesh map phong blinn wire box plane cube cylinder sphere texture tex")

ORDER = [("tree", TREE), ("fence", FENCE), ("glass", GLASS), ("curb", CURB),
         ("lines", LINES), ("gravel", GRAVEL), ("road", ROAD), ("grass", GRASS),
         ("metal", METAL)]


def is_alpha(m):
    s = m["shader"]
    return m["blend"] != 0 or m["alphaTested"] or "AT" in s.split("_") or \
        s.startswith("ksTree") or s.startswith("ksPerPixelAT")


PRE = [("billboard", BILLBOARD), ("screen", SCREEN), ("crowd", CROWD), ("water", WATER),
       ("horizon", HORIZON), ("bale", BALE)]
NOT_SCREEN = kw("support supports frame frames stand stands structure pole poles back rear "
                "base mount mounting truss")
POST = [("rock", ROCK), ("wall", WALL), ("tyre", TYRE), ("building", BUILDING)]


def classify(m):
    t = tokens(m["name"])
    if any(SKIP(x) for x in t):
        return None
    for kind, test in PRE:
        if any(test(x) for x in t):
            if kind == "crowd" and (not is_alpha(m) or any(FENCE(x) for x in t)):
                continue  # crowd sprites are cut-outs; "crowd barrier" is a fence
            if kind == "water" and any(BUILDING(x) or STAND(x) for x in t):
                continue
            if kind == "screen" and any(NOT_SCREEN(x) for x in t):
                continue
            return kind
    if any(STAND(x) for x in t):
        return "stand"
    for kind, test in ORDER:
        if any(test(x) for x in t):
            if kind == "grass" and is_alpha(m):
                return None  # grass billboards/edges: GrassFX belongs on the ground mesh
            return kind
    for kind, test in POST:
        if any(test(x) for x in t):
            return kind
    if is_alpha(m) and any(TREE_IF_ALPHA(x) for x in t):
        return "tree"
    # Generic names (Material #12, mat0): trust the diffuse texture name for grass/trees only.
    if not all(GENERIC(x) or x.isdigit() or len(x) <= 2 for x in t):
        return None
    diff = m["textures"].get("txDiffuse", "")
    dt = tokens(os.path.splitext(diff)[0])
    if any(SKIP(x) for x in dt):
        return None
    if any(GRASS(x) for x in dt) and not is_alpha(m):
        return "grass"
    if any(TREE(x) for x in dt) and is_alpha(m):
        return "tree"
    return None


# ---------------------------------------------------------------- track data

def kn5_files(track_dir, track_id):
    files = set()
    for fn in os.listdir(track_dir):
        if fn.lower().startswith("models") and fn.lower().endswith(".ini"):
            cp = configparser.ConfigParser(strict=False, interpolation=None)
            try:
                with open(os.path.join(track_dir, fn), encoding="utf-8", errors="replace") as f:
                    cp.read_string(f.read())
            except configparser.Error:
                continue
            for sec in cp.sections():
                f = cp[sec].get("FILE")
                if f:
                    files.add(f.strip())
    if not files:
        files.add(track_id + ".kn5")
    return [os.path.join(track_dir, f) for f in sorted(files)
            if os.path.isfile(os.path.join(track_dir, f))]


def track_materials(track_dir, track_id):
    mats, tris, radius = {}, defaultdict(int), defaultdict(float)
    errors = []
    for path in kn5_files(track_dir, track_id):
        try:
            d = parse(path)
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (os.path.basename(path), e))
            continue
        texmap = {t["name"]: t for t in d["textures"]}
        for m in d["materials"]:
            nt = texmap.get(m["textures"].get("txNormal", ""))
            m["nm_alpha"] = bool(nt and nt.get("alpha"))
            m["nm_tex"] = nt
            mats.setdefault(m["name"], m)
        for mesh in d["meshes"]:
            if mesh["material"]:
                tris[mesh["material"]] += mesh["tris"]
                radius[mesh["material"]] = max(radius[mesh["material"]], mesh["radius"])
    out = {}
    for n, m in mats.items():
        if tris.get(n):
            m["radius"] = radius[n]
            out[n] = m
    return out, errors


def _stats(xs):
    n = len(xs)
    m = sum(xs) / n
    return m, (sum((x - m) ** 2 for x in xs) / n) ** 0.5


def _corr(a, b):
    ma, sa = _stats(a)
    mb, sb = _stats(b)
    if sa < 1e-6 or sb < 1e-6:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (len(a) * sa * sb)


def height_alpha_stats(m):
    """Look at the normal map's pixels: is its alpha channel a height map?
    Returns dict(ok, a_std, r_std, corr_r, corr_g) or None if unreadable."""
    tex = m.get("nm_tex")
    if not tex or not tex.get("alpha"):
        return None
    try:
        px = sample_rgba(read_texture(tex))
    except OSError:
        return None
    if len(px) < 256:
        return None
    r = [p[0] for p in px]
    g = [p[1] for p in px]
    a = [p[3] for p in px]
    _, a_std = _stats(a)
    _, r_std = _stats(r)
    cr, cg = abs(_corr(a, r)), abs(_corr(a, g))
    ok = a_std >= 12 and r_std >= 8 and cr < 0.55 and cg < 0.55
    return {"ok": ok, "a_std": round(a_std, 1), "r_std": round(r_std, 1),
            "corr_r": round(cr, 2), "corr_g": round(cg, 2)}


def strip_block(text):
    return re.sub(r"\r?\n?" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"[^\n]*\n?",
                  "\n", text, flags=re.S)


def read_text(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def existing_config(ac_root, track_id, local_ini):
    """All config text that already applies to the track, includes followed."""
    cfg_dir = os.path.join(ac_root, "extension", "config", "tracks")
    local_dir = os.path.dirname(local_ini)
    texts, seen = [], set()

    def add(path, base_dirs, depth=0):
        key = os.path.normcase(os.path.abspath(path))
        if key in seen or depth > 4 or not os.path.isfile(path):
            return
        seen.add(key)
        t = read_text(path)
        if path == local_ini:
            t = strip_block(t)
        texts.append(t)
        incs = re.findall(r"^\s*\[INCLUDE:\s*([^\]]+)\]", t, re.M)
        for line in re.findall(r"^\s*INCLUDE\s*=\s*(.+)$", t, re.M):
            incs += [x.strip() for x in line.split(",")]
        for inc in incs:
            inc = inc.split(";")[0].strip()
            if not inc or inc.lower().startswith("common/") or inc.lower().startswith("common\\"):
                continue
            for b in base_dirs:
                if os.path.isfile(os.path.join(b, inc)):
                    add(os.path.join(b, inc), base_dirs, depth + 1)
                    break

    bases = [local_dir, cfg_dir, os.path.join(cfg_dir, "loaded")]
    add(local_ini, bases)
    ignore_others = re.search(r"^\s*IGNORE_OTHER_CONFIGS\s*=\s*1", "\n".join(texts), re.M)
    if not ignore_others:
        add(os.path.join(cfg_dir, track_id + ".ini"), bases)
        add(os.path.join(cfg_dir, "loaded", track_id + ".ini"), bases)
    return "\n".join(texts)


def config_facts(text):
    sections = set()
    for s in re.findall(r"^\s*\[([^\]]+)\]", text, re.M):
        sections.add(re.sub(r"_(\d+|\.\.\.)$", "", s.strip().upper()))
    patterns = []
    for v in re.findall(r"^\s*[A-Z_]*MATERIALS[A-Z_]*\s*=\s*(.+)$", text, re.M | re.I):
        v = v.split(";")[0]
        for p in v.split(","):
            p = p.strip()
            # A bare "?" or "*" is a catch-all (e.g. a shadow fix for every
            # material); it doesn't mean the author configured each material.
            if p and "{" not in p and ":" not in p and p.strip("?* "):
                patterns.append(p.lower())
    for v in re.findall(r"material:\s*([^,;\n\]]+)", text, re.I):
        patterns.append(v.strip().lower())
    return sections, patterns


def covered(name, patterns):
    n = name.lower()
    for p in patterns:
        if p == n:
            return True
        if ("?" in p or "*" in p) and fnmatch.fnmatchcase(n, p.replace("?", "*")):
            return True
    return False


# ---------------------------------------------------------------- render

def esc(names):
    return ", ".join(n for n in names if n and "," not in n and n.strip() == n
                     and "[" not in n and ";" not in n)


def build_block(track_id, mats, sections, patterns, existing_text=""):
    g = defaultdict(list)
    for n, m in mats.items():
        k = classify(m)
        if k:
            g[k].append(n)
    for k in g:
        g[k].sort(key=str.lower)
    fresh = not sections and not patterns
    out, did = [], []

    def miss(sec):
        return sec not in sections

    if fresh:
        out += ["[ABOUT]", "AUTHOR = ac-track-upgrade (auto-generated baseline)", "VERSION = 1.0", ""]
    if miss("WIND"):
        out += ["[WIND]", "DYNAMIC_FLAGS = AUTO", ""]
    if fresh:
        out += ["[BASIC]", "USE_WINTER_DIRT_COLOR = 1", "",
                "[BOUNCED_LIGHT]", "SUPPORTED = 1", ""]
        did.append("baseline")

    if miss("GRASS_FX") and g["grass"]:
        out += ["[GRASS_FX]", "GRASS_MATERIALS = " + esc(g["grass"])]
        occl = g["road"] + g["curb"] + g["lines"]
        if occl:
            out.append("OCCLUDING_MATERIALS = " + esc(occl))
        if g["gravel"]:
            out.append("OCCLUDING_MATERIALS_ALPHA = " + esc(g["gravel"]))
        out.append("")
        did.append("grassfx(%d)" % len(g["grass"]))

    if miss("RAIN_FX") and (g["road"] or g["grass"]):
        out.append("[RAIN_FX]")
        if g["road"]:
            out.append("PUDDLES_MATERIALS = " + esc(g["road"]))
        if g["road"] + g["gravel"]:
            out.append("SOAKING_MATERIALS = " + esc(g["road"] + g["gravel"]))
        if g["lines"]:
            out.append("LINES_MATERIALS = " + esc(g["lines"]))
        if g["metal"] + g["glass"] + g["curb"]:
            out.append("SMOOTH_MATERIALS = " + esc(g["metal"] + g["glass"] + g["curb"]))
        if g["grass"] + g["gravel"] + g["tree"]:
            out.append("ROUGH_MATERIALS = " + esc(g["grass"] + g["gravel"] + g["tree"]))
        out.append("")
        did.append("rainfx")

    trees = [n for n in g["tree"] if is_alpha(mats[n]) and not covered(n, patterns)]
    if trees:
        out += ["[SHADER_REPLACEMENT_...]", "DESCRIPTION = trees: proper foliage shading, solid alpha",
                "MATERIALS = " + esc(trees), "SHADER = ksTree", "BLEND_MODE = ALPHA_TEST",
                "IS_TRANSPARENT = 0", "CAST_SHADOWS = 1", ""]
        for key, limit, target in (("ksAmbient", 0.4, 0.3), ("ksDiffuse", 0.35, 0.25),
                                   ("ksSpecular", 0.05, 0)):
            hot = [n for n in trees if mats[n]["props"].get(key, 0) > limit]
            if hot:
                out += ["[MATERIAL_ADJUSTMENT_...]",
                        "DESCRIPTION = trees: %s was too high (glowing/plastic look)" % key,
                        "MATERIALS = " + esc(hot), "KEY_0 = " + key, "VALUE_0 = %s" % target, ""]
        did.append("trees(%d)" % len(trees))

    fences = [n for n in g["fence"] if is_alpha(mats[n]) and not covered(n, patterns)]
    if fences:
        out += ["[SHADER_REPLACEMENT_...]", "DESCRIPTION = fences: alpha test, proper shadows",
                "MATERIALS = " + esc(fences), "BLEND_MODE = ALPHA_TEST", "IS_TRANSPARENT = 0",
                "CAST_SHADOWS = 1", "DOUBLE_FACE_SHADOW_BIASED = 1", ""]
        did.append("fences(%d)" % len(fences))

    glass = [n for n in g["glass"] if is_alpha(mats[n]) and not covered(n, patterns)]
    if glass:
        out += ["[SHADER_REPLACEMENT_...]", "DESCRIPTION = glass: no solid shadows",
                "MATERIALS = " + esc(glass), "CAST_SHADOWS = 0", ""]
        did.append("glass(%d)" % len(glass))

    def free(kind, opaque=None, min_radius=0):
        res = []
        for n in g[kind]:
            m = mats[n]
            if covered(n, patterns):
                continue
            if opaque is True and is_alpha(m):
                continue
            if m.get("radius", 0) < min_radius:
                continue
            res.append(n)
        return res

    def cap(names, key, limit, target, why):
        hot = [n for n in names if mats[n]["props"].get(key, 0) > limit]
        if hot:
            out.extend(["[MATERIAL_ADJUSTMENT_...]", "DESCRIPTION = " + why,
                        "MATERIALS = " + esc(hot), "KEY_0 = " + key, "VALUE_0 = %s" % target, ""])
        return len(hot)

    templates = []   # sections using templates from common/materials_track.ini
    night = []       # adjustments using NIGHT_SMOOTH from common/conditions.ini
    SEA_WORDS = ("sea", "ocean", "mare", "harbour", "harbor")
    POOL_WORDS = ("pool", "pools")

    # Settings below follow what track authors use in hand-tuned, in-game-tested
    # CSP configs (surveyed across ~400 configs).

    # Crowds: authors keep ambient around 0.3 and diffuse 0.15-0.3.
    crowd = free("crowd")
    if crowd:
        n = cap(crowd, "ksAmbient", 0.45, 0.3, "crowd: natural shading instead of glowing cut-outs")
        n += cap(crowd, "ksDiffuse", 0.35, 0.2, "crowd: natural shading instead of glowing cut-outs")
        if n:
            did.append("crowd(%d)" % len(crowd))

    # Stands and buildings: no flat ambient glow, no plastic shine, solid shadows.
    for kind, label in (("stand", "stands"), ("building", "buildings")):
        names = free(kind, opaque=True)
        if not names:
            continue
        cap(names, "ksAmbient", 0.5, 0.4, "%s: less flat ambient glow, more depth" % label)
        cap(names, "ksSpecular", 0.3, 0.12, "%s: no plastic shine" % label)
        out += ["[SHADER_REPLACEMENT_...]", "DESCRIPTION = %s: solid shadows" % label,
                "MATERIALS = " + esc(names), "CAST_SHADOWS = 1", "DOUBLE_FACE_SHADOW_BIASED = 1", ""]
        did.append("%s(%d)" % (label, len(names)))

    # (Window interiors are not generated: authors tune room size, window grid and
    # offsets to each texture, and untuned rooms don't line up with the windows.)

    # Billboards: matte print, softly floodlit at night.
    boards = free("billboard", opaque=True)
    if boards:
        cap(boards, "ksAmbient", 0.5, 0.4, "billboards: less flat ambient glow")
        cap(boards, "ksSpecular", 0.35, 0.15, "billboards: matte print, not plastic")
        lit = [n for n in boards if not mats[n]["props"].get("ksEmissive", 0)]
        if lit:
            night += ["[MATERIAL_ADJUSTMENT_...]", "DESCRIPTION = billboards: softly floodlit at night",
                      "MATERIALS = " + esc(lit), "KEY_0 = ksEmissive", "VALUE_0 = 1, 0.95, 0.88, 0.2",
                      "VALUE_0_OFF = 0", "CONDITION = NIGHT_SMOOTH", ""]
        did.append("billboards(%d)" % len(boards))

    # Video screens: LED pixel matrix, mapped by texture coordinates like every author does.
    scripted = any(x.startswith(("SCRIPTABLE_DISPLAY", "DISPLAY", "MATERIAL_DIGITALSCREEN"))
                   for x in sections) or "Material_DigitalScreen" in existing_text
    screens = [] if scripted else free("screen", opaque=True)
    if screens:
        templates += ["[Material_DigitalScreen]", "Materials = " + esc(screens),
                      "MatrixType = IPS", "UseTextureCoordinates = 1", "ScreenScale = 512",
                      "Emissive = 4", ""]
        did.append("screens(%d)" % len(screens))

    # Water: animated CSP water shader, large surfaces only.
    water = free("water", min_radius=15)
    if water:
        groups = (("SEA", [n for n in water if any(x in SEA_WORDS for x in tokens(n))]),
                  ("POOL", [n for n in water if any(x in POOL_WORDS for x in tokens(n))]),
                  ("LAKE", [n for n in water
                            if not any(x in SEA_WORDS + POOL_WORDS for x in tokens(n))]))
        for typ, names in groups:
            for transparent in (False, True):
                part = [n for n in names if is_alpha(mats[n]) == transparent]
                if part:
                    templates += ["[Material_Water]", "Materials = " + esc(part), "Type = " + typ,
                                  "UseRecommendedTextures = 1", "UseRecommendedDetailTexture = 1",
                                  "UseAlphaFromDiffuse = %d" % transparent, ""]
        did.append("water(%d)" % len(water))

    # Hay bales: 3D fur, author settings.
    bales = free("bale", opaque=True)
    if bales:
        templates += ["[Material_Bale]", "Materials = " + esc(bales), "FurScale = 2",
                      "FurAmbient = 0.2", "FurOcclusion = 0.2", "FurWorldUVScale = 0.2", ""]
        did.append("bales(%d)" % len(bales))

    # Distant horizon meshes: only ones clearly named so, with the authors' neutral settings.
    horizon = [n for n in free("horizon", min_radius=100)
               if any(x.startswith(("horizon", "horizont", "backdrop", "panoram")) for x in tokens(n))]
    if horizon:
        templates += ["[Material_Horizon]", "Materials = " + esc(horizon), "LocalContrast = 1",
                      "AlignNormals = 1", ""]
        did.append("horizon(%d)" % len(horizon))

    # Sand, gravel, dirt, rocks, walls, tyres: no shine; 3D relief only where the
    # normal map's alpha really is a height map (checked pixel by pixel).
    for kind, label in (("gravel", "sand/gravel/dirt"), ("rock", "rocks"), ("wall", "walls"),
                        ("tyre", "tyre walls")):
        names = free(kind, opaque=True)
        if not names:
            continue
        if kind == "wall":
            cap(names, "ksSpecular", 0.25, 0.1, "%s: no plastic shine" % label)
        else:
            cap(names, "ksSpecular", 0.1, 0.03, "%s: no wet-plastic shine when dry" % label)
        cap(names, "ksAmbient", 0.5, 0.4, "%s: less flat ambient glow" % label)
        deep = []
        if kind != "tyre":
            for n in names:
                st = height_alpha_stats(mats[n])
                if st and st["ok"]:
                    deep.append(n)
        if deep:
            templates += ["[Material_DisplacementMap]", "Materials = " + esc(deep),
                          "DisplacementScale = %s" % (0.3 if kind in ("rock", "gravel") else 0.2),
                          "DisplacementDistanceNear = 10", "DisplacementDistanceFar = 30",
                          "UseParallaxShadows = 1", ""]
        did.append("%s(%d%s)" % (kind, len(names), ", 3D" if deep else ""))

    if templates:
        if "materials_track.ini" not in existing_text:
            out += ["[INCLUDE: common/materials_track.ini]", ""]
        out += templates
    if night:
        if "conditions.ini" not in existing_text:
            out += ["[INCLUDE: common/conditions.ini]", ""]
        out += night

    if fresh:
        out += ["[SHADER_REPLACEMENT_...]", "DESCRIPTION = less shadow acne on thin geometry",
                "MATERIALS = ?", "DOUBLE_FACE_SHADOW_BIASED = 1", ""]

    # Drop sections with an empty MATERIALS list (all names unrepresentable).
    text = "\n".join(out)
    text = re.sub(r"\[[^\]]+\]\n(?:[^\n\[]*\n)*?[A-Za-z_]*(?:MATERIALS|Materials) = \n(?:[^\n\[]+\n)*\n?", "", text)
    if did:
        text = "; upgrades: " + " ".join(did) + "\n" + text
    return text, did, g


# ---------------------------------------------------------------- apply

def strip_block_bytes(raw):
    return re.sub(rb"\r?\n?" + re.escape(BEGIN.encode()) + rb".*?" + re.escape(END.encode())
                  + rb"[^\n]*\n?", b"\n", raw, flags=re.S)


def _newline(data):
    return b"\r\n" if b"\r\n" in data or not data else b"\n"


def write_block(local_ini, block):
    """Put our block at the end of the track's ext_config.ini.

    The file as it is now is always the base: whatever is outside our block
    (the author's config, a newer one from a mod update, your own edits) is
    kept byte for byte. A backup is (re)taken whenever the file holds no
    block of ours, so it always matches the latest original."""
    os.makedirs(os.path.dirname(local_ini), exist_ok=True)
    backup, mark = local_ini + BACKUP_SUFFIX, local_ini + CREATED_MARK
    if os.path.isfile(local_ini):
        with open(local_ini, "rb") as f:
            raw = f.read()
        base = strip_block_bytes(raw).rstrip()
        if BEGIN.encode() not in raw:
            # A file without our block is an original (first upgrade, or a mod
            # update replaced it): it is not ours, so back it up and unmark it.
            with open(backup, "wb") as f:
                f.write(raw)
            if os.path.exists(mark):
                os.remove(mark)
        elif os.path.exists(mark) and base.strip():
            # Someone added their own config to a file we created: it is now theirs.
            with open(backup, "wb") as f:
                f.write(base + _newline(base))
            os.remove(mark)
    else:
        base = b""
        open(mark, "w").close()
    nl = _newline(base)
    text = BEGIN + "\n" + block.rstrip() + "\n" + END + "\n"
    with open(local_ini, "wb") as f:
        f.write((base + nl + nl if base else b"") + text.replace("\n", nl.decode()).encode("utf-8"))


def revert(local_ini):
    """Remove our block. Everything else in the file is kept, including changes
    made after the upgrade; the backup is only used when it still matches, so
    the original comes back byte for byte."""
    backup, mark = local_ini + BACKUP_SUFFIX, local_ini + CREATED_MARK
    if not os.path.isfile(local_ini):
        if os.path.exists(mark):
            os.remove(mark)
        return None
    with open(local_ini, "rb") as f:
        raw = f.read()
    if BEGIN.encode() not in raw:
        if os.path.exists(mark):
            os.remove(mark)  # replaced by someone else's file since: not ours
        return None
    base = strip_block_bytes(raw).rstrip()
    if os.path.exists(mark) and not base.strip():
        os.remove(local_ini)
        os.remove(mark)
        d = os.path.dirname(local_ini)
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
        return "removed"
    if os.path.exists(mark):
        os.remove(mark)
    if os.path.exists(backup):
        with open(backup, "rb") as f:
            original = f.read()
        if original.rstrip() == base:
            os.replace(backup, local_ini)
            return "restored"
    with open(local_ini, "wb") as f:
        f.write(base + _newline(base))
    return "stripped"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    ac_root = args[0]
    tracks_dir = os.path.join(ac_root, "content", "tracks")
    names = args[1:] or sorted(os.listdir(tracks_dir), key=str.lower)
    summary = defaultdict(int)
    for tid in names:
        tdir = os.path.join(tracks_dir, tid)
        local_ini = os.path.join(tdir, "extension", "ext_config.ini")
        if not os.path.isdir(tdir) or tid.lower() == "extension":
            continue
        if "--revert" in flags:
            r = revert(local_ini)
            if r:
                print("%-45s %s" % (tid, r))
                summary[r] += 1
            continue
        mats, errors = track_materials(tdir, tid)
        if not mats:
            print("%-45s no readable kn5 %s" % (tid, "; ".join(errors)))
            summary["unreadable"] += 1
            continue
        existing = existing_config(ac_root, tid, local_ini)
        sections, patterns = config_facts(existing)
        block, did, g = build_block(tid, mats, sections, patterns, existing)
        if "--report" in flags:
            for k in sorted(g):
                print("    %-6s %s" % (k, ", ".join(g[k])[:300]))
        if not did:
            print("%-45s nothing missing" % tid)
            summary["complete"] += 1
            continue
        print("%-45s %s%s" % (tid, " ".join(did), "  [!] " + "; ".join(errors) if errors else ""))
        summary["upgraded"] += 1
        if "--dry-run" not in flags:
            write_block(local_ini, block)
    print("\n" + ", ".join("%s: %d" % kv for kv in sorted(summary.items())))


# ---------------------------------------------------------------- API for the app

def list_tracks(ac_root):
    tracks_dir = os.path.join(ac_root, "content", "tracks")
    if not os.path.isdir(tracks_dir):
        return []
    return sorted((t for t in os.listdir(tracks_dir)
                   if os.path.isdir(os.path.join(tracks_dir, t)) and t.lower() != "extension"),
                  key=str.lower)


def local_ini_path(ac_root, tid):
    return os.path.join(ac_root, "content", "tracks", tid, "extension", "ext_config.ini")


def track_state(ac_root, tid):
    """'new' (config created by us), 'upgraded' (block appended) or ''."""
    li = local_ini_path(ac_root, tid)
    if os.path.exists(li + CREATED_MARK):
        return "new"
    if os.path.isfile(li) and BEGIN in read_text(li):
        return "upgraded"
    return ""


def applied_summary(ac_root, tid):
    """The '; upgrades:' list from the block this tool wrote, or []."""
    li = local_ini_path(ac_root, tid)
    if not os.path.isfile(li):
        return []
    t = read_text(li)
    i = t.find(BEGIN)
    if i < 0:
        return []
    m = re.search(r"^; upgrades: (.+)$", t[i:i + 2000], re.M)
    return re.findall(r"\S+\([^)]*\)|\S+", m.group(1)) if m else []


def has_any_config(ac_root, tid):
    cfg = os.path.join(ac_root, "extension", "config", "tracks")
    li = local_ini_path(ac_root, tid)
    own = os.path.isfile(li) and not os.path.exists(li + CREATED_MARK)
    return own or os.path.isfile(os.path.join(cfg, tid + ".ini")) or \
        os.path.isfile(os.path.join(cfg, "loaded", tid + ".ini"))


def analyze(ac_root, tid):
    """Return dict(ok, did, block, errors) without writing anything."""
    tdir = os.path.join(ac_root, "content", "tracks", tid)
    mats, errors = track_materials(tdir, tid)
    if not mats:
        return {"ok": False, "did": [], "block": "", "errors": errors or ["no readable .kn5"]}
    existing = existing_config(ac_root, tid, local_ini_path(ac_root, tid))
    sections, patterns = config_facts(existing)
    block, did, _ = build_block(tid, mats, sections, patterns, existing)
    return {"ok": True, "did": did, "block": block, "errors": errors}


# Bump when classification or generated settings change, so every track is
# processed again on the next "Upgrade all".
RULES_VERSION = "2.5"


def fingerprint(ac_root, tid):
    """Changes when the track's models, the configs that apply to it, or this
    tool's rules change. Cheap: file sizes/dates and small config files only."""
    import hashlib
    h = hashlib.sha1(RULES_VERSION.encode())
    tdir = os.path.join(ac_root, "content", "tracks", tid)
    for p in kn5_files(tdir, tid):
        st = os.stat(p)
        h.update(("%s|%d|%d\n" % (os.path.basename(p).lower(), st.st_size, st.st_mtime_ns)).encode())
    h.update(existing_config(ac_root, tid, local_ini_path(ac_root, tid)).encode("utf-8", "replace"))
    return h.hexdigest()


def _fp_path(ac_root):
    return os.path.join(ac_root, STATE_DIR, "fingerprints.json")


def load_fingerprints(ac_root):
    import json
    try:
        with open(_fp_path(ac_root), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_fingerprints(ac_root, data):
    import json
    os.makedirs(os.path.dirname(_fp_path(ac_root)), exist_ok=True)
    tmp = _fp_path(ac_root) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, _fp_path(ac_root))


def apply(ac_root, tid, cache=None, force=False):
    """Upgrade one track. With a fingerprint cache and force=False, a track
    that hasn't changed since it was last processed is skipped."""
    if cache is not None and not force:
        try:
            if cache.get(tid) == fingerprint(ac_root, tid):
                return {"ok": True, "did": [], "block": "", "errors": [], "skipped": True}
        except OSError:
            pass
    r = analyze(ac_root, tid)
    if r["ok"] and r["did"]:
        write_block(local_ini_path(ac_root, tid), r["block"])
    if cache is not None:
        try:
            cache[tid] = fingerprint(ac_root, tid)
        except OSError:
            cache.pop(tid, None)
    return r


def revert_track(ac_root, tid, cache=None):
    """Undo our block and any community config this app downloaded for the track."""
    if cache is not None:
        cache.pop(tid, None)
    res = revert(local_ini_path(ac_root, tid))
    removed = remove_community(ac_root, tid)
    if removed and not res:
        return "community"
    return res


STATE_DIR = ".ac-track-upgrader"


def _community_journal(ac_root):
    return os.path.join(ac_root, STATE_DIR, "community.json")


def _load_community(ac_root):
    import json
    try:
        with open(_community_journal(ac_root), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_community(ac_root, data):
    import json
    os.makedirs(os.path.dirname(_community_journal(ac_root)), exist_ok=True)
    with open(_community_journal(ac_root), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def record_community(ac_root, tid, files):
    data = _load_community(ac_root)
    data[tid] = sorted(set(data.get(tid, []) + list(files)))
    _save_community(ac_root, data)


def remove_community(ac_root, tid):
    """Delete community config files this app installed for tid. Returns count."""
    data = _load_community(ac_root)
    files = data.pop(tid, [])
    n = 0
    for p in files:
        full = os.path.join(ac_root, "extension", "config", "tracks", p)
        if os.path.isfile(full):
            os.remove(full)
            n += 1
    if files:
        _save_community(ac_root, data)
    return n


COMMUNITY_REPO = "ac-custom-shaders-patch/acc-extension-config"


def community_index():
    """Paths under config/tracks/ in CSP's community config repository."""
    import json
    import urllib.request
    url = "https://api.github.com/repos/%s/git/trees/master?recursive=1" % COMMUNITY_REPO
    req = urllib.request.Request(url, headers={"User-Agent": "ac-track-upgrader"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        tree = json.load(resp)["tree"]
    return [e["path"][len("config/tracks/"):] for e in tree
            if e["type"] == "blob" and e["path"].startswith("config/tracks/")
            and "/" not in e["path"][len("config/tracks/"):]]


def install_community(ac_root, tid, index):
    """Download the community config (and its companion files) for a track
    that has no config. Returns the list of files written."""
    import urllib.request
    want = [p for p in index if p.lower() == tid.lower() + ".ini"
            or (p.lower().startswith(tid.lower() + "__"))]
    if not any(p.lower().endswith(".ini") for p in want):
        return []
    dst_dir = os.path.join(ac_root, "extension", "config", "tracks")
    written = []
    for p in want:
        dst = os.path.join(dst_dir, p)
        if os.path.exists(dst):
            continue
        url = "https://raw.githubusercontent.com/%s/master/config/tracks/%s" % (
            COMMUNITY_REPO, urllib.request.quote(p))
        req = urllib.request.Request(url, headers={"User-Agent": "ac-track-upgrader"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        with open(dst, "wb") as f:
            f.write(data)
        written.append(p)
        record_community(ac_root, tid, [p])
    return written


if __name__ == "__main__":
    main()
