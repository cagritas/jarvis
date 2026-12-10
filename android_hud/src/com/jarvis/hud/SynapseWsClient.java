package com.jarvis.hud;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;

/**
 * Pure Java RFC-6455 WebSocket + HTTP endpoint/heartbeat client for JARVIS HUD.
 * Zero external library dependencies; runs on minSdk 21+ and standard JVM.
 */
public final class SynapseWsClient {
    public interface Listener {
        void onConnected(String baseUrl, boolean isUsbTunnel);
        void onEnvelope(String eventType, JSONObject payload);
        void onDisconnected();
    }

    private static final String FALLBACK_MDNS_HOST = "jarvis.local";
    private static final char[] B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".toCharArray();

    private final Listener listener;
    private final SecureRandom random = new SecureRandom();
    private volatile boolean running = false;
    private volatile String lanHost = "192.168.1.12";
    private volatile String token = "";
    private volatile String activeBaseUrl = null;
    private volatile Socket currentSocket = null;
    private OutputStream currentOut = null;
    private final Object sendLock = new Object();
    private Thread workerThread = null;

    public SynapseWsClient(Listener listener) {
        this.listener = listener;
    }

    public synchronized void start(String lanHost, String token) {
        stop();
        this.lanHost = (lanHost != null && !lanHost.trim().isEmpty()) ? lanHost.trim() : "192.168.1.12";
        this.token = token != null ? token.trim() : "";
        this.running = true;
        this.workerThread = new Thread(new Runnable() {
            @Override
            public void run() {
                runLoop();
            }
        }, "SynapseWsClient");
        this.workerThread.setDaemon(true);
        this.workerThread.start();
    }

    public synchronized void stop() {
        running = false;
        closeSocketQuietly(currentSocket);
        currentSocket = null;
        if (workerThread != null) {
            workerThread.interrupt();
            workerThread = null;
        }
    }

    public String getActiveBaseUrl() {
        return activeBaseUrl;
    }

    public boolean sendJson(String jsonText) {
        if (jsonText == null) return false;
        byte[] payload = jsonText.getBytes(StandardCharsets.UTF_8);
        return sendFrame(0x1, payload);
    }

    private boolean sendFrame(int opcode, byte[] payload) {
        synchronized (sendLock) {
            OutputStream out = currentOut;
            if (out == null) return false;
            try {
                int len = payload.length;
                ByteArrayOutputStream frame = new ByteArrayOutputStream(14 + len);
                frame.write(0x80 | (opcode & 0x0F));
                if (len < 126) {
                    frame.write(0x80 | len);
                } else if (len < 65536) {
                    frame.write(0x80 | 126);
                    frame.write((len >> 8) & 0xFF);
                    frame.write(len & 0xFF);
                } else {
                    frame.write(0x80 | 127);
                    for (int i = 7; i >= 0; i--) {
                        frame.write((int) (((long) len >> (i * 8)) & 0xFF));
                    }
                }
                byte[] mask = new byte[4];
                random.nextBytes(mask);
                frame.write(mask);
                for (int i = 0; i < len; i++) {
                    frame.write(payload[i] ^ mask[i & 3]);
                }
                out.write(frame.toByteArray());
                out.flush();
                return true;
            } catch (IOException ignored) {
                closeSocketQuietly(currentSocket);
                return false;
            }
        }
    }

