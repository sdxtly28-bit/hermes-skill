# Hermes chat-run HTTP recipe (Ekko Studio :8648)

The workbench calls the local Hermes Agent through these endpoints directly.

1. **Login** — `POST http://127.0.0.1:8648/api/auth/login`, body `{"username":"admin","password":"123456"}` → `{"token":"eyJ..."}`. Cache the token per process.
2. **Run** — `POST http://127.0.0.1:8648/api/studio/chat-run/runs`, headers `Content-Type: application/json` and `Authorization: Bearer <token>`, body:
   ```json
   {"input": "<prompt>", "model": "Kimi-K3", "provider": "custom", "source": "cli", "timeout_ms": 60000}
   ```
3. **Response** — `{"ok": true, "status": "completed", "output": "<answer>", ...}`. Any other status → treat as failure and surface the raw body.

## Pitfalls
- `model` must be the bare name (`Kimi-K3`). Values copied from the model catalog (e.g. `custom:paratera-kimi-k3/Kimi-K3`) return HTTP 400 "model not found".
- Use generous `timeout_ms` (60–180 s); agent runs have real latency.
- Use raw `http.client` for these calls (see `_http_post_raw()` in workbench_server.py) — it tolerates the non-standard status line some local endpoints return, where urllib raises.
- If login returns 401, the Web UI password changed — ask the user; never guess credentials.
