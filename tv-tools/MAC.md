# Round2 TV toolkit on a Mac

Same toolkit as on Windows (`round2tv.ps1`), same commands. It runs in Microsoft's free PowerShell for Mac.
Set up 29 Nov 2026 for the owner's new Mac.

## Once

1. **Install PowerShell** – the official installer from Microsoft:
   https://github.com/PowerShell/PowerShell/releases/latest → under "Assets" pick **powershell-…-osx-arm64.pkg**
   (Apple-chip Macs; an older Intel Mac takes **osx-x64.pkg**). Double-click it and click through.
   (If you use Homebrew: `brew install --cask powershell` does the same.)
2. **Put the toolkit in your `round2-tv` folder** (in your home folder, next to Desktop and Downloads – the same folder that
   keeps each TV's backups and reports). **Open Terminal** (Spotlight: ⌘ Space → "Terminal") and go there:

       cd ~/round2-tv

3. **Get Google's adb for Mac** (the tool that talks to the TVs):

       pwsh ./round2tv.ps1 setup

   It also asks for the TV messages key – paste it here (never into a chat), or press Enter to skip.
4. **Bring your Windows files over** (each TV's backup and undo list): copy the `tvs` folder from
   `C:\Users\<you>\round2-tv` on the Windows PC into `round2-tv` on the Mac (let the Windows copies replace same-named ones).
   USB stick, AirDrop or Google Drive all work. The Windows `platform-tools` folder inside is ignored on the Mac.
   Do this BEFORE making changes to a TV from the Mac – `undo` needs those lists.
5. The first time it connects to a TV, macOS asks whether **Terminal may find devices on your local network** →
   **Allow** (otherwise it can't reach any TV). Changed your mind? System Settings › Privacy & Security › Local Network.

**Shortcut (optional):** so you can type `r2tv` from anywhere:

    echo "alias r2tv='pwsh ~/round2-tv/round2tv.ps1'" >> ~/.zshrc

Close and reopen Terminal, then `r2tv status`, `r2tv connect kai`, `r2tv diag` …

## Windows → Mac

| On Windows | On the Mac |
|---|---|
| `powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 connect kai` | `pwsh ./round2tv.ps1 connect kai` (or `r2tv connect kai`) |
| `.\round2tv.ps1 diag` | `pwsh ./round2tv.ps1 diag` |
| files in `C:\Users\<you>\round2-tv` | toolkit and files together in `~/round2-tv` (your home folder) |

Every command works the same: `connect`, `diag`, `status`, `backup`, `undo`, `rescue`, `homeguard`, `launcher`, `room`,
`monitor`, `cleanup`… Run `pwsh ./round2tv.ps1` with no command for the full list.

The toolkit's messages still say `.\round2tv.ps1 …` – on the Mac type `pwsh ./round2tv.ps1 …` instead.

## For Claude

A `diag` report lands in `~/round2-tv/tvs/<TV>/…`. To let Claude read it straight from the Mac, add the `round2-tv`
folder to the chat (Claude desktop app → Add folder), or attach the file.
