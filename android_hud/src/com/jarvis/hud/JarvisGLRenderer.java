package com.jarvis.hud;

import android.opengl.GLES20;
import android.opengl.GLSurfaceView;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.ArrayList;
import java.util.Random;

import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/**
 * Hardware-accelerated OpenGL ES 2.0 JARVIS Neural Core renderer (Mali-400 MP2 safe).
 * Renders background glow, motherboard circuits, plasma rings, Stark armor arcs,
 * 48-bar equalizer, 80-node 3D Fibonacci sphere, and photon pulses in 4 batched draw calls.
 */
public final class JarvisGLRenderer implements GLSurfaceView.Renderer {
    public interface FpsListener {
        void onFps(int fps);
    }

    // ---- GLSL ES 1.00 Shaders (mediump safe for Mali-400 MP2) ----
    private static final String BG_VS =
        "attribute vec2 aPos;\n" +
        "varying vec2 vUv;\n" +
        "void main() {\n" +
        "  vUv = aPos;\n" +
        "  gl_Position = vec4(aPos, 0.0, 1.0);\n" +
        "}\n";

    private static final String BG_FS =
        "precision mediump float;\n" +
        "varying vec2 vUv;\n" +
        "uniform vec3 uColor;\n" +
        "uniform float uEnergy;\n" +
        "uniform float uAspect;\n" +
        "void main() {\n" +
        "  vec2 p = vec2(vUv.x * uAspect, vUv.y);\n" +
        "  float d = length(p);\n" +
        "  float glow = exp(-d * d * (2.6 - uEnergy * 0.7)) * (0.20 + uEnergy * 0.16);\n" +
        "  float vig = smoothstep(1.55, 0.45, d);\n" +
        "  vec3 col = vec3(0.012, 0.004, 0.012) + uColor * glow;\n" +
        "  col *= mix(0.32, 1.0, vig);\n" +
        "  gl_FragColor = vec4(col, 1.0);\n" +
        "}\n";

    private static final String COLOR_VS =
        "attribute vec2 aPos;\n" +
        "attribute vec4 aColor;\n" +
        "uniform vec2 uInvHalfSize;\n" +
        "varying vec4 vColor;\n" +
        "void main() {\n" +
        "  vColor = aColor;\n" +
        "  gl_Position = vec4(aPos.x * uInvHalfSize.x, -aPos.y * uInvHalfSize.y, 0.0, 1.0);\n" +
        "}\n";

    private static final String COLOR_FS =
        "precision mediump float;\n" +
        "varying vec4 vColor;\n" +
        "void main() {\n" +
        "  gl_FragColor = vColor;\n" +
        "}\n";

    private static final String POINT_VS =
        "attribute vec2 aPos;\n" +
        "attribute float aSize;\n" +
        "attribute vec4 aColor;\n" +
        "uniform vec2 uInvHalfSize;\n" +
        "varying vec4 vColor;\n" +
        "void main() {\n" +
        "  vColor = aColor;\n" +
        "  gl_PointSize = aSize;\n" +
        "  gl_Position = vec4(aPos.x * uInvHalfSize.x, -aPos.y * uInvHalfSize.y, 0.0, 1.0);\n" +
        "}\n";

    private static final String POINT_FS =
        "precision mediump float;\n" +
        "varying vec4 vColor;\n" +
        "void main() {\n" +
        "  vec2 c = gl_PointCoord - vec2(0.5, 0.5);\n" +
        "  float d = length(c) * 2.0;\n" +
        "  if (d > 1.0) discard;\n" +
        "  float halo = pow(1.0 - d, 3.0);\n" +
        "  float core = smoothstep(0.35, 0.0, d);\n" +
        "  vec3 rgb = mix(vColor.rgb, vec3(1.0, 0.96, 0.95), core * 0.55);\n" +
        "  gl_FragColor = vec4(rgb, vColor.a * (halo * 0.85 + core * 0.65));\n" +
        "}\n";

    // ---- Visual Constants & Buffers ----
    private static final int LINE_STRIDE = 6;   // x, y, r, g, b, a
    private static final int TRI_STRIDE = 6;    // x, y, r, g, b, a
    private static final int PT_STRIDE = 7;     // x, y, size, r, g, b, a
    private static final int MAX_LINE_VERTS = 8192;
    private static final int MAX_TRI_VERTS = 24576;
    private static final int MAX_PT_VERTS = 512;

    private static final int NODES = 80;
    private static final int BAR_COUNT = 48;
    private static final int PLASMA_SEGS = 48;
    private static final int TICK_COUNT = 72;
    private static final int ORBIT_SEGS = 48;

