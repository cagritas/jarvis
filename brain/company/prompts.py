"""KV-cache-friendly shared-prefix prompts for JARVIS DevCompany roles."""

from __future__ import annotations

import json
from typing import Any

from brain.company.specs import ArchitectureSpec, ReviewIssue, TaskNode

_COMPANY_SYSTEM_CONSTITUTION = (
    "Sen JARVIS Yerel Yapay Zeka Yazilim Sirketi'nin bir uyesisin. "
    "Calisma kurallari:\n"
    "1. Asla hayali dosya yolu veya var olmayan sembol uydurma; sadece verilen RepoMap ve kod icerigine dayan.\n"
    "2. Kod uretiminde temiz tip ipuclari (type hints), eksik olmayacak tam mantik ve birim testler yaz.\n"
    "3. Istenen cikti formatina (JSON veya <<<FILE_WRITE>>> / <<<FILE_EDIT>>>) harfiyen uy.\n"
    "4. Aciklama ve ozet alanlarini dogal, net Turkce yaz; kod ve tanimlayicilar temiz Ingilizce olsun."
)


def build_shared_mission_prefix(
    project_slug: str,
    title: str,
    brief: str,
    repo_map: str,
    lessons: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Build identical leading messages so llama-server reuses KV-cache across all company roles."""
    lessons_block = ""
    if lessons:
        lines = [
            f"- [{item.get('error_signature', '')}] Neden: {item.get('root_cause_tr', '')} -> Cozum: {item.get('fix_pattern_tr', '')}"
            for item in lessons[:4]
        ]
        lessons_block = "\n### Gecmis Muhendislik Dersleri\n" + "\n".join(lines)

    shared_ctx = (
        f"### Proje: {project_slug}\n"
        f"### Gorev Basligi: {title}\n"
        f"### Gorev Brifingi\n{brief}\n\n"
        f"### Depo Yapisal Haritasi (AST RepoMap)\n{repo_map.strip()}"
        f"{lessons_block}"
    )
    return [
        {"role": "system", "content": _COMPANY_SYSTEM_CONSTITUTION},
        {"role": "user", "content": shared_ctx},
        {
            "role": "assistant",
            "content": "Ortak proje baglami, AST haritasi ve muhendislik dersleri hafizaya alindi. Rol talimatini bekliyorum.",
        },
    ]


def build_architect_turn() -> dict[str, str]:
    """Prompt Architect agent to produce strict ArchitectureSpec + TaskDAG JSON."""
    content = """[ROL: BAS MIMAR (ARCHITECT)]
Yukaridaki proje brifingi ve RepoMap'e gore moduler, temiz ve paralel yurutulebilir bir uygulama plani tasarla.
Yalnizca asagidaki JSON semasina birebir uyan TEK bir JSON nesnesi dondur (baska aciklama yazma):
{
  "summary_tr": "Mimari yaklasimin kisa Turkce ozeti",
  "design_notes": ["Onemli tasarim karari 1", "Karar 2"],
  "tasks": [
    {
      "id": "t1",
      "title": "Kisa gorev basligi",
      "description": "Ne yapilacagi, hangi fonksiyon/sinif imzalarinin eklenecegi veya duzeltilecegi",
      "target_files": ["pkg/module.py"],
      "depends_on": []
    },
    {
      "id": "t2",
      "title": "Birim testleri yaz",
      "description": "Tum yeni davranislari ve kenar durumlari dogrulayan pytest testleri",
      "target_files": ["tests/test_module.py"],
      "depends_on": ["t1"]
    }
  ],
  "acceptance_criteria": ["Kriter 1", "Kriter 2"]
}
Kurallar:
- En fazla 4 gorev olustur. Bagimsiz modulleri paralel dalga halinde birak (`depends_on: []`).
- HER hedef dosya icin yalnizca TEK gorev olustur (ayni dosyaya t1 ve t3 diye iki ayri gorev yazma).
- Yalnizca brifte istenen ozellik ve dosyalari planla; istenmeyen gereksiz dosyalar uydurma.
- Son gorev mutlaka testleri kapsasin ve kod gorevlerine `depends_on` ile baglansin."""
    return {"role": "user", "content": content}


def build_coder_turn(
    arch_spec: ArchitectureSpec,
    task: TaskNode,
    existing_files: dict[str, str],
    extra_feedback: str = "",
    reference_files: dict[str, str] | None = None,
) -> dict[str, str]:
    """Prompt Senior Coder agent to emit exact FILE_WRITE / FILE_EDIT blocks."""
    files_ctx_parts: list[str] = []
    for rel_path, txt in existing_files.items():
        if txt:
            files_ctx_parts.append(f"--- HEDEF DOSYA (MEVCUT): {rel_path} ---\n{txt}\n--- SON: {rel_path} ---")
        else:
            files_ctx_parts.append(f"--- HEDEF DOSYA: {rel_path} (henuz mevcut degil, sifirdan olustur) ---")
    if reference_files:
        for rel_path, txt in reference_files.items():
            if txt and rel_path not in existing_files:
                files_ctx_parts.append(f"--- BAGIMLI REFERANS DOSYA (SALT OKUNUR): {rel_path} ---\n{txt}\n--- SON: {rel_path} ---")
    files_ctx = "\n\n".join(files_ctx_parts) if files_ctx_parts else "(Hedef dosya belirtilmedi)"

    notes = "\n".join(f"- {n}" for n in arch_spec.design_notes)
    sibling_tasks = "\n".join(
        f"- {t.id}: {t.title} -> dosyalar={t.target_files}"
        for t in arch_spec.tasks
    )
    fb_block = f"\n\n### Duzeltme / Denetci Geri Bildirimi\n{extra_feedback}" if extra_feedback else ""

    content = f"""[ROL: KIDEMLI KODLAYICI (SENIOR CODER)]
Mimari Ozet: {arch_spec.summary_tr}
Tasarim Notlari:
{notes}
Tum Ekip Gorevleri:
{sibling_tasks}

SANA ATANAN GOREV ({task.id}): {task.title}
Detay: {task.description}
Hedef Dosyalar: {task.target_files}

{files_ctx}{fb_block}

CIKTI FORMATI:
Degisiklik yapmak istedigin her dosya icin ONCELIKLE <<<FILE_WRITE>>> blogu kullan (ozellikle 300 satirdan kisa dosyalarda tam dosyayi <<<FILE_WRITE>>> ile yazmak en guvenilir yontemdir):
1) Yeni dosya veya tam yeniden yazim icin (ONERILEN):
<<<FILE_WRITE path="goreceli/dosya/yolu.py">>>
...dosyanin TAM icerigi...
<<<END_FILE_WRITE>>>

