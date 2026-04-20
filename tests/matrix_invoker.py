"""
Тестовый double для интеграционных проверок маршрутизации (master / прямой выбор / LLM route).

Без реального HTTP: имитирует ответы `invoke` и `invoke_full_response` (режим route с делегированием).
"""
from __future__ import annotations

from typing import Any


class MatrixFakeAgentInvoker:
    """
    - invoke: возвращает детерминированный текст по agent_id.
    - invoke_full_response: при options.mode == \"route\" может вернуть metadata.route
      для делегирования на `route_delegate_to` (если задан), иначе — прямой текстовый ответ LLM.
    """

    def __init__(self, route_delegate_to: str | None = None) -> None:
        self.route_delegate_to = route_delegate_to
        self.calls: list[dict[str, Any]] = []

    async def invoke(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list | None = None,
    ) -> str:
        self.calls.append(
            {
                "fn": "invoke",
                "agent_id": agent_id,
                "message": message,
                "options_mode": (options or {}).get("mode"),
            }
        )
        return f"reply-{agent_id}"

    async def invoke_full_response(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list | None = None,
    ) -> dict:
        opts = options or {}
        self.calls.append(
            {
                "fn": "invoke_full_response",
                "agent_id": agent_id,
                "message": message,
                "options_mode": opts.get("mode"),
            }
        )
        if (opts.get("mode") or "").strip().lower() == "route":
            if self.route_delegate_to:
                return {
                    "response": "",
                    "metadata": {"route": {"agent_id": self.route_delegate_to, "reason": "test"}},
                }
            return {"response": "route-direct-answer", "metadata": {}}
        return {"response": f"full-{agent_id}", "metadata": {}}
