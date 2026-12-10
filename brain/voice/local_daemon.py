"""Local wall-case voice daemon: auto-probes connected mics (skipping dead/rail-saturated ACP_DMIC) and streams to /ws/voice."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import websockets

from brain.voice.audio_utils import is_rail_saturated_or_dead
from brain.voice.wakeword_vad import FRAME_SAMPLES_16K


def _pipewire_env() -> dict[str, str]:
    env = os.environ.copy()
    if "XDG_RUNTIME_DIR" not in env:
        env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
    return env


def probe_local_capture_device_sync() -> dict[str, Any]:
    """Scan local ALSA/PipeWire capture sources and return first healthy non-saturated microphone."""
    env = _pipewire_env()
    candidates: list[tuple[str, list[str]]] = []

    if shutil.which("pactl"):
        try:
            out = subprocess.check_output(["pactl", "list", "short", "sources"], text=True, env=env, timeout=2.5, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                parts = line.split("\t")
                if len(parts) < 2:
                    continue
                name = parts[1].strip()
                if ".monitor" in name:
                    continue
                if "acp" in name.lower():
                    # Probe explicitly; unplugged ACP_DMIC typically sits at rail saturation
                    candidates.append((f"pulse:{name}", ["parecord", f"--device={name}", "--rate=16000", "--channels=1", "--format=s16le", "--raw"]))
                else:
                    candidates.insert(0, (f"pulse:{name}", ["parecord", f"--device={name}", "--rate=16000", "--channels=1", "--format=s16le", "--raw"]))
        except Exception:
            pass

    if shutil.which("arecord"):
        try:
            out = subprocess.check_output(["arecord", "-l"], text=True, timeout=2.5, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                if line.startswith("card "):
                    tokens = line.split()
                    card_idx = tokens[1].rstrip(":")
                    dev_token = [t for t in tokens if t.startswith("device")]
                    dev_idx = "0"
                    if dev_token:
                        pass
                    if "device " in line:
                        dev_idx = line.split("device ", 1)[1].split(":", 1)[0].strip()
                    alsa_dev = f"plughw:{card_idx},{dev_idx}"
                    candidates.append((f"alsa:{alsa_dev}", ["arecord", "-D", alsa_dev, "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw", "-q"]))
        except Exception:
            pass

    rejected: list[dict[str, str]] = []
    for label, cmd in candidates:
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
            try:
                assert proc.stdout is not None
                raw = proc.stdout.read(16000)  # 0.5s sample @ 16 kHz s16le mono
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
            bad, reason = is_rail_saturated_or_dead(raw)
            if not bad:
                return {"available": True, "device": label, "cmd": cmd, "status": reason, "rejected": rejected}
            rejected.append({"device": label, "reason": reason})
        except Exception as exc:
            rejected.append({"device": label, "reason": str(exc)})

    return {"available": False, "device": None, "cmd": None, "status": "no_healthy_local_mic", "rejected": rejected}


async def _play_wav_bytes(wav_bytes: bytes, active_procs: set[asyncio.subprocess.Process]) -> None:
    env = _pipewire_env()
    player = shutil.which("paplay") or shutil.which("aplay")
    if not player:
        return
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tf.write(wav_bytes)
        tmp_path = tf.name
    try:
        proc = await asyncio.create_subprocess_exec(player, tmp_path, env=env)
        active_procs.add(proc)
        await proc.wait()
        active_procs.discard(proc)
    finally:
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except OSError:
            pass


async def run_local_daemon(ws_url: str = "ws://127.0.0.1:8000/ws/voice", poll_interval_s: float = 10.0) -> None:
    """Continuously idle until a healthy local mic appears, then stream audio <-> /ws/voice."""
    frame_bytes = FRAME_SAMPLES_16K * 2  # 2560 bytes (80 ms)
    env = _pipewire_env()

    while True:
        probe = await asyncio.to_thread(probe_local_capture_device_sync)
        if not probe["available"]:
            await asyncio.sleep(poll_interval_s)
            continue

        cap_cmd: list[str] = probe["cmd"]
        active_players: set[asyncio.subprocess.Process] = set()
        play_queue: asyncio.Queue[bytes] = asyncio.Queue()

        try:
            async with websockets.connect(ws_url, max_size=16_777_216) as ws:
                cap_proc = await asyncio.create_subprocess_exec(
                    *cap_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env=env,
                )

                async def _sender(proc: asyncio.subprocess.Process = cap_proc) -> None:
                    assert proc.stdout is not None
                    while True:
                        chunk = await proc.stdout.readexactly(frame_bytes)
                        await ws.send(chunk)

                async def _player_worker(
                    q: asyncio.Queue[bytes] = play_queue,
                    players: list[asyncio.subprocess.Process] = active_players,
                ) -> None:
                    while True:
                        wav_b = await q.get()
                        try:
                            await _play_wav_bytes(wav_b, players)
                        finally:
                            q.task_done()

                async def _receiver(
                    q: asyncio.Queue[bytes] = play_queue,
                    players: list[asyncio.subprocess.Process] = active_players,
                ) -> None:
                    async for raw in ws:
                        if not isinstance(raw, str):
                            continue
                        ev = json.loads(raw)
                        etype = ev.get("type")
                        if etype == "voice.tts_chunk":
                            wav_b = base64.b64decode(ev["audio_b64"])
                            await q.put(wav_b)
                        elif etype == "voice.barge_in":
                            while not q.empty():
                                try:
                                    q.get_nowait()
                                    q.task_done()
                                except asyncio.QueueEmpty:
                                    break
                            for p in list(players):
                                if p.returncode is None:
                                    p.terminate()

                sender_t = asyncio.create_task(_sender())
                recv_t = asyncio.create_task(_receiver())
                play_t = asyncio.create_task(_player_worker())
                done, pending = await asyncio.wait(
                    {sender_t, recv_t, play_t},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for t in pending:
                    t.cancel()
                if cap_proc.returncode is None:
                    cap_proc.terminate()
        except Exception:
            await asyncio.sleep(5.0)


def main() -> None:
    asyncio.run(run_local_daemon())


if __name__ == "__main__":
    main()
