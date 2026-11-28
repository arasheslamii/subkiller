"""Run one cancellation from the terminal using our agent loop (M2 de-risking).

Usage: .venv/bin/python scripts/cancel_cli.py streamflix|fitgym [--approve yes|no]
  --approve: answer ask_user automatically (for non-interactive runs); otherwise prompts on stdin.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import config, store  # noqa: E402
from app.h_client import HClient  # noqa: E402
from app.runner import run_cancellation  # noqa: E402
from app.tools import ToolBox  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


async def main(key: str, auto: str | None):
    store.init()

    async def ask_user(sid, cid, question, options):
        print(f"\n🙋 AGENT ASKS: {question}\n   options: {options}")
        if auto:
            ans = next((o for o in options if o.lower().startswith(auto)), options[0] if auto == "yes" else options[-1])
            print(f"   auto-answer: {ans}")
            return ans
        ans = await asyncio.wait_for(asyncio.to_thread(input, "   your answer> "), timeout=config.ASK_USER_TIMEOUT_S)
        return ans.strip() or options[0]

    t0 = asyncio.get_event_loop().time()

    def emit(step):
        k = step["kind"]
        dt = asyncio.get_event_loop().time() - t0
        if k == "observe":
            line = f"👁  {step.get('url')}  [{step.get('title')}]"
        elif k == "action":
            line = f"{step['label']} {step.get('text','')}"
        elif k == "think":
            line = f"💭 {step['text'][:160]}"
        elif k in ("tool_call", "tool_result"):
            line = f"🔧 {k} {step['tool']} {json.dumps(step.get('args') or step.get('result'))[:200]}"
        elif k == "metrics":
            return
        elif k == "done":
            line = "DONE " + json.dumps({x: step.get(x) for x in ("status", "seconds", "answer", "share_url", "error")})[:900]
        else:
            line = f"{k}: {json.dumps({x: v for x, v in step.items() if x not in ('run_id', 'service', 'kind', 'ts')})[:200]}"
        print(f"[{dt:5.0f}s] {line}", flush=True)

    h = HClient()
    try:
        res = await run_cancellation(key, h, ToolBox(ask_user), emit)
    finally:
        await h.close()
    OUT.mkdir(exist_ok=True)
    (OUT / f"result-{key}-{res['session_id'][:8]}.json").write_text(json.dumps(res, indent=2))
    ok = isinstance(res.get("answer"), dict) and res["answer"].get("cancelled")
    proof = store.rows("SELECT * FROM cancellations WHERE service_key=?", key)
    print(f"\nRESULT: cancelled={ok} status={res['status']} in {res['seconds']}s; logged proof={proof[0] if proof else None}")


if __name__ == "__main__":
    key = sys.argv[1]
    auto = sys.argv[sys.argv.index("--approve") + 1].lower() if "--approve" in sys.argv else None
    asyncio.run(main(key, auto))
