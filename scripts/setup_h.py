"""Create/update H resources: H-hosted vault (+ one item per mock site) and the `subscription-canceller` agent.
Idempotent — re-run after changing site URLs or instructions.

Usage: .venv/bin/python scripts/setup_h.py [--no-vault] [--memory]
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import agent_spec, catalog, config  # noqa: E402
from app.h_client import HClient  # noqa: E402


async def main():
    use_vault = "--no-vault" not in sys.argv and config.USE_VAULT
    h = HClient()
    try:
        vault_id = None
        if use_vault:
            st = config.h_state()
            vault_id = st.get("vault_id")
            if not vault_id or not await h.get_vault(vault_id):
                vault_id = (await h.create_vault("subscription-killer-demo"))["id"]
                config.save_h_state({"vault_id": vault_id, "vault_items": {}})
                print("created vault", vault_id)
            else:
                print("vault ok", vault_id)
            items = {i.get("name"): i for i in await h.list_vault_items(vault_id)}
            for key, s in catalog.SERVICES.items():
                base = s["base_url"]()
                if not base:
                    print(f"  skip {key}: no URL configured")
                    continue
                name = f"{s['name']} demo login"
                values = {"username": s["account_email"], "email": s["account_email"], "password": s["password"]}
                if name in items:
                    await h.update_vault_item(vault_id, items[name]["id"], urls=[base], values=values)
                    print(f"  updated item {name} -> {base}")
                else:
                    it = await h.create_vault_item(vault_id, name, [base], values)
                    print(f"  created item {name} -> {base} (fields: {it.get('fields') or list(values)})")
        spec = agent_spec.agent_spec(vault_id, memory="--memory" in sys.argv)
        a = await h.upsert_agent(spec)
        env = a["environments"][0] if a.get("environments") else {}
        print(f"agent {a['name']} model={a.get('model')} vault={env.get('vault_id') if isinstance(env, dict) else env} "
              f"tools={[t['name'] for t in a.get('tools') or []]} memory={a.get('memory')}")
        config.save_h_state({"agent": a["name"]})
    finally:
        await h.close()


if __name__ == "__main__":
    asyncio.run(main())
