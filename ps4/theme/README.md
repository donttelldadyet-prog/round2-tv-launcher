# Round2 member PS4 theme (test, owner 29 Nov 2026 8:21pm)

Not built, not installed – previews only so far. Plan + findings: project docs `claude/ps4-themes.md` (how the PS4 picks a theme:
profile setting dc01 = the theme package's content ID) and `claude/ps4-theme-design-guide.md` (file rules – also
round2sg-home `docs/ps4-theme-design-guide.md`).

**v2 (owner 8:28pm: "the R2 UI is for staff-facing apps only – draft a design based on 100% design cues of our TV launcher and
Round2 website")** – void #06050a, CRT scanlines, soft room-colour glow, Press Start 2P pixel text, Chakra Petch wordmark, the
slanted selection bar and the ◇ rule (thumbnail only), room colour as the accent.
- `waves.py <RRGGBB> <ROOM>` – the animated background: 48 looping frames at 640x360 (within the PS4's limit of 48 frames / 6 MiB
  of DXT1 .dds): chunky 8-bit "pixel" waves (blocks, white top block, like the launcher's segmented PRESS OK bar) glowing in the room
  colour, scanlines, and a bottom line "> PLAYER 1 · READY" / "ROUND2 MEMBER · <ROOM>" in Press Start 2P at its native 8 px.
- `icons.py <RRGGBB>` – the 9 top-row icons as 16x16 pixel art, 128x128 white + 152x152 glow versions in the room colour.
- `thumb.html` – the 740x416 theme picture (|ROUND2| wordmark, PLAYER 1 · READY, ◇ rule, slanted room-colour "▶ MEMBER" bar).

Owner's requirement (29 Nov 8:21pm): **themes must auto-install and auto-update on every PS4** (like the Round2 tile), so one change
can reach all PS4s at once in future. Not launched – owner 8:05pm "we are not ready to launch just yet".
