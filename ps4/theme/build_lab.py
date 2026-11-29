#!/usr/bin/env python3
"""Round2 PS4 theme LAB (owner 30 Nov 1:10am: "could we do something with the waves … so the design elevates").

One test package for Kaeden that answers two things on screen:
  1. Can the scene engine MOVE a layer smoothly (actor position + trans_time) and FADE one smoothly (colour + trans_time)?
     The reference theme (Dynamic-Theme-Template) only uses trans_time="0.00" on colour, so this is the first real try.
  2. Does a still, sharp 1080p base + small layers look better than a baked video loop?

Layers, back to front (one shared plane per size, like the frames today):
  base   1920x1080 DXT1   Sunset Drive still (native 1080p frame) + the soft launcher shade (glow + scanlines)
  glow   960x540   DXT5   room-colour glow along the bottom – should BREATHE (alpha 1 -> 0.35 -> 1)
  waveA  1104x540  DXT5   our own room-colour waves on a 15% wider plane – should SWAY right
  waveB  1104x540  DXT5   a second, thinner set – should SWAY left (opposite, so it never looks like one picture sliding)
  frame  1920x1080 DXT5   the sharp Round2 frame (logo, room card, key line, address) – never moves

What the owner should see if it works: waves gliding gently back and forth over ~6 s and the glow breathing. If they jump every
6 s instead, trans_time doesn't move positions (then: frames for motion, still base for sharpness). If the background is blank /
"data corrupted", position isn't allowed in a case – the still twin and the current themes are unaffected.
"""
import argparse, hashlib, json, math, os, shutil, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from utc import dxt1, mdx, raf   # MIT, Imxnxl/PS4-Ultimate-Theme-Creator
from build_theme import ICONS, run

SW, SH, SWIDE, SBAND = 1408, 224, 1.3, 224   # stack strips: texture size, plane width x screen, plane height px
WIDE = 1.15          # wave plane is 15% wider than the screen so a sway never shows its edge
SWAY = 5.0           # sideways move in scene units (screen half-width ~98.7 at the plane) ≈ 5% ≈ 48 px
T = 6.0              # one sway / breath, seconds


def hexrgb(h):
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def waves(w, h, colour, lines, amp, y0, thick, seed, sheet=0.0):
    """Seamless-ish room-colour glow waves: soft glow + thin white core, transparent elsewhere. Kept in the bottom band
    (guide: the middle y 300-720 of 1080 holds the game tiles)."""
    rng = np.random.default_rng(seed)
    xs = np.arange(w, dtype=np.float32)[None, :]; ys = np.arange(h, dtype=np.float32)[:, None]
    glow = np.zeros((h, w), np.float32); core = np.zeros((h, w), np.float32)
    for i in range(lines):
        f1, f2 = rng.uniform(1.2, 2.2), rng.uniform(2.5, 4.0); p1, p2 = rng.uniform(0, 6.28, 2)
        yc = y0 + i * thick * 2.2 + amp * (0.65 * np.sin(xs / w * 6.283 * f1 + p1) + 0.35 * np.sin(xs / w * 6.283 * f2 + p2))
        d = np.abs(ys - yc)
        glow = np.maximum(glow, np.exp(-(d / (thick * 2.4)) ** 2) * (0.75 - 0.12 * i))
        core = np.maximum(core, np.exp(-(d / max(0.9, thick * 0.22)) ** 2) * (0.9 - 0.15 * i))
        if sheet:   # soft translucent ribbon body hanging under the line (the PS4 waves' "sheet" look)
            below = np.clip((ys - yc) / (thick * 10), 0, 1)
            glow = np.maximum(glow, sheet * np.exp(-((ys - yc - thick * 5) / (thick * 6)) ** 2) * (1 - 0.6 * below))
    fade = np.clip(np.minimum(xs, w - 1 - xs) / (w * 0.06), 0, 1)        # soft ends
    glow *= fade; core *= fade
    c = hexrgb(colour)
    rgb = c[None, None, :] * glow[..., None] + 255 * core[..., None]
    a = np.clip(np.maximum(glow * 0.85, core), 0, 1)
    rgb = np.where(a[..., None] > 0.001, rgb / np.maximum(a[..., None], 1e-3), 0)
    return np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8)