2) Yalnizca cok buyuk dosyalarda kismi duzenleme icin (hem <<<SEARCH>>> hem <<<REPLACE>>> ZORUNLUDUR):
<<<FILE_EDIT path="goreceli/dosya/yolu.py">>>
<<<SEARCH>>>
...mevcut kod satirlari...
<<<REPLACE>>>
...yeni kod satirlari...
<<<END_FILE_EDIT>>>

3) Dosya zaten onceki gorev tarafindan eksiksiz hale getirilmisse ve degisiklik gerekmiyorsa yalnizca sunu yaz:
<<<NO_CHANGES>>>

Kurallar:
- `ruff` temizligine uy (kullanilmayan import birakma, PEP8 temizligi, acik tip ipuclari).
- Sadece kendi gorevinin dosyalarini duzenle; TODO veya yarim fonksiyon birakma.
- Bloklarin disinda HICBIR aciklama veya yorum metni yazma; yalnizca kod bloklarini dondur."""
    return {"role": "user", "content": content}


def build_analyst_compress_prompt(raw_failure_log: str) -> str:
    """Prompt Qwen3-1.7B sidecar to distill noisy lint/test logs into <350-token JSON."""
    trimmed = raw_failure_log[-7000:]
    return (
        "Asagidaki test/lint hata ciktisini incele ve yalnizca tek bir JSON nesnesi dondur:\n"
        '{"failing_target": "dosya::test_adi", "file_hint": "yol.py:satir", '
        '"root_cause_tr": "Kisa ve net teknik neden", "fix_hint_tr": "Nasil duzeltilecegi"}\n\n'
        f"HAM HATA CIKTISI:\n{trimmed}"
    )


def build_qa_autofix_turn(
    arch_spec: ArchitectureSpec,
    diagnostic_summary: str,
    raw_failure_tail: str,
    relevant_files: dict[str, str],
    round_idx: int,
) -> dict[str, str]:
    """Prompt QA Engineer agent to repair lint/test errors inside the worktree."""
    files_ctx = "\n\n".join(
        f"--- DOSYA: {p} ---\n{txt}\n--- SON: {p} ---"
        for p, txt in relevant_files.items()
    )
    content = f"""[ROL: QA MUHENDISI (OTO-TAMIR TURU {round_idx})]
