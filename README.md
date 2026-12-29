# Round2 Home

The home screen for the TVs in the Round2 rooms at 20 Haji Lane. It uses the same game-menu look as the round2.sg homepage ([donttelldadyet-prog/round2sg-home](https://github.com/donttelldadyet-prog/round2sg-home)) and is driven entirely by the TV remote.

Main menu: **Inputs** (PlayStation and guest HDMI ports), **AirPlay** (if PhairPlay is installed), **YouTube** (opens TizenTube, the ad-free YouTube, when installed), **Netflix**, **Prime Video**, **HBO Max** (Deluxe and VIP rooms only), **More apps** and **Options** (background, transition, home animation, menu sounds, rain ambience). There is no "Continue" item on purpose, so a new guest can't reopen the previous guest's app.

## Where things live

| Path | What it is |
| --- | --- |
| `web/index.html` | The menu screen itself. Edit this to change the look, menu items or text. The settings block near the top of the script sets HDMI port names. |
| `app/` | The small Android app that shows the menu full-screen and opens apps and HDMI inputs for it. |
| `.github/workflows/build.yml` | Builds the app on every push to `main` and publishes it as a GitHub release (`round2-home.apk` for Android TVs, `round2-home.ipk` for LG). |
| `webos/` | The LG version's extras: its app info and icons, and a small background service that downloads event backgrounds. `tools/build-webos.sh` packages it. |
| `tv-tools/round2tv.ps1` | Windows toolkit that connects to a TV with adb, backs it up, cleans it up, installs the app and undoes everything. |
| `tv-tools/cleanup.txt` | The approved list of ad and bloat apps to disable on the TCL TVs. |
| `signing/round2-tv.jks` | The app's signing key, so each new build installs over the previous one. |
| `manager/systems.json` | The control centre's **Systems** list: every Round2 system and its stage (live / testing / building / planned / on the shelf / off / broken). **Update it whenever a system changes stage.** |
| `manager/msg/` | Guest messages: the guest page (`?c=CODE`) and the staff page. See `docs/guest-messages.md`. |
| `docs/notifications.md` | **TV notifications at a glance**: flow chart of every timer and priority (guest / Round2 / 10-5-wrap / credit banner / food), cut-offs, code map. Read before touching any banner. |

## Set up a TV (Windows)

Run these from the `tv-tools` folder in PowerShell. Every change is recorded in `undo.ps1`.

```
powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 start
powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 cleanup .\cleanup.txt
powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 tweaks
powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 launcher
powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 homeguard
powershell -ExecutionPolicy Bypass -File .\round2tv.ps1 room vale
```

`start` connects and backs up without changing anything. `launcher` installs the latest release of this repo and makes it the home screen; on Google TV (TCL), then run `homeguard` so the remote's Home button opens Round2 Home. Never use `launcher-force` on Google TV: disabling its home screen starts a recovery loop. On TCL TVs `homeguard` also grants TCL's auto-start permission (`APP_AUTO_START`), without which TCL blocks the Home-button helper. If Home still opens Google TV after `homeguard`, go to TV Settings > Device Preferences > Accessibility > **Round2 Home button** and switch it off and on once. On first start the app asks which room the TV is in; `room <name>` changes it later.

To put everything back: `.\round2tv.ps1 undo`. When finished with a TV: `.\round2tv.ps1 lockdown` turns network debugging off.

## Change the menu

1. Edit `web/index.html` on GitHub (pencil icon) and commit to `main`.
2. Wait for the **Build Round2 Home** action to finish (Actions tab). It publishes a new release.
3. Update each TV: control centre › TVs › **Update to x** on its tile (LG installs by itself; Android gets it ready and staff
   press Install in Options › Staff › Update app), or on the TV itself: Options › Staff › **Update app**. The laptop
   (`.\round2tv.ps1 install donttelldadyet-prog/round2-tv-launcher`) is only needed when a TV can't be reached that way.

To preview the menu on a computer, open `web/index.html` in a browser and use the arrow keys and Enter.

## Backgrounds

Options > Background on the TV lists the room's backgrounds with a live preview: the room's scene loops first, then Round2 Lounge. The choice is saved per TV.

To add a scene loop (e.g. for another room):
1. Add a line to `web/media/sources.txt`: a file name and the video's download link (an 8 s seamless loop works best).
2. Add an entry under `SCENES` in `web/index.html` with that file name. Use `layout: 'low'` when the logo sits where the description card normally is, and set `focus` to the logo's position so the launch transition dives into it.
3. Commit. The build downloads, compresses and thumbnails the video and puts it in the app.

The Kai loops (Neon Summit) were made in OpenArt: still images with Nano Banana 2.1 from the Round2 logo plus style references, animated with Veo 3.1 using the same first and last frame so they loop.

## Each room's TV: what's different (reviewed 14 Nov 2026)

One menu (`web/index.html`) runs everywhere; the differences are in how each TV lets an app be the home screen, play sound
and stay alive. Read this before changing anything "for all TVs".

| Room | TV | Home button | Things only this TV does |
| --- | --- | --- | --- |
| **Kai** | TCL Google TV, Android 11 | Accessibility helper `HomeGuard` (own process `:guard`) catches the Home key – no flash of the Google home | **TCL Safety Guard** (`com.tcl.guard`, "tguard-kill") closes background apps and blocks the helper unless Round2 Home has TCL's auto-start permission (`APP_AUTO_START`, granted by `round2tv.ps1 homeguard`; on the TV: Safety Guard › Auto launch + Relevance start › Round2 Home ON). The TV moves the **volume** itself before the helper sees the key, so on TCL the helper swallows volume keys and does nothing (anything else = 2 steps). TCL refuses our foreground notification, so `GuardKeep` is **not** started on TCL (starting it got the helper killed). Background video is drawn natively (Realtek chip). |
| **Max** | Sony Android TV | `HomeGuard` | Sony runs Netflix and the HDMI inputs **outside Android**: the menu is never paused/resumed, so Home arrives as `onNewIntent` → `r2Home`, `leavingAt` decides whether a message shows on the menu or as the small banner, and the menu can stay marked "away" (ambience silent) until a key press clears it (1.0.278). Home also swaps a small banner for the big one there (1.0.287 – onResume never runs on Sony). Sony keeps the app running in standby (the check-in reports the screen state so the control centre doesn't show it online forever). Sound goes headphone jack → amp → passive speakers. |
| **Kaeden** | Sony Android TV | `HomeGuard` | Under renovation since ~30 Oct 2026 – TV keeps running and reporting. (One of the Sonys is a 2015 model with the old `leanbacklauncher` and no web-audio output – hence `NativeSound`, which every Android TV now uses.) |
| **Atlas** | Prism+, Android 9 | `HomeWatch`: polls "Usage access" every 0.3 s and jumps back when the TV's home shows – the stock home **flashes for a moment** | Prism+ hides the Accessibility switch (it can be listed as on while Android never starts it) and locks network debugging, so: `HomeWatch` instead of `HomeGuard`, `BootReceiver` opens the menu at power-on, Staff tools walk through the hidden permission pages, and the laptop connects by USB (`connect usb`). |
| **Vale, Scarlett** | LG webOS, rooted (Homebrew Channel) | LG Input Hook button `773` → `round2d.sh key`; Home ×3 = LG's home | The helper `webos/service/round2d.sh` does what the Android app does natively: opens the menu at power-on, food/message cards over apps (`webos/alerts`), check-ins, updates through Homebrew Channel (SHA-256 checked), screensaver block. The menu reloads itself after 10+ minutes away and checks the sound engine's speed every minute (LG's web audio could break up or run fast). Never let LG install a system update. |
| **Bella** | LG webOS, rooted | as Vale/Scarlett | Also runs **our own AirPlay receiver** (`airplay-webos/`, app `sg.round2.airplay`, listed in `manager/lg.json` by `tools/hbrepo.py`) because this LG can't get LG's AirPlay. The sound-speed check was added for this TV. |

The Android TVs' AirPlay is someone else's app (`io.github.jqssun.airplay` or PhairPlay) – the menu only opens it.
PC toolkit: `round2tv.ps1 diag` saves a report (helper state, who closed it and why, volume changes, audio focus, the log).
`round2tv.ps1 connect kai` (any room name) uses the address the TV itself reported in its last check-in (Android app 1.0.286+,
shown on the TVs page as `ADB …:5555`), then the one typed in Theme manager › Rooms › Advanced. The first time, the PC asks for
the TV messages key (control centre › Tests & systems › Keys) and keeps it in its `round2-tv` folder as `tv-key` (15 Nov).
**Atlas network debugging – TRIAL, not yet tried at the shop (owner, 16 Nov):** updating the app can't open debugging (no app
may), so Atlas is still cable-only. `connect usb` now also runs `adb tcpip 5555` and reads back `service.adb.tcp.port`; it
says on screen and in the log whether the Prism+ accepted it. Unknown: does it accept, and does it survive a power-off
(on stock Android 9 it normally resets at restart; making it stick needs `persist.adb.tcp.port`, i.e. root). Test: cable →
`connect usb` → unplug → `connect atlas` → TV off/on → `connect atlas` again. Write the result here.
Checked 16 Nov 12:56am: Kai on 1.0.286 and reporting; Atlas last checked in ~11 h earlier (off), still 1.0.280.

### Kai: remote presses multiplied / helper killed – options ON HOLD (owner, 14 Nov 2026: "keep this logged, hold off")
**What happened (14 Nov, ~5:50–6:05pm, after a long session in Kai):** the remote registered presses several times ("spoilt
remote"). Kai's tile: `Home-button helper stopped Sat 5:57 PM · killed (signal) · "tguard-kill"` (TCL Safety Guard), TV on
v1.0.276. Fixed by hand at the TV: Settings › Accessibility › Round2 Home button **off, then on**. No `diag` report was taken
before the fix, so the cause is likely, not proven: an Accessibility helper that filters keys gets EVERY remote press first
(Android has no "Home only"), so when Safety Guard slows or kills its process, every button is late or repeated – not just Home.
(6 Nov measurements: volume moved once with the helper off, twice with it on; 9 Nov: the helper swallows volume on TCL.)

**Next time, before fixing:** `round2tv.ps1 diag` from the shop laptop (a restart or the off/on wipes part of the record). On the Mac: `pwsh ./round2tv.ps1 diag` (tv-tools/MAC.md).

**20 Nov 2026, ~6pm – again, right after updating Kai to 1.0.287** (owner: "updating kai fucked up the remote again"). The TV's
own check-in (`exits`): 17:58:54 `stop sg.round2.tvhome due to installPackageLI` for both `guard` (the Home-button helper) and
`menu` – i.e. the update itself stopped the helper, and on this TCL it didn't come back healthy. Kai's message log: "That's a
wrap!" at 6:00pm showed as the big banner at 6:00, 6:05, 6:10 and was never OK'd (cut-off 6:15) – fits a remote that wasn't
getting through. Fix by hand as on 14 Nov (Accessibility › Round2 Home button off, then on). **Lesson: updating Kai = the helper
needs that off/on afterwards** until one of the options below is chosen (option 3 – restart a helper that is ON but not
running, e.g. right after an update via MY_PACKAGE_REPLACED – would cover this case).
**Built 20 Nov (owner: "ok build for me"), app 1.0.288, TCL only:** `UpdateReceiver.guardCheck` – the helper switched ON in
Accessibility but neither bound by Android nor its `:guard` process alive → off, 1.5 s, on; at most once per 10 min; checked
20 s and 60 s after the app starts (so after every update) and with each 5-minute check-in. The update's own off/on now waits
1.5 s (was 0.5 s). Everything it does goes to the TV's log (`msgLog`, "helper: …" lines; engine `msglog` action) and the
check-in carries `hg` = on / on-stopped / off (+np = no permission to restart). Never switches the helper on when it is off.

**29 Nov 2026, afternoon – menu "crashed" + remote multi-pressing again (guests in; found while cleaning ~4pm).** First `diag`
from the owner's new Mac (16:14, tv-tools/MAC.md). Helper ON and bound at 16:14, no crashed services (it had recovered or been
switched off/on). What the TV recorded: **11:25–11:28** the menu stuttering non-stop (TCL "jankTimes:31" every 2 s, a 423 ms
WebView frame); **11:41 and 12:02** Android *restarting* FoodAlerts + HomeGuard (`restart_service`) = Round2's process had been
killed twice – no crash trace, no low-memory kill line, TCL's TGuard memory manager active → killed by the system, not an app
bug; **14:23:07–14:23:18** volume presses arriving doubled/tripled (two `ADJUST_RAISE` 4 ms apart, volume stepping 14→18→12)
and **14:26:20** five click sounds in 150 ms = remote keys delivered in bursts; **14:26:30** Round2 took 0.76 s to come back to
the front; **14:27:33** Google Assistant (`katniss`) muted the TV and it stayed muted until **16:04:56** (likely a burst hit
the mic button). TCL's process freezer tracks Round2's `:guard` process (`AppRecordListenerForFreeze … :guard using=false`).
Likely (not proven): TCL freezes/kills the Home-button helper's process; Android waits for an Accessibility key filter, so held
presses come out late and in bursts. Same family as 14 Nov / 20 Nov. Next proof: the TV's own check-in `exits` for 29 Nov
(engine/control centre) and a `diag` taken WHILE it's misbehaving.
**Test chosen 29 Nov 4:24pm (owner: "lets try the battery fix"):** `round2tv.ps1 keepalive` puts Round2 Home on Android's battery
list (`dumpsys deviceidle whitelist +sg.round2.tvhome`, kept across restarts; `keepalive off` undoes it). If Kai's remote bursts
again with it on, TCL's freezer ignores that list → next step is option 1 below.

**30 Nov 2026 – again, guests in (Home opened Settings and scrolled to the bottom).** Kai's log + check-in: 11:03 and 11:05 our
self-repair restarted the helper ("running again" both times); 11:04:16 / 11:04:27 / 11:05:35 TCL killed it (+ the menu once,
`killed (signal)`); no kills after that, so the helper was ON and running through the afternoon. 14:04 volume driven down to 1 and
back; 14:07 one button repeating every 0.05 s = Android's key-repeat while it hasn't seen the "button released" – what happens
when an Accessibility key filter holds a key back (the helper slow/frozen) – and also what a Bluetooth remote does if the release
is lost (TV log full of Bluetooth audio/AVRCP traffic during Netflix). ~2pm the owner switched the helper off himself (guest
arriving 2:20pm); 15:22 `diag` (accessibility list empty, sound muted). keepalive (battery list) didn't stop TCL killing it at 11:04.

**30 Nov 2026 17:29 – Safety Guard switched off on Kai (owner: "can you do it for me automatically").** New toolkit command
`tguard off|on` (`pm disable-user --user 0 com.tcl.guard`, undo `pm enable`; recorded in Kai's undo list). Run from the owner's
Mac (`~/round2-tv/Kai - Safety Guard off.command`; `… check.command` shows the state). Result: package state `disabled-user`,
**but its process keeps running until the TV restarts** – `com.tcl.guard` is pid 1002, user `system`, and at 17:32 it was still
logging `TGuardMemoryManagerKillHandler … tguard-kill` (killing gms, TCL's own services; "killing failed as all are depended on
by others"). Same check: TV up 1 day 23 h, **load average ~26** (the TV is badly overloaded – a likely reason for late/repeated
remote presses on its own), helper `sg.round2.tvhome:guard` running (pid 3836). Next: restart Kai when the room is empty, then
`check` again: guard gone, no tguard-kill lines, load down? If the TV misbehaves without it: `tguard on` + restart.
17:37 owner restarted Kai. 17:45 check (up 8 min): still `disabled-user`, but TCL's system **starts com.tcl.guard anyway** (pid
2955, user system; its permission-shield service fails to start, "not found"); **0 "is killing package record" lines since the
restart** (before: several a minute). Load average still ~25 → overload isn't Safety Guard. Our helper not running after the
restart (Accessibility switch is the owner's to turn on). Watch: kills in the next days, remote bursts, any TV oddities.
17:51 snapshot (`Kai - what is busy.command`, saved as `busy-…txt` in Kai's folder): **the high load number is a false alarm** –
~25 Realtek driver tasks (hdmi/audio/scaler/film-mode detectors, `rtkd`, `rtdlog`) sit permanently in the "waiting" (D) state and
count towards load without working. Real use: CPU 45–55 % busy of 4 cores at 1.3 GHz, 0 % disk wait. Memory is the tight part:
2 GB total, ~420 MB available, 417 MB swap used (Prime Video, YouTube, Play Movies, Google screensaver, TCL apps all loaded).
17:59 (owner: "ok go") second cleanup on Kai, `tv-tools/cleanup-tcl-kai-2.txt`: Google TV shop (`com.google.android.videos`),
TCL account, TCL phone-to-TV sharing, TCL analytics, partner-app auto-installer – all `disabled-user`, undo recorded (the Mac's
first `backup` of Kai, 30 Nov 17:58). Kept: menu apps, TCL miracast, screensaver (dreamx – its smart-home panel goes with it),
`com.tcl.tv.tclhome_passive` (TCL Home handling – not risked). Memory right after: ~430 MB available (gain shows after a restart).

**30 Nov 2026 18:04 – deep probe of Kai (owner: "maybe you can do a deep probe? this issue has not been resolved since we
started").** Mac double-click scripts in `tv-tools/mac/` (copied to `~/round2-tv`), reports in Kai's folder (`probe-…`, `probe2-…`).
- **PROVEN – the "homescreen crashed" is our bug, triggered by TCL's freezer.** 17:42:22 `FreezeManager: doFreeze 1664 pro
  sg.round2.tvhome res true` (TCL froze the Round2 menu process while it was in the background – owner in Settings). 17:47:00
  the helper brought Round2 back → `onResume` → `FoodAlerts.start()` → `startForegroundService()` on the already-running
  service; `onStartCommand` never calls `startForeground()`, the service wasn't foreground any more → 10 s later
  `RemoteServiceException: Context.startForegroundService() did not then call Service.startForeground()` (dropbox
  data_app_crash 17:47:12, app 1.0.288) → Android killed the whole menu. Fix (needs a TV update): `FoodAlerts.start()` skips
  `startForegroundService` when the service already runs, and `onStartCommand` calls `startForeground` again.
- **TCL has a SECOND freezer, separate from Safety Guard:** `FreezeManager` inside system_server (prop `persist.sys.freeze=true`,
  cgroup `/dev/freezer/{frozen,thaw}`). After the restart with Safety Guard off it froze ~20 apps (Prime, YouTube, Play Store,
  gms, Round2's menu once). `com.tcl.guard` off does NOT switch it off. It watches our `:guard` process too
  (`AppRecordListenerForFreeze … :guard using=…`). Not yet seen freezing `:guard` itself – that is the remaining suspect for the
  remote bursts (a frozen Accessibility key filter holds every press). `dumpsys tguard` prints nothing.
- Remote: **TCL RC902V Bluetooth voice remote** (`/dev/input/event3`, BT HID, `0c:e2:60:01:6c:e8`); also `rtk_keypad` (TV buttons/IR)
  and `mtkinp` (TCL's own injected input). Key repeat isn't done by the remote driver (`HandlesKeyRepeat: false`) – Android does it.
- Helper healthy at 18:04: `:guard` oom_adj 100, foreground cpuset, not in the frozen cgroup; Accessibility bound, not crashed.
- **Recorder running on Kai since 18:10** (`/data/local/tmp/r2rec`: `getevent -lt` raw remote presses, the full TV log rotating
  24×8 MB, a SYNC line every 30 s mapping uptime ↔ clock), until the TV restarts. Next time the remote jumps: double-click
  `Kai - collect recording` on the Mac. Raw presses single but the TV acting on many = the TV/helper; raw presses repeated =
  the remote/Bluetooth. And whether `FreezeManager` froze `:guard` at that moment.
- **18:13 (owner: "go ahead") TCL's freezer switched off on Kai:** `setprop persist.sys.freeze false` from adb was ACCEPTED
  (before true, after false; script `Kai - freezer off`; undo `setprop persist.sys.freeze true`). Unknown yet whether
  FreezeManager reads it live or only at start-up – check the recorder's log for `doFreeze` lines after 18:13, else restart Kai
  (then start the recorder again – it stops on a restart).
- **App fix for the menu crash (same "go ahead"):** FoodAlerts, GuardKeep and HomeWatch answer every start with
  `startForeground()` in `onStartCommand`, and `FoodAlerts.start()` doesn't ask again while the service runs. All Android TVs
  get it (harmless where nothing freezes). Light check before: 22 passed, 3 to look at (7am watchdog, Kaeden offline 26 days,
  clean-slate history) – none from this. Design check before release: round2sg-home design/ since 29 Nov is member page, PS4
  tile and booking feedback only – nothing for the TV app.
  Built as **1.0.290** (8b8ce0d, CI green); Light check after: same 22 passed / 3 to look at. Recorder log 18:18: last TCL
  `doFreeze` 18:03:57, none after the 18:13 switch-off yet (not proof – nothing may have gone to the background since).
- **18:24 (owner out: "do it for me as well as the restart") Kai updated 1.0.289 → 1.0.290 by adb (APK checksum checked) and
  restarted** (`Kai - update and restart`): back 18:25, `persist.sys.freeze` still false, helper bound, `:guard` + menu running,
  `com.tcl.guard` running but switched off, 15 apps switched off, recorder started again. **0 `doFreeze` in the first 6 min
  after start-up** (17:37 restart: ~11 in 5 min, and FreezeManager log lines stopped entirely) → TCL's freezer looks really off.
- **30 Nov 23:33 – first guest session with Safety Guard + freezer off and 1.0.290 (owner: "check kai's tv any problems after a
  guest session").** `Kai - after session check` (one-pass `grep -F` on the TV – a `grep -ciE` alternation over the 190 MB log
  hung for 10+ min on this TV; pulling the whole log over Wi-Fi dropped "device offline"). Log covers 18:24–23:30: **0 freezes,
  0 Safety Guard kills, 0 Round2 crashes/kills, 0 ANRs, 0 key-dispatch timeouts**; helper's last exit 17:47 (the update);
  Accessibility bound, never crashed. Raw remote (TCL RC902V, BT): 97 presses, every DOWN has its UP, gaps 150–700 ms and holds
  100–260 ms = a person tapping (the 22:56 run of 20 VOLUMEDOWN was taps ~180 ms apart, one 2.6 s hold); nothing from the
  remote itself looks doubled. TV-side dispatched keys aren't logged on this TV, so "TV doubled a press" can't be ruled out
  from logs alone – but with no freezes and no dispatch timeouts, its known cause was absent. Seen: TV off 18:45 → on 19:30:39
  (KEY_POWER via `mtkinp`); in standby the Bluetooth process restarts every ~20 s (TCL "DeviceMode SwitchTurning"), and after
  power-on the remote only reconnected at 19:35:01 (~4.5 min; after the 17:37 restart it took ~9 min). Worth watching:
  "remote dead for the first minutes after switching on".

**Ways forward, none chosen:**
1. *Helper stops listening to the remote on TCL* – watch for the TV's own home screen appearing and jump back to Round2
   (like `HomeWatch` on Atlas, but event-driven from the Accessibility helper). Remote goes straight to the menu, volume moves
   once by itself. Costs: a brief flash of the Google TV home on every Home press (how long on this TV: untested – Android
   holds back app switches for a few seconds after Home in some cases); hold-Home for the TV's own home goes (Staff tools ›
   "TV home for 5 minutes" stays). Needs a TV update; change only for TCL.
   **Already tried once:** 6 Nov 2026 (c21afcf, Kai only) and taken back the same evening (fdbdedc, "catch Home again (no
   flash)") because of the Google TV home flash on every Home press. Picking it up again means accepting that flash.
2. *Stop what kills it instead* – switch TCL Safety Guard (`com.tcl.guard`) off from the laptop, or find stronger protection
   than Auto launch + Relevance start. One time, reversible, no TV update, nothing changes for guests. Unknown: whether TCL
   lets it be switched off and what else it takes with it; only helps if Safety Guard really is the cause.
3. *Self-repair + a "Restart helper" button on the TV tile* – the menu restarts a helper that is switched on but not running
   (the Accessibility switch stays the master switch – owner's rule, Oct 2026: never switch it on by itself when it is off),
   and the control centre can do it from a phone. Doesn't prevent the fault, shortens it to seconds. Needs a TV update.
4. *"Home screen manager" apps (Launcher Manager, Projectivy's override, Button Mapper)* – on Google TV they use the SAME
   trick as our helper (an Accessibility service that catches Home), and TCL owners report the same thing with them
   (service switched off, Home back to the stock launcher). No gain, and one more app for Safety Guard to close.
5. *Round2 as the TV's only home screen (stock launcher disabled by ADB)* – ruled out in October: on Google TV disabling the
   stock home starts a recovery loop (`round2tv.ps1 launcherforce` refuses for that reason). Some people report it working on
   TCL sets; not worth a bricked room TV.

Known leftovers, harmless (not cleaned up to avoid a TV update for nothing): `HomeGuard` still carries the removed
"let go of the buttons when late" switch (`LAG_MS`, `keysOn`/`setKeys`); `web/index.html` has Samsung/Tizen app ids and two
unused functions (`nZoom`, `surface`); the TVs still tell **Make** directly when a guest OKs "Loot dropped"
(`ACK_URL` in `web/index.html`, `FoodAlerts.java`, `round2d.sh`) – to move behind the engine with the rest of the food menu.

## Other TV brands

- **TCL, Sony and other Google TV / Android TV sets:** this app, as above.
- **Samsung (Tizen):** the menu already has Samsung app IDs, but it must be packaged as a signed Tizen web app. See [CleanFrame](https://github.com/nthnclrk/CleanFrame), which this project uses as its reference for remote navigation and device handling.
- **LG (webOS):** `round2-home.ipk`, built from the same menu with every release. See [LG TVs](#lg-tvs-webos) below.

## LG TVs (webOS)

Scarlett, Vale and Bella have LG TVs. They run the same menu as the other rooms, packaged as an LG app. LG doesn't let an app replace its home screen, so Round2 Home is an app you open (see "Getting guests to it" below).

**Rooted LG TVs (recommended):** if the TV has Homebrew Channel (rooted), skip the Developer Mode setup below and use [Rooted LG TVs](#rooted-lg-tvs) instead: no timer, no PC, and the TV opens Round2 Home by itself.

**One-time setup per TV, not rooted** (about 20 minutes):

1. On a computer, create a free account at [webostv.developer.lge.com](https://webostv.developer.lge.com) (Sign in > Create account). **Each LG TV needs its own account**: signing a second TV into the same account switches Developer Mode off on the first one (and removes Round2 Home from it). If LG accepts it, Gmail's `+` trick gives you separate addresses, e.g. `you+scarlett@gmail.com`.
2. On the TV, open **LG Content Store**, search **Developer Mode**, install it and open it. Sign in with that account, switch **Dev Mode Status** on (the TV restarts), open the app again and switch **Key Server** on. Leave this screen up: it shows the TV's IP address and a passphrase.
3. On the Windows PC, install **webOS Dev Manager** from [its releases page](https://github.com/webosbrew/dev-manager-desktop/releases) (the `.msi` file). Open it, choose **Add device**, and type the TV's IP address and the passphrase.
4. Download `round2-home.ipk` from this repo's [latest release](https://github.com/donttelldadyet-prog/round2-tv-launcher/releases/latest). In Dev Manager, open **Apps**, click **Install**, and pick the file.
5. On the TV, open **Round2 Home** from the apps row and pick the room.

**Keep Developer Mode alive.** LG switches Developer Mode off when its timer runs out (1000 hours, about six weeks), and that removes Round2 Home from the TV. Dev Manager shows the time left on its Info page and has an **Extend** button (the Developer Mode app on the TV has one too). Extend it when you update the TVs, or at least once a month. If it does run out, repeat steps 2 to 5.

**Updating:** after a change to the menu, download the new `round2-home.ipk` and install it again from Dev Manager (step 4). Settings and the room choice are kept.

**Getting guests to it:** on LG's Home screen, move Round2 Home to the front of the apps row (press and hold OK on it, then **Move**). After opening Netflix or an HDMI input from Round2 Home, the remote's **Back** button returns to it. The **Home** button always opens LG's own home bar.

**What's different on LG:** HDMI ports open LG's own input apps; More apps lists the apps the TV allows Round2 Home to see; AirPlay is built into most LG TVs from 2018 on, so the AirPlay item only explains how to mirror. Event backgrounds download in the background like on the other TVs.

### Rooted LG TVs

With Homebrew Channel on the TV, Round2 Home installs and updates from the TV remote, has no Developer Mode timer, and a small helper makes the TV behave like the other rooms:

- switching the TV on opens Round2 Home (also with Quick Start+ on), and the guest's Options changes are reset;
- pressing **Home** anywhere – Netflix, an HDMI input, any app, or Round2 Home itself – opens Round2 Home's main menu;
- pressing **Home 3 times quickly** opens LG's own home screen (for staff: LG settings, the app list, Homebrew Channel).

**Setup, once per TV (with the remote):**

1. LG Settings > Support > Software Update: switch **Auto Update** off. An LG update can remove root and every homebrew app.
2. Open **Homebrew Channel** > Settings (gear, top right):
   - switch **Block system updates** on;
   - switch **Telnet** off, and leave **SSH Server** off unless you're using it. Both give full control of the TV to anyone on the shop Wi-Fi (SSH uses the password `alpine` until a key is added), and Round2 Home needs neither.
   - **Add repository**, type `https://donttelldadyet-prog.github.io/round2-tv-launcher/lg.json` and confirm.
3. Back in Homebrew Channel, pick **Round2 Home** > **Install**, then **Launch**, and pick the room. The helper sets itself up on that first start.
4. Unplug the TV for 10 seconds and plug it back in, so the start-up hook runs once.

Don't install LG's Developer Mode app on a rooted TV.

**Home button:** opens Round2 Home's main menu from anywhere, including from inside Round2 Home. Press **Home 3 times quickly** to get LG's own home screen (for staff, or if the menu freezes).

For this to be reliable, also install **LG Input Hook** from Homebrew Channel and open it once. Round2 Home then sets button `773` (Home) in it to run `sh /var/lib/webosbrew/round2/round2d.sh key`, so the TV never receives Home and LG's home bar can't take over. Without LG Input Hook, the helper only catches LG's home bar after it has opened, which isn't always reliable. If Round2 Home is removed, that setting falls back to opening LG's home. To undo, delete the `773` entry in LG Input Hook.

**Switches:** Options > Staff mode (PIN) > **Open when TV turns on** and **Home button** (OPENS ROUND2 / LG HOME). **Update app** in the same list installs the newest version from GitHub through Homebrew Channel; the menu closes and reopens by itself. Homebrew Channel also shows updates.

**To undo:** switch both off in Options, or delete `/var/lib/webosbrew/init.d/round2` over SSH and restart the TV. The helper's log is `/var/lib/webosbrew/round2/log.txt`.

How it works: `webos/service/round2d.sh` watches LG's power state and which app is in front (Luna `getPowerState` and `getForegroundAppInfo`). Round2 Home writes the start-up hook and switches through Homebrew Channel's root service (`org.webosbrew.hbchannel.service/exec`). The build publishes `manager/lg.json` (the Homebrew Channel listing) with every release.

## Notes

- **TV screensaver on the menu** (Staff tools › TV screensaver on the menu, default OFF = kept away, 31 Oct 2026):
  Android: `MainActivity.applyAwake` sets `FLAG_KEEP_SCREEN_ON` while the menu is in front (no Daydream/screensaver, no screen-off timer);
  LG (rooted): the helper's `watch_saver` subscribes to `com.webos.service.tvpower/power/registerScreenSaverRequest` and answers
  `responseScreenSaverRequest` with `ack:false` while Round2 Home is in front (flag file `saverblock.off` = let the TV decide).
  Both let go after 3 hours without a remote press on the menu (Android: key time in the app; LG: the menu writes `menukey`),
  so a TV left on overnight still goes to its screensaver and sleeps. Apps (Netflix, HDMI) are never touched.

- The signing key is in this repo on purpose so builds stay installable over each other. Anyone with the key could build an update, but installing it still needs adb access to the TV, which `lockdown` turns off.
- Background videos and fonts are bundled in the app, so the menu looks right without internet. Rain and menu sounds are generated on the TV; event backgrounds and uploaded ambience sounds (Theme manager › Sounds) are downloaded in the background.
- Useful toolkit commands: `tizentube` (installs TizenTube from its GitHub releases), `airplay` (PhairPlay), `perf` (measures how smooth the menu is), `status`, `monitor`, `undo`.

## Working on this with Claude

Point Claude at this repo and the website repo. A good opening message: "Read the README in donttelldadyet-prog/round2-tv-launcher. I want to change …".

> **Booking times:** a SimplyBook booking ends 15 min after the guest's session (cleaning). Guest-facing timing (wrap-up / time's up messages) uses the session end. See [docs/booking-times.md](docs/booking-times.md).

## How Round2's automation fits together (read first) – updated 14 Nov 2026 (the copy in round2sg-home `README.md` is the fuller one)

**Rule: Cloudflare first, Make.com last.** Make has a hard monthly budget (10,000 operations, shared by everything), so
nothing that runs often, polls, or waits may live in Make. Anything fast or frequent runs in the **Round2 engine on
Cloudflare** (free, instant). Make only does the few jobs that need its Google connections, and only when something real
happened (a paid order). Pages must never poll Make, and Make webhook addresses must not appear in public pages – they
go through the engine.

**The Round2 engine** = Cloudflare Worker `round2-book` (`https://round2-book.donttelldadyet.workers.dev`), source
`worker/round2-book.js` in **round2sg-home** (branch `main`). One Durable Object (`HoldBook`) holds its
state (SQLite) and wakes itself with alarms. Deploy = upload that file through the Cloudflare API with `keep_bindings`
(see round2sg-home `HANDOFF.md`). Secrets live only in Cloudflare – the full list of names is in round2sg-home `README.md`.

| Job | Where it runs | Notes |
|---|---|---|
| Booking page (`slots/`): free times, prices, holds, HitPay, writing into SimplyBook | Engine | SimplyBook is the calendar. Bookings end 15 min after the session (cleaning) – `docs/booking-times.md` |
| Room food menu (`menu/`): pricing check, HitPay payment, payment check | Engine | Guests pay live (`HITPAY_LIVE_*`), test tools always the sandbox – same as bookings; never swap the keys |
| Food order → room TV alert + kitchen Telegram slip | Engine | Instantly after payment |
| Food order → accounting sheet + Drive slip (kitchen phone prints it) | Make `[BACKEND] ROOM MENU PAID ORDER` | Called once per paid order by the engine |
| Telegram pickup button, Madd nightly settlement | Make (`[CONTROL] MADD PAYOUT TELEGRAM`, `[BACKEND] MADD NIGHTLY SETTLEMENT LOG`) | |
| Guest/Round2 TV messages: every page talks to the engine's `/gm` front door | Engine → Make `[BACKEND] GUEST MESSAGE LINKS` | Engine checks codes, caches, caps edits; Make keeps the message records |
| Message timer (send each message to its TV on time) | Engine (alarm, 1 min before) | Make's old 15-min timer is OFF |
| Vale ↔ Atlas mirror bookings | Engine (`mirrorOnSb`, since 11 Nov 2026) | Make's `[BACKEND] SYSTEM BLOCKS MIRROR ROOMS` is switched off (kept as fallback) |
| TVs ⇄ control centre (messages, OKs, food alerts, website stats) | Firebase Realtime Database | Pages listen live (EventSource); no Make |

Docs: round2-tv-launcher `docs/guest-messages.md` (front door, timer), `docs/booking-times.md`, `docs/site-stats.md`;
round2sg-home `HANDOFF.md`, `docs/own-booking-plan.md`.

**15 Dec 2026 – Scarlett (LG, webOS 10.3.2 / "webOS 25"): Home flashes LG's home, YouTube card said "Ads: Shown".**
1.0.293: the control centre's TV log request (gm `tvlog`, ask=1) now also sends the Diagnostics checks (`status_report` in
round2d.sh). Scarlett's: LG Input Hook 1.5.1 installed (app + service), keybinds.json 773 = our `round2d.sh key` command
(correct), but no inputhook process and no init.d entry for it (init.d holds only `round2`); every Home press in the helper
log is `front com.webos.app.home` → `open Round2 Home (home)` = the fallback path (LG's home opens first → the flash). The
webosbrew page for Input Hook says the app must be launched once before it works, then it persists across reboots – so the
hook isn't active on Scarlett now. YouTube: Homebrew "YouTube AdFree" 0.5.3 (vendor webosbrew.org) in /media/developer;
the menu's own getAppInfo check didn't see it on this webOS – 1.0.293 also checks as root (luna-send + the appinfo.json).
Also seen: our helper deletes Homebrew's `webosbrew_failsafe` flag while the boot scripts run (it logs "Homebrew was in
failsafe mode" on normal boots) – to look at.


## Vale (LG) – Magic Remote can't pair: the TV's IR receiver is broken (29–30 Dec 2026)
- LG pairs a Magic Remote only after the TV gets the remote's IR signal, so with a dead IR receiver the normal wheel press does nothing.
- Found on Vale (webOS 10.3.2) via helper 1.0.294–1.0.298 (read-only probe in the remote log + guarded `rcu` call, engine staff
  `tvlog` with `rcu`=method, `p`=payload with ' for ", `n`=replies): the Magic Remote service is `com.webos.service.mrcu`
  (/usr/sbin/lginput2). `isPaired` / `getConnectionStatus` → **Not Paired**, not connected. `test/getAdapterStatus` → Bluetooth
  powered, pairable, discoverable, discovering. `startPairing` and `test/startPairing` answer **"Invalid Parameter"** with `{}`,
  `{"subscribe":true}`, `{"type":"ble"}`, `{"deviceType":"mrcu"}`; `test/startDiscovery {}` is accepted but the MR23GA (owner held
  Home+Settings, pressed the wheel) did not pair. LG's own apps don't contain the literal call (search removed in 1.0.299 – took 2 min
  and held the helper; a log request must stay quick).
- Lesson: never put a whole-filesystem search in the log request – it runs inside the helper loop (Vale needed 2 wall restarts).
- Real fix: replace the TV's IR receiver board (small board with the power button/LED). Until then the ThinQ app or a USB/BT keyboard.
- **30 Dec 12:40am–1:10am (helper 1.0.300–1.0.301, rcu can now also call `bluetooth/...` → com.webos.service.bluetooth2):**
  `bluetooth/adapter/startDiscovery` + `bluetooth/device/getStatus` found the remote as **"LGE MR23" 00:00:00:4d:61:0b** (BLE).
  `bluetooth/adapter/pair {"address","subscribe":true}` → endPairing, device **paired: true** (GATT connected; the remote's light
  now stays on while a button is held = it thinks it's paired). But the Magic Remote service never took it: `isPaired` / 
  `getConnectionStatus` stay "Not Paired"/not connected; `test/pair {address,subscribe}` and `hid/connect {address}` answer
  returnValue true and change nothing; a TV restart keeps the bond but no connection. `startPairing` / `test/startPairing` still
  "Invalid Parameter" (also with `address`). lginput2 has no JSON schema strings (json-c); setting names still unknown.
  The BT device list also holds guests' phones paired in the past – don't copy it anywhere.
- **✅ FIXED 30 Dec 1:52am – recipe that re-pairs an LG Magic Remote with NO IR (helper 1.0.301+, engine 95e08db3+):**
  1. On the remote: hold Home + Settings (MR23; older: Home + Back) 5 s until it blinks, then press the wheel every ~2 s.
  2. `tvlog` rcu `bluetooth/adapter/startDiscovery {}` then `bluetooth/device/getStatus {'subscribe':true}` n=4 → find "LGE MRxx" + address.
  3. `bluetooth/adapter/pair {'address':'<addr>','subscribe':true}` n=2 → `"request":"endPairing"` (still pressing the wheel).
  4. `bluetooth/hid/connect {'address':'<addr>'}` → "Already connected" = good. Check `getConnectionStatus` → connected:true,
     isBleRemocon:true. (Vale's MR23 = 00:00:00:4d:61:0b – its normal address since 20 Jul, not damaged.)
  What did NOT work: mrcu startPairing / test/startPairing (no single setting accepted – 7,636 tried on the TV by rcu
  `findkeys`), mrcu test/pair, mrcu hid/connect, restarting the TV. Unpair cause on 29 Dec 21:56: the remote's own
  Back-combo (pairing_history "UNPAIR(KEY_BACK)") – a guest/staff holding Back + another key.
- **Staff tools › "Re-pair Magic Remote" (LG, rooted; TV 1.0.306, 30 Dec 2am, owner):** the recipe above as one button. Staff hold
  Home + Settings 5 s until the remote blinks, press OK on the item (with the LG ThinQ phone app if the remote is dead), then press
  the remote's wheel every 2 s. Helper `round2d.sh rcpair`: scan up to 75 s for "LGE MR…/LG MR…/MRnn", pair, connect as input,
  check `getConnectionStatus`, retry once; progress lines in /var/lib/webosbrew/round2/rcpair.txt, shown as toasts. Only OK starts it.
