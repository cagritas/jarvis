/* JARVIS Full-Screen Crimson Neural Core HUD: Circuits + 3D Sphere + Plasma Membrane + Lifecycle FX */
(() => {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("token") || "";
  const mode = params.get("mode") || "hud";

  const body = document.body;
  const canvas = document.getElementById("hudCanvas");
  const ctx = canvas.getContext("2d", { alpha: false });

  const connDot = document.getElementById("connDot");
  const connLabel = document.getElementById("connLabel");
  const linkTag = document.getElementById("linkTag");
  const hudClock = document.getElementById("hudClock");
  const tBat = document.getElementById("tBat");
  const tCpu = document.getElementById("tCpu");
  const tNvme = document.getElementById("tNvme");
  const tRam = document.getElementById("tRam");
  const tGtt = document.getElementById("tGtt");
  const engineTag = document.getElementById("engineTag");
  const lastMetrics = document.getElementById("lastMetrics");
  const coreStateEl = document.getElementById("coreState");

  const touchDock = document.getElementById("touchDock");
  const bootBanner = document.getElementById("bootBanner");
  const bootLine = document.getElementById("bootLine");
  const standbyOverlay = document.getElementById("standbyOverlay");
  const standbyClock = document.getElementById("standbyClock");
  const standbyTitle = document.getElementById("standbyTitle");
  const standbySub = document.getElementById("standbySub");

  const approvalModal = document.getElementById("approvalModal");
  const appTierBadge = document.getElementById("appTierBadge");
  const appToolName = document.getElementById("appToolName");
  const appSummary = document.getElementById("appSummary");
  const appDiff = document.getElementById("appDiff");
  const hmacBox = document.getElementById("hmacBox");
  const hmacDisplayCode = document.getElementById("hmacDisplayCode");
  const hmacDots = document.getElementById("hmacDots");
  const btnApprove = document.getElementById("btnApprove");
  const btnReject = document.getElementById("btnReject");

  const bridge = window.JarvisAndroid || null;
  let ws = null;
  let reconnectAttempt = 0;
  let disconnectTimer = null;
  let dockHideTimer = null;
  let pendingApproval = null;
  let enteredChallenge = "";
  let lastActivityMs = Date.now();
  let isDimmed = false;
  let inStandby = false;
  let lastBootMs = 0;
  let lastLlmMetrics = "TTFT -- ms // -- tok/s";
  let currentFps = 0;
  let fpsFrames = 0;
  let fpsLastCheck = performance.now();
  window.__JARVIS_FPS = 0;

  // Offscreen static caches (rebuilt only on resize or noticeable color shift)
  const bgCache = document.createElement("canvas");
  const bgCtx = bgCache.getContext("2d", { alpha: false });
  const circuitCache = document.createElement("canvas");
  const circuitCtx = circuitCache.getContext("2d");
  const pulseSprite = document.createElement("canvas");
  pulseSprite.width = 24;
  pulseSprite.height = 24;
  const pulseCtx = pulseSprite.getContext("2d");
  let cachesDirty = true;
  let cachedCr = -999, cachedCg = -999, cachedCb = -999;
  let cachedAr = -999, cachedAg = -999, cachedAb = -999;

  // Responsive canvas sizing (locked 1x dpr for max ARMv7 throughput)
  function resizeCanvas() {
    canvas.width = Math.max(1, window.innerWidth);
    canvas.height = Math.max(1, window.innerHeight);
    bgCache.width = canvas.width;
    bgCache.height = canvas.height;
    circuitCache.width = canvas.width;
    circuitCache.height = canvas.height;
    cachesDirty = true;
  }
  window.addEventListener("resize", resizeCanvas);
  resizeCanvas();

  // State machine & physics
  const BAR_COUNT = 48;
  const core = {
    state: "idle",
    color: [255, 31, 61],       // Primary Crimson
    targetColor: [255, 31, 61],
    accent2: [255, 130, 80],    // Secondary highlight arc
    targetAccent2: [255, 130, 80],
    speed: 1.0,
    targetSpeed: 1.0,
    energy: 0.28,
    shockwave: 0.0,
    circuitBuild: 1.0,          // 0 -> 1 draw progress during boot, drains 1 -> 0 on shutdown
    targetCircuitBuild: 1.0,
    coreScale: 1.0,
    targetCoreScale: 1.0,
    angle: 0,
    bars: new Float32Array(BAR_COUNT),
  };

  // Precomputed trig lookup tables (zero per-frame trig for rings/ticks/bars)
  const PLASMA_SEGS = 48;
  const plasmaAng = new Float32Array(PLASMA_SEGS);
  const plasmaCos = new Float32Array(PLASMA_SEGS);
  const plasmaSin = new Float32Array(PLASMA_SEGS);
  for (let s = 0; s < PLASMA_SEGS; s++) {
    const a = (s / PLASMA_SEGS) * Math.PI * 2;
    plasmaAng[s] = a;
    plasmaCos[s] = Math.cos(a);
    plasmaSin[s] = Math.sin(a);
  }

  const TICK_COUNT = 72;
  const tickCos = new Float32Array(TICK_COUNT);
  const tickSin = new Float32Array(TICK_COUNT);
  for (let i = 0; i < TICK_COUNT; i++) {
    const a = (i / TICK_COUNT) * Math.PI * 2;
    tickCos[i] = Math.cos(a);
    tickSin[i] = Math.sin(a);
  }

  const barCos = new Float32Array(BAR_COUNT);
  const barSin = new Float32Array(BAR_COUNT);
  for (let i = 0; i < BAR_COUNT; i++) {
    const a = (i / BAR_COUNT) * Math.PI * 2;
    barCos[i] = Math.cos(a);
    barSin[i] = Math.sin(a);
  }

  // Precompute 3D Fibonacci Neural Sphere (64 nodes + constellation edges + flat projection buffers)
  const sphereNodes = [];
  const NODES = 64;
  const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < NODES; i++) {
    const y = 1 - (i / (NODES - 1)) * 2;
    const rad = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = GOLDEN_ANGLE * i;
    sphereNodes.push({
      x: Math.cos(theta) * rad,
      y: y,
      z: Math.sin(theta) * rad,
      size: 1.2 + (i % 3) * 0.55,
    });
  }
  const sphereEdges = [];
  for (let i = 0; i < NODES; i++) {
    for (let j = i + 1; j < NODES; j++) {
      const dx = sphereNodes[i].x - sphereNodes[j].x;
      const dy = sphereNodes[i].y - sphereNodes[j].y;
      const dz = sphereNodes[i].z - sphereNodes[j].z;
      if (dx * dx + dy * dy + dz * dz < 0.34) {
        sphereEdges.push([i, j]);
      }
    }
  }
  const projX = new Float32Array(NODES);
  const projY = new Float32Array(NODES);
  const projZ = new Float32Array(NODES);
  const projSz = new Float32Array(NODES);

  // Procedural Radiating Motherboard Circuit Traces (normalized offsets from center radius)
  const CIRCUITS = [
    // Right wing traces
    { pts: [[1.02, -0.18], [1.45, -0.18], [1.65, -0.38], [2.25, -0.38], [2.42, -0.25], [2.85, -0.25]], node: true },
    { pts: [[1.05, -0.04], [1.62, -0.04], [1.78, -0.14], [2.55, -0.14], [2.72, 0.02], [3.05, 0.02]], node: true },
    { pts: [[1.03, 0.14], [1.48, 0.14], [1.66, 0.34], [2.35, 0.34], [2.54, 0.52], [2.95, 0.52]], node: true },
    { pts: [[0.88, -0.56], [1.22, -0.82], [2.05, -0.82], [2.24, -0.66], [2.78, -0.66]], node: true },
    { pts: [[0.84, 0.58], [1.18, 0.86], [1.98, 0.86], [2.15, 0.72], [2.68, 0.72]], node: true },
    { pts: [[0.62, -0.86], [0.95, -1.16], [1.85, -1.16]], node: false },
    { pts: [[0.58, 0.86], [0.90, 1.15], [1.80, 1.15]], node: false },
    // Left wing traces (mirror balanced)
    { pts: [[-1.02, -0.18], [-1.45, -0.18], [-1.65, -0.38], [-2.25, -0.38], [-2.42, -0.25], [-2.85, -0.25]], node: true },
    { pts: [[-1.05, -0.04], [-1.62, -0.04], [-1.78, -0.14], [-2.55, -0.14], [-2.72, 0.02], [-3.05, 0.02]], node: true },
    { pts: [[-1.03, 0.14], [-1.48, 0.14], [-1.66, 0.34], [-2.35, 0.34], [-2.54, 0.52], [-2.95, 0.52]], node: true },
    { pts: [[-0.88, -0.56], [-1.22, -0.82], [-2.05, -0.82], [-2.24, -0.66], [-2.78, -0.66]], node: true },
    { pts: [[-0.84, 0.58], [-1.18, 0.86], [-1.98, 0.86], [-2.15, 0.72], [-2.68, 0.72]], node: true },
    { pts: [[-0.62, -0.86], [-0.95, -1.16], [-1.85, -1.16]], node: false },
    { pts: [[-0.58, 0.86], [-0.90, 1.15], [-1.80, 1.15]], node: false },
  ];

  // Photon pulses traveling along circuits
  const pulses = CIRCUITS.map((c, idx) => ({
    circuitIdx: idx,
    t: (idx * 0.19) % 1,
    spd: 0.22 + (idx % 4) * 0.08,
  }));

  function setVisualState(stateName, labelTxt) {
    core.state = stateName;
    body.className = `state-${stateName}`;
    if (labelTxt) coreStateEl.textContent = labelTxt;

    const presets = {
      idle:     [[255, 31, 61],  [255, 130, 80],  0.85, 1.0, 1.0],
      boot:     [[255, 55, 85],  [255, 225, 140], 3.20, 1.0, 1.0],
      gear2:    [[255, 157, 0],  [255, 230, 110], 2.40, 1.0, 1.0],
      research: [[0, 229, 255],  [170, 245, 255], 2.85, 1.0, 1.0],
      stream:   [[255, 42, 72],  [255, 235, 225], 2.95, 1.0, 1.0],
      approval: [[255, 0, 45],   [255, 255, 255], 3.80, 1.0, 1.0],
      shutdown: [[255, 20, 50],  [140, 10, 30],   5.20, 0.0, 0.06],
      standby:  [[180, 15, 40],  [90, 10, 20],    0.20, 0.0, 0.25],
    }[stateName] || [[255, 31, 61], [255, 130, 80], 0.85, 1.0, 1.0];

    core.targetColor = presets[0];
    core.targetAccent2 = presets[1];
    core.targetSpeed = presets[2];
    core.targetCircuitBuild = presets[3];
    core.targetCoreScale = presets[4];

    if (stateName === "boot" || stateName === "approval" || stateName === "research") {
      core.shockwave = 1.0;
    }
  }

  function wakeDisplay(brightness = 0.96) {
    lastActivityMs = Date.now();
    isDimmed = false;
    if (bridge && typeof bridge.setBrightness === "function") {
      try { bridge.setBrightness(brightness); } catch (_) {}
    }
  }

  function sleepDisplay(brightness = 0.06) {
    isDimmed = true;
    if (bridge && typeof bridge.setBrightness === "function") {
      try { bridge.setBrightness(brightness); } catch (_) {}
    }
  }

  function pulseEnergy(amount = 0.45) {
    core.energy = Math.min(1.0, core.energy + amount);
    for (let i = 0; i < core.bars.length; i++) {
      if (Math.random() < 0.48) {
        core.bars[i] = Math.min(1.0, core.bars[i] + 0.35 + Math.random() * 0.65);
      }
    }
  }

  // Lifecycle Sequences
  let bootTimers = [];
  function playBootSequence() {
    bootTimers.forEach(clearTimeout);
    bootTimers = [];
    inStandby = false;
    standbyOverlay.classList.add("hidden");
    wakeDisplay(1.0);

    core.circuitBuild = 0.0;
    core.coreScale = 0.12;
    setVisualState("boot", "ATEŞLENİYOR");
    bootBanner.classList.remove("hidden");

    const steps = [
      "[01/04] VULKAN 1.4 RENOIR :: 24.0 GiB GTT ATEŞLENİYOR",
      "[02/04] QWEN3-30B-A3B UD-Q3_K_XL :: NÖRAL MATRİS SENKRON",
      "[03/04] ANTIGRAVITY CLI GEMINI 4 PRO :: HİBRİT KÖPRÜ AKTİF",
      "[ONLINE] J.A.R.V.I.S. SİSTEMİ HAZIR — HOŞ GELDİN ÇAĞRI",
    ];
    steps.forEach((msg, idx) => {
      bootTimers.push(
        setTimeout(() => {
          bootLine.textContent = msg;
          pulseEnergy(0.65);
          core.shockwave = 0.7;
        }, idx * 550)
      );
    });
    bootTimers.push(
      setTimeout(() => {
        bootBanner.classList.add("hidden");
        setVisualState("idle", "ÇEVRİMİÇİ");
      }, steps.length * 550 + 450)
    );
  }

  function playShutdownSequence(titleTxt = "GÜÇ KESİLİYOR // BEKLEME MODU") {
    inStandby = true;
    bootBanner.classList.add("hidden");
    setVisualState("shutdown", "KAPATILIYOR");
    setTimeout(() => {
      if (!inStandby) return;
      standbyTitle.textContent = titleTxt;
      standbySub.textContent = "JARVIS bilgisayarı açıldığında otomatik ateşlenecek";
      standbyOverlay.classList.remove("hidden");
      setVisualState("standby", "BEKLEMEDE");
      sleepDisplay(0.06);
    }, 1250);
  }

  // Polyline helper supporting partial draw length p in [0, 1]
  function drawPartialTrace(pts, cx, cy, baseR, progress) {
    if (progress <= 0.01) return null;
    let totalLen = 0;
    const segLens = [];
    for (let i = 1; i < pts.length; i++) {
      const dx = (pts[i][0] - pts[i - 1][0]) * baseR;
      const dy = (pts[i][1] - pts[i - 1][1]) * baseR;
      const len = Math.hypot(dx, dy);
      segLens.push(len);
      totalLen += len;
    }
    let rem = totalLen * progress;
    ctx.beginPath();
    ctx.moveTo(cx + pts[0][0] * baseR, cy + pts[0][1] * baseR);
    let endX = cx + pts[0][0] * baseR;
    let endY = cy + pts[0][1] * baseR;
    for (let i = 1; i < pts.length && rem > 0; i++) {
      const x1 = cx + pts[i - 1][0] * baseR;
      const y1 = cy + pts[i - 1][1] * baseR;
      const x2 = cx + pts[i][0] * baseR;
      const y2 = cy + pts[i][1] * baseR;
      const l = segLens[i - 1];
      if (rem >= l) {
        ctx.lineTo(x2, y2);
        endX = x2;
        endY = y2;
        rem -= l;
      } else {
        const f = rem / l;
        endX = x1 + (x2 - x1) * f;
        endY = y1 + (y2 - y1) * f;
        ctx.lineTo(endX, endY);
        rem = 0;
      }
    }
    ctx.stroke();
    return [endX, endY];
  }

  function pointAlongTrace(pts, cx, cy, baseR, t) {
    const idxFloat = t * (pts.length - 1);
    const i = Math.min(pts.length - 2, Math.max(0, Math.floor(idxFloat)));
    const f = idxFloat - i;
    const x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f;
    const y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f;
    return [cx + x * baseR, cy + y * baseR];
  }

  function rebuildStaticCaches(w, h, cr, cg, cb, ar, ag, ab) {
    cachesDirty = false;
    cachedCr = cr; cachedCg = cg; cachedCb = cb;
    cachedAr = ar; cachedAg = ag; cachedAb = ab;

    const cx = w * 0.5;
    const cy = h * 0.5;

    // 1. Pre-baked deep backdrop + subtle radial glow + outer vignette
    bgCtx.fillStyle = "#030103";
    bgCtx.fillRect(0, 0, w, h);

    const glowR = Math.max(w, h) * 0.65;
    const bgGrad = bgCtx.createRadialGradient(cx, cy, 10, cx, cy, glowR);
    bgGrad.addColorStop(0, `rgba(${cr}, ${cg}, ${cb}, 0.20)`);
    bgGrad.addColorStop(0.42, `rgba(${cr}, ${cg}, ${cb}, 0.05)`);
    bgGrad.addColorStop(1, "rgba(3, 1, 3, 0)");
    bgCtx.fillStyle = bgGrad;
    bgCtx.fillRect(0, 0, w, h);

    const vigGrad = bgCtx.createRadialGradient(cx, cy, Math.min(w, h) * 0.38, cx, cy, glowR);
    vigGrad.addColorStop(0, "rgba(0, 0, 0, 0)");
    vigGrad.addColorStop(1, "rgba(0, 0, 0, 0.68)");
    bgCtx.fillStyle = vigGrad;
    bgCtx.fillRect(0, 0, w, h);

    // 2. Pre-baked full motherboard circuit traces + pads
    const traceBase = Math.min(w, h) * 0.27;
    circuitCtx.clearRect(0, 0, w, h);
    circuitCtx.lineWidth = 1.6;
    circuitCtx.strokeStyle = `rgba(${cr}, ${cg}, ${cb}, 0.42)`;
    circuitCtx.beginPath();
    for (let i = 0; i < CIRCUITS.length; i++) {
      const pts = CIRCUITS[i].pts;
      circuitCtx.moveTo(cx + pts[0][0] * traceBase, cy + pts[0][1] * traceBase);
      for (let p = 1; p < pts.length; p++) {
        circuitCtx.lineTo(cx + pts[p][0] * traceBase, cy + pts[p][1] * traceBase);
      }
    }
    circuitCtx.stroke();

    circuitCtx.fillStyle = `rgba(${cr}, ${cg}, ${cb}, 0.82)`;
    circuitCtx.beginPath();
    for (let i = 0; i < CIRCUITS.length; i++) {
      if (!CIRCUITS[i].node) continue;
      const pts = CIRCUITS[i].pts;
      const last = pts[pts.length - 1];
      const tx = cx + last[0] * traceBase;
      const ty = cy + last[1] * traceBase;
      circuitCtx.moveTo(tx + 3.0, ty);
      circuitCtx.arc(tx, ty, 3.0, 0, Math.PI * 2);
    }
    circuitCtx.fill();

    // 3. Pre-baked 24x24 photon pulse glow sprite (zero shadowBlur!)
    pulseCtx.clearRect(0, 0, 24, 24);
    const pGrad = pulseCtx.createRadialGradient(12, 12, 0.5, 12, 12, 11);
    pGrad.addColorStop(0, `rgba(${ar}, ${ag}, ${ab}, 1.0)`);
    pGrad.addColorStop(0.28, `rgba(${ar}, ${ag}, ${ab}, 0.85)`);
    pGrad.addColorStop(0.62, `rgba(${cr}, ${cg}, ${cb}, 0.35)`);
    pGrad.addColorStop(1, `rgba(${cr}, ${cg}, ${cb}, 0)`);
    pulseCtx.fillStyle = pGrad;
    pulseCtx.fillRect(0, 0, 24, 24);
  }

  // Main High-FPS Render Loop (Zero shadowBlur, batched paths, pre-baked caches)
  const ARC_DEFS = [
    { r: 0.93, lw: 4.5, spd: 0.55, isAcc: false, alpha: 0.88, spans: [[0.08, 1.35], [1.95, 3.25], [3.85, 5.40]] },
    { r: 0.74, lw: 3.2, spd: -0.95, isAcc: false, alpha: 0.75, spans: [[0.35, 1.90], [2.45, 4.15], [4.65, 5.95]] },
    { r: 0.67, lw: 3.0, spd: 1.35, isAcc: true, alpha: 0.95, spans: [[0.2, 1.45]] },
    { r: 0.54, lw: 2.2, spd: -1.45, isAcc: false, alpha: 0.82, spans: [[0.0, 2.50], [3.15, 5.65]] },
  ];

  let lastFrame = performance.now();
  function renderFrame(now) {
    // Standby CPU saver when opaque standby overlay covers viewport
    if (inStandby && !standbyOverlay.classList.contains("hidden")) {
      lastFrame = now;
      requestAnimationFrame(renderFrame);
      return;
    }

    const dt = Math.min(0.05, (now - lastFrame) / 1000);
    lastFrame = now;

    // Live 1s rolling FPS meter
    fpsFrames++;
    if (now - fpsLastCheck >= 1000) {
      currentFps = Math.round((fpsFrames * 1000) / (now - fpsLastCheck));
      window.__JARVIS_FPS = currentFps;
      lastMetrics.textContent = `${currentFps} FPS // ${lastLlmMetrics}`;
      fpsFrames = 0;
      fpsLastCheck = now;
    }

    const colorLerp = Math.min(1, dt * 6);
    for (let i = 0; i < 3; i++) {
      core.color[i] += (core.targetColor[i] - core.color[i]) * colorLerp;
      core.accent2[i] += (core.targetAccent2[i] - core.accent2[i]) * colorLerp;
    }
    core.speed += (core.targetSpeed - core.speed) * Math.min(1, dt * 4);
    core.circuitBuild += (core.targetCircuitBuild - core.circuitBuild) * Math.min(1, dt * 3.2);
    core.coreScale += (core.targetCoreScale - core.coreScale) * Math.min(1, dt * 4.5);
    core.energy = Math.max(0.18, core.energy - dt * 0.85);
    core.shockwave = Math.max(0.0, core.shockwave - dt * 1.3);
    core.angle += dt * core.speed;

    const w = canvas.width;
    const h = canvas.height;
    const cx = w * 0.5;
    const cy = h * 0.5;
    const baseR = Math.min(w, h) * 0.34 * core.coreScale;

    const cr = Math.round(core.color[0]);
    const cg = Math.round(core.color[1]);
    const cb = Math.round(core.color[2]);
    const ar = Math.round(core.accent2[0]);
    const ag = Math.round(core.accent2[1]);
    const ab = Math.round(core.accent2[2]);

    const colorDelta = Math.abs(cr - cachedCr) + Math.abs(cg - cachedCg) + Math.abs(cb - cachedCb)
                     + Math.abs(ar - cachedAr) + Math.abs(ag - cachedAg) + Math.abs(ab - cachedAb);
    if (cachesDirty || colorDelta >= 6) {
      rebuildStaticCaches(w, h, cr, cg, cb, ar, ag, ab);
    }

    const col = (a) => `rgba(${cr}, ${cg}, ${cb}, ${a})`;
    const acc = (a) => `rgba(${ar}, ${ag}, ${ab}, ${a})`;

    // 0. Pre-baked backdrop + vignette (1 drawImage, zero clearRect/gradient)
    ctx.drawImage(bgCache, 0, 0);

    // 1. Radiating Motherboard Circuit Traces + Pre-baked Photon Pulses
    const traceBase = Math.min(w, h) * 0.27;
    if (core.circuitBuild >= 0.99) {
      ctx.drawImage(circuitCache, 0, 0);
    } else if (core.circuitBuild > 0.01) {
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = col(0.32 + core.energy * 0.22);
      for (let i = 0; i < CIRCUITS.length; i++) {
        const tip = drawPartialTrace(CIRCUITS[i].pts, cx, cy, traceBase, core.circuitBuild);
        if (tip && CIRCUITS[i].node && core.circuitBuild > 0.92) {
          ctx.fillStyle = col(0.75);
          ctx.fillRect(tip[0] - 2.5, tip[1] - 2.5, 5, 5);
        }
      }
    }
    if (core.circuitBuild > 0.4) {
      const dir = core.state === "shutdown" ? -1 : 1;
      for (let i = 0; i < pulses.length; i++) {
        const p = pulses[i];
        p.t = (p.t + dir * dt * p.spd * (0.6 + core.speed * 0.65) + 1) % 1;
        if (p.t > core.circuitBuild) continue;
        const [px, py] = pointAlongTrace(CIRCUITS[p.circuitIdx].pts, cx, cy, traceBase, p.t);
        ctx.drawImage(pulseSprite, px - 12, py - 12);
      }
    }

    // 2. Organic Undulating Plasma Membrane Rings (2 layers x 48 segments)
    ctx.lineWidth = 2.0;
    for (let layer = 0; layer < 2; layer++) {
      ctx.beginPath();
      const waveAmp = baseR * (0.028 + core.energy * 0.045) * (layer + 1) * 0.55;
      const ringR = baseR * (0.97 + layer * 0.065);
      const phase1 = core.angle * (1.8 + layer * 0.7);
      const phase2 = core.angle * 1.1;
      const freq1 = 5 + layer * 2;
      for (let s = 0; s < PLASMA_SEGS; s++) {
        const a = plasmaAng[s];
        const n = Math.sin(a * freq1 + phase1) * Math.cos(a * 3 - phase2);
        const rr = ringR + n * waveAmp;
        const px = cx + plasmaCos[s] * rr;
        const py = cy + plasmaSin[s] * rr;
        if (s === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.strokeStyle = col(0.28 - layer * 0.09);
      ctx.stroke();
    }

    // 3. Concentric Segmented Stark Rings & Batched Bezel Ticks (Zero shadowBlur)
    ctx.save();
    ctx.translate(cx, cy);

    // 72 compass bezel ticks -> 2 batched draw calls (12 major + 60 minor)
    ctx.save();
    ctx.rotate(core.angle * 0.14);
    const rMaj = baseR * 0.80;
    const rMin = baseR * 0.84;
    const rOut = baseR * 0.89;

    ctx.strokeStyle = col(0.85);
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    for (let i = 0; i < TICK_COUNT; i += 6) {
      ctx.moveTo(tickCos[i] * rMaj, tickSin[i] * rMaj);
      ctx.lineTo(tickCos[i] * rOut, tickSin[i] * rOut);
    }
    ctx.stroke();

    ctx.strokeStyle = col(0.30);
    ctx.lineWidth = 1.0;
    ctx.beginPath();
    for (let i = 0; i < TICK_COUNT; i++) {
      if (i % 6 === 0) continue;
      ctx.moveTo(tickCos[i] * rMin, tickSin[i] * rMin);
      ctx.lineTo(tickCos[i] * rOut, tickSin[i] * rOut);
    }
    ctx.stroke();
    ctx.restore();

    // 4 Stark armor rings -> 2 batched strokes each (halo + crisp core, zero shadowBlur)
    const haloPrimary = col(0.20);
    const haloAccent = acc(0.24);
    for (let k = 0; k < ARC_DEFS.length; k++) {
      const seg = ARC_DEFS[k];
      const rr = baseR * seg.r;
      ctx.save();
      ctx.rotate(core.angle * seg.spd);
      ctx.beginPath();
      for (let j = 0; j < seg.spans.length; j++) {
        const s = seg.spans[j][0];
        const e = seg.spans[j][1];
        ctx.moveTo(Math.cos(s) * rr, Math.sin(s) * rr);
        ctx.arc(0, 0, rr, s, e);
      }
      ctx.lineWidth = seg.lw + 6;
      ctx.strokeStyle = seg.isAcc ? haloAccent : haloPrimary;
      ctx.stroke();

      ctx.lineWidth = seg.lw;
      ctx.strokeStyle = seg.isAcc ? acc(seg.alpha) : col(seg.alpha);
      ctx.stroke();
      ctx.restore();
    }

    // 4. 48-Bar Harmonic Radial Frequency Ring -> 2 batched strokes (base + hot peaks)
    ctx.save();
    ctx.rotate(-core.angle * 0.25);
    const barBaseR = baseR * 0.57;
    const barScaleR = baseR * 0.14;
    const energyMul = 0.38 + core.energy * 0.82;
    const barDecay = dt * 2.1;
    const waveT = now * 0.005;

    ctx.lineWidth = 2.6;
    for (let i = 0; i < BAR_COUNT; i++) {
      core.bars[i] = Math.max(0.06, core.bars[i] - barDecay);
    }
    // Build normal vs hot bar paths without extra arrays
    ctx.strokeStyle = col(0.46 + core.energy * 0.25);
    ctx.beginPath();
    for (let i = 0; i < BAR_COUNT; i++) {
      const amp = Math.max(0.06, core.bars[i] + 0.1 * Math.sin(waveT + i * 0.42)) * energyMul;
      if (amp > 0.55) continue;
      const r2 = barBaseR + barScaleR * amp;
      ctx.moveTo(barCos[i] * barBaseR, barSin[i] * barBaseR);
      ctx.lineTo(barCos[i] * r2, barSin[i] * r2);
    }
    ctx.stroke();

    ctx.strokeStyle = acc(0.92);
    ctx.beginPath();
    for (let i = 0; i < BAR_COUNT; i++) {
      const amp = Math.max(0.06, core.bars[i] + 0.1 * Math.sin(waveT + i * 0.42)) * energyMul;
      if (amp <= 0.55) continue;
      const r2 = barBaseR + barScaleR * amp;
      ctx.moveTo(barCos[i] * barBaseR, barSin[i] * barBaseR);
      ctx.lineTo(barCos[i] * r2, barSin[i] * r2);
    }
    ctx.stroke();
    ctx.restore();
    ctx.restore(); // exit translate(cx, cy)

    // 5. 3D Rotating Fibonacci Neural Sphere (64 nodes, zero GC allocations, batched edges/nodes)
    const sphereR = baseR * 0.47;
    const rotY = core.angle * 0.48;
    const rotX = 0.35 * Math.sin(now * 0.0007);
    const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    const cosX = Math.cos(rotX), sinX = Math.sin(rotX);

    for (let i = 0; i < NODES; i++) {
      const p = sphereNodes[i];
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      const persp = 2.6 / (2.6 - z2 * 0.65);
      projX[i] = cx + x1 * sphereR * persp;
      projY[i] = cy + y2 * sphereR * persp;
      projZ[i] = z2;
      projSz[i] = p.size * persp;
    }

    // Batched constellation edges: 2 passes (bright front + dim mid)
    ctx.lineWidth = 0.9;
    ctx.strokeStyle = col(0.36 + core.energy * 0.18);
    ctx.beginPath();
    for (let e = 0; e < sphereEdges.length; e++) {
      const ia = sphereEdges[e][0];
      const ib = sphereEdges[e][1];
      const depth = (projZ[ia] + projZ[ib]) * 0.5;
      if (depth <= 0.12) continue;
      ctx.moveTo(projX[ia], projY[ia]);
      ctx.lineTo(projX[ib], projY[ib]);
    }
    ctx.stroke();

    ctx.strokeStyle = col(0.14 + core.energy * 0.08);
    ctx.beginPath();
    for (let e = 0; e < sphereEdges.length; e++) {
      const ia = sphereEdges[e][0];
      const ib = sphereEdges[e][1];
      const depth = (projZ[ia] + projZ[ib]) * 0.5;
      if (depth < -0.35 || depth > 0.12) continue;
      ctx.moveTo(projX[ia], projY[ia]);
      ctx.lineTo(projX[ib], projY[ib]);
    }
    ctx.stroke();

    // Batched sphere nodes: dim back nodes via fillRect + bright front accent nodes in 1 arc batch
    ctx.fillStyle = col(0.42);
    for (let i = 0; i < NODES; i++) {
      if (projZ[i] > 0.38) continue;
      const s = projSz[i];
      ctx.fillRect(projX[i] - s, projY[i] - s, s * 2, s * 2);
    }

    ctx.fillStyle = acc(0.92);
    ctx.beginPath();
    for (let i = 0; i < NODES; i++) {
      if (projZ[i] <= 0.38) continue;
      const px = projX[i];
      const py = projY[i];
      const s = projSz[i];
      ctx.moveTo(px + s, py);
      ctx.arc(px, py, s, 0, Math.PI * 2);
    }
    ctx.fill();

    // Tilted 3D Orbital Ellipses around sphere (2 strokes)
    ctx.strokeStyle = col(0.32);
    ctx.lineWidth = 1.2;
    for (let idx = 0; idx < 2; idx++) {
      const tilt = idx === 0 ? 0.45 : -0.45;
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(tilt + core.angle * (idx === 0 ? 0.12 : -0.10));
      ctx.beginPath();
      ctx.ellipse(0, 0, sphereR * 1.48, sphereR * 0.44, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    // 6. Shockwave Ring
    if (core.shockwave > 0.01) {
      const swR = baseR * (1.28 - core.shockwave * 0.92);
      ctx.strokeStyle = acc(core.shockwave * 0.9);
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.arc(cx, cy, swR, 0, Math.PI * 2);
      ctx.stroke();
    }

    requestAnimationFrame(renderFrame);
  }
  requestAnimationFrame(renderFrame);

  // Gatekeeper Approval UI
  function showApproval(pl) {
    pendingApproval = pl;
    enteredChallenge = "";
    wakeDisplay(1.0);
    setVisualState("approval", "GÜVENLİK ONAYI");
    if (bridge && typeof bridge.vibrate === "function") {
      try { bridge.vibrate(240); } catch (_) {}
    }

    const isTier2 = Number(pl.tier) === 2;
    appTierBadge.textContent = isTier2 ? "SEVİYE 2 KRİPTOGRAFİK KİLİT" : "SEVİYE 1 DEĞİŞİKLİK ONAYI";
    appToolName.textContent = `${pl.tool_name}.${pl.action}`;
    appSummary.textContent = pl.summary_tr || "Onay gereken işlem";

    if (pl.diff_preview) {
      appDiff.textContent = pl.diff_preview;
      appDiff.classList.remove("hidden");
    } else {
      appDiff.classList.add("hidden");
    }

    if (isTier2) {
      hmacDisplayCode.textContent = pl.display_challenge_code || "----";
      hmacDots.textContent = "_ _ _ _";
      hmacBox.classList.remove("hidden");
    } else {
      hmacBox.classList.add("hidden");
    }
    approvalModal.classList.remove("hidden");
  }

  function sendApproval(approved) {
    if (!pendingApproval || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({
      type: "approval.resolve",
      payload: {
        approval_id: pendingApproval.approval_id,
        approved: approved,
        challenge_code: approved ? (enteredChallenge || pendingApproval.display_challenge_code || null) : null,
        source_channel: "hud",
      },
    }));
    approvalModal.classList.add("hidden");
    pendingApproval = null;
    setVisualState("gear2", "ONAY İLETİLDİ");
  }

  btnApprove.addEventListener("click", () => sendApproval(true));
  btnReject.addEventListener("click", () => sendApproval(false));
  document.getElementById("numpad").addEventListener("click", (ev) => {
    const key = ev.target.getAttribute("data-k");
    if (!key) return;
    if (key === "C") enteredChallenge = "";
    else if (key === "OK") {
      if (enteredChallenge.length === 4) sendApproval(true);
      return;
    } else if (enteredChallenge.length < 4) {
      enteredChallenge += key;
    }
    hmacDots.textContent = enteredChallenge.padEnd(4, "_").split("").join(" ");
  });

  // WebSocket SynapseBus Client
  function connectWs() {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${window.location.host}/ws/synapse?mode=${encodeURIComponent(mode)}&token=${encodeURIComponent(token)}`;
    connLabel.textContent = "BAĞLANIYOR";
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      reconnectAttempt = 0;
      if (disconnectTimer) {
        clearTimeout(disconnectTimer);
        disconnectTimer = null;
      }
      connLabel.textContent = "CANLI";
      linkTag.textContent = window.location.hostname === "127.0.0.1"
        ? "NEURAL CORE v4.2 // USB TÜNELİ"
        : "NEURAL CORE v4.2 // LAN WI-FI";
    };

    ws.onmessage = (event) => {
      let env;
      try { env = JSON.parse(event.data); } catch (_) { return; }
      const et = env.event_type;
      const pl = env.payload || {};

      if (et === "sys.telemetry") {
        tCpu.textContent = pl.cpu_temp_c != null ? `${pl.cpu_temp_c}°C` : "--°C";
        tNvme.textContent = pl.nvme_temp_c != null ? `${pl.nvme_temp_c}°C` : "--°C";
        tRam.textContent = pl.ram_available_gib != null ? `${pl.ram_available_gib}G` : "--G";
        tGtt.textContent = pl.gtt_used_gib != null ? `${pl.gtt_used_gib}G` : "--G";
        return;
      }

      wakeDisplay(0.96);

      if (et === "sys.lifecycle") {
        if (pl.phase === "boot" || pl.phase === "wake") {
          const nowMs = Date.now();
          if (!lastBootMs || inStandby || nowMs - lastBootMs > 1500) {
            lastBootMs = nowMs;
            playBootSequence();
          }
        } else if (pl.phase === "shutdown" || pl.phase === "standby") {
          playShutdownSequence(pl.message || "GÜÇ KESİLİYOR // BEKLEME MODU");
        } else if (pl.phase === "reload") {
          window.location.reload();
        }
        return;
      }

      if (et === "user.input") {
        setVisualState("gear2", "KOMUT ALINDI");
        pulseEnergy(0.5);
      } else if (et === "brain.gear_selected") {
        const g = Number(pl.gear || 1);
        setVisualState(g >= 2 ? "gear2" : "gear2", g >= 2 ? `VİTES ${g} // DÜŞÜNÜYOR` : "ANALİZ EDİYOR");
        pulseEnergy(0.45);
      } else if (et === "company.stage") {
        const st = String(pl.stage || "");
        const lbl = pl.label_tr || "ŞİRKET ÇALIŞIYOR";
        if (st === "reviewing" || st === "qa_fixing") setVisualState("research", lbl);
        else if (st === "merged") setVisualState("idle", lbl);
        else if (st === "failed" || st === "rejected") setVisualState("approval", lbl);
        else setVisualState("gear2", lbl);
        pulseEnergy(0.72);
      } else if (et === "brain.thought_step") {
        pulseEnergy(0.42);
      } else if (et === "tool.started") {
        const toolName = String(pl.tool || pl.name || "arac").toLowerCase();
        if (toolName.includes("gemini") || toolName.includes("antigravity")) {
          setVisualState("research", "GEMINI // ARAŞTIRIYOR");
          engineTag.textContent = "ANTIGRAVITY CLI // GEMINI 4 PRO";
        } else {
          setVisualState("gear2", `ARAÇ // ${toolName.toUpperCase()}`);
        }
        pulseEnergy(0.65);
      } else if (et === "brain.token_delta") {
        if (core.state !== "stream") {
          setVisualState("stream", "YANITLIYOR");
        }
        pulseEnergy(0.32);
      } else if (et === "brain.final_response") {
        const tm = pl.timings || {};
        const ttft = pl.ttft_ms != null ? Math.round(pl.ttft_ms) : "--";
        const tps = typeof tm.predicted_per_second === "number" ? tm.predicted_per_second.toFixed(2) : "--";
        lastLlmMetrics = `TTFT ${ttft} ms // ${tps} tok/s`;
        lastMetrics.textContent = `${currentFps} FPS // ${lastLlmMetrics}`;
        engineTag.textContent = "QWEN3-CODER 30B // PGVECTOR";
        setVisualState("idle", "ÇEVRİMİÇİ");
      } else if (et === "gate.approval_req") {
        showApproval(pl);
      } else if (et === "gate.approval_res") {
        approvalModal.classList.add("hidden");
        setVisualState("gear2", "İŞLENİYOR");
      } else if (et === "sys.error") {
        setVisualState("approval", "SİSTEM UYARISI");
      }
    };

    ws.onclose = () => {
      connLabel.textContent = "KOPUK";
      if (!disconnectTimer && !inStandby) {
        disconnectTimer = setTimeout(() => {
          playShutdownSequence("BAĞLANTI KESİLDİ // BEKLEME MODU");
        }, 3500);
      }
      const waitMs = Math.min(8000, 1000 * Math.pow(1.4, reconnectAttempt++));
      setTimeout(connectWs, waitMs);
    };
  }

  // Screen tap reveals minimal FX dock for 5s and wakes from standby
  window.addEventListener("pointerdown", (ev) => {
    wakeDisplay(0.96);
    if (inStandby && ws && ws.readyState === WebSocket.OPEN) {
      inStandby = false;
      standbyOverlay.classList.add("hidden");
      setVisualState("idle", "ÇEVRİMİÇİ");
      return;
    }
    if (!approvalModal.classList.contains("hidden")) return;
    touchDock.classList.remove("hidden");
    clearTimeout(dockHideTimer);
    dockHideTimer = setTimeout(() => touchDock.classList.add("hidden"), 5000);
  }, { passive: true });

  document.getElementById("btnBootFx").addEventListener("click", (e) => {
    e.stopPropagation();
    playBootSequence();
  });
  document.getElementById("btnThinkFx").addEventListener("click", (e) => {
    e.stopPropagation();
    setVisualState("gear2", "DÜŞÜNÜYOR");
    pulseEnergy(0.9);
    setTimeout(() => {
      if (core.state === "gear2") setVisualState("research", "GEMINI // ARAŞTIRIYOR");
    }, 1800);
    setTimeout(() => {
      if (core.state === "research") setVisualState("idle", "ÇEVRİMİÇİ");
    }, 3800);
  });
  document.getElementById("btnSleepFx").addEventListener("click", (e) => {
    e.stopPropagation();
    playShutdownSequence("MANUEL UYKU // STANDBY");
  });

  // Live Clock & Auto-Dim after 10 min
  setInterval(() => {
    const d = new Date();
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    const ss = String(d.getSeconds()).padStart(2, "0");
    hudClock.textContent = `${hh}:${mm}:${ss}`;
    standbyClock.textContent = `${hh}:${mm}`;

    if (!isDimmed && !inStandby && Date.now() - lastActivityMs > 600000) {
      sleepDisplay(0.08);
    }
  }, 1000);

  async function reportHeartbeat() {
    let bat = { battery_pct: null, charging: null, temp_c: null };
    let info = { device_id: "web-hud", model: "HUD", has_ir: false };
    if (bridge) {
      try { bat = JSON.parse(bridge.getBatteryJson()); } catch (_) {}
      try { info = JSON.parse(bridge.getDeviceInfoJson()); } catch (_) {}
    }
    if (bat.battery_pct != null) {
      tBat.textContent = `TAB ${bat.battery_pct}%${bat.charging ? "⚡" : ""}`;
      if (bat.temp_c != null && bat.temp_c >= 42.0) {
        tBat.classList.add("alert");
        tBat.textContent = `TAB ${bat.battery_pct}% ${bat.temp_c}°C!`;
      } else {
        tBat.classList.remove("alert");
      }
    }
    try {
      await fetch(`/v1/devices/heartbeat?token=${encodeURIComponent(token)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Jarvis-Token": token },
        body: JSON.stringify({
          device_id: info.device_id || "hud-client",
          model: info.model || "Android HUD",
          battery_pct: bat.battery_pct,
          charging: bat.charging,
          temp_c: bat.temp_c,
          has_ir: Boolean(info.has_ir),
          mode: mode,
        }),
      });
    } catch (_) {}
  }

  reportHeartbeat();
  setInterval(reportHeartbeat, 30000);
  connectWs();
})();