    private static final float[][][] CIRCUITS = new float[][][] {
        // Right wing traces
        {{1.02f,-0.18f}, {1.45f,-0.18f}, {1.65f,-0.38f}, {2.25f,-0.38f}, {2.42f,-0.25f}, {2.85f,-0.25f}},
        {{1.05f,-0.04f}, {1.62f,-0.04f}, {1.78f,-0.14f}, {2.55f,-0.14f}, {2.72f, 0.02f}, {3.05f, 0.02f}},
        {{1.03f, 0.14f}, {1.48f, 0.14f}, {1.66f, 0.34f}, {2.35f, 0.34f}, {2.54f, 0.52f}, {2.95f, 0.52f}},
        {{0.88f,-0.56f}, {1.22f,-0.82f}, {2.05f,-0.82f}, {2.24f,-0.66f}, {2.78f,-0.66f}},
        {{0.84f, 0.58f}, {1.18f, 0.86f}, {1.98f, 0.86f}, {2.15f, 0.72f}, {2.68f, 0.72f}},
        {{0.62f,-0.86f}, {0.95f,-1.16f}, {1.85f,-1.16f}},
        {{0.58f, 0.86f}, {0.90f, 1.15f}, {1.80f, 1.15f}},
        // Left wing traces (mirrored)
        {{-1.02f,-0.18f}, {-1.45f,-0.18f}, {-1.65f,-0.38f}, {-2.25f,-0.38f}, {-2.42f,-0.25f}, {-2.85f,-0.25f}},
        {{-1.05f,-0.04f}, {-1.62f,-0.04f}, {-1.78f,-0.14f}, {-2.55f,-0.14f}, {-2.72f, 0.02f}, {-3.05f, 0.02f}},
        {{-1.03f, 0.14f}, {-1.48f, 0.14f}, {-1.66f, 0.34f}, {-2.35f, 0.34f}, {-2.54f, 0.52f}, {-2.95f, 0.52f}},
        {{-0.88f,-0.56f}, {-1.22f,-0.82f}, {-2.05f,-0.82f}, {-2.24f,-0.66f}, {-2.78f,-0.66f}},
        {{-0.84f, 0.58f}, {-1.18f, 0.86f}, {-1.98f, 0.86f}, {-2.15f, 0.72f}, {-2.68f, 0.72f}},
        {{-0.62f,-0.86f}, {-0.95f,-1.16f}, {-1.85f,-1.16f}},
        {{-0.58f, 0.86f}, {-0.90f, 1.15f}, {-1.80f, 1.15f}},
    };

    private static final boolean[] CIRCUIT_HAS_NODE = new boolean[] {
        true, true, true, true, true, false, false,
        true, true, true, true, true, false, false
    };

    private static final class ArcDef {
        final float r;
        final float lw;
        final float spd;
        final boolean isAccent;
        final float alpha;
        final float[][] spans;
        ArcDef(float r, float lw, float spd, boolean isAccent, float alpha, float[][] spans) {
            this.r = r; this.lw = lw; this.spd = spd;
            this.isAccent = isAccent; this.alpha = alpha; this.spans = spans;
        }
    }

    private static final ArcDef[] ARC_DEFS = new ArcDef[] {
        new ArcDef(0.93f, 4.5f,  0.55f, false, 0.90f, new float[][]{{0.08f,1.35f}, {1.95f,3.25f}, {3.85f,5.40f}}),
        new ArcDef(0.74f, 3.2f, -0.95f, false, 0.78f, new float[][]{{0.35f,1.90f}, {2.45f,4.15f}, {4.65f,5.95f}}),
        new ArcDef(0.67f, 3.0f,  1.35f, true,  0.96f, new float[][]{{0.20f,1.45f}}),
        new ArcDef(0.54f, 2.2f, -1.45f, false, 0.84f, new float[][]{{0.00f,2.50f}, {3.15f,5.65f}}),
    };

    // Precomputed geometry tables
    private final float[] nodeX = new float[NODES];
    private final float[] nodeY = new float[NODES];
    private final float[] nodeZ = new float[NODES];
    private final float[] nodeSize = new float[NODES];
    private final float[] projX = new float[NODES];
    private final float[] projY = new float[NODES];
    private final float[] projZ = new float[NODES];
    private final float[] projSz = new float[NODES];
    private final int[] edgeA;
    private final int[] edgeB;

    private final float[] plasmaAng = new float[PLASMA_SEGS + 1];
    private final float[] plasmaCos = new float[PLASMA_SEGS + 1];
    private final float[] plasmaSin = new float[PLASMA_SEGS + 1];
    private final float[] tickCos = new float[TICK_COUNT];
    private final float[] tickSin = new float[TICK_COUNT];
    private final float[] barCos = new float[BAR_COUNT];
    private final float[] barSin = new float[BAR_COUNT];
    private final float[] orbitCos = new float[ORBIT_SEGS + 1];
    private final float[] orbitSin = new float[ORBIT_SEGS + 1];

    private final float[] pulseT = new float[CIRCUITS.length];
    private final float[] pulseSpd = new float[CIRCUITS.length];
    private final float[] bars = new float[BAR_COUNT];
    private final Random rng = new Random();

    // Pre-allocated native arrays & direct FloatBuffers
    private final float[] lineData = new float[MAX_LINE_VERTS * LINE_STRIDE];
    private final float[] triData = new float[MAX_TRI_VERTS * TRI_STRIDE];
    private final float[] ptData = new float[MAX_PT_VERTS * PT_STRIDE];
    private final FloatBuffer bgBuf;
    private final FloatBuffer lineBuf;
    private final FloatBuffer triBuf;
    private final FloatBuffer ptBuf;
    private int lineFloats = 0;
    private int triFloats = 0;
    private int ptFloats = 0;

    // GL handles
    private int bgProg, bgPosLoc, bgColorLoc, bgEnergyLoc, bgAspectLoc;
    private int colorProg, colorPosLoc, colorColLoc, colorInvHalfLoc;
    private int ptProg, ptPosLoc, ptSizeLoc, ptColLoc, ptInvHalfLoc;

    private int viewW = 1024;
    private int viewH = 600;
    private float densityScale = 1.0f;

