#!/usr/bin/env python3
"""P02 Evaluation Runner: Compare Zero-shot (v1) vs Few-shot (v2) on unchanged 12-ticket holdout set."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient

from app.db import init_db
from app.llm_client import ThinkingMode, ValidationRetryExhaustedError, run_triage_with_retries
from app.main import create_app
from app.prompt_loader import load_and_render_prompt
from app.schemas import CreateLogTicketRequest


def evaluate_run(
    label: str,
    template_name: str,
    holdout: list[dict[str, Any]],
    model_name: str | None,
    thinking_mode: ThinkingMode,
    client: TestClient,
    delay_sec: float,
) -> dict[str, Any]:
    rows = []
    schema_pass = 0
    api_db_pass = 0
    status_ok = 0
    priority_ok = 0
    team_ok = 0
    null_steps_ok = 0
    full_exact = 0
    abstentions = 0
    latencies: list[int] = []

    print(f"\n=== RUN: {label} (template={template_name}, thinking={thinking_mode}) ===")
    for idx, case in enumerate(holdout, 1):
        cid = case["id"]
        exp = case["expected"]
        rendered = load_and_render_prompt(template_name, raw_ticket=case["raw_ticket"])
        try:
            res = run_triage_with_retries(rendered, model_name=model_name, thinking_mode=thinking_mode)
            schema_pass += 1
            latencies.append(res.latency_ms)
            out = res.output

            payload = CreateLogTicketRequest(
                raw_ticket=case["raw_ticket"],
                extraction_status=out.extraction_status,
                title=out.title,
                priority=out.priority,
                team=out.team,
                reproduction_steps=out.reproduction_steps,
                evidence_quote=out.evidence_quote,
                prompt_template_id=rendered.template_id,
                prompt_version=rendered.version,
                prompt_hash=rendered.sha256_hash,
                model_name=res.model_name,
            )
            post_resp = client.post("/api/v1/tickets", json=payload.model_dump())
            saved = post_resp.status_code == 201
            if saved:
                api_db_pass += 1

            if out.extraction_status == "cannot_extract":
                abstentions += 1

            s_match = out.extraction_status == exp["extraction_status"]
            p_match = out.priority == exp["priority"]
            t_match = out.team == exp["team"]
            n_match = (out.reproduction_steps is None) == exp["steps_should_be_null"]

            status_ok += int(s_match)
            priority_ok += int(p_match)
            team_ok += int(t_match)
            null_steps_ok += int(n_match)
            if s_match and p_match and t_match and n_match:
                full_exact += 1

            mark = "PASS" if (s_match and p_match and t_match and n_match) else "DIFF"
            print(
                f"  [{idx:02d}/{len(holdout)}] {cid} -> {mark} | "
                f"pred=({out.extraction_status}, {out.priority}, {out.team}, steps_null={out.reproduction_steps is None}) "
                f"vs exp=({exp['extraction_status']}, {exp['priority']}, {exp['team']}, steps_null={exp['steps_should_be_null']})"
            )
            rows.append(
                {
                    "id": cid,
                    "schema_valid": True,
                    "api_db_saved": saved,
                    "predicted": out.model_dump(),
                    "expected": exp,
                    "matches": {
                        "status": s_match,
                        "priority": p_match,
                        "team": t_match,
                        "null_steps": n_match,
                    },
                    "latency_ms": res.latency_ms,
                }
            )
        except ValidationRetryExhaustedError as exc:
            print(f"  [{idx:02d}/{len(holdout)}] {cid} -> FAIL_SCHEMA: {exc}")
            rows.append({"id": cid, "schema_valid": False, "api_db_saved": False, "errors": exc.validation_errors})

        if delay_sec > 0 and idx < len(holdout):
            time.sleep(delay_sec)

    total = len(holdout)
    return {
        "label": label,
        "template_name": template_name,
        "thinking_mode": thinking_mode,
        "total": total,
        "schema_valid_count": schema_pass,
        "schema_valid_rate": round(100.0 * schema_pass / total, 1),
        "api_db_pass_count": api_db_pass,
        "status_exact_rate": round(100.0 * status_ok / total, 1),
        "priority_exact_rate": round(100.0 * priority_ok / total, 1),
        "team_exact_rate": round(100.0 * team_ok / total, 1),
        "null_steps_accuracy": round(100.0 * null_steps_ok / total, 1),
        "full_exact_count": full_exact,
        "full_exact_rate": round(100.0 * full_exact / total, 1),
        "abstention_rate": round(100.0 * abstentions / total, 1),
        "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else 0,
        "rows": rows,
    }


def write_markdown_report(runs: list[dict[str, Any]], out_path: Path) -> None:
    lines = [
        "# Báo Cáo Đánh Giá P02 — Zero-Shot vs Few-Shot (Tập Holdout Cố Định)",
        "",
        "## Phương pháp đánh giá (Evaluation Method) & Lý do chọn",
        "- **Schema Valid & API/DB Pass Rate:** Kiểm chứng deterministic qua Pydantic (`extra='forbid'`) + `POST /api/v1/tickets` + SQLite `CHECK` (điều kiện cổng M1: ≥ 90%).",
        "- **Per-field Exact Match (`extraction_status`, `priority`, `team`):** Chấm chính xác từng trường rời rạc để phát hiện rõ lỗi nhầm mức độ ưu tiên hay team phụ trách.",
        "- **Null-Steps Anti-Hallucination Accuracy:** Kiểm tra deterministic xem khi khách không nêu bước tái hiện, AI có trả đúng `null` thay vì tự bịa bước hay không.",
        "- **Abstention Rate (song song Accuracy):** Theo dõi tỷ lệ AI chọn `cannot_extract` (mục tiêu thực tế trên holdout là `2/12 = 16.7%`) để tránh bẫy prompt quá nhút nhát hoặc quá liều.",
        "",
        "## Bảng So Sánh Kết Quả",
        "",
        "| Run | Template | Thinking | Schema & DB Pass | Priority Exact | Team Exact | Null-Steps Acc | Full Exact | Abstention Rate | Avg Latency |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in runs:
        lines.append(
            f"| {r['label']} | `{r['template_name']}` | `{r['thinking_mode']}` | "
            f"{r['api_db_pass_count']}/{r['total']} ({r['schema_valid_rate']}%) | "
            f"{r['priority_exact_rate']}% | {r['team_exact_rate']}% | "
            f"{r['null_steps_accuracy']}% | **{r['full_exact_count']}/{r['total']} ({r['full_exact_rate']}%)** | "
            f"{r['abstention_rate']}% | {r['avg_latency_ms']} ms |"
        )
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy P02 Eval trên 12 holdout tickets cố định.")
    parser.add_argument("--model", default=None, help="Override GEMINI_MODEL")
    parser.add_argument("--effort-sweep", action="store_true", help="Chạy thêm mức thinking=low trên v2 để làm DoD #9")
    parser.add_argument("--delay", type=float, default=1.5, help="Độ trễ giữa các request (giây) cho Free Tier")
    args = parser.parse_args()

    eval_db = ROOT / "data" / "p02_eval.db"
    if eval_db.exists():
        eval_db.unlink()
    init_db(eval_db)
    client = TestClient(create_app(db_path=eval_db))

    holdout_path = ROOT / "eval" / "p02_holdout_tickets.jsonl"
    holdout = [json.loads(line) for line in holdout_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    runs = [
        evaluate_run("Run 1 — Zero-shot", "triage_v1_zeroshot", holdout, args.model, "off", client, args.delay),
        evaluate_run("Run 2 — Few-shot (4 ex)", "triage_v2_fewshot", holdout, args.model, "off", client, args.delay),
    ]
    if args.effort_sweep:
        runs.append(
            evaluate_run("Run 3 — Few-shot + Thinking Low", "triage_v2_fewshot", holdout, args.model, "low", client, args.delay)
        )

    out_json = ROOT / "outputs" / "p02_results.json"
    out_md = ROOT / "outputs" / "p02_report.md"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown_report(runs, out_md)

    print(f"\n[DONE] Đã lưu bảng so sánh P02 tại: {out_md}")
    print(f"[DONE] Chi tiết JSON tại: {out_json}")


if __name__ == "__main__":
    main()
