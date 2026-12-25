#!/usr/bin/env python3
"""P01 Runner: Execute all 6 steps on 5 diverse tickets -> real API POST + SQLite DB + Step 6 verification."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient

from app.db import DEFAULT_DB_PATH, get_ticket_by_id, init_db
from app.llm_client import run_triage_with_retries
from app.main import create_app
from app.prompt_loader import load_and_render_prompt
from app.schemas import CreateLogTicketRequest


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy P01: 5 ticket thật qua đủ 6 bước + kiểm chứng API & SQLite.")
    parser.add_argument("--template", default="triage_v1_zeroshot", help="Tên prompt template")
    parser.add_argument("--model", default=None, help="Override GEMINI_MODEL")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Đường dẫn file SQLite thật")
    parser.add_argument("--delay", type=float, default=1.0, help="Độ trễ giữa các call (giây)")
    args = parser.parse_args()

    if args.db.exists():
        args.db.unlink()
    init_db(args.db)
    app = create_app(db_path=args.db)
    client = TestClient(app)

    tickets_path = ROOT / "eval" / "p01_sample_tickets.jsonl"
    samples = [json.loads(line) for line in tickets_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    results = []
    print(f"=== CHẠY P01 DEMO ({len(samples)} tickets | template={args.template}) ===\n")

    for idx, item in enumerate(samples, 1):
        tid = item["id"]
        raw = item["raw_ticket"]
        print(f"[{tid}] ({item['category']}) -> Đang gọi LLM API thật...")

        rendered = load_and_render_prompt(args.template, raw_ticket=raw)
        llm_res = run_triage_with_retries(rendered, model_name=args.model)

        payload = CreateLogTicketRequest(
            raw_ticket=raw,
            extraction_status=llm_res.output.extraction_status,
            title=llm_res.output.title,
            priority=llm_res.output.priority,
            team=llm_res.output.team,
            reproduction_steps=llm_res.output.reproduction_steps,
            evidence_quote=llm_res.output.evidence_quote,
            prompt_template_id=rendered.template_id,
            prompt_version=rendered.version,
            prompt_hash=rendered.sha256_hash,
            model_name=llm_res.model_name,
        )
        post_resp = client.post("/api/v1/tickets", json=payload.model_dump())
        assert post_resp.status_code == 201, f"API create log ticket failed: {post_resp.status_code} {post_resp.text}"
        created = post_resp.json()

        get_resp = client.get(f"/api/v1/tickets/{created['id']}")
        db_row = get_ticket_by_id(created["id"], db_path=args.db)
        verified = get_resp.status_code == 200 and db_row is not None and db_row.title == created["title"]

        print(f"   OK API POST /api/v1/tickets -> HTTP {post_resp.status_code} (id={created['id']})")
        print(f"   OK Step 6 Verify (GET API + SQLite) -> {'PASS' if verified else 'FAIL'}")
        print(f"   JSON: {json.dumps(llm_res.output.model_dump(), ensure_ascii=False)}\n")

        results.append(
            {
                "sample_id": tid,
                "category": item["category"],
                "raw_ticket": raw,
                "triage_json": llm_res.output.model_dump(),
                "api_http_status": post_resp.status_code,
                "db_record_id": created["id"],
                "verified_step6": verified,
                "prompt_version": rendered.version,
                "prompt_hash": rendered.sha256_hash,
                "model_name": llm_res.model_name,
                "attempts": llm_res.attempts,
                "latency_ms": llm_res.latency_ms,
            }
        )
        if args.delay > 0 and idx < len(samples):
            time.sleep(args.delay)

    out_path = ROOT / "outputs" / "p01_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] Đã lưu 5 JSON output thực tế tại: {out_path}")
    print(f"[DONE] Kiểm tra bản ghi thật trong SQLite tại: {args.db}")


if __name__ == "__main__":
    main()
