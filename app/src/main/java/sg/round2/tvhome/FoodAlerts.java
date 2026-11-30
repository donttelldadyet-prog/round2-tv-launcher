package sg.round2.tvhome;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Food order alerts for this room's TV.
 *
 * Make.com writes to this room's node in Firebase (FB_URL below) when an order is paid ("received") and when
 * Madd Pizza taps "Food is at the pickup point" in Telegram ("ready"). This service keeps one
 * connection to that topic open and shows the alert:
 *  - Round2 Home in front: the menu shows it in its own style (window.r2Food).
 *  - another app in front (Netflix, the PlayStation input): a card drawn over it, if Round2 Home
 *    may draw over other apps (round2tv.ps1 alerts switches that on); otherwise a plain toast.
 * A "ready" alert comes back once after 5 minutes, and again on the menu, until a guest presses OK.
 *
 * The topic name is r2-<FOOD_ALERT_KEY>-<room>. The key is a GitHub Actions secret, so it isn't
 * in the public code; without it the service does nothing. It reads only this room's topic.
 */
public class FoodAlerts extends Service {

    private static final String PREFS = "food";
    private static final long REPEAT_MS = 5 * 60_000;
    private static final long RECEIVED_SHOW_MS = 20_000, READY_SHOW_MS = 45_000;

    private static volatile HttpURLConnection live, liveMsg;
    private static volatile FoodAlerts inst;
    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile boolean running;
    private View card;

    /* ---------- for the menu (Bridge) and the receivers ---------- */

    static boolean enabled() { return BuildConfig.FOOD_ALERT_KEY != null && BuildConfig.FOOD_ALERT_KEY.length() >= 12; }

    /* Kai 30 Nov (crash report): every startForegroundService() – also for a service that is already running – must be
       answered by startForeground() within 10 s, or Android kills the WHOLE app ("did not then call startForeground").
       TCL's freezer had made the running service lose its foreground state; the next call from onResume crashed the menu.
       So: don't ask again while it runs, and answer every start with startForeground. */
    static void start(Context c) {
        if (!enabled()) return;
        if (inst != null) return;   // already running (see above)
        try {
            Intent i = new Intent(c, FoodAlerts.class);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
        } catch (Exception ignored) { }
    }

    /** The menu tells us the room (topic name), and its colours for the card. */
    static void setRoom(Context c, String room, String color, String ink) {
        if (room == null || !room.matches("[a-z]{2,20}")) return;
        SharedPreferences p = prefs(c);
        boolean changed = !room.equals(p.getString("room", ""));
        p.edit().putString("room", room).putString("color", color == null ? "" : color).putString("ink", ink == null ? "" : ink).apply();
        if (changed) { drop(); }
        start(c);
    }

    /** The Round2 menu came to the front: drop the card drawn over other apps (the menu shows its own). */
    /** Round2 Home went to the background (an app, an HDMI input, standby): a message still waiting for OK
     *  becomes a small banner straight away. */
    static void menuLeft() {
        final FoodAlerts s = inst;
        if (s != null && prefs(s).getString("msg", null) != null) mlog(s, "menu left (paused) with a message waiting");
        if (s != null) s.main.postDelayed(new Runnable() { @Override public void run() { s.main.removeCallbacks(s.msgTick); s.main.post(s.msgTick); } }, 700);
    }

