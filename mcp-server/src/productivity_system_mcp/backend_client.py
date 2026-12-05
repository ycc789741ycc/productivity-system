"""The only way this server reaches productivity-system: its HTTP API, with a
scoped personal API token. No database access, no backend imports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from productivity_system_mcp.config import Settings

TICKETS_PATH = "/api/v1/tickets"
SPRINTS_PATH = "/api/v1/sprints"
BACKLOG_PATH = "/api/v1/backlog"
GOALS_PATH = "/api/v1/learning-goals"
SKILLS_PATH = "/api/v1/learning-skills"
EVALUATIONS_PATH = "/api/v1/learning-evaluations"
ANSWERS_PATH = "/api/v1/learning-answers"
MATERIALS_PATH = "/api/v1/materials"


class BackendError(Exception):
    """Base for every failure talking to the backend."""


class BackendUnavailableError(BackendError):
    """The backend could not be reached, timed out, or failed (5xx)."""


class BackendAuthError(BackendError):
    """The API token was refused (401) or lacks a scope (403)."""


class BackendRejectedError(BackendError):
    """The backend refused the request as invalid (4xx other than auth)."""

    def __init__(self, status_code: int, detail: Any) -> None:
        super().__init__(f"backend returned {status_code}")
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class CreatedCard:
    id: str
    front: str
    tags: list[str]


@dataclass(frozen=True)
class BatchResult:
    cards: list[CreatedCard]
    is_replay: bool


class BackendClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self._base_url = str(settings.mcp_backend_url).rstrip("/")
        self._token = settings.mcp_backend_api_token
        self._timeout = settings.mcp_backend_timeout_seconds
        # Tests pass a transport; production uses httpx's default.
        self._transport = transport

    async def create_flashcards(
        self, cards: list[dict[str, Any]], *, idempotency_key: str, request_id: str
    ) -> BatchResult:
        body = await self._request(
            "POST",
            "/api/v1/flashcards/batch",
            request_id=request_id,
            json={"cards": cards},
            headers={"Idempotency-Key": idempotency_key},
        )
        return BatchResult(
            cards=[
                CreatedCard(id=str(item["id"]), front=str(item["front"]), tags=list(item["tags"]))
                for item in body["items"]
            ],
            is_replay=bool(body["is_replay"]),
        )

    async def get_tags(self, *, request_id: str) -> list[str]:
        body = await self._request("GET", "/api/v1/flashcards/tags", request_id=request_id)
        return [str(tag) for tag in body["tags"]]

    # Tickets (ADR 0007). Bodies come back as the backend's JSON; the tool
    # layer validates the parts it passes on.

    async def list_tickets(self, params: dict[str, Any], *, request_id: str) -> Any:
        return await self._request("GET", TICKETS_PATH, request_id=request_id, params=params)

    async def get_ticket(self, ticket_id: str, *, request_id: str) -> Any:
        return await self._request("GET", f"{TICKETS_PATH}/{ticket_id}", request_id=request_id)

    async def list_ticket_events(self, ticket_id: str, *, request_id: str) -> Any:
        return await self._request(
            "GET", f"{TICKETS_PATH}/{ticket_id}/events", request_id=request_id
        )

    async def get_ticket_stats(self, start: str, end: str, *, request_id: str) -> Any:
        return await self._request(
            "GET",
            f"{TICKETS_PATH}/stats",
            request_id=request_id,
            params={"start": start, "end": end},
        )

    async def create_ticket(self, fields: dict[str, Any], *, request_id: str) -> Any:
        return await self._request("POST", TICKETS_PATH, request_id=request_id, json=fields)

    async def update_ticket(
        self, ticket_id: str, changes: dict[str, Any], *, request_id: str
    ) -> Any:
        return await self._request(
            "PATCH", f"{TICKETS_PATH}/{ticket_id}", request_id=request_id, json=changes
        )

    async def update_ticket_status(self, ticket_id: str, status: str, *, request_id: str) -> Any:
        return await self._request(
            "PUT",
            f"{TICKETS_PATH}/{ticket_id}/status",
            request_id=request_id,
            json={"status": status},
        )

    async def update_ticket_archived(
        self, ticket_id: str, is_archived: bool, *, request_id: str
    ) -> Any:
        return await self._request(
            "PUT",
            f"{TICKETS_PATH}/{ticket_id}/archive",
            request_id=request_id,
            json={"archived": is_archived},
        )

    # Sprints and the backlog (ADR 0008): reads, and storing a proposal.
    # Applying a proposal is cookie-only on the backend.

    async def get_sprint_overview(self, *, request_id: str) -> Any:
        return await self._request("GET", f"{SPRINTS_PATH}/overview", request_id=request_id)

    async def get_backlog(self, *, request_id: str) -> Any:
        return await self._request("GET", BACKLOG_PATH, request_id=request_id)

    async def list_sprint_tickets(self, sprint_id: str, *, request_id: str) -> Any:
        return await self._request(
            "GET", f"{SPRINTS_PATH}/{sprint_id}/tickets", request_id=request_id
        )

    async def create_sprint_proposal(
        self, sprint_id: str, proposal: dict[str, Any], *, request_id: str
    ) -> Any:
        return await self._request(
            "POST", f"{SPRINTS_PATH}/{sprint_id}/proposals", request_id=request_id, json=proposal
        )

    # Learning maps (ADR 0009): plan maps and tests, read progress, score open
    # answers. Accepting a map and taking tests are cookie-only on the backend.

    async def list_learning_goals(self, *, request_id: str) -> Any:
        return await self._request("GET", GOALS_PATH, request_id=request_id)

    async def get_learning_goal(self, goal_id: str, *, request_id: str) -> Any:
        return await self._request("GET", f"{GOALS_PATH}/{goal_id}", request_id=request_id)

    async def create_learning_goal(self, goal: dict[str, Any], *, request_id: str) -> Any:
        return await self._request("POST", GOALS_PATH, request_id=request_id, json=goal)

    async def update_learning_map(
        self, goal_id: str, skills: list[dict[str, Any]], *, request_id: str
    ) -> Any:
        return await self._request(
            "PUT", f"{GOALS_PATH}/{goal_id}/map", request_id=request_id, json={"skills": skills}
        )

    async def update_skill_questions(
        self, skill_id: str, questions: list[dict[str, Any]], *, request_id: str
    ) -> Any:
        return await self._request(
            "PUT",
            f"{SKILLS_PATH}/{skill_id}/questions",
            request_id=request_id,
            json={"questions": questions},
        )

    async def list_learning_evaluations(self, params: dict[str, Any], *, request_id: str) -> Any:
        return await self._request("GET", EVALUATIONS_PATH, request_id=request_id, params=params)

    async def create_chatgpt_evaluation(
        self, answer_id: str, evaluation: dict[str, Any], *, request_id: str
    ) -> Any:
        return await self._request(
            "POST",
            f"{ANSWERS_PATH}/{answer_id}/chatgpt-evaluation",
            request_id=request_id,
            json=evaluation,
        )

    # Reading materials (ADR 0012): search, read, save and edit content.
    # Deleting, read state and links by hand are cookie-only on the backend.

    async def list_materials(self, params: dict[str, Any], *, request_id: str) -> Any:
        return await self._request("GET", MATERIALS_PATH, request_id=request_id, params=params)

    async def get_material(self, material_id: str, *, request_id: str) -> Any:
        return await self._request("GET", f"{MATERIALS_PATH}/{material_id}", request_id=request_id)

    async def create_material(self, material: dict[str, Any], *, request_id: str) -> Any:
        return await self._request("POST", MATERIALS_PATH, request_id=request_id, json=material)

    async def update_material(
        self, material_id: str, update: dict[str, Any], *, request_id: str
    ) -> Any:
        return await self._request(
            "PATCH", f"{MATERIALS_PATH}/{material_id}", request_id=request_id, json=update
        )

    async def list_ticket_materials(self, ticket_id: str, *, request_id: str) -> Any:
        return await self._request(
            "GET", f"{TICKETS_PATH}/{ticket_id}/materials", request_id=request_id
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        request_id: str,
        json: Any = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        all_headers = {
            "Authorization": f"Bearer {self._token.get_secret_value()}",
            "Accept": "application/json",
            "X-Request-Id": request_id,
            **(headers or {}),
        }
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url, timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.request(
                    method, path, json=json, params=params, headers=all_headers
                )
        except httpx.TimeoutException as exc:
            raise BackendUnavailableError("timed out waiting for productivity-system") from exc
        except httpx.HTTPError as exc:
            raise BackendUnavailableError("could not reach productivity-system") from exc

        if response.status_code >= 500:
            raise BackendUnavailableError(f"productivity-system failed ({response.status_code})")
        if response.status_code in (401, 403):
            raise BackendAuthError(
                f"productivity-system refused the token ({response.status_code})"
            )
        if response.status_code >= 400:
            raise BackendRejectedError(response.status_code, _get_detail(response))
        return response.json()


def _get_detail(response: httpx.Response) -> Any:
    try:
        return response.json().get("detail")
    except ValueError:
        return None
