package com.jarvis.hud;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.ConsumerIrManager;
import android.opengl.GLSurfaceView;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class MainActivity extends Activity implements SynapseWsClient.Listener, JarvisGLRenderer.FpsListener {
    private static final String PREFS_NAME = "jarvis_hud_prefs";
    private static final String KEY_TOKEN = "hud_token";
    private static final String KEY_LAN_HOST = "lan_host";
    private static final String DEFAULT_LAN_HOST = "192.168.1.12";

    private static final int COL_CRIMSON = 0xFFFF1F3D;
    private static final int COL_AMBER = 0xFFFF9D00;
    private static final int COL_CYAN = 0xFF00E5FF;
    private static final int COL_EMBER = 0xFFFF5238;
    private static final int COL_TEXT = 0xFFFFE9EC;
    private static final int COL_MUTED = 0xB8FFAFBC;
    private static final int COL_CARD_BG = 0xCC0A0206;

    private Handler mainHandler;
    private SharedPreferences prefs;
    private float dp = 1.0f;

    private GLSurfaceView glView;
    private JarvisGLRenderer renderer;
    private SynapseWsClient wsClient;

    // Corner HUD views
    private LinearLayout cardTL, cardTR, cardBL, cardBR;
    private GradientDrawable bgTL, bgTR, bgBL, bgBR, connTagBg, dockBg, bootBg, standbyHaloBg;
    private TextView brandNameView, connLabelView, linkTagView;
    private TextView hudClockView, batView;
    private TextView tCpuView, tNvmeView, tRamView, tGttView;
    private TextView engineTagView, metricsView;
    private TextView coreStateView;

    // Overlays
    private LinearLayout touchDock;
    private LinearLayout bootBanner;
    private TextView bootLineView;
    private LinearLayout standbyOverlay;
    private TextView standbyClockView, standbyTitleView, standbySubView;

    // Gatekeeper Approval Modal
    private FrameLayout approvalModal;
    private TextView appTierBadge, appToolName, appSummary, appDiff;
    private LinearLayout hmacBox;
    private TextView hmacPrompt, hmacDots;
    private String pendingApprovalId = null;
    private String pendingFallbackCode = null;
    private String enteredChallenge = "";

    // State
    private volatile boolean destroyed = false;
    private boolean inStandby = false;
    private boolean isDimmed = false;
    private long lastActivityMs = 0L;
    private long lastBootMs = 0L;
    private int currentFps = 0;
    private String lastLlmMetrics = "TTFT -- ms // -- tok/s";
    private String currentStateName = "idle";

    private final SimpleDateFormat fmtClockSec = new SimpleDateFormat("HH:mm:ss", Locale.US);
    private final SimpleDateFormat fmtClockMin = new SimpleDateFormat("HH:mm", Locale.US);

    private final Runnable hideDockRunnable = new Runnable() {
        @Override
        public void run() {
            if (touchDock != null) touchDock.setVisibility(View.GONE);
        }
    };

    private final Runnable disconnectStandbyRunnable = new Runnable() {
        @Override
        public void run() {
            if (!inStandby) {
                playShutdownSequence("BAĞLANTI KESİLDİ // BEKLEME MODU");
            }
        }
    };

    private final Runnable clockTickRunnable = new Runnable() {
        @Override
        public void run() {
            if (destroyed) return;
            Date now = new Date();
            if (hudClockView != null) hudClockView.setText(fmtClockSec.format(now));
            if (standbyClockView != null) standbyClockView.setText(fmtClockMin.format(now));
            if (!isDimmed && !inStandby && System.currentTimeMillis() - lastActivityMs > 600000L) {
                sleepDisplay(0.08f);
            }
            mainHandler.postDelayed(this, 1000L);
        }
    };

    private final Runnable heartbeatRunnable = new Runnable() {
        @Override
        public void run() {
            if (destroyed) return;
            sendBatteryHeartbeat();
            mainHandler.postDelayed(this, 30000L);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        applyImmersiveMode();

        dp = getResources().getDisplayMetrics().density;
        mainHandler = new Handler(Looper.getMainLooper());
        prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        consumeIntentExtras(getIntent());
        lastActivityMs = System.currentTimeMillis();

        FrameLayout root = buildHudLayout();
        setContentView(root);

        applyStateAccent(COL_CRIMSON, "BAŞLATILIYOR");
        wsClient = new SynapseWsClient(this);
        restartWsClient();

        mainHandler.post(clockTickRunnable);
        mainHandler.postDelayed(heartbeatRunnable, 1200L);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (consumeIntentExtras(intent)) {
            restartWsClient();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyImmersiveMode();
        if (glView != null) glView.onResume();
    }

    @Override
    protected void onPause() {
        if (glView != null) glView.onPause();
        super.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) applyImmersiveMode();
    }

    @Override
    protected void onDestroy() {
        destroyed = true;
        if (mainHandler != null) mainHandler.removeCallbacksAndMessages(null);
        if (wsClient != null) wsClient.stop();
        super.onDestroy();
    }

    private void restartWsClient() {
        String host = prefs.getString(KEY_LAN_HOST, DEFAULT_LAN_HOST);
        String tok = prefs.getString(KEY_TOKEN, "");
        if (wsClient != null) wsClient.start(host, tok);
    }

    private boolean consumeIntentExtras(Intent intent) {
        if (intent == null) return false;
        boolean updated = false;
        SharedPreferences.Editor ed = prefs.edit();
        String tok = intent.getStringExtra("jarvis_token");
        if (tok != null && !tok.trim().isEmpty()) {
            ed.putString(KEY_TOKEN, tok.trim());
            updated = true;
        }
        String host = intent.getStringExtra("jarvis_lan_host");
        if (host != null && !host.trim().isEmpty()) {
            ed.putString(KEY_LAN_HOST, host.trim());
            updated = true;
        }
        if (updated) ed.apply();
        return updated;
    }

    private void applyImmersiveMode() {
        View decor = getWindow().getDecorView();
        decor.setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
        );
    }

    // ---- Native UI Builder ----
    private int px(float d) {
        return Math.round(d * dp);
    }

    private GradientDrawable makeCardDrawable(int borderColor, int bgColor, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(bgColor);
        g.setCornerRadius(px(radiusDp));
        g.setStroke(Math.max(1, px(1)), borderColor);
        return g;
    }

    private TextView makeLabel(String txt, float sp, int color, boolean bold) {
        TextView tv = new TextView(this);
        tv.setText(txt);
        tv.setTextColor(color);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        tv.setTypeface(Typeface.MONOSPACE, bold ? Typeface.BOLD : Typeface.NORMAL);
        tv.setIncludeFontPadding(false);
        return tv;
    }

    private FrameLayout buildHudLayout() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xFF030103);

        // Layer 0: Native OpenGL ES 2.0 Surface
        renderer = new JarvisGLRenderer(this);
        glView = new GLSurfaceView(this);
        glView.setEGLContextClientVersion(2);
        glView.setPreserveEGLContextOnPause(true);
        glView.setRenderer(renderer);
        glView.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);
        root.addView(glView, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        // Tap handling on root to wake or show minimal FX dock
        root.setOnTouchListener(new View.OnTouchListener() {
            @Override
            public boolean onTouch(View v, MotionEvent event) {
                if (event.getAction() == MotionEvent.ACTION_DOWN) {
                    handleScreenTap();
                }
                return false;
            }
        });

        int padH = px(10), padV = px(6), margin = px(12);

        // Top-Left Card
        bgTL = makeCardDrawable(0x44FF1F3D, COL_CARD_BG, 4);
        cardTL = new LinearLayout(this);
        cardTL.setOrientation(LinearLayout.VERTICAL);
        cardTL.setBackground(bgTL);
        cardTL.setPadding(padH, padV, padH, padV);

        LinearLayout brandRow = new LinearLayout(this);
        brandRow.setOrientation(LinearLayout.HORIZONTAL);
        brandRow.setGravity(Gravity.CENTER_VERTICAL);
        brandNameView = makeLabel("J.A.R.V.I.S.", 13, COL_CRIMSON, true);
        brandNameView.setLetterSpacing(0.22f);
        connTagBg = makeCardDrawable(COL_CRIMSON, Color.TRANSPARENT, 3);
        connLabelView = makeLabel("BAĞLANIYOR", 9, COL_CRIMSON, true);
        connLabelView.setBackground(connTagBg);
        connLabelView.setPadding(px(6), px(1), px(6), px(1));
        LinearLayout.LayoutParams connLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        connLp.leftMargin = px(8);
        brandRow.addView(brandNameView);
        brandRow.addView(connLabelView, connLp);

        linkTagView = makeLabel("NEURAL CORE v4.4 // GLES2", 10, COL_MUTED, false);
        linkTagView.setPadding(0, px(3), 0, 0);
        cardTL.addView(brandRow);
        cardTL.addView(linkTagView);

        FrameLayout.LayoutParams lpTL = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.START);
        lpTL.setMargins(margin, margin, margin, margin);
        root.addView(cardTL, lpTL);

        // Top-Right Card
        bgTR = makeCardDrawable(0x44FF1F3D, COL_CARD_BG, 4);
        cardTR = new LinearLayout(this);
        cardTR.setOrientation(LinearLayout.VERTICAL);
        cardTR.setGravity(Gravity.END);
        cardTR.setBackground(bgTR);
        cardTR.setPadding(padH, padV, padH, padV);
        hudClockView = makeLabel("00:00:00", 15, COL_TEXT, true);
        hudClockView.setLetterSpacing(0.14f);
        batView = makeLabel("TAB --%", 10, COL_MUTED, false);
        batView.setPadding(0, px(3), 0, 0);
        cardTR.addView(hudClockView);
        cardTR.addView(batView);

        FrameLayout.LayoutParams lpTR = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.END);
        lpTR.setMargins(margin, margin, margin, margin);
        root.addView(cardTR, lpTR);

        // Bottom-Left Card (CPU, NVMe, RAM, GTT)
        bgBL = makeCardDrawable(0x44FF1F3D, COL_CARD_BG, 4);
        cardBL = new LinearLayout(this);
        cardBL.setOrientation(LinearLayout.HORIZONTAL);
        cardBL.setBackground(bgBL);
        cardBL.setPadding(padH, padV, padH, padV);
        tCpuView = addMiniStat(cardBL, "CPU", "--°C", false);
        tNvmeView = addMiniStat(cardBL, "NVMe", "--°C", true);
        tRamView = addMiniStat(cardBL, "RAM", "--G", true);
        tGttView = addMiniStat(cardBL, "GTT", "--G", true);

        FrameLayout.LayoutParams lpBL = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.START);
        lpBL.setMargins(margin, margin, margin, margin);
        root.addView(cardBL, lpBL);

        // Bottom-Right Card (Engine + Live FPS)
        bgBR = makeCardDrawable(0x44FF1F3D, COL_CARD_BG, 4);
        cardBR = new LinearLayout(this);
        cardBR.setOrientation(LinearLayout.VERTICAL);
        cardBR.setGravity(Gravity.END);
        cardBR.setBackground(bgBR);
        cardBR.setPadding(padH, padV, padH, padV);
        engineTagView = makeLabel("QWEN3 UD-Q3 // PGVECTOR", 10, COL_MUTED, false);
        metricsView = makeLabel("-- FPS // TTFT -- ms", 10, COL_MUTED, true);
        metricsView.setPadding(0, px(3), 0, 0);
        cardBR.addView(engineTagView);
        cardBR.addView(metricsView);

        FrameLayout.LayoutParams lpBR = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.END);
        lpBR.setMargins(margin, margin, margin, margin);
        root.addView(cardBR, lpBR);

        // Center Core Label
        LinearLayout centerBox = new LinearLayout(this);
        centerBox.setOrientation(LinearLayout.VERTICAL);
        centerBox.setGravity(Gravity.CENTER);
        TextView coreTitle = makeLabel("J.A.R.V.I.S.", 18, Color.WHITE, true);
        coreTitle.setLetterSpacing(0.32f);
        coreTitle.setShadowLayer(px(8), 0, 0, COL_CRIMSON);
        coreStateView = makeLabel("BAŞLATILIYOR", 10, COL_CRIMSON, true);
        coreStateView.setLetterSpacing(0.24f);
        coreStateView.setPadding(0, px(4), 0, 0);
        centerBox.addView(coreTitle);
        centerBox.addView(coreStateView);

        FrameLayout.LayoutParams lpCenter = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        root.addView(centerBox, lpCenter);

        // Boot Banner Ticker
        bootBg = makeCardDrawable(COL_CRIMSON, 0xDC120208, 4);
        bootBanner = new LinearLayout(this);
        bootBanner.setBackground(bootBg);
        bootBanner.setPadding(px(16), px(7), px(16), px(7));
        bootBanner.setVisibility(View.GONE);
        bootLineView = makeLabel("[OK] VULKAN GTT 24G // NEURAL CORE IGNITION", 11, 0xFFFFD6DE, true);
        bootBanner.addView(bootLineView);
        FrameLayout.LayoutParams lpBoot = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        lpBoot.bottomMargin = px(62);
        root.addView(bootBanner, lpBoot);

        // Auto-Hiding Touch Dock
        dockBg = makeCardDrawable(COL_CRIMSON, 0xE60C0206, 6);
        touchDock = new LinearLayout(this);
        touchDock.setOrientation(LinearLayout.HORIZONTAL);
        touchDock.setBackground(dockBg);
        touchDock.setPadding(px(10), px(6), px(10), px(6));
        touchDock.setVisibility(View.GONE);
        touchDock.addView(makeDockButton("BOOT FX", new View.OnClickListener() {
            @Override public void onClick(View v) { playBootSequence(); }
        }, false));
        touchDock.addView(makeDockButton("DÜŞÜNME FX", new View.OnClickListener() {
            @Override public void onClick(View v) { triggerDemoThink(); }
        }, true));
        touchDock.addView(makeDockButton("UYKU FX", new View.OnClickListener() {
            @Override public void onClick(View v) { playShutdownSequence("MANUEL UYKU // STANDBY"); }
        }, true));
        FrameLayout.LayoutParams lpDock = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        lpDock.bottomMargin = px(14);
        root.addView(touchDock, lpDock);

        // Standby Full-Screen Overlay (solid dark crimson backdrop)
        standbyOverlay = new LinearLayout(this);
        standbyOverlay.setOrientation(LinearLayout.VERTICAL);
        standbyOverlay.setGravity(Gravity.CENTER);
        standbyOverlay.setBackgroundColor(0xFF060103);
        standbyOverlay.setVisibility(View.GONE);

        View haloView = new View(this);
        standbyHaloBg = new GradientDrawable();
        standbyHaloBg.setShape(GradientDrawable.OVAL);
        standbyHaloBg.setColor(0x28FF1F3D);
        standbyHaloBg.setStroke(px(2), 0xAAFF1F3D);
        haloView.setBackground(standbyHaloBg);
        standbyOverlay.addView(haloView, new LinearLayout.LayoutParams(px(96), px(96)));

        standbyClockView = makeLabel("00:00", 46, 0xDCEEE0E6, true);
        standbyClockView.setLetterSpacing(0.18f);
        standbyClockView.setPadding(0, px(12), 0, px(6));
        standbyTitleView = makeLabel("JARVIS ÇEKİRDEĞİ BEKLEMEDE", 13, COL_CRIMSON, true);
        standbyTitleView.setLetterSpacing(0.20f);
        standbySubView = makeLabel("Sistem açıldığında otomatik ateşlenecek", 11, COL_MUTED, false);
        standbySubView.setPadding(0, px(6), 0, 0);
        standbyOverlay.addView(standbyClockView);
        standbyOverlay.addView(standbyTitleView);
        standbyOverlay.addView(standbySubView);
        root.addView(standbyOverlay, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        // Zero-Trust Gatekeeper Approval Modal
        approvalModal = buildApprovalModal();
        approvalModal.setVisibility(View.GONE);
        root.addView(approvalModal, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        return root;
    }

    private TextView addMiniStat(LinearLayout parent, String label, String initialVal, boolean marginLeft) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView k = makeLabel(label, 9, COL_MUTED, false);
        TextView v = makeLabel(initialVal, 11, COL_TEXT, true);
        col.addView(k);
        col.addView(v);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        if (marginLeft) lp.leftMargin = px(10);
        parent.addView(col, lp);
        return v;
    }

    private Button makeDockButton(String label, View.OnClickListener click, boolean marginLeft) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(0xFFFFE8EC);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        b.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        b.setBackground(makeCardDrawable(0x88FF1F3D, 0x28FF1F3D, 4));
        b.setPadding(px(12), px(6), px(12), px(6));
        b.setMinHeight(0);
        b.setMinimumHeight(0);
        b.setOnClickListener(click);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        if (marginLeft) lp.leftMargin = px(8);
        b.setLayoutParams(lp);
        return b;
    }

    private FrameLayout buildApprovalModal() {
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(0xEB080105);
        overlay.setClickable(true);

        ScrollView scroll = new ScrollView(this);
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(makeCardDrawable(COL_CRIMSON, 0xF512040A, 8));
        card.setPadding(px(16), px(14), px(16), px(14));

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        appTierBadge = makeLabel("SEVİYE 1 ONAY KAPISI", 11, Color.WHITE, true);
        appTierBadge.setBackground(makeCardDrawable(COL_CRIMSON, COL_CRIMSON, 4));
        appTierBadge.setPadding(px(10), px(4), px(10), px(4));
        appToolName = makeLabel("tool.action", 12, 0xFFFF9EB0, true);
        appToolName.setGravity(Gravity.END);
        LinearLayout.LayoutParams toolLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f);
        head.addView(appTierBadge);
        head.addView(appToolName, toolLp);
        card.addView(head);

        appSummary = makeLabel("", 14, Color.WHITE, true);
        appSummary.setPadding(0, px(10), 0, px(10));
        card.addView(appSummary);

        appDiff = makeLabel("", 11, 0xFFFFDCE3, false);
        appDiff.setBackground(makeCardDrawable(0x40FFA0AF, 0xFF080205, 4));
        appDiff.setPadding(px(10), px(8), px(10), px(8));
        appDiff.setVisibility(View.GONE);
        card.addView(appDiff);

        hmacBox = new LinearLayout(this);
        hmacBox.setOrientation(LinearLayout.VERTICAL);
        hmacBox.setGravity(Gravity.CENTER_HORIZONTAL);
        hmacBox.setPadding(0, px(10), 0, px(10));
        hmacBox.setVisibility(View.GONE);
        hmacPrompt = makeLabel("4 Haneli Güvenlik Kodu: ----", 12, 0xFFFFC2CD, true);
        hmacDots = makeLabel("_ _ _ _", 22, Color.WHITE, true);
        hmacDots.setPadding(0, px(6), 0, px(8));
        hmacBox.addView(hmacPrompt);
        hmacBox.addView(hmacDots);

        GridLayout numpad = new GridLayout(this);
        numpad.setColumnCount(3);
        String[] keys = new String[]{"1","2","3","4","5","6","7","8","9","SİL","0","OK"};
        for (final String k : keys) {
            Button btn = new Button(this);
            btn.setText(k);
            btn.setTextColor(Color.WHITE);
            btn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
            btn.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            btn.setBackground(makeCardDrawable(0x88FF1F3D, 0x28FF1F3D, 5));
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) { onNumpadKey(k); }
            });
            GridLayout.LayoutParams glp = new GridLayout.LayoutParams();
            glp.width = px(68);
            glp.height = px(40);
            glp.setMargins(px(4), px(4), px(4), px(4));
            numpad.addView(btn, glp);
        }
        hmacBox.addView(numpad);
        card.addView(hmacBox);

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setPadding(0, px(10), 0, 0);

        Button btnReject = new Button(this);
        btnReject.setText("REDDET");
        btnReject.setTextColor(0xFFFF91A4);
        btnReject.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        btnReject.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        btnReject.setBackground(makeCardDrawable(COL_CRIMSON, 0x3DFF1F3D, 5));
        btnReject.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { sendApproval(false); }
        });

        Button btnApprove = new Button(this);
        btnApprove.setText("ONAYLA");
        btnApprove.setTextColor(0xFF002014);
        btnApprove.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        btnApprove.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        btnApprove.setBackground(makeCardDrawable(0xFF00F5A0, 0xFF00D69A, 5));
        btnApprove.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { sendApproval(true); }
        });

        LinearLayout.LayoutParams lpA = new LinearLayout.LayoutParams(0, px(44), 1.0f);
        LinearLayout.LayoutParams lpB = new LinearLayout.LayoutParams(0, px(44), 1.0f);
        lpB.leftMargin = px(10);
        actions.addView(btnReject, lpA);
        actions.addView(btnApprove, lpB);
        card.addView(actions);

        scroll.addView(card);
        FrameLayout.LayoutParams lpCard = new FrameLayout.LayoutParams(
            px(560), FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        lpCard.setMargins(px(20), px(16), px(20), px(16));
        overlay.addView(scroll, lpCard);
        return overlay;
    }

    // ---- State Transitions & FX ----
    private void setVisualState(String stateName, String labelTxt) {
        currentStateName = stateName;
        if (renderer != null) renderer.setVisualState(stateName);
        int accent = COL_CRIMSON;
        if ("gear2".equals(stateName)) accent = COL_AMBER;
        else if ("research".equals(stateName)) accent = COL_CYAN;
        else if ("stream".equals(stateName)) accent = COL_EMBER;
        else if ("boot".equals(stateName)) accent = 0xFFFF3B5C;
        else if ("approval".equals(stateName)) accent = 0xFFFF0033;
        applyStateAccent(accent, labelTxt);
    }

    private void applyStateAccent(int accentColor, String statusText) {
        int borderCol = (0x55 << 24) | (accentColor & 0x00FFFFFF);
        if (bgTL != null) bgTL.setStroke(Math.max(1, px(1)), borderCol);
        if (bgTR != null) bgTR.setStroke(Math.max(1, px(1)), borderCol);
        if (bgBL != null) bgBL.setStroke(Math.max(1, px(1)), borderCol);
        if (bgBR != null) bgBR.setStroke(Math.max(1, px(1)), borderCol);
        if (connTagBg != null) connTagBg.setStroke(Math.max(1, px(1)), accentColor);
        if (brandNameView != null) brandNameView.setTextColor(accentColor);
        if (connLabelView != null) connLabelView.setTextColor(accentColor);
        if (coreStateView != null) {
            if (statusText != null) coreStateView.setText(statusText);
            coreStateView.setTextColor(accentColor);
        }
    }

    private void wakeDisplay(float brightness) {
        lastActivityMs = System.currentTimeMillis();
        isDimmed = false;
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = Math.max(0.03f, Math.min(1.0f, brightness));
        getWindow().setAttributes(lp);
    }

    private void sleepDisplay(float brightness) {
        isDimmed = true;
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = Math.max(0.03f, Math.min(1.0f, brightness));
        getWindow().setAttributes(lp);
    }

    private void handleScreenTap() {
        wakeDisplay(0.96f);
        if (inStandby) {
            inStandby = false;
            standbyOverlay.setVisibility(View.GONE);
            if (glView != null) glView.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);
            setVisualState("idle", "ÇEVRİMİÇİ");
            return;
        }
        if (approvalModal.getVisibility() == View.VISIBLE) return;
        touchDock.setVisibility(View.VISIBLE);
        mainHandler.removeCallbacks(hideDockRunnable);
        mainHandler.postDelayed(hideDockRunnable, 5000L);
    }

    private void triggerDemoThink() {
        setVisualState("gear2", "DÜŞÜNÜYOR");
        if (renderer != null) renderer.pulseEnergy(0.90f);
        mainHandler.postDelayed(new Runnable() {
            @Override public void run() {
                if ("gear2".equals(currentStateName)) setVisualState("research", "GEMINI // ARAŞTIRIYOR");
            }
        }, 1800L);
        mainHandler.postDelayed(new Runnable() {
            @Override public void run() {
                if ("research".equals(currentStateName)) setVisualState("idle", "ÇEVRİMİÇİ");
            }
        }, 3800L);
    }

    private void playBootSequence() {
        inStandby = false;
        standbyOverlay.setVisibility(View.GONE);
        if (glView != null) glView.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);
        wakeDisplay(1.0f);
        if (renderer != null) renderer.triggerBoot();
        applyStateAccent(0xFFFF3B5C, "ATEŞLENİYOR");
        bootBanner.setVisibility(View.VISIBLE);

        final String[] steps = new String[] {
            "[01/04] VULKAN 1.4 RENOIR :: 24.0 GiB GTT ATEŞLENİYOR",
            "[02/04] QWEN3-CODER-30B + 1.7B :: ÇİFT MODEL SENKRON",
            "[03/04] DEVCOMPANY & PGVECTOR :: OTONOM MÜHENDİSLİK HAZIR",
            "[ONLINE] J.A.R.V.I.S. v5.0 HAZIR — HOŞ GELDİN ÇAĞRI"
        };
        for (int i = 0; i < steps.length; i++) {
            final String msg = steps[i];
            mainHandler.postDelayed(new Runnable() {
                @Override public void run() {
                    if (destroyed || inStandby) return;
                    bootLineView.setText(msg);
                    if (renderer != null) renderer.pulseEnergy(0.65f);
                }
            }, i * 550L);
        }
        mainHandler.postDelayed(new Runnable() {
            @Override public void run() {
                if (destroyed || inStandby) return;
                bootBanner.setVisibility(View.GONE);
                setVisualState("idle", "ÇEVRİMİÇİ");
            }
        }, steps.length * 550L + 450L);
    }

    private void playShutdownSequence(final String titleTxt) {
        inStandby = true;
        bootBanner.setVisibility(View.GONE);
        if (renderer != null) renderer.triggerShutdown();
        applyStateAccent(COL_CRIMSON, "KAPATILIYOR");
        mainHandler.postDelayed(new Runnable() {
            @Override public void run() {
                if (!inStandby || destroyed) return;
                standbyTitleView.setText(titleTxt);
                standbySubView.setText("JARVIS bilgisayarı açıldığında otomatik ateşlenecek");
                standbyOverlay.setVisibility(View.VISIBLE);
                if (renderer != null) renderer.setVisualState("standby");
                applyStateAccent(COL_CRIMSON, "BEKLEMEDE");
                sleepDisplay(0.06f);
                if (glView != null) glView.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
            }
        }, 1250L);
    }

    // ---- Approval Gatekeeper ----
    private void showApproval(JSONObject pl) {
        pendingApprovalId = pl.optString("approval_id", "");
        pendingFallbackCode = pl.optString("display_challenge_code", "");
        enteredChallenge = "";
        wakeDisplay(1.0f);
        setVisualState("approval", "GÜVENLİK ONAYI");
        vibrateDevice(240);

        boolean isTier2 = pl.optInt("tier", 1) == 2;
        appTierBadge.setText(isTier2 ? "SEVİYE 2 KRİPTOGRAFİK KİLİT" : "SEVİYE 1 DEĞİŞİKLİK ONAYI");
        appToolName.setText(pl.optString("tool_name", "tool") + "." + pl.optString("action", ""));
        appSummary.setText(pl.optString("summary_tr", "Onay gereken işlem"));

        String diff = pl.optString("diff_preview", "");
        if (!diff.isEmpty()) {
            appDiff.setText(diff);
            appDiff.setVisibility(View.VISIBLE);
        } else {
            appDiff.setVisibility(View.GONE);
        }

        if (isTier2) {
            String code = pendingFallbackCode.isEmpty() ? "----" : pendingFallbackCode;
            hmacPrompt.setText("4 Haneli Güvenlik Kodu (Referans: " + code + ")");
            hmacDots.setText("_ _ _ _");
            hmacBox.setVisibility(View.VISIBLE);
        } else {
            hmacBox.setVisibility(View.GONE);
        }
        approvalModal.setVisibility(View.VISIBLE);
    }

    private void onNumpadKey(String key) {
        if ("SİL".equals(key)) {
            enteredChallenge = "";
        } else if ("OK".equals(key)) {
            if (enteredChallenge.length() == 4) sendApproval(true);
            return;
        } else if (enteredChallenge.length() < 4) {
            enteredChallenge += key;
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 4; i++) {
            if (i > 0) sb.append(' ');
            sb.append(i < enteredChallenge.length() ? enteredChallenge.charAt(i) : '_');
        }
        hmacDots.setText(sb.toString());
    }

    private void sendApproval(boolean approved) {
        if (pendingApprovalId == null || pendingApprovalId.isEmpty() || wsClient == null) return;
        try {
            JSONObject payload = new JSONObject();
            payload.put("approval_id", pendingApprovalId);
            payload.put("approved", approved);
            if (approved) {
                String code = !enteredChallenge.isEmpty() ? enteredChallenge : pendingFallbackCode;
                payload.put("challenge_code", (code != null && !code.isEmpty()) ? code : JSONObject.NULL);
            } else {
                payload.put("challenge_code", JSONObject.NULL);
            }
            payload.put("source_channel", "hud");
            JSONObject msg = new JSONObject();
            msg.put("type", "approval.resolve");
            msg.put("payload", payload);
            wsClient.sendJson(msg.toString());
        } catch (Exception ignored) {}
        approvalModal.setVisibility(View.GONE);
        pendingApprovalId = null;
        setVisualState("gear2", "ONAY İLETİLDİ");
    }

    // ---- SynapseWsClient.Listener & FpsListener ----
    @Override
    public void onConnected(String baseUrl, final boolean isUsbTunnel) {
        mainHandler.post(new Runnable() {
            @Override public void run() {
                if (destroyed) return;
                mainHandler.removeCallbacks(disconnectStandbyRunnable);
                connLabelView.setText("CANLI");
                linkTagView.setText(isUsbTunnel ? "NEURAL CORE v5.0 // GLES2 USB" : "NEURAL CORE v5.0 // GLES2 LAN");
            }
        });
    }

    @Override
    public void onEnvelope(final String eventType, final JSONObject pl) {
        mainHandler.post(new Runnable() {
            @Override public void run() {
                if (destroyed) return;
                handleEnvelopeOnUi(eventType, pl);
            }
        });
    }

    private void handleEnvelopeOnUi(String et, JSONObject pl) {
        if ("sys.telemetry".equals(et)) {
            tCpuView.setText(pl.has("cpu_temp_c") && !pl.isNull("cpu_temp_c") ? String.format(Locale.US, "%.1f°C", pl.optDouble("cpu_temp_c")) : "--°C");
            tNvmeView.setText(pl.has("nvme_temp_c") && !pl.isNull("nvme_temp_c") ? String.format(Locale.US, "%.1f°C", pl.optDouble("nvme_temp_c")) : "--°C");
            tRamView.setText(pl.has("ram_available_gib") && !pl.isNull("ram_available_gib") ? String.format(Locale.US, "%.2fG", pl.optDouble("ram_available_gib")) : "--G");
            tGttView.setText(pl.has("gtt_used_gib") && !pl.isNull("gtt_used_gib") ? String.format(Locale.US, "%.2fG", pl.optDouble("gtt_used_gib")) : "--G");
            return;
        }

        wakeDisplay(0.96f);

        if ("sys.lifecycle".equals(et)) {
            String phase = pl.optString("phase", "");
            if ("boot".equals(phase) || "wake".equals(phase)) {
                long nowMs = System.currentTimeMillis();
                if (lastBootMs == 0L || inStandby || nowMs - lastBootMs > 1500L) {
                    lastBootMs = nowMs;
                    playBootSequence();
                }
            } else if ("shutdown".equals(phase) || "standby".equals(phase)) {
                playShutdownSequence(pl.optString("message", "GÜÇ KESİLİYOR // BEKLEME MODU"));
            }
            return;
        }

        if ("user.input".equals(et)) {
            setVisualState("gear2", "KOMUT ALINDI");
            if (renderer != null) renderer.pulseEnergy(0.50f);
        } else if ("brain.gear_selected".equals(et)) {
            int g = pl.optInt("gear", 1);
            setVisualState("gear2", g >= 2 ? ("VİTES " + g + " // DÜŞÜNÜYOR") : "ANALİZ EDİYOR");
            if (renderer != null) renderer.pulseEnergy(0.45f);
        } else if ("company.stage".equals(et)) {
            String stage = pl.optString("stage", "");
            String label = pl.optString("label_tr", "ŞİRKET ÇALIŞIYOR");
            if ("reviewing".equals(stage) || "qa_fixing".equals(stage)) {
                setVisualState("research", label);
            } else if ("merged".equals(stage)) {
                setVisualState("idle", label);
            } else if ("failed".equals(stage) || "rejected".equals(stage)) {
                setVisualState("approval", label);
            } else {
                setVisualState("gear2", label);
            }
            engineTagView.setText("DEVCOMPANY // QWEN3-CODER-30B + 1.7B");
            if (renderer != null) renderer.pulseEnergy(0.75f);
        } else if ("brain.thought_step".equals(et)) {
            if (renderer != null) renderer.pulseEnergy(0.42f);
        } else if ("tool.started".equals(et)) {
            String tool = pl.optString("tool", pl.optString("name", "arac")).toLowerCase(Locale.US);
            if (tool.contains("gemini") || tool.contains("antigravity")) {
                setVisualState("research", "GEMINI // ARAŞTIRIYOR");
                engineTagView.setText("ANTIGRAVITY CLI // GEMINI 4 PRO");
            } else {
                setVisualState("gear2", "ARAÇ // " + tool.toUpperCase(Locale.US));
            }
            if (renderer != null) renderer.pulseEnergy(0.65f);
        } else if ("brain.token_delta".equals(et)) {
            if (!"stream".equals(currentStateName)) setVisualState("stream", "YANITLIYOR");
            if (renderer != null) renderer.pulseEnergy(0.32f);
        } else if ("brain.final_response".equals(et)) {
            JSONObject tm = pl.optJSONObject("timings");
            String ttft = (pl.has("ttft_ms") && !pl.isNull("ttft_ms")) ? String.valueOf(Math.round(pl.optDouble("ttft_ms"))) : "--";
            String tps = (tm != null && tm.has("predicted_per_second") && !tm.isNull("predicted_per_second"))
                ? String.format(Locale.US, "%.2f", tm.optDouble("predicted_per_second")) : "--";
            lastLlmMetrics = "TTFT " + ttft + " ms // " + tps + " tok/s";
            metricsView.setText(currentFps + " FPS // " + lastLlmMetrics);
            engineTagView.setText("QWEN3-CODER-30B + 1.7B // PGVECTOR");
            setVisualState("idle", "ÇEVRİMİÇİ");
        } else if ("gate.approval_req".equals(et)) {
            showApproval(pl);
        } else if ("gate.approval_res".equals(et)) {
            approvalModal.setVisibility(View.GONE);
            setVisualState("gear2", "İŞLENİYOR");
        } else if ("sys.error".equals(et)) {
            setVisualState("approval", "SİSTEM UYARISI");
        }
    }

    @Override
    public void onDisconnected() {
        mainHandler.post(new Runnable() {
            @Override public void run() {
                if (destroyed) return;
                connLabelView.setText("KOPUK");
                if (!inStandby) {
                    mainHandler.removeCallbacks(disconnectStandbyRunnable);
                    mainHandler.postDelayed(disconnectStandbyRunnable, 3500L);
                }
            }
        });
    }

    @Override
    public void onFps(final int fps) {
        mainHandler.post(new Runnable() {
            @Override public void run() {
                if (destroyed) return;
                currentFps = fps;
                metricsView.setText(fps + " FPS // " + lastLlmMetrics);
            }
        });
    }

    // ---- Hardware Telemetry & Device Bridges (Ready for Note 3 IR too) ----
    private void sendBatteryHeartbeat() {
        Intent bat = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        int pct = -1;
        boolean charging = false;
        double tempC = -1.0;
        if (bat != null) {
            int level = bat.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = bat.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            int status = bat.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            int tempTenths = bat.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
            if (level >= 0 && scale > 0) pct = Math.round((level * 100f) / scale);
            charging = (status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL);
            if (tempTenths > 0) tempC = tempTenths / 10.0;
        }
        if (pct >= 0) {
            if (tempC >= 42.0) {
                batView.setTextColor(0xFFFF4764);
                batView.setText(String.format(Locale.US, "TAB %d%% %.1f°C!", pct, tempC));
            } else {
                batView.setTextColor(COL_MUTED);
                batView.setText("TAB " + pct + "%" + (charging ? "⚡" : ""));
            }
        }

        final JSONObject body = new JSONObject();
        try {
            String androidId = Settings.Secure.getString(getContentResolver(), Settings.Secure.ANDROID_ID);
            String devId = Build.MODEL.toLowerCase(Locale.US).replace(' ', '_') + "_"
                + (androidId != null ? androidId.substring(0, Math.min(6, androidId.length())) : "hud");
            body.put("device_id", devId);
            body.put("model", Build.BRAND + " " + Build.MODEL);
            if (pct >= 0) body.put("battery_pct", pct);
            body.put("charging", charging);
            if (tempC > 0) body.put("temp_c", tempC);
            body.put("has_ir", hasIrEmitter());
            body.put("mode", "hud");
        } catch (Exception ignored) {}

        final String base = wsClient != null ? wsClient.getActiveBaseUrl() : null;
        final String host = prefs.getString(KEY_LAN_HOST, DEFAULT_LAN_HOST);
        final String targetBase = (base != null && !base.isEmpty()) ? base : ("http://" + host + ":8000");
        final String tok = prefs.getString(KEY_TOKEN, "");
        new Thread(new Runnable() {
            @Override public void run() {
                SynapseWsClient.postHeartbeat(targetBase, tok, body);
            }
        }, "HeartbeatPost").start();
    }

    private void vibrateDevice(int ms) {
        try {
            Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            if (v == null || !v.hasVibrator()) return;
            long dur = Math.max(20, Math.min(1500, ms));
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                v.vibrate(VibrationEffect.createOneShot(dur, VibrationEffect.DEFAULT_AMPLITUDE));
            } else {
                v.vibrate(dur);
            }
        } catch (Exception ignored) {}
    }

    public boolean hasIrEmitter() {
        try {
            ConsumerIrManager ir = (ConsumerIrManager) getSystemService(Context.CONSUMER_IR_SERVICE);
            return ir != null && ir.hasIrEmitter();
        } catch (Exception ignored) {
            return false;
        }
    }

    public boolean transmitIr(int carrierFreqHz, String patternCsv) {
        try {
            ConsumerIrManager ir = (ConsumerIrManager) getSystemService(Context.CONSUMER_IR_SERVICE);
            if (ir == null || !ir.hasIrEmitter() || patternCsv == null) return false;
            String[] parts = patternCsv.split(",");
            int[] pattern = new int[parts.length];
            for (int i = 0; i < parts.length; i++) {
                pattern[i] = Integer.parseInt(parts[i].trim());
            }
            ir.transmit(carrierFreqHz, pattern);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }
}
