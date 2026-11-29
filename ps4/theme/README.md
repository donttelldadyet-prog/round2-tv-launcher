# Round2 member PS4 theme (test, owner 29 Nov 2026 8:21pm)

Not built, not installed – previews only so far. Plan + findings: project docs `claude/ps4-themes.md` (how the PS4 picks a theme:
profile setting dc01 = the theme package's content ID) and `claude/ps4-theme-design-guide.md` (file rules – also
round2sg-home `docs/ps4-theme-design-guide.md`).

- `waves.py` – the animated background: 48 looping frames at 640x360 (within the PS4's limit of 48 frames / 6 MiB of DXT1 .dds),
  glowing waves in the room colour with thin white/room-colour cores. Room colour is the `ac` value at the top.
- `icons.py` – the 9 top-row icons (community, event, friend, message, notification, party, power, setting, trophy) as thin
  rounded lines in the R2 UI style, 128x128 white + 152x152 glow versions in the room colour.

Owner's requirement (29 Nov 8:21pm): **themes must auto-install and auto-update on every PS4** (like the Round2 tile), so one change
can reach all PS4s at once in future. Not launched – owner 8:05pm "we are not ready to launch just yet".
