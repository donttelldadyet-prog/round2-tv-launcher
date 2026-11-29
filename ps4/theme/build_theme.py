#!/usr/bin/env python3
"""Build one Round2 member PS4 theme package (design F) for one room.

Owner 29 Nov 2026 9:51pm: "launch v1.0.1 for the member theme ps4 profile on kaeden only, we'll build from there".

  python3 build_theme.py --room kaeden --video lounge.mp4 --overlay ov2x.png --design <round2sg-home>/design \
      --version 1.0.1 --pkgtool <PkgTool.Core.dll> --out out/

Design F = the room's own TV background video (from the TV theme manager) behind the TV launcher frame (overlay PNG,
rendered from frame.html at 1920x1080, transparent). Layout and limits follow docs/ps4-theme-design-guide.md:
  scene/background.raf/  24 frames 960x540 DXT1 (6,223,872 B < 6 MiB, <= 48 frames), plane.mdx, index.xml (wait in s)
  theme.xml              format-version 4.0 + themecolor (required), font/focus colours as #AARRGGBB, no music
  texture/preview.png    740x416 theme picture;  texture/function_icon/<9>.png 128 px + <9>_glow.png 152 px
  sce_sys/param.sfo      CATEGORY ac + IRO_TAG 2 (theme, not an app);  sce_sys/icon0.png 512, sce_sys/pic1.png 1920x1080
Packaged with LibOrbisPkg PkgTool (maxton, open source) patched so pkg_ps4_theme writes iro_tag SS_THEME (2).
Content ID per room stays the same across versions (the member profile's dc01 points at it); the version is in
CONTENT_VER + the release json.
"""
import argparse, json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from utc import dxt1, mdx, raf   # MIT, Imxnxl/PS4-Ultimate-Theme-Creator (unchanged copies)

ICONS = ["community", "event", "friend", "message", "notification", "party", "power", "setting", "trophy"]
W, H, N, FPS, SEAM = 960, 540, 24, 8, 6


def content_id(room, static=False, hd=False):
    lab = ("MEMBER" + room.upper() + ("ST" if static else "HD" if hd else ""))[:16].ljust(16, "0")
    return "UP0000-RTWO00002_00-" + lab


def run(cmd, **kw):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)
    if r.returncode != 0 or "Error" in r.stdout:
        raise SystemExit("FAILED: " + " ".join(cmd) + "\n" + r.stdout)
    return r.stdout


def frames_from_video(video, tmp):
    """N+SEAM frames at FPS from the start, cover-scaled to WxH."""
    os.makedirs(tmp, exist_ok=True)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vf",
         f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-frames:v", str(N + SEAM),
         os.path.join(tmp, "s%02d.png")])
    src = [np.asarray(Image.open(os.path.join(tmp, f"s{i + 1:02d}.png")).convert("RGB"), dtype=np.float32) for i in range(N + SEAM)]
    if len(src) < N + SEAM:
        raise SystemExit("video too short")
    out = []
    for k in range(N):   # loop seam: the last SEAM frames fade into the frames that come before the loop's first frame
        f = src[k + SEAM]
        if k >= N - SEAM:
            a = (k - (N - SEAM) + 1) / (SEAM + 1)
            f = (1 - a) * f + a * src[k - (N - SEAM)]
        out.append(f)
    return out


