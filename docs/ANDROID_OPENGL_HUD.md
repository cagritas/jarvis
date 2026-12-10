# Native OpenGL ES 2.0 Android Kiosk HUD (`61 FPS`)

<p align="center">
  <img src="images/hud_opengl_alcatel.png" alt="Live Alcatel 1T 7 61 FPS OpenGL ES 2.0 Capture" width="78%" />
</p>

## 1. Why I Replaced WebView with Pure OpenGL ES 2.0

An old **Alcatel 1T 7 (`TCL 8068`)** tablet (`MediaTek MT8321A`, `Mali-400 MP2`, `Android 8.1 Go`, `957 MB RAM`, `1024×600`) serves as JARVIS's wall-mounted face. Chromium WebView blocklists the Mali-400 MP2 GPU and falls back to CPU software rasterization (`~110 MB` RAM and choppy frame drops on animated Canvas 2D shaders/blurs).

Rewriting the entire client in [`android_hud/`](../android_hud/) as a **zero-WebView native OpenGL ES 2.0 application (`40 KB` APK)** eliminated every bottleneck:

| Metric | Old Chromium WebView | Final Native OpenGL ES 2.0 (`v4.4`) |
|---|---|---|
| **Measured FPS (`SurfaceView queueBuffer`)** | Choppy (<20 FPS on tablet) | **`60.83–60.85 FPS` (61 FPS live)** |
| **`dumpsys gfxinfo` Janky Frames** | High / Software Skia | **`0 (0.00%)` · `p50=8ms`, `p99=9ms`, `0` Missed Vsync** |
| **Memory (`dumpsys meminfo TOTAL PSS`)** | `~112.5 MB` | **`18.96 MB` (`18,960 KB`, `0` Swap)** |
| **APK Binary Size** | WebView wrapper | **`40 KB` signed standalone APK** |

---

## 2. Four-Draw-Call GLSL Architecture ([`JarvisGLRenderer.java`](../android_hud/src/com/jarvis/hud/JarvisGLRenderer.java))

Every animated frame on the Mali-400 MP2 GPU allocates **zero heap objects** and executes **only 4 OpenGL ES 2.0 draw calls** with hardware additive neon bloom (`GLES20.glBlendFunc(GL_SRC_ALPHA, GL_ONE)`):

1. **Draw 1 (`GL_TRIANGLE_STRIP`, 4 verts):** Procedural crimson/amber/cyan radial core glow + outer vignette shader (`BG_SHADER`).
2. **Draw 2 (`GL_LINES`, pre-allocated `FloatBuffer`):** 14 symmetric motherboard circuit traces (supporting smooth `0 → 1` boot draw and shutdown drain), 72 rotating compass bezel ticks, 80-node 3D Fibonacci neural sphere constellation edges, and 2 counter-rotating orbital ellipses.
3. **Draw 3 (`GL_TRIANGLES`):** 2 undulating sinusoidal plasma rings, 4 Stark concentric armor rings (each rendered as a soft halo ribbon + crisp core ribbon), 48 harmonic frequency equalizer bars, and expanding shockwaves.
4. **Draw 4 (`GL_POINTS` + `gl_PointCoord` radial shader):** 14 photon pulses traveling along motherboard circuits, circuit terminal pads, and depth-shaded 3D sphere star nodes.

---

## 3. Cognitive State Colors & Lifecycle Animations

<p align="center">
  <img src="images/hud_crimson_boot.png" alt="Boot Ignition" width="48%" />
  <img src="images/hud_crimson_idle.png" alt="Crimson Online Idle" width="48%" />
</p>
<p align="center">
  <img src="images/hud_crimson_active.png" alt="Amber Thinking State" width="48%" />
  <img src="images/hud_crimson_standby.png" alt="Power-Down Standby" width="48%" />
</p>

- **Real-Time State Mirroring ([`SynapseWsClient.java`](../android_hud/src/com/jarvis/hud/SynapseWsClient.java)):** A custom pure-Java RFC-6455 WebSocket client connects to `/ws/synapse?mode=hud` (probing USB `127.0.0.1:8000` → LAN → ZeroTier) and transitions smoothly across Crimson (`idle`), Amber (`gear2`), Cyan (`research`), Scarlet-White (`stream`), and Red Alert (`gate.approval_req` with an interactive Tier-2 4-digit touch numpad).
- **Zero-Power Standby:** When the host shuts down (`sys.lifecycle`), circuits drain inward, screen brightness dims to `6%`, and `GLSurfaceView` switches to `RENDERMODE_WHEN_DIRTY`.
- **Automatic USB Plug-and-Play ([`jarvis_hud_usb_watch.sh`](../infra/brain_stack/jarvis_hud_usb_watch.sh)):** Plugging the tablet into the wall PC triggers `adb reverse tcp:8000 tcp:8000`, auto-upgrades outdated APKs, and launches `MainActivity` with the `.hud_token`.
- **IR Blaster Ready:** [`MainActivity.java`](../android_hud/src/com/jarvis/hud/MainActivity.java) already exposes `ConsumerIrManager` (`hasIrEmitter()` / `transmitIr()`) for pairing with a Samsung Galaxy Note 3 companion.