def bottom_glow(w, h, colour):
    xs = np.linspace(-1, 1, w)[None, :]; ys = np.linspace(0, 1, h)[:, None]
    g = np.exp(-((ys - 1.0) / 0.32) ** 2) * np.exp(-(xs / 0.9) ** 2) * 0.32
    c = hexrgb(colour)
    return np.dstack([np.broadcast_to(c, (h, w, 3)), np.clip(g, 0, 1) * 255]).astype(np.uint8)


CYCLE, STEP = 120.0, 3.0                       # whole stack loops seamlessly every 2 minutes, one case every 3 s
PXW = 0.0985                                   # scene units per screen pixel at the plane (98.7 units = half of 1920 px... ≈ 0.1)
BAND_Y = [760, 778, 792, 806, 768, 820]         # each line's resting height on screen (px from top) – below the tile band
# per line: (sway units, n sway, drift units, n drift, n fade, n tilt) – n = cycles per 2 minutes, all different so the lines
# never move together
PATHS = [(8, 2, 1.6, 5, 3, 4), (6, 3, 1.2, 7, 4, 3), (9, 2, 1.0, 4, 5, 5), (5, 5, 1.8, 3, 6, 2), (7, 4, 1.4, 6, 7, 6), (6, 6, 1.1, 8, 2, 7)]


def stack_path(o, i, t):
    sw, nx, dr, ny, na, nr = PATHS[i % 6]; ph = i * 1.3
    x = sw * math.sin(2 * math.pi * nx * t / CYCLE + ph) * (1 if i % 2 else -1)
    y = dr * math.sin(2 * math.pi * ny * t / CYCLE + ph * 0.7)
    a = 0.62 + 0.38 * math.sin(2 * math.pi * na * t / CYCLE + ph * 1.9)
    r = o.rot * math.sin(2 * math.pi * nr * t / CYCLE + ph * 0.4)
    return x, y, a, r


def stack_scene(o, rd, hw, hh, Z, strips):
    """Lab 0002: one actor per wave line on its own thin wide strip; 40 cases × 3 s, every line gets its own target each case
    (trans_time = the case length, so motion never stops)."""
    open(os.path.join(rd, "strip.mdx"), "wb").write(mdx.quad_model(node_name="strip", half_w=hw * SWIDE, half_h=hh * SBAND / 1080))
    def ly(i, y): return f"{(540 - BAND_Y[i % 6]) * PXW + y:.3f}"
    L = ['<?xml version="1.0" encoding="UTF-8"?>', '<raf angle_unit="degree">', '',
         '\t<system camera_switch_mode="vertical" layer_switch_distance="0"/>', '',
         f'\t<camera id="camera1" type="perspective" yfov="{raf.CAMERA_YFOV:g}" znear="{raf.CAMERA_ZNEAR:g}" zfar="{raf.CAMERA_ZFAR:g}"'
         ' position="0 0 0" direction="0 0 -1" up="0 1 0"/>', '\t<light id="light1" type="ambient" color="1 1 1"/>', '',
         '\t<model id="plane" file="plane.fbx"/>', '\t<model id="strip" file="strip.fbx"/>', '']
    mats = ["base", "glow"] + [f"w{i}" for i in range(len(strips))] + ["frame"]
    for m in mats:
        L += [f'\t<material id="{m}" effect="pure_texture">', f'\t\t<texture file="{m}.dds"/>', '\t</material>']
    L += ['', f'\t<actor id="base" model="plane" material="base" color="1 1 1 1" position="0 0 {Z}" zsort="back_to_front"/>',
          f'\t<actor id="glow" model="plane" material="glow" color="1 1 1 1" position="0 0 {Z + 0.01:g}" zsort="back_to_front"/>']
    for i in range(len(strips)):
        x, y, a, r = stack_path(o, i, 0.0); z = Z + 0.02 + i * 0.004
        rot = f' rotation="0 0 {r:.2f}"' if o.rot else ""
        L.append(f'\t<actor id="w{i}" model="strip" material="w{i}" color="1 1 1 {a:.2f}" position="{x:.3f} {ly(i, y)} {z:g}"{rot} zsort="back_to_front"/>')
    L += [f'\t<actor id="frame" model="plane" material="frame" color="1 1 1 1" position="0 0 {Z + 0.05:g}" zsort="back_to_front"/>', '', '\t<sequence>']
    k = int(CYCLE / STEP)
    for c in range(k):
        t = (c + 1) * STEP
        L.append(f'\t\t<case wait="{STEP:g}">')
        for i in range(len(strips)):
            x, y, a, r = stack_path(o, i, t); z = Z + 0.02 + i * 0.004
            rot = f' rotation="0 0 {r:.2f}"' if o.rot else ""
            L.append(f'\t\t\t<actor id="w{i}" position="{x:.3f} {ly(i, y)} {z:g}" color="1 1 1 {a:.2f}"{rot} trans_time="{STEP:g}"/>')
        ga = 0.55 + 0.45 * math.cos(2 * math.pi * 10 * t / CYCLE)
        L.append(f'\t\t\t<actor id="glow" color="1 1 1 {ga:.2f}" trans_time="{STEP:g}"/>')
        L.append('\t\t</case>')
    L += ['\t</sequence>', '', '</raf>', '']
    return L