def compose(rgb, ov):
    a = ov[..., 3:4] / 255.0
    return np.clip(rgb * (1 - a) + ov[..., :3] * a, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", required=True); ap.add_argument("--video", required=True); ap.add_argument("--overlay", required=True)
    ap.add_argument("--design", required=True); ap.add_argument("--version", required=True); ap.add_argument("--pkgtool", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--static", action="store_true", help="test twin: still picture (texture/background), no animated scene, own content ID")
    ap.add_argument("--hd", action="store_true", help="HD test (owner 29 Nov 10:45pm 'can we increase resolution'): the frame (wordmark, room card,"
                    " key line, address) is its own sharp 1920x1080 layer (DXT5, own actor in front); --overlay is then the soft layer only"
                    " (glow + scanlines, baked into the frames) and --sharp the text layer; 16 video frames (2 s loop) to fit 6 MiB")
    ap.add_argument("--label", help="the 16-character end of the content ID (default MEMBER<ROOM>[ST|HD]); from v1.0.2 one per version, e.g. MEMBERKAEDEN0102 – a new version installs beside the old one and member loads switch to it")
    ap.add_argument("--thumb", help="740x416 theme picture (default design/ps4-theme/previews/theme-thumbnail.png)")
    ap.add_argument("--sharp", help="sharp text layer PNG (1920x1080, transparent) for --hd")
    o = ap.parse_args()
    global N, SEAM
    if o.hd:
        N, SEAM = 16, 4
    rooms = json.load(open(os.path.join(o.design, "rooms.json")))
    rooms = rooms.get("rooms", rooms)
    colour = rooms[o.room]["colour"].lstrip("#").upper()
    tj = json.load(open(os.path.join(o.design, "ps4-theme", "theme.json")))
    cid = content_id(o.room, o.static, o.hd) if not o.label else "UP0000-RTWO00002_00-" + o.label.upper()[:16].ljust(16, "0")
    tag = o.room + ("_static" if o.static else "_hd" if o.hd else "") + ("_" + o.label.lower()[-4:] if o.label and o.label.upper().startswith("MEMBER") else "_" + o.label.lower() if o.label else "")
    work = os.path.join(o.out, "work-" + tag); shutil.rmtree(work, ignore_errors=True)
    c = os.path.join(work, "content"); os.makedirs(c)

    # --- animated scene ---
    ov2 = Image.open(o.overlay).convert("RGBA")
    ov = np.asarray(ov2.resize((W, H), Image.LANCZOS), dtype=np.float32)
    frames = frames_from_video(o.video, os.path.join(work, "src"))
    rd = os.path.join(work, "scene-unused" if o.static else "content/scene/background.raf"); os.makedirs(rd)
    names, total = [], 0
    for i, f in enumerate(frames):
        rgba = np.dstack([compose(f, ov), np.full((H, W), 255, np.uint8)])
        b = dxt1.encode_dds(rgba); n = f"{i:02d}.dds"
        open(os.path.join(rd, n), "wb").write(b); names.append(n); total += len(b)
        if i == 0:
            Image.fromarray(rgba[..., :3]).save(os.path.join(work, "frame00.png"))
    hw, hh = raf.plane_half_size()
    plane = mdx.quad_model(node_name=raf.MODEL_ID, half_w=hw, half_h=hh)
    open(os.path.join(rd, raf.MODEL_REAL_FILE), "wb").write(plane)
    scene = raf.build_scene(names, 1.0 / FPS)
    if o.hd:   # the sharp frame layer: one more material + an actor just in front of the video (same plane, always shown)
        sp = os.path.join(work, "sharp.png"); Image.open(o.sharp).convert("RGBA").resize((1920, 1080), Image.LANCZOS).save(sp)
        run(["convert", sp, "-define", "dds:compression=dxt5", "-define", "dds:mipmaps=0", os.path.join(rd, "ov.dds")])
        total += os.path.getsize(os.path.join(rd, "ov.dds"))
        scene = scene.replace("\n\t<actor id=\"f00\"", '\t<material id="ov" effect="pure_texture">\n\t\t<texture file="ov.dds"/>\n\t</material>\n\n\t<actor id="f00"', 1)
        scene = scene.replace("\n\n\t<sequence>", '\n\t<actor id="ov" model="plane" material="ov" color="1 1 1 1" position="0 0 9.05" zsort="back_to_front"/>\n\n\t<sequence>', 1)
    with open(os.path.join(rd, "index.xml"), "w", newline="\n") as fh:
        fh.write(scene)
    if len(names) > 48 or total > 6 * 1024 * 1024:
        raise SystemExit(f"scene over the limit: {len(names)} frames, {total} B")

    # --- theme.xml (format-version + themecolor required; themecolor 4 = dark grey, the dark built-in base) ---
    col = tj["colours"]
    focus = "#FF" + colour if col.get("focus") == "room" else col["focus"]
    xml = "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>', "<theme>", "    <format-version>4.0</format-version>",
        "    <themecolor>4</themecolor>", f"    <label>Round2-Member-{o.room.capitalize()}</label>",
        f"    <fontcolor>{col['text'].upper()}</fontcolor>", f"    <fontshadowcolor>{col['text_shadow'].upper()}</fontshadowcolor>",
        f"    <focuscolor>{focus.upper()}</focuscolor>", "    <homescreen-dimmer>#00FFFFFF</homescreen-dimmer>",
        "    <functionscreen-dimmer>#00FFFFFF</functionscreen-dimmer>", "    <titlename-dimmer>#00FFFFFF</titlename-dimmer>",
        "    <homebgm-enable>False</homebgm-enable>", "</theme>", ""])
    with open(os.path.join(c, "theme.xml"), "w", newline="\n") as fh:
        fh.write(xml)

    # --- pictures + icons ---
    tx = os.path.join(c, "texture"); fi = os.path.join(tx, "function_icon"); os.makedirs(fi)
    Image.open(o.thumb or os.path.join(o.design, "ps4-theme", "previews", "theme-thumbnail.png")).convert("RGBA").resize((740, 416), Image.LANCZOS).save(os.path.join(tx, "preview.png"))
    for n in ICONS:
        for suf, sz in (("", 128), ("_glow", 152)):
            im = Image.open(os.path.join(o.design, "ps4-theme", "icons", n + suf + ".png")).convert("RGBA")
            if im.size != (sz, sz):
                raise SystemExit(f"icon {n}{suf} is {im.size}, needs {sz}x{sz}")
            im.save(os.path.join(fi, n + suf + ".png"))
    ss = os.path.join(c, "sce_sys"); os.makedirs(ss)
    big = Image.open(os.path.join(work, "src", f"s{SEAM + 1:02d}.png")).convert("RGB").resize((1920, 1080), Image.LANCZOS)
    big = Image.alpha_composite(big.convert("RGBA"), ov2.resize((1920, 1080)))
    big.convert("RGB").save(os.path.join(ss, "pic1.png"))
    if o.static:   # still picture: home + top-menu backgrounds (1920x1080), what the PS4 shows when a theme has no scene
        os.makedirs(os.path.join(tx, "background"))
        big.convert("RGB").save(os.path.join(tx, "background", "homescreen.png"))
        big.convert("RGB").save(os.path.join(tx, "background", "functionscreen.png"))
    th = Image.open(os.path.join(tx, "preview.png")).convert("RGB")
    th.crop(((740 - 416) // 2, 0, (740 - 416) // 2 + 416, 416)).resize((512, 512), Image.LANCZOS).save(os.path.join(ss, "icon0.png"))

    # --- param.sfo (theme: CATEGORY ac + IRO_TAG 2, no APP_* fields) ---
    sfo = os.path.join(ss, "param.sfo"); pt = ["dotnet", o.pkgtool]
    run(pt + ["sfo_new", sfo])
    maj, mi = o.version.split(".")[0], "".join(o.version.split(".")[1:])
    for k, t, ms, v in [("ATTRIBUTE", "integer", None, "0"), ("CATEGORY", "utf8", 4, "ac"), ("CONTENT_ID", "utf8", 48, cid),
                        ("CONTENT_VER", "utf8", 8, f"{int(maj):02d}.{int(mi):02d}"), ("FORMAT", "utf8", 4, "obs"), ("IRO_TAG", "integer", None, "2"),
                        ("PUBTOOLINFO", "utf8", 512, "c_date=20261129"), ("TITLE", "utf8", 128, f"Round2 Member {o.room.capitalize()}" + (" (still)" if o.static else " (HD test)" if o.hd else "")),
                        ("TITLE_ID", "utf8", 12, "RTWO00002"), ("VERSION", "utf8", 8, "01.00")]:
        a = ["sfo_setentry", "--value", v, "--type", t] + (["--maxsize", str(ms)] if ms else []) + [sfo, k]
        run(pt + a)

    # --- gp4 + package ---
    files = sorted(os.path.relpath(os.path.join(dp, f), c).replace(os.sep, "/") for dp, _, fs in os.walk(c) for f in fs)
    dirs = {}
    for t in files:
        node = dirs
        for part in t.split("/")[:-1]:
            node = node.setdefault(part, {})
    def rdirs(node, ind):
        out = []
        for name, ch in sorted(node.items()):
            if ch:
                out += [" " * ind + f'<dir targ_name="{name}">'] + rdirs(ch, ind + 2) + [" " * ind + "</dir>"]
            else:
                out.append(" " * ind + f'<dir targ_name="{name}"/>')
        return out
    gp4 = "\n".join(['<?xml version="1.0" encoding="utf-8" standalone="yes"?>', '<psproject fmt="gp4" version="1000">', "  <volume>",
                     "    <volume_type>pkg_ps4_theme</volume_type>", "    <volume_id>PS4VOLUME</volume_id>", "    <volume_ts>2026-11-29 22:00:00</volume_ts>",
                     f'    <package content_id="{cid}" passcode="{"0" * 32}"/>', "  </volume>", '  <files img_no="0">'] +
                    [f'    <file targ_path="{t}" orig_path="content/{t}"/>' for t in files] + ["  </files>", "  <rootdir>"] + rdirs(dirs, 4) +
                    ["  </rootdir>", "</psproject>", ""])
    gp = os.path.join(work, "theme.gp4"); open(gp, "w").write(gp4)
    pd = os.path.join(work, "pkg"); os.makedirs(pd)
    print(run(pt + ["pkg_build", gp, pd], cwd=work)[-800:])
    built = [f for f in os.listdir(pd) if f.endswith(".pkg")]
    if not built:
        raise SystemExit("no pkg built")
    src = os.path.join(pd, built[0]); dst = os.path.join(o.out, f"round2_theme_{tag}.pkg"); shutil.copy(src, dst)
    import hashlib
    sha = hashlib.sha256(open(dst, "rb").read()).hexdigest()
    info = {"v": o.version, "room": o.room, "content_id": cid, "sha256": sha, "size": os.path.getsize(dst), "frames": 0 if o.static else len(names), "scene_bytes": 0 if o.static else total}
    info["static"] = o.static; info["hd"] = o.hd
    json.dump(info, open(os.path.join(o.out, f"round2_theme_{tag}.json"), "w"))
    print(json.dumps(info))


if __name__ == "__main__":
    main()
