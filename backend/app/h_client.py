"""Thin async wrapper over the H Agents API (raw HTTP; verified in M0)."""
import httpx

from . import config


class HClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        self.http = httpx.AsyncClient(
            base_url=base_url or config.H_BASE_URL,
            headers={"Authorization": f"Bearer {api_key or config.HAI_API_KEY}"},
            timeout=60,
        )

    async def close(self):
        await self.http.aclose()

    async def _req(self, method, path, **kw):
        r = await self.http.request(method, path, **kw)
        if r.status_code >= 400:
            raise HError(r.status_code, r.text[:2000], f"{method} {path}")
        return r

    # --- sessions
    async def create_session(self, body: dict, idempotency_key: str | None = None) -> dict:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        return (await self._req("POST", "/sessions", json=body, headers=headers)).json()

    async def get_session(self, sid: str) -> dict:
        return (await self._req("GET", f"/sessions/{sid}")).json()

    async def changes(self, sid: str, from_index: int, wait: int = 20) -> dict | None:
        r = await self._req("GET", f"/sessions/{sid}/changes",
                            params={"from_index": from_index, "wait_for_seconds": wait}, timeout=wait + 20)
        return None if r.status_code == 204 else r.json()

    async def post_tool_result(self, sid: str, call: dict, result=None, error: str | None = None):
        tool_req = {"tool_name": call["tool_name"], "args": call.get("args") or {}, "id": call.get("id")}
        body = ({"kind": "error_event", "error": error, "origin": "custom_tools", "tool_req": tool_req}
                if error is not None else {"kind": "tool_result", "tool_req": tool_req, "result": result})
        await self._req("POST", f"/sessions/{sid}/tool_results", json=body)

    async def send_message(self, sid: str, text: str):
        await self._req("POST", f"/sessions/{sid}/messages", json={"type": "user_message", "message": text})

    async def cancel_session(self, sid: str):
        await self._req("DELETE", f"/sessions/{sid}")

    async def share_session(self, sid: str) -> str:
        path = (await self._req("POST", f"/sessions/{sid}/share")).json()["share_url"]
        host = config.H_BASE_URL.split("/api/")[0]
        return host + path

    async def list_sessions(self, **params) -> dict:
        return (await self._req("GET", "/sessions", params=params)).json()

    async def session_quota(self) -> dict:
        return (await self._req("GET", "/sessions/quota")).json()

    # --- agents
    async def upsert_agent(self, spec: dict) -> dict:
        r = await self.http.get(f"/agents/{spec['name']}")
        if r.status_code == 404:
            return (await self._req("POST", "/agents", json=spec)).json()
        return (await self._req("PUT", f"/agents/{spec['name']}", json=spec)).json()

    # --- vaults
    async def create_vault(self, name: str) -> dict:
        return (await self._req("POST", "/vaults", json={"name": name, "provider_config": {"provider": "internal"}})).json()

    async def get_vault(self, vault_id: str) -> dict | None:
        r = await self.http.get(f"/vaults/{vault_id}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    async def list_vault_items(self, vault_id: str) -> list:
        data = (await self._req("GET", f"/vaults/{vault_id}/items", params={"size": 100})).json()
        return data.get("items", data if isinstance(data, list) else [])

    async def create_vault_item(self, vault_id: str, name: str, urls: list, values: dict) -> dict:
        return (await self._req("POST", f"/vaults/{vault_id}/items", json={"name": name, "urls": urls, "values": values})).json()

    async def update_vault_item(self, vault_id: str, item_id: str, **fields) -> dict:
        return (await self._req("PATCH", f"/vaults/{vault_id}/items/{item_id}", json=fields)).json()

    # --- schedules (stretch)
    async def create_schedule(self, body: dict) -> dict:
        return (await self._req("POST", "/schedules", json=body)).json()

    async def schedule_runs(self, schedule_id: str) -> list:
        return (await self._req("GET", f"/schedules/{schedule_id}/runs", params={"size": 20})).json().get("items", [])

    async def delete_schedule(self, schedule_id: str):
        r = await self.http.delete(f"/schedules/{schedule_id}")
        if r.status_code not in (200, 202, 204, 404):
            r.raise_for_status()

    async def trigger_schedule(self, schedule_id: str) -> dict:
        return (await self._req("POST", f"/schedules/{schedule_id}/trigger")).json()


class HError(Exception):
    def __init__(self, status, body, where):
        super().__init__(f"{where} -> {status}: {body}")
        self.status, self.body = status, body
