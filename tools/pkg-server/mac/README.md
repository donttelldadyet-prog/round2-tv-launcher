# Round2 PKG server – Mac version

Same job as the Windows `Round2-PKG-Server.ps1` 1.5, for the owner's MacBook (29 Dec 2026). The D-Link router's own HTTP File
Service is broken (port 8021 refuses connections, firmware 1.07R), so the Mac reads the PKGs from the router drive over Samba
(`/Volumes/share/sda1`) and shares them with the PS4s. Same links (`/f/<code>/<id>/<name>`, `/j/<code>/<id>.json`), same
engine report (`pkglap`), so the control centre and the PS4 helper need no change.

- Start: double-click **Start Round2 PKG server.command** (it connects the router drive if it isn't yet). First start: allow
  incoming connections for python3 if macOS asks, and paste the staff code on the page that opens (http://localhost:8890/).
- Keep the Terminal window open, the Mac on power and the lid open while PS4s install. It runs `caffeinate` while downloads run
  and 30 min after.
- Files next to the script: `pkg-folders.txt` (folders shared, default the router drive), `pkg-token.txt` (secret link code),
  `pkg-staff.txt` (staff code, only on this Mac), `pkg-rooms.txt` (PS4 address → room for the log).
- New PKGs on the drive show up by themselves within 2 minutes.
- **1.6-mac – drag and drop:** drop PKG files on the page (or "choose files"). They are copied to the router drive – no Finder
  "not enough free space" refusal – and named from what's inside: `<Title> - Base|Patch vN - CUSAxxxxx.pkg`,
  `<Title> - Backport vN (FW x+) - CUSAxxxxx.pkg` (backport + firmware taken from the original name), `<DLC title> - DLC - CUSAxxxxx.pkg`.
  A file that's already there (same name and size) isn't copied twice; a non-PKG is refused. **Tidy names** renames messy names
  already on the drive the same way. Keep the page open until the copies finish.
