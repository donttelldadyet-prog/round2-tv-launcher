# Round2 member PS4 theme (test, owner 29 Nov 2026 8:21pm)

Not built, not installed – previews only so far. Plan + findings: project docs `claude/ps4-themes.md` (how the PS4 picks a theme:
profile setting dc01 = the theme package's content ID) and `claude/ps4-theme-design-guide.md` (file rules – also
round2sg-home `docs/ps4-theme-design-guide.md`).

**v3 (owner 8:49pm: "the designs are too far apart, feels disconnected, synchronise them more, lean into the TV launcher more since
guests will see that layout and design as well")** – built from the launcher's own CSS (round2-tv-launcher `web/index.html`):
`.bg-glow` (room colour radial 38%x46% at 50%/52% over #0d0a16→#06050a) + `.bg-shade` (1px scanlines every 3px, side darkening),
the |ROUND2| wordmark top-left, the key line + "20 HAJI LANE · SINGAPORE" at the bottom, the "★ THIS ROOM" room card, and the waves
drawn as the launcher's segmented bar (boot bar / PRESS OK rhythm) in the room colour.
- `frame.html` + `render.py <#RRGGBB> <ROOM>` – 24 looping frames at 960x540 (DXT1 fits the 6 MiB limit), rendered in Chrome so
  the fonts (Chakra Petch, Press Start 2P) are the launcher's.
- `icons.py` – the 9 top-row icons as angular line icons in the launcher ink (#f4f1fb); the selected (_glow) version is the
  launcher's selected menu row: a slanted room-colour bar with the icon in dark ink (#0b0914).
- `thumb.html` – the 740x416 theme picture: a mini launcher (wordmark, MAIN MENU + ◇ rule, slanted "▶ MEMBER" bar, room card).