    private void runLoop() {
        int attempt = 0;
        while (running) {
            String base = probeReachableBase();
            if (base == null) {
                attempt++;
                sleepBackoff(attempt);
                continue;
            }
            activeBaseUrl = base;
            boolean notifiedConnect = false;
            try {
                URL url = new URL(base);
                String host = url.getHost();
                int port = url.getPort() > 0 ? url.getPort() : 8000;
                boolean isUsb = "127.0.0.1".equals(host) || "localhost".equals(host);

                Socket sock = new Socket();
                sock.setTcpNoDelay(true);
                sock.setSoTimeout(45000);
                sock.connect(new InetSocketAddress(host, port), 2500);
                currentSocket = sock;

                InputStream in = new BufferedInputStream(sock.getInputStream(), 16384);
                OutputStream out = sock.getOutputStream();
                synchronized (sendLock) {
                    currentOut = out;
                }

                performHandshake(host, port, in, out);
                attempt = 0;
                notifiedConnect = true;
                if (listener != null) {
                    listener.onConnected(base, isUsb);
                }
                readLoop(in);
            } catch (Exception ignored) {
                // Handled below via backoff & disconnect callback
            } finally {
                synchronized (sendLock) {
                    currentOut = null;
                }
                closeSocketQuietly(currentSocket);
                currentSocket = null;
                if (notifiedConnect && listener != null) {
                    listener.onDisconnected();
                }
            }
            if (running) {
                attempt++;
                sleepBackoff(attempt);
            }
        }
    }

    private String probeReachableBase() {
        String[] candidates = new String[] {
            "http://127.0.0.1:8000",
            "http://" + lanHost + ":8000",
            "http://" + FALLBACK_MDNS_HOST + ":8000"
        };
        for (String base : candidates) {
            if (!running) return null;
            if (isHttpReachable(base + "/hud/manifest.json")) {
                return base;
            }
        }
        return null;
    }