    // Thread-safe target state
    private volatile String currentState = "idle";
    private volatile float targetR = 1.0f, targetG = 0.12f, targetB = 0.24f;
    private volatile float targetAccR = 1.0f, targetAccG = 0.51f, targetAccB = 0.31f;
    private volatile float targetSpeed = 0.90f;
    private volatile float targetCircuitBuild = 1.0f;
    private volatile float targetCoreScale = 1.0f;
    private volatile float pendingEnergy = 0.0f;
    private volatile float pendingShockwave = 0.0f;
    private volatile float forceCircuitBuild = -1.0f;
    private volatile float forceCoreScale = -1.0f;

    // Live render state (GL thread only)
    private float curR = 1.0f, curG = 0.12f, curB = 0.24f;
    private float accR = 1.0f, accG = 0.51f, accB = 0.31f;
    private float speed = 0.90f;
    private float energy = 0.28f;
    private float shockwave = 0.0f;
    private float circuitBuild = 1.0f;
    private float coreScale = 1.0f;
    private float angle = 0.0f;
    private float totalTime = 0.0f;
    private long lastNs = 0L;
    private int fpsFrames = 0;
    private long fpsLastMs = 0L;

    private final FpsListener fpsListener;

    public JarvisGLRenderer(FpsListener fpsListener) {
        this.fpsListener = fpsListener;

        // Fibonacci sphere nodes
        double golden = Math.PI * (3.0 - Math.sqrt(5.0));
        for (int i = 0; i < NODES; i++) {
            double y = 1.0 - (i / (double) (NODES - 1)) * 2.0;
            double rad = Math.sqrt(Math.max(0.0, 1.0 - y * y));
            double theta = golden * i;
            nodeX[i] = (float) (Math.cos(theta) * rad);
            nodeY[i] = (float) y;
            nodeZ[i] = (float) (Math.sin(theta) * rad);
            nodeSize[i] = 2.6f + (i % 3) * 1.1f;
        }
        ArrayList<int[]> edges = new ArrayList<int[]>();
        for (int i = 0; i < NODES; i++) {
            for (int j = i + 1; j < NODES; j++) {
                float dx = nodeX[i] - nodeX[j];
                float dy = nodeY[i] - nodeY[j];
                float dz = nodeZ[i] - nodeZ[j];
                if (dx * dx + dy * dy + dz * dz < 0.28f) {
                    edges.add(new int[]{i, j});
                }
            }
        }
        edgeA = new int[edges.size()];
        edgeB = new int[edges.size()];
        for (int i = 0; i < edges.size(); i++) {
            edgeA[i] = edges.get(i)[0];
            edgeB[i] = edges.get(i)[1];
        }

        for (int s = 0; s <= PLASMA_SEGS; s++) {
            float a = (float) ((s / (double) PLASMA_SEGS) * Math.PI * 2.0);
            plasmaAng[s] = a;
            plasmaCos[s] = (float) Math.cos(a);
            plasmaSin[s] = (float) Math.sin(a);
        }
        for (int i = 0; i < TICK_COUNT; i++) {
            float a = (float) ((i / (double) TICK_COUNT) * Math.PI * 2.0);
            tickCos[i] = (float) Math.cos(a);
            tickSin[i] = (float) Math.sin(a);
        }
        for (int i = 0; i < BAR_COUNT; i++) {
            float a = (float) ((i / (double) BAR_COUNT) * Math.PI * 2.0);
            barCos[i] = (float) Math.cos(a);
            barSin[i] = (float) Math.sin(a);
            bars[i] = 0.10f;
        }
        for (int s = 0; s <= ORBIT_SEGS; s++) {
            float a = (float) ((s / (double) ORBIT_SEGS) * Math.PI * 2.0);
            orbitCos[s] = (float) Math.cos(a);
            orbitSin[s] = (float) Math.sin(a);
        }
        for (int i = 0; i < CIRCUITS.length; i++) {
            pulseT[i] = (i * 0.19f) % 1.0f;
            pulseSpd[i] = 0.22f + (i % 4) * 0.08f;
        }

        float[] quad = new float[]{-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f};
        bgBuf = ByteBuffer.allocateDirect(quad.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        bgBuf.put(quad).position(0);

        lineBuf = ByteBuffer.allocateDirect(lineData.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        triBuf = ByteBuffer.allocateDirect(triData.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        ptBuf = ByteBuffer.allocateDirect(ptData.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
    }

    public void setVisualState(String stateName) {
        if (stateName == null) stateName = "idle";
        currentState = stateName;
        if ("boot".equals(stateName)) {
            targetR = 1.00f; targetG = 0.22f; targetB = 0.33f;
            targetAccR = 1.00f; targetAccG = 0.88f; targetAccB = 0.55f;
            targetSpeed = 3.20f; targetCircuitBuild = 1.0f; targetCoreScale = 1.0f;
            pendingShockwave = 1.0f;
        } else if ("gear2".equals(stateName)) {
            targetR = 1.00f; targetG = 0.62f; targetB = 0.00f;
            targetAccR = 1.00f; targetAccG = 0.90f; targetAccB = 0.43f;
            targetSpeed = 2.45f; targetCircuitBuild = 1.0f; targetCoreScale = 1.0f;
        } else if ("research".equals(stateName)) {
            targetR = 0.00f; targetG = 0.90f; targetB = 1.00f;
            targetAccR = 0.67f; targetAccG = 0.96f; targetAccB = 1.00f;
            targetSpeed = 2.90f; targetCircuitBuild = 1.0f; targetCoreScale = 1.0f;
            pendingShockwave = 1.0f;
        } else if ("stream".equals(stateName)) {
            targetR = 1.00f; targetG = 0.16f; targetB = 0.28f;
            targetAccR = 1.00f; targetAccG = 0.92f; targetAccB = 0.88f;
            targetSpeed = 3.05f; targetCircuitBuild = 1.0f; targetCoreScale = 1.0f;
        } else if ("approval".equals(stateName)) {
            targetR = 1.00f; targetG = 0.00f; targetB = 0.18f;
            targetAccR = 1.00f; targetAccG = 1.00f; targetAccB = 1.00f;
            targetSpeed = 3.85f; targetCircuitBuild = 1.0f; targetCoreScale = 1.0f;
            pendingShockwave = 1.0f;
        } else if ("shutdown".equals(stateName)) {
            targetR = 1.00f; targetG = 0.08f; targetB = 0.20f;
            targetAccR = 0.55f; targetAccG = 0.04f; targetAccB = 0.12f;
            targetSpeed = 5.20f; targetCircuitBuild = 0.0f; targetCoreScale = 0.06f;
        } else if ("standby".equals(stateName)) {
            targetR = 0.70f; targetG = 0.06f; targetB = 0.16f;
            targetAccR = 0.35f; targetAccG = 0.04f; targetAccB = 0.08f;
            targetSpeed = 0.20f; targetCircuitBuild = 0.0f; targetCoreScale = 0.25f;
        } else {
            targetR = 1.00f; targetG = 0.12f; targetB = 0.24f;
            targetAccR = 1.00f; targetAccG = 0.51f; targetAccB = 0.31f;
            targetSpeed = 0.90f; targetCircuitBuild = 1.0f; targetCoreScale = 1.0f;
        }
    }

    public void pulseEnergy(float amount) {
        pendingEnergy = Math.min(1.0f, pendingEnergy + amount);
    }

    public void triggerBoot() {
        forceCircuitBuild = 0.0f;
        forceCoreScale = 0.12f;
        setVisualState("boot");
        pulseEnergy(0.70f);
    }

    public void triggerShutdown() {
        setVisualState("shutdown");
    }

    @Override
    public void onSurfaceCreated(GL10 gl, EGLConfig config) {
        GLES20.glClearColor(0.012f, 0.004f, 0.012f, 1.0f);
        GLES20.glDisable(GLES20.GL_DEPTH_TEST);
        GLES20.glDisable(GLES20.GL_CULL_FACE);

        bgProg = linkProgram(BG_VS, BG_FS);
        bgPosLoc = GLES20.glGetAttribLocation(bgProg, "aPos");
        bgColorLoc = GLES20.glGetUniformLocation(bgProg, "uColor");
        bgEnergyLoc = GLES20.glGetUniformLocation(bgProg, "uEnergy");
        bgAspectLoc = GLES20.glGetUniformLocation(bgProg, "uAspect");

        colorProg = linkProgram(COLOR_VS, COLOR_FS);
        colorPosLoc = GLES20.glGetAttribLocation(colorProg, "aPos");
        colorColLoc = GLES20.glGetAttribLocation(colorProg, "aColor");
        colorInvHalfLoc = GLES20.glGetUniformLocation(colorProg, "uInvHalfSize");

        ptProg = linkProgram(POINT_VS, POINT_FS);
        ptPosLoc = GLES20.glGetAttribLocation(ptProg, "aPos");
        ptSizeLoc = GLES20.glGetAttribLocation(ptProg, "aSize");
        ptColLoc = GLES20.glGetAttribLocation(ptProg, "aColor");
        ptInvHalfLoc = GLES20.glGetUniformLocation(ptProg, "uInvHalfSize");

        lastNs = System.nanoTime();
        fpsLastMs = System.currentTimeMillis();
        fpsFrames = 0;
    }

    @Override
    public void onSurfaceChanged(GL10 gl, int width, int height) {
        viewW = Math.max(1, width);
        viewH = Math.max(1, height);
        densityScale = Math.max(0.75f, Math.min(viewW, viewH) / 600.0f);
        GLES20.glViewport(0, 0, viewW, viewH);
    }

    @Override
    public void onDrawFrame(GL10 gl) {
        long nowNs = System.nanoTime();
        float dt = (lastNs == 0L) ? 0.016f : Math.min(0.05f, Math.max(0.001f, (nowNs - lastNs) / 1e9f));
        lastNs = nowNs;
        totalTime += dt;

        // Apply thread-safe impulses
        float pe = pendingEnergy;
        if (pe > 0f) {
            pendingEnergy = 0f;
            energy = Math.min(1.0f, energy + pe);
            for (int i = 0; i < BAR_COUNT; i++) {
                if (rng.nextFloat() < 0.48f) {
                    bars[i] = Math.min(1.0f, bars[i] + 0.35f + rng.nextFloat() * 0.65f);
                }
            }
        }
        float ps = pendingShockwave;
        if (ps > 0f) {
            pendingShockwave = 0f;
            shockwave = Math.max(shockwave, ps);
        }
        float fcb = forceCircuitBuild;
        if (fcb >= 0f) {
            forceCircuitBuild = -1.0f;
            circuitBuild = fcb;
        }
        float fcs = forceCoreScale;
        if (fcs >= 0f) {
            forceCoreScale = -1.0f;
            coreScale = fcs;
        }

        // Physics interpolation
        float cl = Math.min(1.0f, dt * 6.0f);
        curR += (targetR - curR) * cl;
        curG += (targetG - curG) * cl;
        curB += (targetB - curB) * cl;
        accR += (targetAccR - accR) * cl;
        accG += (targetAccG - accG) * cl;
        accB += (targetAccB - accB) * cl;
        speed += (targetSpeed - speed) * Math.min(1.0f, dt * 4.0f);
        circuitBuild += (targetCircuitBuild - circuitBuild) * Math.min(1.0f, dt * 3.2f);
        coreScale += (targetCoreScale - coreScale) * Math.min(1.0f, dt * 4.5f);
        energy = Math.max(0.18f, energy - dt * 0.85f);
        shockwave = Math.max(0.0f, shockwave - dt * 1.3f);
        angle += dt * speed;

        // Live 1s FPS callback
        fpsFrames++;
        long nowMs = System.currentTimeMillis();
        if (nowMs - fpsLastMs >= 1000L) {
            int fps = Math.round((fpsFrames * 1000.0f) / (nowMs - fpsLastMs));
            fpsFrames = 0;
            fpsLastMs = nowMs;
            if (fpsListener != null) {
                fpsListener.onFps(fps);
            }
        }

        // Reset batch counters
        lineFloats = 0;
        triFloats = 0;
        ptFloats = 0;

        float minDim = Math.min(viewW, viewH);
        float baseR = minDim * 0.34f * coreScale;
        float traceBase = minDim * 0.27f;

        // 1. Motherboard Circuit Traces (lines) + Endpoint Pads & Photon Pulses (points)
        if (circuitBuild > 0.01f) {
            float cAlpha = 0.38f + energy * 0.22f;
            for (int i = 0; i < CIRCUITS.length; i++) {
                emitPartialTrace(CIRCUITS[i], traceBase, circuitBuild, curR, curG, curB, cAlpha, CIRCUIT_HAS_NODE[i]);
            }
        }
        if (circuitBuild > 0.40f) {
            float dir = "shutdown".equals(currentState) ? -1.0f : 1.0f;
            for (int i = 0; i < CIRCUITS.length; i++) {
                float t = (pulseT[i] + dir * dt * pulseSpd[i] * (0.6f + speed * 0.65f) + 1.0f) % 1.0f;
                pulseT[i] = t;
                if (t > circuitBuild) continue;
                float[][] pts = CIRCUITS[i];
                float idxF = t * (pts.length - 1);
                int idx = Math.min(pts.length - 2, Math.max(0, (int) idxF));
                float f = idxF - idx;
                float px = (pts[idx][0] + (pts[idx + 1][0] - pts[idx][0]) * f) * traceBase;
                float py = (pts[idx][1] + (pts[idx + 1][1] - pts[idx][1]) * f) * traceBase;
                addPoint(px, py, 22.0f * densityScale, accR, accG, accB, 0.98f);
            }
        }

        // 2. Organic Undulating Plasma Membrane Rings (2 thick additive triangle ribbons)
        for (int layer = 0; layer < 2; layer++) {
            float waveAmp = baseR * (0.028f + energy * 0.045f) * (layer + 1) * 0.55f;
            float ringR = baseR * (0.97f + layer * 0.065f);
            float phase1 = angle * (1.8f + layer * 0.7f);
            float phase2 = angle * 1.1f;
            int freq1 = 5 + layer * 2;
            float halfW = (layer == 0 ? 1.6f : 1.2f) * densityScale;
            float alpha = 0.32f - layer * 0.10f;

            float prevInX = 0, prevInY = 0, prevOutX = 0, prevOutY = 0;
            for (int s = 0; s <= PLASMA_SEGS; s++) {
                float a = plasmaAng[s];
                float n = (float) (Math.sin(a * freq1 + phase1) * Math.cos(a * 3.0f - phase2));
                float rr = ringR + n * waveAmp;
                float inX = plasmaCos[s] * (rr - halfW);
                float inY = plasmaSin[s] * (rr - halfW);
                float outX = plasmaCos[s] * (rr + halfW);
                float outY = plasmaSin[s] * (rr + halfW);
                if (s > 0) {
                    addQuad(prevInX, prevInY, prevOutX, prevOutY, outX, outY, inX, inY, curR, curG, curB, alpha);
                }
                prevInX = inX; prevInY = inY;
                prevOutX = outX; prevOutY = outY;
            }
        }

        // 3. 72 Rotating Compass Bezel Ticks (lines)
        float tickRot = angle * 0.14f;
        float cosT = (float) Math.cos(tickRot), sinT = (float) Math.sin(tickRot);
        float rMaj = baseR * 0.80f, rMin = baseR * 0.84f, rOut = baseR * 0.89f;
        for (int i = 0; i < TICK_COUNT; i++) {
            boolean major = (i % 6) == 0;
            float rx = tickCos[i] * cosT - tickSin[i] * sinT;
            float ry = tickCos[i] * sinT + tickSin[i] * cosT;
            float r1 = major ? rMaj : rMin;
            float a = major ? 0.88f : 0.30f;
            addLine(rx * r1, ry * r1, rx * rOut, ry * rOut, curR, curG, curB, a);
        }

        // 4. Heavy Glowing Stark Armor Arcs (4 concentric rings, double additive ribbons: halo + sharp core)
        for (int k = 0; k < ARC_DEFS.length; k++) {
            ArcDef seg = ARC_DEFS[k];
            float rr = baseR * seg.r;
            float rot = angle * seg.spd;
            float rC = seg.isAccent ? accR : curR;
            float gC = seg.isAccent ? accG : curG;
            float bC = seg.isAccent ? accB : curB;
            float lwScaled = seg.lw * densityScale;
            for (int j = 0; j < seg.spans.length; j++) {
                float sA = seg.spans[j][0] + rot;
                float eA = seg.spans[j][1] + rot;
                // Halo pass + sharp core pass (true hardware additive bloom)
                emitArcRibbon(rr, sA, eA, (lwScaled + 9.0f * densityScale) * 0.5f, rC, gC, bC, 0.22f);
                emitArcRibbon(rr, sA, eA, lwScaled * 0.5f, rC, gC, bC, seg.alpha);
            }
        }

        // 5. 48-Bar Radial Harmonic Frequency Ring (oriented quads in triData)
        float barRot = -angle * 0.25f;
        float cosB = (float) Math.cos(barRot), sinB = (float) Math.sin(barRot);
        float barBaseR = baseR * 0.57f;
        float barScaleR = baseR * 0.14f;
        float energyMul = 0.38f + energy * 0.82f;
        float barDecay = dt * 2.1f;
        float waveT = totalTime * 5.0f;
        float halfBarW = 1.35f * densityScale;
        for (int i = 0; i < BAR_COUNT; i++) {
            bars[i] = Math.max(0.06f, bars[i] - barDecay);
            float harmonic = 0.1f * (float) Math.sin(waveT + i * 0.42f);
            float amp = Math.max(0.06f, bars[i] + harmonic) * energyMul;
            float r2 = barBaseR + barScaleR * amp;
            float ux = barCos[i] * cosB - barSin[i] * sinB;
            float uy = barCos[i] * sinB + barSin[i] * cosB;
            float px = -uy * halfBarW;
            float py = ux * halfBarW;
            boolean hot = amp > 0.55f;
            float br = hot ? accR : curR;
            float bg = hot ? accG : curG;
            float bb = hot ? accB : curB;
            float ba = hot ? 0.92f : Math.min(0.88f, 0.44f + amp * 0.52f);
            addQuad(
                ux * barBaseR - px, uy * barBaseR - py,
                ux * barBaseR + px, uy * barBaseR + py,
                ux * r2 + px, uy * r2 + py,
                ux * r2 - px, uy * r2 - py,
                br, bg, bb, ba
            );
        }

        // 6. 3D Rotating Fibonacci Neural Sphere (80 nodes + edges + tilted orbital ellipses)
        float sphereR = baseR * 0.47f;
        float rotY = angle * 0.48f;
        float rotX = 0.35f * (float) Math.sin(totalTime * 0.7f);
        float cosY = (float) Math.cos(rotY), sinY = (float) Math.sin(rotY);
        float cosX = (float) Math.cos(rotX), sinX = (float) Math.sin(rotX);

        for (int i = 0; i < NODES; i++) {
            float x1 = nodeX[i] * cosY - nodeZ[i] * sinY;
            float z1 = nodeX[i] * sinY + nodeZ[i] * cosY;
            float y2 = nodeY[i] * cosX - z1 * sinX;
            float z2 = nodeY[i] * sinX + z1 * cosX;
            float persp = 2.6f / (2.6f - z2 * 0.65f);
            projX[i] = x1 * sphereR * persp;
            projY[i] = y2 * sphereR * persp;
            projZ[i] = z2;
            projSz[i] = nodeSize[i] * persp * densityScale * 2.2f;
        }
        for (int e = 0; e < edgeA.length; e++) {
            int ia = edgeA[e], ib = edgeB[e];
            float depth = (projZ[ia] + projZ[ib]) * 0.5f;
            if (depth < -0.35f) continue;
            float ea = Math.max(0.08f, Math.min(0.65f, (depth + 1.0f) * 0.22f + energy * 0.16f));
            addLine(projX[ia], projY[ia], projX[ib], projY[ib], curR, curG, curB, ea);
        }
        for (int i = 0; i < NODES; i++) {
            boolean front = projZ[i] > 0.40f;
            float na = Math.min(0.96f, Math.max(0.22f, (projZ[i] + 1.0f) * 0.44f));
            addPoint(projX[i], projY[i], projSz[i],
                front ? accR : curR, front ? accG : curG, front ? accB : curB, na);
        }

        // Tilted 3D Orbital Ellipses around sphere
        float orbA = sphereR * 1.48f;
        float orbB = sphereR * 0.44f;
        for (int idx = 0; idx < 2; idx++) {
            float tilt = (idx == 0 ? 0.45f : -0.45f) + angle * (idx == 0 ? 0.12f : -0.10f);
            float ct = (float) Math.cos(tilt), st = (float) Math.sin(tilt);
            float px0 = orbitCos[0] * orbA * ct - orbitSin[0] * orbB * st;
            float py0 = orbitCos[0] * orbA * st + orbitSin[0] * orbB * ct;
            for (int s = 1; s <= ORBIT_SEGS; s++) {
                float ex = orbitCos[s] * orbA;
                float ey = orbitSin[s] * orbB;
                float rx = ex * ct - ey * st;
                float ry = ex * st + ey * ct;
                addLine(px0, py0, rx, ry, curR, curG, curB, 0.34f);
                px0 = rx; py0 = ry;
            }
        }

        // 7. Shockwave Ring
        if (shockwave > 0.01f) {
            float swR = baseR * (1.28f - shockwave * 0.92f);
            emitArcRibbon(swR, 0.0f, (float) (Math.PI * 2.0), 2.2f * densityScale, accR, accG, accB, shockwave * 0.9f);
        }

        // ---- Execute 4 Hardware Draw Calls ----
        float invHalfX = 2.0f / viewW;
        float invHalfY = 2.0f / viewH;

        // Draw 1: Procedural radial glow + dark vignette backdrop (opaque)
        GLES20.glDisable(GLES20.GL_BLEND);
        GLES20.glUseProgram(bgProg);
        GLES20.glUniform3f(bgColorLoc, curR, curG, curB);
        GLES20.glUniform1f(bgEnergyLoc, energy);
        GLES20.glUniform1f(bgAspectLoc, (float) viewW / viewH);
        GLES20.glEnableVertexAttribArray(bgPosLoc);
        bgBuf.position(0);
        GLES20.glVertexAttribPointer(bgPosLoc, 2, GLES20.GL_FLOAT, false, 8, bgBuf);
        GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
        GLES20.glDisableVertexAttribArray(bgPosLoc);

        // Enable additive neon blending for HUD geometry
        GLES20.glEnable(GLES20.GL_BLEND);
        GLES20.glBlendFunc(GLES20.GL_SRC_ALPHA, GLES20.GL_ONE);

        // Draw 2: Batched Lines (Circuits + Ticks + Sphere Edges + Orbits)
        if (lineFloats > 0) {
            lineBuf.position(0);
            lineBuf.put(lineData, 0, lineFloats);
            GLES20.glUseProgram(colorProg);
            GLES20.glUniform2f(colorInvHalfLoc, invHalfX, invHalfY);
            GLES20.glEnableVertexAttribArray(colorPosLoc);
            GLES20.glEnableVertexAttribArray(colorColLoc);
            lineBuf.position(0);
            GLES20.glVertexAttribPointer(colorPosLoc, 2, GLES20.GL_FLOAT, false, LINE_STRIDE * 4, lineBuf);
            lineBuf.position(2);
            GLES20.glVertexAttribPointer(colorColLoc, 4, GLES20.GL_FLOAT, false, LINE_STRIDE * 4, lineBuf);
            GLES20.glDrawArrays(GLES20.GL_LINES, 0, lineFloats / LINE_STRIDE);
            GLES20.glDisableVertexAttribArray(colorPosLoc);
            GLES20.glDisableVertexAttribArray(colorColLoc);
        }

        // Draw 3: Batched Triangles (Plasma Ribbons + Stark Halo/Core Arcs + Equalizer Bars + Shockwave)
        if (triFloats > 0) {
            triBuf.position(0);
            triBuf.put(triData, 0, triFloats);
            GLES20.glUseProgram(colorProg);
            GLES20.glUniform2f(colorInvHalfLoc, invHalfX, invHalfY);
            GLES20.glEnableVertexAttribArray(colorPosLoc);
            GLES20.glEnableVertexAttribArray(colorColLoc);
            triBuf.position(0);
            GLES20.glVertexAttribPointer(colorPosLoc, 2, GLES20.GL_FLOAT, false, TRI_STRIDE * 4, triBuf);
            triBuf.position(2);
            GLES20.glVertexAttribPointer(colorColLoc, 4, GLES20.GL_FLOAT, false, TRI_STRIDE * 4, triBuf);
            GLES20.glDrawArrays(GLES20.GL_TRIANGLES, 0, triFloats / TRI_STRIDE);
            GLES20.glDisableVertexAttribArray(colorPosLoc);
            GLES20.glDisableVertexAttribArray(colorColLoc);
        }

        // Draw 4: Batched Soft Bloom Points (Photon Pulses + Circuit Pads + Sphere Nodes)
        if (ptFloats > 0) {
            ptBuf.position(0);
            ptBuf.put(ptData, 0, ptFloats);
            GLES20.glUseProgram(ptProg);
            GLES20.glUniform2f(ptInvHalfLoc, invHalfX, invHalfY);
            GLES20.glEnableVertexAttribArray(ptPosLoc);
            GLES20.glEnableVertexAttribArray(ptSizeLoc);
            GLES20.glEnableVertexAttribArray(ptColLoc);
            ptBuf.position(0);
            GLES20.glVertexAttribPointer(ptPosLoc, 2, GLES20.GL_FLOAT, false, PT_STRIDE * 4, ptBuf);
            ptBuf.position(2);
            GLES20.glVertexAttribPointer(ptSizeLoc, 1, GLES20.GL_FLOAT, false, PT_STRIDE * 4, ptBuf);
            ptBuf.position(3);
            GLES20.glVertexAttribPointer(ptColLoc, 4, GLES20.GL_FLOAT, false, PT_STRIDE * 4, ptBuf);
            GLES20.glDrawArrays(GLES20.GL_POINTS, 0, ptFloats / PT_STRIDE);
            GLES20.glDisableVertexAttribArray(ptPosLoc);
            GLES20.glDisableVertexAttribArray(ptSizeLoc);
            GLES20.glDisableVertexAttribArray(ptColLoc);
        }
    }

    // ---- Geometry Emission Helpers (Zero Allocation) ----
    private void addLine(float x1, float y1, float x2, float y2, float r, float g, float b, float a) {
        if (lineFloats + LINE_STRIDE * 2 > lineData.length) return;
        int o = lineFloats;
        lineData[o] = x1; lineData[o + 1] = y1; lineData[o + 2] = r; lineData[o + 3] = g; lineData[o + 4] = b; lineData[o + 5] = a;
        lineData[o + 6] = x2; lineData[o + 7] = y2; lineData[o + 8] = r; lineData[o + 9] = g; lineData[o + 10] = b; lineData[o + 11] = a;
        lineFloats = o + 12;
    }

    private void addQuad(float x0, float y0, float x1, float y1, float x2, float y2, float x3, float y3,
                         float r, float g, float b, float a) {
        if (triFloats + TRI_STRIDE * 6 > triData.length) return;
        int o = triFloats;
        // Tri 1: 0, 1, 2
        triData[o] = x0; triData[o+1] = y0; triData[o+2] = r; triData[o+3] = g; triData[o+4] = b; triData[o+5] = a;
        triData[o+6] = x1; triData[o+7] = y1; triData[o+8] = r; triData[o+9] = g; triData[o+10] = b; triData[o+11] = a;
        triData[o+12] = x2; triData[o+13] = y2; triData[o+14] = r; triData[o+15] = g; triData[o+16] = b; triData[o+17] = a;
        // Tri 2: 0, 2, 3
        triData[o+18] = x0; triData[o+19] = y0; triData[o+20] = r; triData[o+21] = g; triData[o+22] = b; triData[o+23] = a;
        triData[o+24] = x2; triData[o+25] = y2; triData[o+26] = r; triData[o+27] = g; triData[o+28] = b; triData[o+29] = a;
        triData[o+30] = x3; triData[o+31] = y3; triData[o+32] = r; triData[o+33] = g; triData[o+34] = b; triData[o+35] = a;
        triFloats = o + 36;
    }

    private void addPoint(float x, float y, float size, float r, float g, float b, float a) {
        if (ptFloats + PT_STRIDE > ptData.length) return;
        int o = ptFloats;
        ptData[o] = x; ptData[o + 1] = y; ptData[o + 2] = size;
        ptData[o + 3] = r; ptData[o + 4] = g; ptData[o + 5] = b; ptData[o + 6] = a;
        ptFloats = o + PT_STRIDE;
    }

    private void emitArcRibbon(float r, float startAng, float endAng, float halfW,
                               float cr, float cg, float cb, float alpha) {
        float span = endAng - startAng;
        int segs = Math.max(8, Math.min(48, (int) Math.ceil(span * 10.0f)));
        float rIn = Math.max(1.0f, r - halfW);
        float rOut = r + halfW;
        float c0 = (float) Math.cos(startAng), s0 = (float) Math.sin(startAng);
        float pxIn = c0 * rIn, pyIn = s0 * rIn;
        float pxOut = c0 * rOut, pyOut = s0 * rOut;
        for (int i = 1; i <= segs; i++) {
            float a = startAng + (span * i) / segs;
            float ca = (float) Math.cos(a), sa = (float) Math.sin(a);
            float nxIn = ca * rIn, nyIn = sa * rIn;
            float nxOut = ca * rOut, nyOut = sa * rOut;
            addQuad(pxIn, pyIn, pxOut, pyOut, nxOut, nyOut, nxIn, nyIn, cr, cg, cb, alpha);
            pxIn = nxIn; pyIn = nyIn;
            pxOut = nxOut; pyOut = nyOut;
        }
    }

    private void emitPartialTrace(float[][] pts, float traceBase, float progress,
                                  float cr, float cg, float cb, float alpha, boolean hasEndNode) {
        float totalLen = 0.0f;
        for (int i = 1; i < pts.length; i++) {
            float dx = (pts[i][0] - pts[i - 1][0]) * traceBase;
            float dy = (pts[i][1] - pts[i - 1][1]) * traceBase;
            totalLen += (float) Math.hypot(dx, dy);
        }
        float rem = totalLen * Math.min(1.0f, progress);
        float endX = pts[0][0] * traceBase;
        float endY = pts[0][1] * traceBase;
        for (int i = 1; i < pts.length && rem > 0.0f; i++) {
            float x1 = pts[i - 1][0] * traceBase;
            float y1 = pts[i - 1][1] * traceBase;
            float x2 = pts[i][0] * traceBase;
            float y2 = pts[i][1] * traceBase;
            float l = (float) Math.hypot(x2 - x1, y2 - y1);
            if (rem >= l || l < 0.001f) {
                addLine(x1, y1, x2, y2, cr, cg, cb, alpha);
                endX = x2; endY = y2;
                rem -= l;
            } else {
                float f = rem / l;
                endX = x1 + (x2 - x1) * f;
                endY = y1 + (y2 - y1) * f;
                addLine(x1, y1, endX, endY, cr, cg, cb, alpha);
                rem = 0.0f;
            }
        }
        if (hasEndNode && progress > 0.92f) {
            addPoint(endX, endY, 10.0f * densityScale, cr, cg, cb, 0.92f);
        }
    }

    private static int compileShader(int type, String src) {
        int s = GLES20.glCreateShader(type);
        GLES20.glShaderSource(s, src);
        GLES20.glCompileShader(s);
        int[] ok = new int[1];
        GLES20.glGetShaderiv(s, GLES20.GL_COMPILE_STATUS, ok, 0);
        if (ok[0] == 0) {
            String log = GLES20.glGetShaderInfoLog(s);
            GLES20.glDeleteShader(s);
            throw new RuntimeException("GLSL compile error: " + log);
        }
        return s;
    }

    private static int linkProgram(String vsSrc, String fsSrc) {
        int vs = compileShader(GLES20.GL_VERTEX_SHADER, vsSrc);
        int fs = compileShader(GLES20.GL_FRAGMENT_SHADER, fsSrc);
        int p = GLES20.glCreateProgram();
        GLES20.glAttachShader(p, vs);
        GLES20.glAttachShader(p, fs);
        GLES20.glLinkProgram(p);
        int[] ok = new int[1];
        GLES20.glGetProgramiv(p, GLES20.GL_LINK_STATUS, ok, 0);
        if (ok[0] == 0) {
            String log = GLES20.glGetProgramInfoLog(p);
            GLES20.glDeleteProgram(p);
            throw new RuntimeException("GLSL link error: " + log);
        }
        return p;
    }
}