Izole kum havuzunda (bwrap) kosulan lint/test kontrolleri basarisiz oldu.
Mimari Amac: {arch_spec.summary_tr}

YAPISAL HATA OZETI (1.7B Analist):
{diagnostic_summary}

HAM SON HATA CIKTISI:
{raw_failure_tail[-2500:]}

ILGILI MEVCUT DOSYALAR:
{files_ctx}

Gorevin: Tum hatalari ve ruff/pytest uyarilarini tamamen giderecek sekilde
<<<FILE_EDIT path="...">>> veya <<<FILE_WRITE path="...">>> bloklari uret.
Sadece gercekten duzeltilmesi gereken dosyalari cikti ver.
- Bloklarin disinda HICBIR aciklama veya yorum metni yazma; yalnizca kod bloklarini dondur."""
    return {"role": "user", "content": content}


def build_reviewer_turn(
    arch_spec: ArchitectureSpec,
    unified_diff: str,
    verification_steps_summary: str,
    min_score: int = 85,
) -> dict[str, str]:
    """Prompt Principal Reviewer agent to audit final diff and score readiness."""
    criteria = "\n".join(f"- {c}" for c in arch_spec.acceptance_criteria)
    content = f"""[ROL: BAS DENETCI (PRINCIPAL REVIEWER)]
Mimari Ozet: {arch_spec.summary_tr}
Kabul Kriterleri:
{criteria}

DOGRULAMA KOMUT SONUCLARI:
{verification_steps_summary}

BIRLESIK GIT DIFF:
```diff
{unified_diff[:18000]}
```

GOREVIN:
Kodu guvenlik, dogruluk, kenar durumlari, tip guvenligi ve test kapsami acisindan bagimsizca denetle.
Yalnizca asagidaki JSON nesnesini dondur (baska metin yazma):
{{
  "score": 92,
  "approved": true,
  "summary_tr": "Denetim ozeti",
  "blocking_issues": [
    {{"severity": "blocker", "file": "dosya.py", "detail_tr": "Varsa engelleyici sorun"}}
  ],
  "praise_tr": ["Guclu yon 1"]
}}
Kural: `score` 0..100 arasi tamsayi olmalidir. Tum testler/lint yesilse ve kritik hata yoksa `blocking_issues: []` ve `approved: true` (`score >= {min_score}`) ver."""
    return {"role": "user", "content": content}


def format_review_issues_feedback(issues: list[ReviewIssue], summary_tr: str) -> str:
    """Format blocking issues from Reviewer into concise actionable feedback for revision."""
    lines = [f"Denetci Ozeti: {summary_tr}"]
    for idx, iss in enumerate(issues, start=1):
        lines.append(f"{idx}. [{iss.severity}] {iss.file}: {iss.detail_tr}")
    return "\n".join(lines)


def sanitize_json_field(val: Any) -> str:
    """Compact string helper for SQL JSON storage."""
    return json.dumps(val, ensure_ascii=False)
