"""Interactive voice CLI client supporting macOS AVFoundation & Linux PipeWire/ALSA over /ws/voice."""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx
import websockets
from rich.console import Console
from rich.panel import Panel

console = Console()


def _detect_mac_mic_index() -> str:
    """Locate preferred built-in or active AVFoundation microphone index on macOS."""
    try:
        out = subprocess.check_output(
            ["ffmpeg", "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
            stderr=subprocess.STDOUT,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        out = exc.output or ""

    audio_section = False
    fallback_idx = "0"
    for line in out.splitlines():
        if "AVFoundation audio devices:" in line:
            audio_section = True
            continue
        if not audio_section:
            continue
        m = re.search(r"\[(\d+)\]\s+(.+)$", line)
        if not m:
            continue
        idx, name = m.group(1), m.group(2)
        if "macbook" in name.lower() or "mikrofon" in name.lower() or "microphone" in name.lower():
            return idx
        fallback_idx = idx
    return fallback_idx


def _capture_cmd(sample_rate: int = 16000) -> list[str]:
    if platform.system() == "Darwin":
        mic_idx = os.environ.get("JARVIS_MAC_MIC") or _detect_mac_mic_index()
        return [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "avfoundation",
            "-i",
            f":{mic_idx}",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "s16le",
            "pipe:1",
        ]
    if shutil.which("parecord"):
        return ["parecord", "--rate=16000", "--channels=1", "--format=s16le", "--raw"]
    return ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw", "-q"]


def _player_cmd(wav_path: str) -> list[str]:
    if platform.system() == "Darwin":
        if shutil.which("afplay"):
            return ["afplay", wav_path]
        return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", wav_path]
    if shutil.which("paplay"):
        return ["paplay", wav_path]
    return ["aplay", wav_path]


async def _play_wav_interruptible(wav_bytes: bytes, active_procs: set[asyncio.subprocess.Process]) -> None:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tf.write(wav_bytes)
        tmp = tf.name
    try:
        proc = await asyncio.create_subprocess_exec(*_player_cmd(tmp))
        active_procs.add(proc)
        await proc.wait()
        active_procs.discard(proc)
    finally:
        try:
            Path(tmp).unlink(missing_ok=True)
        except OSError:
            pass


async def cmd_status(base_http: str) -> None:
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(f"{base_http}/v1/voice/status")
        r.raise_for_status()
        data = r.json()
    console.print(Panel(json.dumps(data, indent=2, ensure_ascii=False), title="[bold cyan]JARVIS Faz 2 Ses Durumu[/bold cyan]"))


async def cmd_say(base_http: str, text: str, mode: str | None = None) -> None:
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(f"{base_http}/v1/voice/tts", json={"text": text, "mode": mode})
        r.raise_for_status()
        engine = r.headers.get("X-Jarvis-TTS-Engine")
        lat = r.headers.get("X-Jarvis-TTS-Latency-Ms")
        console.print(f"[cyan]TTS Engine:[/cyan] {engine} ({lat} ms) — Oynatiliyor...")
        await _play_wav_interruptible(r.content, set())


async def cmd_enroll(base_http: str, speaker_id: str = "cagri") -> None:
    prompts = [
        "Merhaba Jarvis, ben Cagri. Bugun duvardaki kasa ve yerel beyin durumu gayet iyi.",
        "Jarvis, guvenlik onaylarini yalnizca benim sesimle dogrula. Dort haneli kodumu hazirla.",
        "Uc boyutlu yazici ile siyah PETG malzeme bastim, simdi sistem sicakliklarini kontrol et.",
    ]
    console.print(Panel(f"'{speaker_id}' icin 3 adet 4 saniyelik ses ornegi alinacak.", title="[bold yellow]Ses Biyometrisi Kaydi (ECAPA-TDNN)[/bold yellow]"))
    samples_b64: list[str] = []
    cap_base = _capture_cmd(16000)

    for idx, phrase in enumerate(prompts, 1):
        input(f"\n[{idx}/3] Hazir olunca Enter'a bas ve sunu oku:\n  \"{phrase}\"\n> ")
        console.print("[bold red]● Kaydediliyor (4.2 saniye)...[/bold red]")
        proc = await asyncio.create_subprocess_exec(
            *cap_base,
            stdout=asyncio.subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        assert proc.stdout is not None
        need_bytes = int(16000 * 2 * 4.2)
        buf = bytearray()
        try:
            while len(buf) < need_bytes:
                chunk = await asyncio.wait_for(proc.stdout.read(4096), timeout=8.0)
                if not chunk:
                    break
                buf.extend(chunk)
        finally:
            if proc.returncode is None:
                proc.terminate()
                await proc.wait()

        samples_b64.append(base64.b64encode(bytes(buf[:need_bytes])).decode("ascii"))
        console.print("[green]✓ Ornek alindi.[/green]")

    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(
            f"{base_http}/v1/voice/enroll",
            json={"speaker_id": speaker_id, "samples_b64": samples_b64, "replace": True},
        )
        r.raise_for_status()
        res = r.json()
    console.print(Panel(json.dumps(res, indent=2, ensure_ascii=False), title="[bold green]Ses Izi Kaydedildi[/bold green]"))


async def cmd_talk(ws_url: str, ptt_mode: bool = False) -> None:
    cap_base = _capture_cmd(16000)
    frame_bytes = 2560  # 80 ms @ 16 kHz mono s16le

    async with websockets.connect(ws_url, max_size=16_777_216) as ws:
        ready = json.loads(await ws.recv())
        console.print(
            Panel(
                f"Oturum: [cyan]{ready.get('session_id')}[/cyan] | Mod: "
                f"[yellow]{'Bas-Konus (PTT)' if ptt_mode else 'Hey Jarvis (7/24 + Barge-In)'}[/yellow]\n"
                f"Mikrofon komutu: {' '.join(cap_base[:5])}",
                title="[bold cyan]JARVIS Sesli Oturum[/bold cyan]",
            )
        )
        if ptt_mode:
            await ws.send(json.dumps({"type": "voice.control", "action": "set_ptt", "enabled": True}))

        cap_proc = await asyncio.create_subprocess_exec(
            *cap_base,
            stdout=asyncio.subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        active_players: set[asyncio.subprocess.Process] = set()
        play_queue: asyncio.Queue[bytes] = asyncio.Queue()

        async def _sender() -> None:
            assert cap_proc.stdout is not None
            while True:
                chunk = await cap_proc.stdout.readexactly(frame_bytes)
                await ws.send(chunk)

        async def _player_worker() -> None:
            while True:
                wav_b = await play_queue.get()
                try:
                    await _play_wav_interruptible(wav_b, active_players)
                finally:
                    play_queue.task_done()

        async def _receiver() -> None:
            async for raw in ws:
                if not isinstance(raw, str):
                    continue
                ev = json.loads(raw)
                et = ev.get("type")
                if et == "voice.wakeword":
                    console.print(f"[bold cyan]⚡ 'Hey Jarvis' algilandi (skor={ev.get('score')}) — Dinliyorum...[/bold cyan]")
                elif et == "voice.stt":
                    console.print(f"[bold white]Sen (Ses):[/bold white] {ev.get('text')} [dim]({ev.get('stt_ms')} ms)[/dim]")
                elif et == "voice.biometric_check":
                    color = "green" if ev.get("verified") else "red"
                    console.print(f"[{color}][Biyometri] {ev.get('reason')}[/{color}]")
                elif et == "voice.tts_chunk":
                    console.print(f"[bold green]JARVIS:[/bold green] {ev.get('text')} [dim]({ev.get('engine')}, {ev.get('latency_ms')} ms)[/dim]")
                    await play_queue.put(base64.b64decode(ev["audio_b64"]))
                elif et == "voice.barge_in":
                    console.print("[yellow]✋ Araya girildi (Barge-In) — Yanit kesildi.[/yellow]")
                    while not play_queue.empty():
                        try:
                            play_queue.get_nowait()
                            play_queue.task_done()
                        except asyncio.QueueEmpty:
                            break
                    for p in list(active_players):
                        if p.returncode is None:
                            p.terminate()
                elif et == "voice.error":
                    console.print(f"[bold red]Hata:[/bold red] {ev.get('error')}")

        t1 = asyncio.create_task(_sender())
        t2 = asyncio.create_task(_receiver())
        t3 = asyncio.create_task(_player_worker())
        try:
            await asyncio.wait({t1, t2, t3}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (t1, t2, t3):
                t.cancel()
            if cap_proc.returncode is None:
                cap_proc.terminate()
                await cap_proc.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description="JARVIS Faz 2 Ses ve Biyometri CLI")
    parser.add_argument("--http-url", default="http://127.0.0.1:8000", help="Jarvis HTTP URL")
    parser.add_argument("action", nargs="?", default="talk", choices=["talk", "ptt", "enroll", "status", "say"])
    parser.add_argument("text", nargs="*", help="'say' komutu icin metin")
    parser.add_argument("--speaker", default="cagri", help="Kayit edilecek konusmaci kimligi")
    parser.add_argument("--mode", default=None, choices=["auto", "cloud", "local"], help="TTS motor secimi")
    args = parser.parse_args()

    http_base = args.http_url.rstrip("/")
    ws_base = http_base.replace("http://", "ws://").replace("https://", "wss://")

    if args.action == "status":
        asyncio.run(cmd_status(http_base))
    elif args.action == "enroll":
        asyncio.run(cmd_enroll(http_base, speaker_id=args.speaker))
    elif args.action == "say":
        msg = " ".join(args.text).strip() or "Merhaba Çağrı, Jarvis ses sistemi aktif."
        asyncio.run(cmd_say(http_base, msg, mode=args.mode))
    elif args.action == "ptt":
        asyncio.run(cmd_talk(f"{ws_base}/ws/voice", ptt_mode=True))
    else:
        asyncio.run(cmd_talk(f"{ws_base}/ws/voice", ptt_mode=False))


if __name__ == "__main__":
    main()