    /* TV switched on: a message that came while the screen was off shows now */
    private final android.content.BroadcastReceiver screenOn = new android.content.BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { main.removeCallbacks(msgTick); main.postDelayed(msgTick, 4_000); main.post(heartbeat); }
    };
    /* Screen off/asleep (owner, 3 Nov): Sony keeps the app running in standby, so the control centre saw it "online" forever.
       Tell it straight away when the screen goes off; the heartbeat carries "pw" = Active / Suspend like the LGs. */
    private final android.content.BroadcastReceiver frontRx = new android.content.BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { HomeWatch.seen(i.getStringExtra("p")); }
    };
    private final android.content.BroadcastReceiver screenOff = new android.content.BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { main.post(heartbeat); }
    };
    String power() {
        try { return ((android.os.PowerManager) getSystemService(POWER_SERVICE)).isInteractive() ? "Active" : "Suspend"; }
        catch (Exception e) { return "Active"; }
    }

    static void menuInFront() { menuInFront("resume"); }
    static void menuInFront(String how) {
        final FoodAlerts s = inst;
        if (s == null) return;
        if (s.card != null && s.msgCardId != null) mlog(s, s.msgCardId + " back on the menu (" + how + "): small banner off, big banner next");
        s.main.post(new Runnable() { @Override public void run() { s.hideCard(); } });
        /* a message still waiting for OK (e.g. its small banner was up and the guest pressed Home instead of OK) comes
           back straight away as the big banner on the home screen, not at the next 5-minute reminder. If the menu is
           still loading, MainActivity holds it until the page is ready. */
        s.main.postDelayed(new Runnable() { @Override public void run() { s.main.removeCallbacks(s.msgTick); s.main.post(s.msgTick); } }, 1500);
    }

    /** A guest pressed OK on a "ready" alert: stop reminding. */
    static void seen(Context c, String no) {
        SharedPreferences p = prefs(c);
        if (no != null && no.equals(p.getString("pendingNo", ""))) p.edit().remove("pending").remove("pendingNo").apply();
        sendAcks(c);
    }

    /* ---------- "the room has seen it": a reply under the order in the Telegram group ---------- */
    static final String ACK_URL = "https://hook.eu1.make.com/ks522ziapwremxa35kdtan6h6l1oxe17";

    /** Remembers a "ready" order the guests haven't pressed OK on yet (its order reference). */
    private static void addUnacked(Context c, String ref) {
        if (ref == null || !ref.startsWith("R2-")) return;
        try {
            SharedPreferences p = prefs(c);
            org.json.JSONArray a = new org.json.JSONArray(p.getString("unacked", "[]")), out = new org.json.JSONArray();
            long now = System.currentTimeMillis();
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.optJSONObject(i);
                if (o != null && !ref.equals(o.optString("ref")) && now - o.optLong("at") < 3 * 3600_000L) out.put(o);
            }
            out.put(new JSONObject().put("ref", ref).put("at", now));
            while (out.length() > 6) out.remove(0);
            p.edit().putString("unacked", out.toString()).apply();
        } catch (Exception ignored) { }
    }

    /** OK pressed on a "ready" alert: tells Make.com about every order waiting at the pickup point for this room
     *  (a room with two orders gets both confirmed). Make.com replies under each order's message in Telegram. */
    private static void sendAcks(Context c) {
        final SharedPreferences p = prefs(c);
        final String list = p.getString("unacked", "[]"), room = p.getString("room", "");
        p.edit().putString("unacked", "[]").apply();
        if (!enabled() || "[]".equals(list)) return;
        new Thread(new Runnable() { @Override public void run() {
            try {
                org.json.JSONArray a = new org.json.JSONArray(list);
                for (int i = 0; i < a.length(); i++) {
                    String ref = a.getJSONObject(i).optString("ref");
                    String body = "ref=" + java.net.URLEncoder.encode(ref, "UTF-8") + "&room=" + java.net.URLEncoder.encode(room, "UTF-8")
                            + "&k=" + java.net.URLEncoder.encode(BuildConfig.FOOD_ALERT_KEY, "UTF-8");
                    for (int tryNo = 0; tryNo < 2; tryNo++) {
                        HttpURLConnection h = null;
                        try {
                            h = (HttpURLConnection) new URL(ACK_URL).openConnection();
                            h.setConnectTimeout(15_000); h.setReadTimeout(15_000);
                            h.setDoOutput(true); h.setRequestMethod("POST");
                            h.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
                            h.getOutputStream().write(body.getBytes("UTF-8"));
                            if (h.getResponseCode() < 500) break;
                        } catch (Exception e) { sleep(3000); }
                        finally { if (h != null) h.disconnect(); }
                    }
                }
            } catch (Exception ignored) { }
        } }, "food-ack").start();
    }

    /** The "ready" alert nobody has confirmed yet (JSON), or null. */
    static String pending(Context c) {
        SharedPreferences p = prefs(c);
        String j = p.getString("pending", null);
        if (j == null) return null;
        if (System.currentTimeMillis() - p.getLong("pendingAt", 0) > 2 * 3600_000L) { p.edit().remove("pending").remove("pendingNo").apply(); return null; }
        return j;
    }

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences(PREFS, MODE_PRIVATE); }
    private static void drop() {
        HttpURLConnection c = live; if (c != null) try { c.disconnect(); } catch (Exception ignored) { }
        HttpURLConnection m = liveMsg; if (m != null) try { m.disconnect(); } catch (Exception ignored) { }
    }

    /* ---------- the service ---------- */

    @Override public IBinder onBind(Intent i) { return null; }

    @Override
    public void onCreate() {
        super.onCreate();
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            NotificationChannel ch = new NotificationChannel("food", "Round2 food alerts", NotificationManager.IMPORTANCE_MIN);
            ch.setShowBadge(false);
            if (nm != null) nm.createNotificationChannel(ch);
            b = new Notification.Builder(this, "food");
        } else {
            b = new Notification.Builder(this).setPriority(Notification.PRIORITY_MIN);
        }
        b.setSmallIcon(R.drawable.icon).setContentTitle("Round2 food alerts").setContentText("Shows when your order is ready").setOngoing(true);
        fgNote = b.build();
        try { startForeground(4403, fgNote); } catch (Exception ignored) { }
        if (!enabled()) { stopSelf(); return; }
        inst = this;
        running = true;
        Clock.load(this);
        new Thread(() -> { while (running) { Clock.sync(FoodAlerts.this); try { Thread.sleep(30 * 60_000L); } catch (InterruptedException e) { return; } } }, "engine-clock").start();
        new Thread(this::listen, "food-alerts").start();
        new Thread(this::listenMsg, "room-messages").start();
        main.post(msgTick);   // a message waiting from before a restart
        main.postDelayed(lootAgain, REPEAT_MS);   // Loot dropped not OK'd before a restart: reminders carry on (overnight review 5 Nov)
        main.post(heartbeat);   // check-in for the control centre (On the TVs now)
        /* Kai (TCL): the Home-button helper ON but not running after an update or a kill → restart it (UpdateReceiver.guardCheck) */
        main.postDelayed(new Runnable() { @Override public void run() { UpdateReceiver.guardCheck(FoodAlerts.this, "start-up +20 s"); } }, 20_000);
        main.postDelayed(new Runnable() { @Override public void run() { UpdateReceiver.guardCheck(FoodAlerts.this, "start-up +60 s"); } }, 60_000);
        main.postDelayed(cmdPoll, 30_000);   // "Update now" from the control centre
        try { registerReceiver(screenOn, new android.content.IntentFilter(Intent.ACTION_SCREEN_ON)); } catch (Exception ignored) { }
        try {   /* the app in front, from the Accessibility helper's own process (5 Nov) */
            android.content.IntentFilter ff = new android.content.IntentFilter(HomeWatch.FRONT);
            if (Build.VERSION.SDK_INT >= 33) registerReceiver(frontRx, ff, Context.RECEIVER_NOT_EXPORTED); else registerReceiver(frontRx, ff);
        } catch (Exception ignored) { }
        try { registerReceiver(screenOff, new android.content.IntentFilter(Intent.ACTION_SCREEN_OFF)); } catch (Exception ignored) { }
    }

    private Notification fgNote;
    @Override public int onStartCommand(Intent i, int flags, int id) {
        try { if (fgNote != null) startForeground(4403, fgNote); } catch (Exception ignored) { }   // answer every start (Kai 30 Nov)
        return START_STICKY;
    }

    static String lanIp() {
        try {
            for (java.net.NetworkInterface ni : java.util.Collections.list(java.net.NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (java.net.InetAddress a : java.util.Collections.list(ni.getInetAddresses()))
                    if (a instanceof java.net.Inet4Address && a.isSiteLocalAddress()) return a.getHostAddress();
            }
        } catch (Exception ignored) { }
        return "";
    }

    /* Check-in: every 5 minutes /r2/<key>/<room>/helper = {t, tv, v}. The control centre shows a TV as offline when it
       hasn't checked in for 12 minutes (the app was stopped, no network, or the TV is off). */
    private final Runnable heartbeat = new Runnable() {
        @Override public void run() {
            main.removeCallbacks(this);
            final String room = prefs(FoodAlerts.this).getString("room", "");
            if (enabled() && !room.isEmpty()) new Thread(new Runnable() { @Override public void run() {
                HttpURLConnection h = null;
                try {
                    h = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/helper.json").openConnection();
                    h.setConnectTimeout(15_000); h.setReadTimeout(15_000);
                    h.setDoOutput(true); h.setRequestMethod("PUT");
                    h.setRequestProperty("Content-Type", "application/json");
                    JSONObject o = new JSONObject().put("t", new JSONObject().put(".sv", "timestamp")).put("tv", "android").put("v", BuildConfig.VERSION_NAME);
                    if (!HomeWatch.nowFront.isEmpty()) o.put("front", HomeWatch.nowFront).put("frontAt", HomeWatch.nowFrontAt);   /* what's on screen (2 Nov) */
                    o.put("ru", remoteAllowed(FoodAlerts.this));
                    o.put("pw", power());   /* screen on / asleep (3 Nov) */
                    String ip = lanIp(); if (!ip.isEmpty()) o.put("ip", ip);   /* its address on the shop network – the PC toolkit's "connect kai" reads it (15 Nov) */
                    try { org.json.JSONArray ex = exits(); if (ex.length() > 0) o.put("exits", ex); } catch (Exception ignored) { }   /* why a part of the app last stopped (6 Nov) */
                    o.put("hg", UpdateReceiver.guardState(FoodAlerts.this));   /* the Home-button helper: on / on-stopped / off (+np = no permission to restart) – 20 Nov */
                    h.getOutputStream().write(o.toString().getBytes("UTF-8"));
                    h.getResponseCode();
                } catch (Exception ignored) { }
                finally { if (h != null) h.disconnect(); }
            } }, "heartbeat").start();
            UpdateReceiver.guardCheck(FoodAlerts.this, "check-in");
            main.postDelayed(this, 5 * 60_000L);
        }
    };

    /* Remote updates (owner, 2 Nov): the control centre's "Update now" (sent by the engine only when this TV is online and
       its room has no session now or within 10 min) writes /r2/<key>/<room>/cmd = {"id","do":"update","at"}. Android below
       12 can't install without someone pressing Install, and an Install screen must never pop up in front of guests, so
       here it only CHECKS: a newer version → /update {state:"ready"}, and staff install it from Staff tools › Update app. */
    static boolean remoteAllowed(Context c) { return c.getSharedPreferences("r2home", MODE_PRIVATE).getBoolean("remoteUpd", true); }
    private void putUpdate(String room, String state, String v) {
        HttpURLConnection h = null;
        try {
            h = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/update.json").openConnection();
            h.setConnectTimeout(15_000); h.setReadTimeout(15_000); h.setDoOutput(true); h.setRequestMethod("PUT");
            h.setRequestProperty("Content-Type", "application/json");
            h.getOutputStream().write(new JSONObject().put("state", state).put("v", v).put("t", new JSONObject().put(".sv", "timestamp")).toString().getBytes("UTF-8"));
            h.getResponseCode();
        } catch (Exception ignored) { }
        finally { if (h != null) h.disconnect(); }
    }
    private final Runnable cmdPoll = new Runnable() {
        @Override public void run() {
            main.removeCallbacks(this);
            final String room = prefs(FoodAlerts.this).getString("room", "");
            if (enabled() && !room.isEmpty()) new Thread(new Runnable() { @Override public void run() {
                /* the control centre's TVs › Refresh (owner, 5 Nov: "refresh doesn't really refresh"): /ping = {t} → check in now */
                HttpURLConnection p = null;
                try {
                    p = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/ping.json").openConnection();
                    p.setConnectTimeout(15_000); p.setReadTimeout(15_000);
                    java.io.InputStream pin = p.getInputStream(); java.io.ByteArrayOutputStream pb = new java.io.ByteArrayOutputStream(); byte[] pbuf = new byte[512]; int pn;
                    while ((pn = pin.read(pbuf)) > 0) pb.write(pbuf, 0, pn);
                    String pt = pb.toString("UTF-8").trim();
                    if (!pt.isEmpty() && !"null".equals(pt)) {
                        long t = new JSONObject(pt).optLong("t", 0);
                        if (t > prefs(FoodAlerts.this).getLong("pingDone", 0) && Math.abs(Clock.now() - t) < 3 * 60_000L) { prefs(FoodAlerts.this).edit().putLong("pingDone", t).apply(); main.post(heartbeat); }
                    }
                } catch (Exception ignored) { }
                finally { if (p != null) p.disconnect(); }
                HttpURLConnection h = null;
                try {
                    h = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/cmd.json").openConnection();
                    h.setConnectTimeout(15_000); h.setReadTimeout(15_000);
                    java.io.InputStream in = h.getInputStream(); java.io.ByteArrayOutputStream b = new java.io.ByteArrayOutputStream(); byte[] buf = new byte[2048]; int n;
                    while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
                    String t = b.toString("UTF-8").trim();
                    if (t.isEmpty() || "null".equals(t)) return;
                    JSONObject c = new JSONObject(t); String id = c.optString("id", "");
                    if (id.isEmpty() || id.equals(prefs(FoodAlerts.this).getString("cmdDone", ""))) return;
                    prefs(FoodAlerts.this).edit().putString("cmdDone", id).apply();
                    if (Math.abs(Clock.now() - c.optLong("at", 0)) > 10 * 60_000L || !"update".equals(c.optString("do"))) return;
                    final Updater u = new Updater(FoodAlerts.this);
                    if (!remoteAllowed(FoodAlerts.this)) { putUpdate(room, "locked", u.current()); return; }
                    putUpdate(room, "checking", u.current());
                    u.check(new Updater.Report() { @Override public void report(final JSONObject o) {
                        new Thread(new Runnable() { @Override public void run() {
                            String st = o.optString("state");
                            if ("available".equals(st)) putUpdate(room, "ready", o.optString("latest"));
                            else if ("latest".equals(st)) putUpdate(room, "uptodate", u.current());
                            else putUpdate(room, "failed", "couldn't reach GitHub");
                        } }).start();
                    } });
                } catch (Exception ignored) { }
                finally { if (h != null) h.disconnect(); }
            } }, "cmd-poll").start();
            main.postDelayed(this, 30_000L);
        }
    };

    /** a check-in now (the app in front changed), at most every 20 s */
    private static long lastBeatSoon = 0;
    /* Why the app's processes last ended – the menu, and the Home-button helper (":guard"): out of memory, crashed, froze
       (ANR), killed by the system… Android 11+ keeps this. Owner, 6 Nov: Kai's helper stopped mid-film and nobody could
       say why. Newest first, the last 4, times on the engine clock's scale (device time + offset). */
    private org.json.JSONArray exits() throws Exception {
        org.json.JSONArray a = new org.json.JSONArray();
        if (Build.VERSION.SDK_INT < 30) return a;
        android.app.ActivityManager am = (android.app.ActivityManager) getSystemService(ACTIVITY_SERVICE);
        java.util.List<android.app.ApplicationExitInfo> L = am.getHistoricalProcessExitReasons(getPackageName(), 0, 4);
        long off = Clock.now() - System.currentTimeMillis();
        for (android.app.ApplicationExitInfo x : L) {
            String why;
            switch (x.getReason()) {
                case android.app.ApplicationExitInfo.REASON_LOW_MEMORY: why = "low memory"; break;
                case android.app.ApplicationExitInfo.REASON_CRASH: why = "crashed"; break;
                case android.app.ApplicationExitInfo.REASON_CRASH_NATIVE: why = "crashed (native)"; break;
                case android.app.ApplicationExitInfo.REASON_ANR: why = "froze (ANR)"; break;
                case android.app.ApplicationExitInfo.REASON_SIGNALED: why = "killed (signal)"; break;
                case android.app.ApplicationExitInfo.REASON_USER_REQUESTED: why = "stopped (force stop / update)"; break;
                case android.app.ApplicationExitInfo.REASON_PERMISSION_CHANGE: why = "permission change"; break;
                case android.app.ApplicationExitInfo.REASON_DEPENDENCY_DIED: why = "a part it needs stopped"; break;
                case android.app.ApplicationExitInfo.REASON_OTHER: why = "stopped by the system"; break;
                case android.app.ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE: why = "used too much"; break;
                case android.app.ApplicationExitInfo.REASON_EXIT_SELF: why = "closed itself"; break;
                default: why = "reason " + x.getReason();
            }
            String proc = String.valueOf(x.getProcessName()).replace(getPackageName(), "");
            String d = x.getDescription() == null ? "" : x.getDescription().replaceAll("\\s+", " ");
            if (d.length() > 80) d = d.substring(0, 80);
            a.put(new JSONObject().put("p", proc.isEmpty() ? "menu" : proc.replace(":", "")).put("why", why).put("t", x.getTimestamp() + off).put("d", d));
        }
        return a;
    }

    static void beatSoon() {
        final FoodAlerts f = inst; long n = System.currentTimeMillis();
        if (f == null) return;
        if (n - lastBeatSoon < 20_000) { f.main.removeCallbacks(f.heartbeat); f.main.postDelayed(f.heartbeat, 20_000 - (n - lastBeatSoon)); return; }   /* don't lose the latest change */
        lastBeatSoon = n; f.main.post(f.heartbeat);
    }

    @Override
    public void onDestroy() { try { unregisterReceiver(frontRx); } catch (Exception ignored) { } try { unregisterReceiver(screenOn); } catch (Exception ignored) { } try { unregisterReceiver(screenOff); } catch (Exception ignored) { } if (inst == this) inst = null; running = false; drop(); main.removeCallbacksAndMessages(null); hideCard(); super.onDestroy(); }

    /** The Firebase Realtime Database that carries the alerts. Make.com writes each alert to
     *  /r2/<key>/<room>/last; every TV streams its own room's node (Server-Sent Events). */
    static final String FB_URL = "https://round2-tv-default-rtdb.asia-southeast1.firebasedatabase.app";

    private void listen() {
        long wait = 5_000;
        while (running) {
            String room = prefs(this).getString("room", "");
            if (room.isEmpty() || !FB_URL.startsWith("https://")) { sleep(20_000); continue; }
            HttpURLConnection c = null;
            try {
                URL u = new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/last.json");
                c = (HttpURLConnection) u.openConnection();
                c.setConnectTimeout(15_000);
                c.setReadTimeout(120_000);   // Firebase sends a keep-alive every 30 s
                c.setRequestProperty("Accept", "text/event-stream");
                c.setRequestProperty("User-Agent", "Round2Home-Android");
                c.setInstanceFollowRedirects(true);
                live = c;
                BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
                wait = 5_000;
                String line, event = "";
                while (running && (line = r.readLine()) != null) {
                    if (!room.equals(prefs(this).getString("room", ""))) break;   // room changed: reconnect
                    if (line.startsWith("event:")) event = line.substring(6).trim();
                    else if (line.startsWith("data:") && "put".equals(event)) handleEvent(line.substring(5).trim());
                    else if (line.startsWith("data:") && ("cancel".equals(event) || "auth_revoked".equals(event))) break;
                }
            } catch (Exception ignored) {
            } finally {
                live = null;
                if (c != null) try { c.disconnect(); } catch (Exception ignored) { }
            }
            if (running) { sleep(wait); wait = Math.min(wait * 2, 60_000); }
        }
    }

    /** One Firebase "put": {"path":"/","data":{"type":"ready","no":"231025","items":"...","ref":"R2-...","t":1793...}}.
     *  On every (re)connect Firebase sends the current value first; "t" (server time) tells new from already seen. */
    private void handleEvent(String raw) {
        try {
            JSONObject ev = new JSONObject(raw);
            if (!"/".equals(ev.optString("path"))) return;
            JSONObject d = ev.optJSONObject("data");
            if (d == null) return;
            long t = d.optLong("t", 0);
            if (t <= prefs(this).getLong("since", 0)) return;                // already shown
            prefs(this).edit().putLong("since", t).apply();
            String type = d.optString("type");
            long age = Clock.now() / 1000 - t / 1000;
            if ("received".equals(type) && age > 180) return;            // old news after a reconnect
            if ("ready".equals(type) && age > 3600) return;
            if (!"received".equals(type) && !"ready".equals(type)) return;
            String items = d.optString("items");
            JSONObject p = new JSONObject().put("type", type).put("no", d.optString("no"))
                    .put("items", items.length() > 300 ? items.substring(0, 300) : items);
            if (d.optString("ref").startsWith("R2-")) p.put("ref", d.optString("ref"));
            final String json = p.toString();
            if ("ready".equals(type)) {
                addUnacked(this, p.optString("ref", null));
                prefs(this).edit().putString("pending", json).putString("pendingNo", p.optString("no")).putLong("pendingAt", System.currentTimeMillis()).apply();
                final String no = p.optString("no");
                main.postDelayed(new Runnable() { @Override public void run() {
                    String still = pending(FoodAlerts.this);
                    if (still == null || !no.equals(prefs(FoodAlerts.this).getString("pendingNo", ""))) return;   // OK pressed
                    if (!(card != null && no.equals(foodCardNo))) show(still, true);   // not on screen (e.g. the TV was off): again
                    main.postDelayed(this, REPEAT_MS);
                } }, REPEAT_MS);
            }
            main.post(new Runnable() { @Override public void run() { show(json, false); } });
        } catch (Exception ignored) { }
    }

    /* ---------- showing it ---------- */

    private void show(String json, boolean reminder) {
        if (MainActivity.showFood(json)) return;                         // Round2 Home is in front: the menu shows it
        JSONObject p;
        try { p = new JSONObject(json); } catch (Exception e) { return; }
        boolean ready = "ready".equals(p.optString("type"));
        String tag = "ORDER #" + p.optString("no") + (reminder ? " \u00B7 REMINDER" : "");
        String title = ready ? "LOOT DROPPED" : "ORDER LOCKED IN";
        String text = ready ? "It\u2019s at the drop zone \u2014 the rack right outside the entrance. Grab it while it\u2019s hot!"
                            : "Madd Pizza is firing it up. We\u2019ll ping you here when it lands.";
        if (Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(this)) {
            try { Toast.makeText(this, title + "\n" + text, Toast.LENGTH_LONG).show(); } catch (Exception ignored) { }
            return;
        }
        // Loot dropped: stays until OK (owner, 31 Oct 2026); the same order already up: leave it, no flashing again
        if (ready && card != null && p.optString("no").equals(foodCardNo)) return;
        showCard(tag, title, text, p.optString("items"), ready ? 0 : RECEIVED_SHOW_MS, p.optString("no"), ready);
        if (ready) foodCardNo = p.optString("no");
    }
    private String foodCardNo;   // the Loot dropped card on screen, if any

    private int dp(float v) { return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()); }

    private int colour(String hex, int fallback) { try { return Color.parseColor(hex); } catch (Exception e) { return fallback; } }

    /** A card in the menu's style, top right, over whatever is playing. It can't take remote presses. */
    /** Sizes in the menu's 1920-wide units, so the card looks the same on every TV whatever its density. */
    private float u = 1f;
    private TextView okLabel;
    private Runnable onOk;                    // a message's own OK action (acknowledged)
    private Runnable onLeft, onRight;         // a long message: ◀ ▶ turn its pages
    private boolean okLocked;                 // a long message before its last page: OK only points at ▶
    private String bangText = "!", okText = "[OK]  GOT IT";
    private String coinText = null;   /* "+N CREDITS ADDED": the coin that drops into the slot icon */
    private boolean pageTurn;
    private int px(float v) { return Math.round(v * u); }
    /** The menu's fonts (saved as TTF with the app's web files), so the card matches the menu; the TV's own if missing. */
    private Typeface fUi, fBold, fPix; private boolean fontsTried;
    private void fonts() {
        if (fontsTried) return; fontsTried = true;
        try { fUi = Typeface.createFromAsset(getAssets(), "fonts-native/chakra-500.ttf"); } catch (Exception ignored) { }
        try { fBold = Typeface.createFromAsset(getAssets(), "fonts-native/chakra-700.ttf"); } catch (Exception ignored) { }
        try { fPix = Typeface.createFromAsset(getAssets(), "fonts-native/pixel.ttf"); } catch (Exception ignored) { }
    }

    /** A card in the menu's style, top right, over whatever is playing: a room-coloured "!" that pops
     *  and wobbles, and a card that flashes in the room colour.
     *  While it is up it takes the remote: only OK closes it (on a "ready" card that counts as seen);
     *  ◀ ▶ turn a message's pages; Back and any other button just shake it and point at OK.
     *  Netflix gets no presses until it is closed, so a guest can't skip past it by accident. */
    private void showCard(String tag, String title, String text, String items, long ms, final String no, final boolean ready) {
        // this card's own settings (set just before by a message page), then back to the food-alert defaults
        final String bangNow = bangText, okNow = okText, coinNow = coinText; coinText = null;
        final Runnable okAct = onOk, leftAct = onLeft, rightAct = onRight;
        final boolean lockOk = okLocked;
        onOk = null; onLeft = null; onRight = null; okLocked = false; okText = "[OK]  GOT IT";
        hideCard();
        msgCardId = null; foodCardNo = null;   // whatever card was up is gone now (showMsgPage / show set it again)
        u = getResources().getDisplayMetrics().widthPixels / 1920f;
        final int room = colour(prefs(this).getString("color", ""), 0xFFF2C21B);
        final int ink = colour(prefs(this).getString("ink", ""), 0xFF0B0914);
        final int panel = 0xFF110E1A;

        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.HORIZONTAL);
        box.setClipChildren(false); box.setClipToPadding(false);
        box.setPadding(px(14), px(14), px(14), px(14));

        final TextView bang = new TextView(this);
        bang.setText(bangNow); bang.setGravity(Gravity.CENTER);
        final int iconRes = bangNow.startsWith("icon:") ? getResources().getIdentifier("msg_" + bangNow.substring(5), "drawable", getPackageName()) : 0;
        if (iconRes != 0) bang.setText("");
        paintBang(bang, iconRes, room, ink);
        bang.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(44));
        bang.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        LinearLayout.LayoutParams bl = new LinearLayout.LayoutParams(px(76), px(76));
        bl.rightMargin = px(10);
        TextView coin = null;
        if (coinNow != null) {   // the slot icon with a coin that drops into it (three times), like the home screen and LG
            android.widget.FrameLayout fl = new android.widget.FrameLayout(this);
            fl.setClipChildren(false); fl.setClipToPadding(false);
            fl.addView(bang, new android.widget.FrameLayout.LayoutParams(px(76), px(76)));
            coin = new TextView(this);
            coin.setText(coinNow); coin.setGravity(Gravity.CENTER); coin.setTextColor(0xFF5A3D00);
            coin.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(14)); coin.setTypeface(Typeface.DEFAULT_BOLD);
            android.graphics.drawable.GradientDrawable cg = new android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.TL_BR, new int[] { 0xFFFFF3B0, 0xFFF2C21B, 0xFFB8860B });
            cg.setShape(android.graphics.drawable.GradientDrawable.OVAL); cg.setStroke(Math.max(1, px(2)), 0xFFE0A800);
            coin.setBackground(cg); coin.setAlpha(0f);
            fl.addView(coin, new android.widget.FrameLayout.LayoutParams(px(32), px(32), Gravity.CENTER_HORIZONTAL | Gravity.TOP));
            box.addView(fl, bl);
        } else box.addView(bang, bl);

        final LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(px(20), px(16), px(22), px(18));
        final android.graphics.drawable.GradientDrawable bgd = new android.graphics.drawable.GradientDrawable();
        bgd.setColor(panel); bgd.setStroke(Math.max(1, px(2)), room);
        col.setBackground(bgd);
        TextView t1 = new TextView(this);
        t1.setText(tag); t1.setTextColor(room); t1.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(13));
        fonts();
        if (fPix != null) { t1.setTypeface(fPix); t1.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(10)); t1.setLineSpacing(0, 1.4f); }
        else t1.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        t1.setLetterSpacing(0.14f);
        TextView t2 = new TextView(this);
        t2.setText(title); t2.setTextColor(0xFFF4F1FB); t2.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(34));
        t2.setTypeface(fBold != null ? fBold : Typeface.create("sans-serif-condensed", Typeface.BOLD)); t2.setLetterSpacing(0.05f);
        t2.setPadding(0, px(8), 0, px(4));
        if (title == null || title.isEmpty()) t2.setVisibility(View.GONE);   // a message's later pages
        TextView t3 = new TextView(this);
        t3.setText(text); t3.setTextColor(0xFFD6D0E3); t3.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(19));
        t3.setLineSpacing(0, 1.15f);
        if (fUi != null) t3.setTypeface(fUi);
        col.addView(t1); col.addView(t2); col.addView(t3);
        // the order, one row per item, quantity in the room colour (at most 4 rows)
        java.util.List<String> list = new java.util.ArrayList<>();
        for (String x : (items == null ? "" : items).split("\\s*\u00B7\\s*|\n")) if (x.trim().length() > 0 && !"triggered".equals(x.trim())) list.add(x.trim());
        if (!list.isEmpty()) {
            View rule = new View(this); rule.setBackgroundColor(0x24F4F1FB);
            LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, px(1)));
            rl.topMargin = px(10); rl.bottomMargin = px(6);
            col.addView(rule, rl);
            for (int i = 0; i < list.size() && i < 5; i++) {
                String x = (i == 4 && list.size() > 5) ? "+" + (list.size() - 4) + " more" : list.get(i);
                java.util.regex.Matcher mm = java.util.regex.Pattern.compile("^(\\d+)\\s*x\\s+(.*)$", java.util.regex.Pattern.CASE_INSENSITIVE).matcher(x);
                android.text.SpannableStringBuilder sb = new android.text.SpannableStringBuilder();
                if (mm.matches()) {
                    sb.append(mm.group(1) + "\u00D7  ");
                    sb.setSpan(new android.text.style.ForegroundColorSpan(room), 0, sb.length(), 0);
                    sb.append(mm.group(2));
                } else sb.append(x);
                TextView li = new TextView(this);
                li.setText(sb); li.setTextColor(0xFFF4F1FB); li.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(18));
                li.setTypeface(fBold != null ? fBold : Typeface.DEFAULT_BOLD); li.setSingleLine(true); li.setEllipsize(android.text.TextUtils.TruncateAt.END);
                col.addView(li);
                if (i == 4) break;
            }
        }
        {
            final TextView ok = new TextView(this);
            okLabel = ok;
            ok.setText(okNow); ok.setTextColor(ink); ok.setBackgroundColor(room);
            ok.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(15)); ok.setTypeface(fBold != null ? fBold : Typeface.DEFAULT_BOLD); ok.setLetterSpacing(0.12f);
            ok.setPadding(px(12), px(7), px(22), px(7));
            LinearLayout.LayoutParams ol = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            ol.topMargin = px(12);
            col.addView(ok, ol);
        }
        box.addView(col, new LinearLayout.LayoutParams(px(410), LinearLayout.LayoutParams.WRAP_CONTENT));

        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                Build.VERSION.SDK_INT >= 26 ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY : WindowManager.LayoutParams.TYPE_PHONE,
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.END;
        lp.x = px(70); lp.y = px(56);
        try {
            WindowManager wm = (WindowManager) getSystemService(WINDOW_SERVICE);
            {
                box.setFocusable(true); box.setFocusableInTouchMode(true);
                box.setOnKeyListener(new View.OnKeyListener() {
                    @Override public boolean onKey(View v, int code, android.view.KeyEvent e) {
                        if (e.getAction() != android.view.KeyEvent.ACTION_UP) return true;   // swallow the press
                        boolean okKey = code == android.view.KeyEvent.KEYCODE_DPAD_CENTER || code == android.view.KeyEvent.KEYCODE_ENTER
                                || code == android.view.KeyEvent.KEYCODE_NUMPAD_ENTER;
                        if (code == android.view.KeyEvent.KEYCODE_DPAD_LEFT && leftAct != null) { leftAct.run(); return true; }
                        if (code == android.view.KeyEvent.KEYCODE_DPAD_RIGHT && rightAct != null) { rightAct.run(); return true; }
                        if (okKey && lockOk) { nudge(v, room, ink); return true; }   // not the last page yet: point at ▶
                        if (okKey) {                                     // only OK closes it; Back just shakes like any other button
                            if (okAct != null) okAct.run(); else if (ready) seen(FoodAlerts.this, no);
                            hideCard();
                        } else nudge(v, room, ink);   // any other button: shake the card and point at OK
                        return true;
                    }
                });
            }
            wm.addView(box, lp);
            box.requestFocus();
            final View me = box;
            card = box;
            // slide in, the "!" slams in and wobbles, the card flashes the room colour 4 times
            box.setAlpha(0f); box.setTranslationX(px(160));
            box.animate().alpha(1f).translationX(0).setDuration(560).setInterpolator(new android.view.animation.DecelerateInterpolator(2.2f)).start();
            playConfirm();
            if (coin != null) {
                final TextView cn = coin;
                for (int k = 0; k < 3; k++) main.postDelayed(new Runnable() { @Override public void run() {
                    if (card != me) return;
                    cn.setTranslationY(-px(12)); cn.setScaleX(1f); cn.setAlpha(0f);
                    cn.animate().alpha(1f).translationY(px(14)).setDuration(650).setInterpolator(new android.view.animation.AccelerateInterpolator(1.6f)).withEndAction(new Runnable() { @Override public void run() {
                        cn.animate().scaleX(0.16f).translationY(px(40)).alpha(0f).setDuration(450).setInterpolator(new android.view.animation.AccelerateInterpolator()).start();
                    } }).start();
                } }, 900 + k * 1500L);
            }
            bang.setScaleX(0f); bang.setScaleY(0f); bang.setRotation(-30f);
            bang.animate().scaleX(1f).scaleY(1f).rotation(0f).setStartDelay(100).setDuration(450)
                    .setInterpolator(new android.view.animation.OvershootInterpolator(3f)).start();
            final boolean calm = pageTurn; pageTurn = false;   // turning a message's page: no wobble or flashing
            android.animation.ObjectAnimator wob = android.animation.ObjectAnimator.ofFloat(bang, "rotation", 0f, -14f, 12f, -8f, 4f, 0f);
            wob.setDuration(700); wob.setStartDelay(700); wob.setRepeatCount(calm ? 0 : 2); if (!calm) wob.start();
            for (int i = 0; i < (calm ? 0 : 8); i++) {
                final boolean on = i % 2 == 0;
                main.postDelayed(new Runnable() { @Override public void run() { if (card == me) bgd.setColor(on ? room : panel); } }, 200 + i * 250L);
            }
            // then the "!" keeps blinking while the card is up
            main.postDelayed(new Runnable() {
                boolean lit;
                @Override public void run() {
                    if (card != me) return;
                    lit = !lit;
                    paintBang(bang, iconRes, lit ? 0xFFF4F1FB : room, lit ? 0xFF0B0914 : ink);
                    main.postDelayed(this, 550);
                }
            }, 3000);
            if (ms > 0) main.postDelayed(new Runnable() { @Override public void run() { if (card == me) hideCard(); } }, ms);   // 0: stays until OK
        } catch (Exception e) {
            try { Toast.makeText(this, title + "\n" + text, Toast.LENGTH_LONG).show(); } catch (Exception ignored) { }
        }
    }

    /** The square badge: the "!" of a food alert, or a message's drawn icon (cake, heart, star, envelope) in the ink colour. */
    private void paintBang(TextView b, int iconRes, int bg, int fg) {
        if (iconRes == 0) { b.setBackgroundColor(bg); b.setTextColor(fg); return; }
        try {
            android.graphics.drawable.Drawable ic = getDrawable(iconRes).mutate();
            ic.setTint(fg);
            b.setBackground(new android.graphics.drawable.LayerDrawable(new android.graphics.drawable.Drawable[] {
                    new android.graphics.drawable.ColorDrawable(bg), new android.graphics.drawable.InsetDrawable(ic, px(16)) }));
        } catch (Exception e) { b.setBackgroundColor(bg); }
    }

    /** A button other than OK/Back: the card shakes and the OK label flashes, so first-timers see what to press. */
    private void nudge(View v, int room, int ink) {
        v.animate().cancel(); v.setTranslationX(0);
        android.animation.ObjectAnimator sh = android.animation.ObjectAnimator.ofFloat(v, "translationX", 0, -px(16), px(14), -px(10), px(6), 0);
        sh.setDuration(420); sh.start();
        final TextView ok = okLabel;
        if (ok == null) return;
        ok.setBackgroundColor(0xFFF4F1FB); ok.setTextColor(0xFF0B0914);
        ok.animate().scaleX(1.12f).scaleY(1.12f).setDuration(140).withEndAction(new Runnable() { @Override public void run() {
            ok.animate().scaleX(1f).scaleY(1f).setDuration(200).start();
        } }).start();
        final int r = room, i = ink;
        main.postDelayed(new Runnable() { @Override public void run() { ok.setBackgroundColor(r); ok.setTextColor(i); } }, 450);
    }

    /** The menu's own confirm sound. The menu renders its sounds to sfx-<pack>.ok.wav when it loads;
     *  the newest one is the pack in use. No file (sound off, or the menu hasn't run yet): silent. */
    private void playConfirm() {
        try {
            java.io.File best = null;
            java.io.File[] fs = getCacheDir().listFiles();
            if (fs != null) for (java.io.File f : fs)
                if (f.getName().startsWith("sfx-") && f.getName().endsWith(".ok.wav") && (best == null || f.lastModified() > best.lastModified())) best = f;
            if (best == null) return;
            final android.media.MediaPlayer mp = new android.media.MediaPlayer();
            mp.setAudioAttributes(new android.media.AudioAttributes.Builder()
                    .setUsage(android.media.AudioAttributes.USAGE_GAME)   // the menu's own sound channel: some TVs (Atlas) mute notification sounds
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
            mp.setDataSource(best.getPath());
            mp.setOnCompletionListener(new android.media.MediaPlayer.OnCompletionListener() { @Override public void onCompletion(android.media.MediaPlayer m) { m.release(); } });
            mp.prepare();
            mp.start();
        } catch (Exception ignored) { }
    }

    private void hideCard() {
        okLabel = null; bangText = "!";
        if (card == null) return;
        try { ((WindowManager) getSystemService(WINDOW_SERVICE)).removeView(card); } catch (Exception ignored) { }
        card = null;
    }

    /* ---------- personal messages (Theme manager > Messages) ----------
     * The owners write one message per room to /r2/<key>/<room>/msg:
     *   {"id","kind":"birthday|anniversary|celebrate|note","title","text","from","to","ack":true|false,"at":ms,"until":ms}
     * The TV shows it at "at" (over any app, or in the menu), until "until". A message that must be acknowledged
     * comes back every 5 minutes until someone presses OK; the TV then writes /msgAck {"id","t"} so the manager
     * shows it was seen. It also writes /msgShown when it first appears. Removing /msg cancels it. */
    private static final long MSG_REPEAT_MS = 5 * 60_000;

    private void listenMsg() {
        long wait = 5_000;
        while (running) {
            String room = prefs(this).getString("room", "");
            if (room.isEmpty()) { sleep(20_000); continue; }
            HttpURLConnection c = null;
            try {
                c = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/msg.json").openConnection();
                c.setConnectTimeout(15_000); c.setReadTimeout(120_000);
                c.setRequestProperty("Accept", "text/event-stream");
                c.setRequestProperty("User-Agent", "Round2Home-Android");
                liveMsg = c;
                BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
                wait = 5_000;
                String line, event = "";
                while (running && (line = r.readLine()) != null) {
                    if (!room.equals(prefs(this).getString("room", ""))) break;
                    if (line.startsWith("event:")) event = line.substring(6).trim();
                    else if (line.startsWith("data:") && ("put".equals(event) || "patch".equals(event))) handleMsg(line.substring(5).trim());
                    else if (line.startsWith("data:") && ("cancel".equals(event) || "auth_revoked".equals(event))) break;
                }
            } catch (Exception ignored) {
            } finally {
                liveMsg = null;
                if (c != null) try { c.disconnect(); } catch (Exception ignored) { }
            }
            if (running) { sleep(wait); wait = Math.min(wait * 2, 60_000); }
        }
    }

    private void handleMsg(String raw) {
        try {
            JSONObject ev = new JSONObject(raw);
            if (!"/".equals(ev.optString("path"))) return;
            SharedPreferences p = prefs(this);
            JSONObject d = ev.optJSONObject("data");
            if (d == null) {                                               // cancelled in the manager
                p.edit().remove("msg").apply();
                main.post(new Runnable() { @Override public void run() { if (msgCardId != null) hideCard(); msgCardId = null; } });
                return;
            }
            String id = d.optString("id");
            if (id.isEmpty() || id.equals(p.getString("msgDone", ""))) return;
            p.edit().putString("msg", d.toString()).apply();
            main.removeCallbacks(msgTick); main.post(msgTick);
        } catch (Exception ignored) { }
    }

    /** The message waiting to be shown or acknowledged, if it is due now (for the menu), else null. */
    static String msgDue(Context c) {
        try {
            String j = prefs(c).getString("msg", null);
            if (j == null) return null;
            JSONObject d = new JSONObject(j);
            Clock.load(c);
            long now = Clock.now(), at = d.optLong("at", 0), until = d.optLong("until", at + 3 * 3600_000L);
            return now >= at && now <= until ? j : null;
        } catch (Exception e) { return null; }
    }

    private final Runnable lootAgain = new Runnable() {
        @Override public void run() {
            String still = pending(FoodAlerts.this);
            if (still == null) return;   // OK pressed: nothing more
            String no = prefs(FoodAlerts.this).getString("pendingNo", "");
            if (!(card != null && no.equals(foodCardNo))) show(still, true);
            main.postDelayed(this, REPEAT_MS);
        }
    };
    private String msgCardId, asleepId;
    private final Runnable msgTick = new Runnable() {
        @Override public void run() {
            main.removeCallbacks(this);
            SharedPreferences p = prefs(FoodAlerts.this);
            String j = p.getString("msg", null);
            if (j == null) return;
            try {
                JSONObject d = new JSONObject(j);
                String id = d.optString("id");
                long now = Clock.now(), at = d.optLong("at", 0), until = d.optLong("until", at + 3 * 3600_000L);
                if (now > until) { p.edit().remove("msg").apply(); if (card != null && id.equals(msgCardId)) { hideCard(); msgCardId = null; } mlog(FoodAlerts.this, id + " cut-off: gone"); return; }
                if (now < at) { main.postDelayed(this, Math.min(at - now, 60_000)); return; }
                if (!"Active".equals(power())) { if (!id.equals(asleepId)) { asleepId = id; mlog(FoodAlerts.this, id + " due, TV asleep: waits"); } main.postDelayed(this, 60_000); return; }   // TV asleep: waits – the screen-on receiver shows it straight away (overnight review 5 Nov)
                if (card != null && id.equals(msgCardId)) { main.postDelayed(this, Math.max(1_000, Math.min(MSG_REPEAT_MS, until - now + 1_000))); return; }   // still on screen
                if (card != null && foodCardNo != null) { main.postDelayed(this, 30_000); return; }   // Loot dropped is up: it comes first, then this
                boolean again = id.equals(p.getString("msgShownId", ""));
                if (!again) { p.edit().putString("msgShownId", id).apply(); report(FoodAlerts.this, "msgShown", id); }
                showMsg(j, again);
                if (d.optBoolean("ack")) main.postDelayed(this, Math.max(1_000, Math.min(MSG_REPEAT_MS, until - now + 1_000)));   // until OK, or gone at the cut-off
                else p.edit().putString("msgDone", id).remove("msg").apply();
            } catch (Exception ignored) { }
        }
    };

    /** Splits a message into pages of about n characters, at sentence or word breaks, so it can be read one page at
     *  a time (OK turns the page). The same rule is used by the menu and the LG helper. */
    static java.util.List<String> pages(String text, int n) {
        java.util.List<String> out = new java.util.ArrayList<>();
        String t = text == null ? "" : text.replace('\n', ' ').replaceAll("\\s+", " ").trim();
        while (t.length() > n) {
            int cut = -1;
            for (int i = n; i > n / 2; i--) { char ch = t.charAt(i - 1); if ((ch == '.' || ch == '!' || ch == '?') && t.charAt(i) == ' ') { cut = i; break; } }
            if (cut < 0) { cut = t.lastIndexOf(' ', n); if (cut < n / 3) cut = n; }
            out.add(t.substring(0, cut).trim());
            t = t.substring(cut).trim();
        }
        if (t.length() > 0 || out.isEmpty()) out.add(t);
        return out;
    }

    private void showMsg(String json, boolean again) {
        JSONObject d;
        try { d = new JSONObject(json); } catch (Exception e) { return; }
        String why = MainActivity.whereMsg();
        if (MainActivity.showMsg(json)) { mlog(this, d.optString("id") + " " + d.optString("kind") + (again ? " again" : "") + ": big banner (menu) · " + why); return; }   // Round2 Home is in front: the menu shows it
        mlog(this, d.optString("id") + " " + d.optString("kind") + (again ? " again" : "") + ": small banner · " + why + " · front " + HomeWatch.nowFront);
        if (Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(this)) {
            try { Toast.makeText(this, d.optString("title") + "\n" + d.optString("text"), Toast.LENGTH_LONG).show(); } catch (Exception ignored) { }
            return;
        }
        // over another app: the food card's size, so it doesn't take over what they're watching. A long message is
        // read a page at a time: [OK] NEXT 1/3 ... and the last page [OK] SEEN IT (or CLOSE)
        showMsgPage(d, again, pages(d.optString("text"), 110), 0);
    }

    private void showMsgPage(final JSONObject d, final boolean again, final java.util.List<String> pg, final int i) {
        final String id = d.optString("id");
        final boolean ack = d.optBoolean("ack"), last = i >= pg.size() - 1;
        String kind = d.optString("kind", "note");
        String tag = ("birthday".equals(kind) ? "BIRTHDAY" : "anniversary".equals(kind) ? "ANNIVERSARY" : "celebrate".equals(kind) ? "CELEBRATION"
                : "volume".equals(kind) ? "A FRIENDLY REMINDER" : "wrapup".equals(kind) || "timeup".equals(kind) ? "SESSION REMINDER" : "extend".equals(kind) ? "SESSION EXTENDED" : "A MESSAGE")
                + (d.optString("to").isEmpty() ? "" : " \u00B7 FOR " + d.optString("to").toUpperCase()) + (again && i == 0 ? " \u00B7 REMINDER" : "")
                + (pg.size() > 1 ? " \u00B7 " + (i + 1) + "/" + pg.size() : "");
        String text = pg.get(i) + (last && !d.optString("from").isEmpty() ? "\n\u2014 " + d.optString("from") : "");
        coinText = "extend".equals(kind) ? "+" + Math.max(1, d.optInt("n", 1)) : null;
        bangText = "icon:" + (kind.matches("birthday|anniversary|celebrate|volume|wrapup|timeup|extend") ? kind : "note");
        // ◀ ▶ turn the pages (guests can go back to re-read or take a photo); OK only closes it, on the last page
        okText = !last ? (i > 0 ? "\u25C0 \u25B6" : "\u25B6") + "  NEXT PAGE  " + (i + 1) + "/" + pg.size()
                : (pg.size() > 1 ? "\u25C0   " : "") + (ack ? "[OK]  SEEN IT \u00B7 CLOSES THIS" : "[OK]  CLOSE");
        okLocked = !last;
        if (i > 0) onLeft = new Runnable() { @Override public void run() { pageTurn = true; showMsgPage(d, again, pg, i - 1); } };
        if (!last) onRight = new Runnable() { @Override public void run() { pageTurn = true; showMsgPage(d, again, pg, i + 1); } };
        onOk = new Runnable() { @Override public void run() { msgCardId = null; mlog(FoodAlerts.this, id + " OK on the small banner"); if (ack) msgAck(FoodAlerts.this, id); } };
        // must be acknowledged: stays until OK (Back and other buttons only shake it), gone at the cut-off;
        // no OK needed: 45 s (owner's rules, 31 Oct 2026 – docs/guest-messages.md "Big banner vs small banner")
        showCard(tag, i == 0 ? d.optString("title") : "", text, "", ack ? 0 : READY_SHOW_MS, "", false);
        msgCardId = id;
    }

    /** OK pressed on a message (here or in the menu): stop showing it, and tell the manager. */
    static void msgAck(Context c, String id) {
        if (id == null || id.isEmpty()) return;
        SharedPreferences p = prefs(c);
        p.edit().putString("msgDone", id).remove("msg").apply();
        FoodAlerts s = inst;
        if (s != null) s.main.removeCallbacks(s.msgTick);
        report(c, "msgAck", id);
    }

    /** Writes {"id","t":server time} to /r2/<key>/<room>/<node> (the manager reads it as the message's status). */
    private static void report(Context c, final String node, final String id) {
        final String room = prefs(c).getString("room", "");
        if (!enabled() || room.isEmpty()) return;
        new Thread(new Runnable() { @Override public void run() {
            for (int tryNo = 0; tryNo < 3; tryNo++) {
                HttpURLConnection h = null;
                try {
                    h = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/" + node + ".json").openConnection();
                    h.setConnectTimeout(15_000); h.setReadTimeout(15_000);
                    h.setDoOutput(true); h.setRequestMethod("PUT");
                    h.setRequestProperty("Content-Type", "application/json");
                    h.getOutputStream().write(new JSONObject().put("id", id).put("t", new JSONObject().put(".sv", "timestamp")).toString().getBytes("UTF-8"));
                    if (h.getResponseCode() < 300) return;
                } catch (Exception e) { sleep(3000); }
                finally { if (h != null) h.disconnect(); }
            }
        } }, "msg-report").start();
    }

    private static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException ignored) { } }

    /* ---------- the TV's own message log (owner, 20 Nov: Max's "That's a wrap!" – read the TV's records, don't ask him) ----------
       The last 40 message events (big or small banner, OK, Home, cut-off, asleep), kept on the TV and copied to
       /r2/<key>/<room>/msgLog so the engine's tvmsgs report can read them. A few dozen events a day: one small write each. */
    private static final java.util.ArrayDeque<String> MLOG = new java.util.ArrayDeque<>();
    static void mlog(Context c, String what) {
        try {
            Clock.load(c);
            String line = new java.text.SimpleDateFormat("d MMM HH:mm:ss", java.util.Locale.UK) {{ setTimeZone(java.util.TimeZone.getTimeZone("Asia/Singapore")); }}.format(new java.util.Date(Clock.now())) + " " + what;
            final org.json.JSONArray arr;
            synchronized (MLOG) {
                if (MLOG.isEmpty()) { try { org.json.JSONArray old = new org.json.JSONArray(prefs(c).getString("mlog", "[]")); for (int i = 0; i < old.length(); i++) MLOG.add(old.getString(i)); } catch (Exception ignored) { } }
                MLOG.add(line); while (MLOG.size() > 40) MLOG.poll();
                arr = new org.json.JSONArray(MLOG);
            }
            prefs(c).edit().putString("mlog", arr.toString()).apply();
            final String room = prefs(c).getString("room", "");
            if (!enabled() || room.isEmpty()) return;
            new Thread(new Runnable() { @Override public void run() {
                HttpURLConnection h = null;
                try {
                    h = (HttpURLConnection) new URL(FB_URL + "/r2/" + BuildConfig.FOOD_ALERT_KEY + "/" + room + "/msgLog.json").openConnection();
                    h.setConnectTimeout(15_000); h.setReadTimeout(15_000); h.setDoOutput(true); h.setRequestMethod("PUT");
                    h.setRequestProperty("Content-Type", "application/json");
                    h.getOutputStream().write(new JSONObject().put("v", BuildConfig.VERSION_NAME).put("lines", arr).toString().getBytes("UTF-8"));
                    h.getResponseCode();
                } catch (Exception ignored) { } finally { if (h != null) h.disconnect(); }
            } }, "msg-log").start();
        } catch (Exception ignored) { }
    }
}
