"""Rich interactive and scriptable CLI client for JARVIS /ws/synapse."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from typing import Any

import websockets
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from brain import __version__

console = Console()


async def _handle_approval_interactive(payload: dict[str, Any], auto_mode: str | None) -> dict[str, Any]:
    tier = payload.get("tier")
    diff = payload.get("diff_preview")
    summary = payload.get("summary_tr", "")
    approval_id = payload["approval_id"]

    console.print(Panel(summary, title="[bold yellow]GATEKEEPER ONAY KAPISI[/bold yellow]", border_style="yellow"))
    if diff:
        console.print(Syntax(diff, "diff", theme="monokai", word_wrap=True))

    if auto_mode == "approve_all":
        return {
            "type": "approval.resolve",
            "payload": {
                "approval_id": approval_id,
                "approved": True,
                "challenge_code": payload.get("display_challenge_code"),
            },
        }
    if auto_mode == "reject_all":
        return {
            "type": "approval.resolve",
            "payload": {"approval_id": approval_id, "approved": False, "reason": "auto-reject"},
        }

    loop = asyncio.get_running_loop()
    if tier == 2:
        code = payload.get("display_challenge_code", "????")
        console.print(f"[bold red]Tek Kullanimlik 4 Haneli Onay Kodu:[/bold red] [bold white on red] {code} [/bold white on red]")
        entered = await loop.run_in_executor(None, lambda: input("Onaylamak icin 4 haneli kodu girin (iptal icin Enter): ").strip())
        if not entered:
            return {"type": "approval.resolve", "payload": {"approval_id": approval_id, "approved": False}}
        return {"type": "approval.resolve", "payload": {"approval_id": approval_id, "approved": True, "challenge_code": entered}}

    ans = await loop.run_in_executor(None, lambda: input("Bu degisikligi onayliyor musun? [e/H]: ").strip().lower())
    return {
        "type": "approval.resolve",
        "payload": {"approval_id": approval_id, "approved": ans in {"e", "evet", "y", "yes"}},
    }


async def run_cli(url: str, single_prompt: str | None = None, auto_mode: str | None = None) -> None:
    async with websockets.connect(url) as ws:
        init_raw = await ws.recv()
        init_env = json.loads(init_raw)
        session_id = init_env.get("session_id", "")
        tele = init_env.get("payload", {})
        console.print(
            Panel(
                f"Oturum: [cyan]{session_id}[/cyan] | CPU: {tele.get('cpu_temp_c')}°C | "
                f"RAM Bos: {tele.get('ram_available_gib')} GiB | GTT: {tele.get('gtt_used_gib')}/{tele.get('gtt_total_gib')} GiB",
                title=f"[bold cyan]JARVIS Brain v{__version__}[/bold cyan]",
            )
        )

        async def _send_prompt(text: str) -> None:
            await ws.send(json.dumps({"type": "user.input", "payload": {"message": text, "channel": "cli"}}))
            printed_tokens = False
            printed_chunks = False
            at_line_start = True
            while True:
                env = json.loads(await ws.recv())
                etype = env["event_type"]
                pl = env.get("payload", {})
                if etype == "sys.telemetry":
                    continue
                if etype == "company.stage":
                    console.print(f"[bold magenta][Sirket :: {pl.get('stage')}][/bold magenta] {pl.get('label_tr')}")
                    continue
                if etype == "brain.gear_selected":
                    console.print(f"[dim][Vites {pl.get('gear')}] {pl.get('reason')}[/dim]")
                elif etype == "brain.thought_step":
                    console.print(f"[italic magenta][Dusunce][/italic magenta] {pl.get('text')}")
                elif etype == "tool.started":
                    console.print(f"[cyan][Arac Seviye {pl.get('tier')}][/cyan] {pl.get('tool')} -> {pl.get('arguments')}")
                elif etype == "tool.result":
                    preview = json.dumps(pl.get("result"), ensure_ascii=False)[:240]
                    console.print(f"[dim][Sonuc] {preview}[/dim]")
                elif etype == "gate.approval_req":
                    reply = await _handle_approval_interactive(pl, auto_mode)
                    await ws.send(json.dumps(reply))
                elif etype == "gate.approval_res":
                    color = "green" if pl.get("approved") else "red"
                    console.print(f"[{color}][Onay Durumu] {pl.get('reason')}[/{color}]")
                elif etype == "brain.token_delta":
                    token_txt = pl.get("text", "")
                    if token_txt:
                        if not printed_tokens and not printed_chunks:
                            console.print("\n[bold green]JARVIS:[/bold green] ", end="")
                            printed_tokens = True
                            at_line_start = False
                        sys.stdout.write(token_txt)
                        sys.stdout.flush()
                        at_line_start = token_txt.endswith("\n")
                elif etype == "brain.speech_chunk":
                    if printed_tokens:
                        continue
                    if not printed_chunks:
                        console.print("\n[bold green]JARVIS:[/bold green] ", end="")
                        printed_chunks = True
                        at_line_start = False
                    chunk_txt = pl.get("text", "")
                    if not at_line_start and re.match(r"^\d+\.\s", chunk_txt):
                        console.print()
                        at_line_start = True
                    is_nl = bool(pl.get("newline"))
                    console.print(chunk_txt, end="\n" if is_nl else " ")
                    at_line_start = is_nl
                elif etype == "brain.final_response":
                    if not printed_tokens and not printed_chunks and pl.get("text"):
                        console.print(f"\n[bold green]JARVIS:[/bold green] {pl.get('text')}")
                    elif not at_line_start:
                        sys.stdout.write("\n")
                        sys.stdout.flush()
                    timings = pl.get("timings") or {}
                    tok_s = timings.get("predicted_per_second")
                    ttft = pl.get("ttft_ms")
                    tok_str = f"{tok_s:.2f}" if isinstance(tok_s, (int, float)) else str(tok_s)
                    ttft_str = f"{ttft:.0f}" if isinstance(ttft, (int, float)) else str(ttft)
                    console.print(f"[dim](TTFT: {ttft_str} ms | Hiz: {tok_str} tok/s | Vites: {pl.get('gear')})[/dim]\n")
                    break
                elif etype == "sys.error":
                    console.print(f"[bold red]Hata:[/bold red] {pl.get('error')}")
                    break

        if single_prompt:
            await _send_prompt(single_prompt)
            return

        loop = asyncio.get_running_loop()
        while True:
            try:
                user_text = await loop.run_in_executor(None, lambda: input("Sen> ").strip())
            except (EOFError, KeyboardInterrupt):
                break
            if not user_text or user_text in {"/exit", "/quit", "cik"}:
                break
            await _send_prompt(user_text)


def main() -> None:
    parser = argparse.ArgumentParser(description=f"JARVIS Brain v{__version__} SynapseBus CLI")
    parser.add_argument("--url", default="ws://127.0.0.1:8000/ws/synapse", help="SynapseBus WebSocket URL")
    parser.add_argument("--prompt", default=None, help="Tek seferlik komut calistir ve cik")
    parser.add_argument("--auto-mode", choices=["approve_all", "reject_all"], default=None)
    args = parser.parse_args()
    asyncio.run(run_cli(args.url, single_prompt=args.prompt, auto_mode=args.auto_mode))


if __name__ == "__main__":
    main()