def dds5(img, path):
    p = path + ".png"; Image.fromarray(img).save(p)
    run(["convert", p, "-define", "dds:compression=dxt5", "-define", "dds:mipmaps=0", path]); os.unlink(p)
    return os.path.getsize(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="kaeden"); ap.add_argument("--video", required=True); ap.add_argument("--at", type=float, default=3.0)
    ap.add_argument("--soft", required=True, help="soft shade layer 1920x1080 RGBA (glow + scanlines)")
    ap.add_argument("--sharp", required=True, help="sharp frame layer 1920x1080 RGBA (logo, card, key line)")
    ap.add_argument("--design", required=True); ap.add_argument("--pkgtool", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="LABKAEDEN0001"); ap.add_argument("--version", default="1.0")
    ap.add_argument("--thumb")
    ap.add_argument("--stack", type=int, default=0, help="lab 0002 (owner 1:37am 'normal waves are multiple waves stacked'): N separate wave lines, each its own layer/strip with its own sway, drift, fade")
    ap.add_argument("--rot", type=float, default=0.0, help="also tilt each line up to this many degrees (actor rotation – untested attribute)")
    o = ap.parse_args()
    rooms = json.load(open(os.path.join(o.design, "rooms.json"))); rooms = rooms.get("rooms", rooms)
    colour = rooms[o.room]["colour"]
    tj = json.load(open(os.path.join(o.design, "ps4-theme", "theme.json")))
    cid = "UP0000-RTWO00002_00-" + o.label.upper()[:16].ljust(16, "0")
    tag = o.label.lower()
    work = os.path.join(o.out, "work-" + tag); shutil.rmtree(work, ignore_errors=True)
    c = os.path.join(work, "content"); rd = os.path.join(c, "scene", "background.raf"); os.makedirs(rd)

    # --- base: one native 1080p frame + the soft shade ---
    fr = os.path.join(work, "frame.png")
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(o.at), "-i", o.video, "-frames:v", "1",
         "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080", fr])
    base = Image.alpha_composite(Image.open(fr).convert("RGBA"), Image.open(o.soft).convert("RGBA").resize((1920, 1080)))
    base_np = np.asarray(base.convert("RGB")); total = 0
    b = dxt1.encode_dds(np.dstack([base_np, np.full(base_np.shape[:2], 255, np.uint8)])); open(os.path.join(rd, "base.dds"), "wb").write(b); total += len(b)
    # --- layers ---
    total += dds5(bottom_glow(960, 540, colour), os.path.join(rd, "glow.dds"))
    wa = waves(1104, 540, colour, 3, 13, 372, 4.2, 7); wb = waves(1104, 540, colour, 2, 9, 392, 2.8, 11)
    strips = []
    if o.stack:
        for i in range(o.stack):   # one line per strip: 1408x160 texture on a 1.3x wide, 160 px tall plane
            st = waves(SW, SH, colour, 1, [34, 26, 40, 22, 30, 24][i % 6], SH // 2 - 20, [5.0, 3.4, 6.5, 2.6, 4.2, 3.0][i % 6], 31 + i * 7, sheet=[0.22, 0, 0.3, 0, 0.18, 0][i % 6])
            if i % 3 == 2:   # every third line whiter/thinner so the stack reads as several ribbons
                st[..., :3] = np.clip(st[..., :3].astype(np.float32) * 0.6 + 100, 0, 255).astype(np.uint8)
            total += dds5(st, os.path.join(rd, f"w{i}.dds")); strips.append(st)
    else:
        total += dds5(wa, os.path.join(rd, "wavea.dds")); total += dds5(wb, os.path.join(rd, "waveb.dds"))
    sh = np.asarray(Image.open(o.sharp).convert("RGBA").resize((1920, 1080), Image.LANCZOS))
    total += dds5(sh, os.path.join(rd, "frame.dds"))
    if total > 6 * 1024 * 1024:
        raise SystemExit(f"scene over 6 MiB: {total}")

    # --- models: screen plane + 15% wider plane (same depth) ---
    hw, hh = raf.plane_half_size()
    open(os.path.join(rd, "plane.mdx"), "wb").write(mdx.quad_model(node_name="plane", half_w=hw, half_h=hh))
    open(os.path.join(rd, "wide.mdx"), "wb").write(mdx.quad_model(node_name="wide", half_w=hw * WIDE, half_h=hh))
    Z = raf.ACTOR_Z
    L = ['<?xml version="1.0" encoding="UTF-8"?>', '<raf angle_unit="degree">', '',
         '\t<system camera_switch_mode="vertical" layer_switch_distance="0"/>', '',
         f'\t<camera id="camera1" type="perspective" yfov="{raf.CAMERA_YFOV:g}" znear="{raf.CAMERA_ZNEAR:g}" zfar="{raf.CAMERA_ZFAR:g}"'
         ' position="0 0 0" direction="0 0 -1" up="0 1 0"/>', '\t<light id="light1" type="ambient" color="1 1 1"/>', '',
         '\t<model id="plane" file="plane.fbx"/>', '\t<model id="wide" file="wide.fbx"/>', '']
    for m in ("base", "glow", "wavea", "waveb", "frame"):
        L += [f'\t<material id="{m}" effect="pure_texture">', f'\t\t<texture file="{m}.dds"/>', '\t</material>']
    L += ['',
          f'\t<actor id="base" model="plane" material="base" color="1 1 1 1" position="0 0 {Z}" zsort="back_to_front"/>',
          f'\t<actor id="glow" model="plane" material="glow" color="1 1 1 1" position="0 0 {Z + 0.01:g}" zsort="back_to_front"/>',
          f'\t<actor id="wavea" model="wide" material="wavea" color="1 1 1 1" position="0 0 {Z + 0.02:g}" zsort="back_to_front"/>',
          f'\t<actor id="waveb" model="wide" material="waveb" color="1 1 1 0.85" position="0 0 {Z + 0.03:g}" zsort="back_to_front"/>',
          f'\t<actor id="frame" model="plane" material="frame" color="1 1 1 1" position="0 0 {Z + 0.05:g}" zsort="back_to_front"/>', '',
          '\t<sequence>',
          f'\t\t<case wait="{T:g}">',
          f'\t\t\t<actor id="wavea" position="{SWAY:g} 0 {Z + 0.02:g}" trans_time="{T:g}"/>',
          f'\t\t\t<actor id="waveb" position="{-SWAY:g} 0 {Z + 0.03:g}" trans_time="{T:g}"/>',
          f'\t\t\t<actor id="glow" color="1 1 1 0.35" trans_time="{T:g}"/>',
          '\t\t</case>',
          f'\t\t<case wait="{T:g}">',
          f'\t\t\t<actor id="wavea" position="0 0 {Z + 0.02:g}" trans_time="{T:g}"/>',
          f'\t\t\t<actor id="waveb" position="0 0 {Z + 0.03:g}" trans_time="{T:g}"/>',
          f'\t\t\t<actor id="glow" color="1 1 1 1" trans_time="{T:g}"/>',
          '\t\t</case>',
          '\t</sequence>', '', '</raf>', '']
    if o.stack:
        L = stack_scene(o, rd, hw, hh, Z, strips)
    open(os.path.join(rd, "index.xml"), "w", newline="\n").write("\n".join(L))

    # --- preview of the two end positions (for the owner, not in the package) ---
    def comp(dx):
        im = Image.fromarray(base_np).convert("RGBA")
        if o.stack:   # stack preview at t=0: each strip at its start offset
            for i, st in enumerate(strips):
                x, y, a, r = stack_path(o, i, 0.0)
                lay = Image.fromarray(st).resize((int(1920 * SWIDE), SBAND), Image.LANCZOS)
                if r: lay = lay.rotate(r, resample=Image.BICUBIC)
                lay.putalpha(lay.split()[3].point(lambda v, a=a: int(v * a)))
                t = Image.new("RGBA", (1920, 1080)); t.paste(lay, (int(-(1920 * (SWIDE - 1)) / 2 + x / PXW), int(BAND_Y[i % 6] - SBAND / 2 - y / PXW)))
                im = Image.alpha_composite(im, t)
            im = Image.alpha_composite(im, Image.fromarray(bottom_glow(960, 540, colour)).resize((1920, 1080)))
            return Image.alpha_composite(im, Image.fromarray(sh)).convert("RGB")
        for arr, sgn in ((wa, 1), (wb, -1)):
            lay = Image.fromarray(arr).resize((int(1920 * WIDE), 1080), Image.LANCZOS)
            off = int(-(1920 * (WIDE - 1)) / 2 + sgn * dx)
            t = Image.new("RGBA", (1920, 1080)); t.paste(lay, (off, 0)); im = Image.alpha_composite(im, t)
        im = Image.alpha_composite(im, Image.fromarray(bottom_glow(960, 540, colour)).resize((1920, 1080)))
        return Image.alpha_composite(im, Image.fromarray(sh)).convert("RGB")
    px = int(SWAY / 98.7 * 960)
    comp(0).save(os.path.join(o.out, f"{tag}_preview_a.png")); comp(px).save(os.path.join(o.out, f"{tag}_preview_b.png"))

    # --- theme.xml / pictures / icons / sfo / gp4 / pkg (same rules as build_theme.py) ---
    col = tj["colours"]; focus = "#FF" + colour.lstrip("#").upper() if col.get("focus") == "room" else col["focus"]
    xml = "\n".join(['<?xml version="1.0" encoding="utf-8"?>', "<theme>", "    <format-version>4.0</format-version>",
        "    <themecolor>4</themecolor>", f"    <label>Round2-Lab-{o.room.capitalize()}</label>",
        f"    <fontcolor>{col['text'].upper()}</fontcolor>", f"    <fontshadowcolor>{col['text_shadow'].upper()}</fontshadowcolor>",
        f"    <focuscolor>{focus.upper()}</focuscolor>", "    <homescreen-dimmer>#00FFFFFF</homescreen-dimmer>",
        "    <functionscreen-dimmer>#00FFFFFF</functionscreen-dimmer>", "    <titlename-dimmer>#00FFFFFF</titlename-dimmer>",
        "    <homebgm-enable>False</homebgm-enable>", "</theme>", ""])
    open(os.path.join(c, "theme.xml"), "w", newline="\n").write(xml)
    tx = os.path.join(c, "texture"); fi = os.path.join(tx, "function_icon"); os.makedirs(fi)
    Image.open(o.thumb or os.path.join(o.design, "ps4-theme", "previews", "theme-thumbnail.png")).convert("RGBA").resize((740, 416), Image.LANCZOS).save(os.path.join(tx, "preview.png"))
    for n in ICONS:
        for suf in ("", "_glow"):
            shutil.copy(os.path.join(o.design, "ps4-theme", "icons", n + suf + ".png"), os.path.join(fi, n + suf + ".png"))
    ss = os.path.join(c, "sce_sys"); os.makedirs(ss)
    comp(0).save(os.path.join(ss, "pic1.png"))
    th = Image.open(os.path.join(tx, "preview.png")).convert("RGB")
    th.crop(((740 - 416) // 2, 0, (740 - 416) // 2 + 416, 416)).resize((512, 512), Image.LANCZOS).save(os.path.join(ss, "icon0.png"))
    sfo = os.path.join(ss, "param.sfo"); pt = ["dotnet", o.pkgtool]; run(pt + ["sfo_new", sfo])
    maj, mi = o.version.split(".")[0], "".join(o.version.split(".")[1:]) or "0"
    for k, t, ms, v in [("ATTRIBUTE", "integer", None, "0"), ("CATEGORY", "utf8", 4, "ac"), ("CONTENT_ID", "utf8", 48, cid),
                        ("CONTENT_VER", "utf8", 8, f"{int(maj):02d}.{int(mi):02d}"), ("FORMAT", "utf8", 4, "obs"), ("IRO_TAG", "integer", None, "2"),
                        ("PUBTOOLINFO", "utf8", 512, "c_date=20261130"), ("TITLE", "utf8", 128, f"Round2 Lab {o.room.capitalize()} (motion test)"),
                        ("TITLE_ID", "utf8", 12, "RTWO00002"), ("VERSION", "utf8", 8, "01.00")]:
        run(pt + ["sfo_setentry", "--value", v, "--type", t] + (["--maxsize", str(ms)] if ms else []) + [sfo, k])
    files = sorted(os.path.relpath(os.path.join(dp, f), c).replace(os.sep, "/") for dp, _, fs in os.walk(c) for f in fs)
    dirs = {}
    for t in files:
        node = dirs
        for part in t.split("/")[:-1]:
            node = node.setdefault(part, {})
    def rdirs(node, ind):
        out = []
        for name, ch in sorted(node.items()):
            out += ([" " * ind + f'<dir targ_name="{name}">'] + rdirs(ch, ind + 2) + [" " * ind + "</dir>"]) if ch else [" " * ind + f'<dir targ_name="{name}"/>']
        return out
    gp4 = "\n".join(['<?xml version="1.0" encoding="utf-8" standalone="yes"?>', '<psproject fmt="gp4" version="1000">', "  <volume>",
                     "    <volume_type>pkg_ps4_theme</volume_type>", "    <volume_id>PS4VOLUME</volume_id>", "    <volume_ts>2026-11-30 01:00:00</volume_ts>",
                     f'    <package content_id="{cid}" passcode="{"0" * 32}"/>', "  </volume>", '  <files img_no="0">'] +
                    [f'    <file targ_path="{t}" orig_path="content/{t}"/>' for t in files] + ["  </files>", "  <rootdir>"] + rdirs(dirs, 4) +
                    ["  </rootdir>", "</psproject>", ""])
    gp = os.path.join(work, "theme.gp4"); open(gp, "w").write(gp4)
    pd = os.path.join(work, "pkg"); os.makedirs(pd); print(run(pt + ["pkg_build", gp, pd], cwd=work)[-400:])
    built = [f for f in os.listdir(pd) if f.endswith(".pkg")]
    if not built:
        raise SystemExit("no pkg built")
    name = f"round2_theme_{tag}"; dst = os.path.join(o.out, name + ".pkg"); shutil.copy(os.path.join(pd, built[0]), dst)
    info = {"v": o.version, "room": o.room, "content_id": cid, "sha256": hashlib.sha256(open(dst, "rb").read()).hexdigest(),
            "size": os.path.getsize(dst), "scene_bytes": total, "lab": True}
    json.dump(info, open(os.path.join(o.out, name + ".json"), "w")); print(json.dumps(info))


if __name__ == "__main__":
    main()