    private static boolean isHttpReachable(String targetUrl) {
        HttpURLConnection conn = null;
        try {
            URL url = new URL(targetUrl);
            conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(900);
            conn.setReadTimeout(900);
            conn.setRequestMethod("GET");
            int code = conn.getResponseCode();
            return code >= 200 && code < 400;
        } catch (Exception ignored) {
            return false;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private void performHandshake(String host, int port, InputStream in, OutputStream out) throws IOException {
        byte[] nonce = new byte[16];
        random.nextBytes(nonce);
        String wsKey = encodeBase64(nonce);
        String encTok = URLEncoder.encode(token, "UTF-8");
        String path = "/ws/synapse?mode=hud&token=" + encTok;

        String req = "GET " + path + " HTTP/1.1\r\n"
            + "Host: " + host + ":" + port + "\r\n"
            + "Upgrade: websocket\r\n"
            + "Connection: Upgrade\r\n"
            + "Sec-WebSocket-Key: " + wsKey + "\r\n"
            + "Sec-WebSocket-Version: 13\r\n\r\n";
        out.write(req.getBytes(StandardCharsets.US_ASCII));
        out.flush();

        ByteArrayOutputStream hdrBuf = new ByteArrayOutputStream(512);
        int state = 0;
        while (true) {
            int b = in.read();
            if (b < 0) throw new EOFException("Handshake EOF");
            hdrBuf.write(b);
            if (hdrBuf.size() > 8192) throw new IOException("Handshake header too large");
            if ((state == 0 || state == 2) && b == '\r') state++;
            else if ((state == 1 || state == 3) && b == '\n') {
                state++;
                if (state == 4) break;
            } else {
                state = (b == '\r') ? 1 : 0;
            }
        }
        String hdr = hdrBuf.toString("US-ASCII");
        int nl = hdr.indexOf('\n');
        String statusLine = nl > 0 ? hdr.substring(0, nl) : hdr;
        if (!statusLine.contains(" 101 ")) {
            throw new IOException("WebSocket upgrade failed: " + statusLine.trim());
        }
    }

    private void readLoop(InputStream in) throws IOException {
        ByteArrayOutputStream msgBuf = new ByteArrayOutputStream(2048);
        int pendingOpcode = -1;

        while (running) {
            int b1 = in.read();
            if (b1 < 0) return;
            int b2 = in.read();
            if (b2 < 0) return;

            boolean fin = (b1 & 0x80) != 0;
            int opcode = b1 & 0x0F;
            boolean masked = (b2 & 0x80) != 0;
            long len = b2 & 0x7F;
            if (len == 126) {
                len = ((readByte(in) & 0xFF) << 8) | (readByte(in) & 0xFF);
            } else if (len == 127) {
                len = 0;
                for (int i = 0; i < 8; i++) {
                    len = (len << 8) | (readByte(in) & 0xFFL);
                }
            }
            if (len > 4 * 1024 * 1024) {
                throw new IOException("Frame too large: " + len);
            }
            byte[] mask = null;
            if (masked) {
                mask = new byte[4];
                readFully(in, mask);
            }
            byte[] data = new byte[(int) len];
            if (len > 0) {
                readFully(in, data);
                if (masked && mask != null) {
                    for (int i = 0; i < data.length; i++) {
                        data[i] ^= mask[i & 3];
                    }
                }
            }

            if (opcode == 0x8) { // Close
                return;
            } else if (opcode == 0x9) { // Ping -> Pong
                sendFrame(0xA, data);
                continue;
            } else if (opcode == 0xA) { // Pong
                continue;
            }

            if (opcode != 0x0) {
                msgBuf.reset();
                pendingOpcode = opcode;
            }
            msgBuf.write(data);

            if (fin && pendingOpcode == 0x1) {
                String txt = msgBuf.toString("UTF-8");
                msgBuf.reset();
                pendingOpcode = -1;
                try {
                    JSONObject env = new JSONObject(txt);
                    String et = env.optString("event_type", "");
                    JSONObject pl = env.optJSONObject("payload");
                    if (pl == null) pl = new JSONObject();
                    if (listener != null && !et.isEmpty()) {
                        listener.onEnvelope(et, pl);
                    }
                } catch (Exception ignored) {}
            } else if (fin) {
                msgBuf.reset();
                pendingOpcode = -1;
            }
        }
    }

    public static void postHeartbeat(String baseUrl, String token, JSONObject body) {
        if (baseUrl == null || body == null) return;
        HttpURLConnection conn = null;
        try {
            String tok = token != null ? token.trim() : "";
            String encTok = URLEncoder.encode(tok, "UTF-8");
            URL url = new URL(baseUrl + "/v1/devices/heartbeat?token=" + encTok);
            conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(2000);
            conn.setReadTimeout(2000);
            conn.setRequestMethod("POST");
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json");
            conn.setRequestProperty("X-Jarvis-Token", tok);
            byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
            conn.setFixedLengthStreamingMode(bytes.length);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(bytes);
            }
            conn.getResponseCode();
        } catch (Exception ignored) {
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static int readByte(InputStream in) throws IOException {
        int v = in.read();
        if (v < 0) throw new EOFException("Unexpected EOF");
        return v;
    }

    private static void readFully(InputStream in, byte[] dst) throws IOException {
        int off = 0;
        while (off < dst.length) {
            int n = in.read(dst, off, dst.length - off);
            if (n < 0) throw new EOFException("Unexpected EOF");
            off += n;
        }
    }

    private static void closeSocketQuietly(Socket s) {
        if (s != null) {
            try { s.close(); } catch (Exception ignored) {}
        }
    }

    private void sleepBackoff(int attempt) {
        long ms = Math.min(6000L, 1000L + (long) attempt * 800L);
        try {
            Thread.sleep(ms);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
    }

    private static String encodeBase64(byte[] data) {
        StringBuilder sb = new StringBuilder(((data.length + 2) / 3) * 4);
        for (int i = 0; i < data.length; i += 3) {
            int b0 = data[i] & 0xFF;
            int b1 = (i + 1 < data.length) ? (data[i + 1] & 0xFF) : -1;
            int b2 = (i + 2 < data.length) ? (data[i + 2] & 0xFF) : -1;
            sb.append(B64[b0 >> 2]);
            sb.append(B64[((b0 & 0x03) << 4) | (b1 >= 0 ? (b1 >> 4) : 0)]);
            sb.append(b1 >= 0 ? B64[((b1 & 0x0F) << 2) | (b2 >= 0 ? (b2 >> 6) : 0)] : '=');
            sb.append(b2 >= 0 ? B64[b2 & 0x3F] : '=');
        }
        return sb.toString();
    }
}
