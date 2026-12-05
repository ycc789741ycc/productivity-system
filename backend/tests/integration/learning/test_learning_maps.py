"""Learning maps end to end: ChatGPT plans and grades, the user learns (ADR 0009)."""

from __future__ import annotations

from typing import Any

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
ALL_LEARN = ["learn:read", "learn:write", "learn:evaluate"]


def _fresh(client: AsyncClient) -> AsyncClient:
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def _token(client: AsyncClient, scopes: list[str]) -> dict[str, str]:
    resp = await client.post(f"{API}/api-tokens", json={"name": "ChatGPT", "scopes": scopes})
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _choice(prompt: str, correct: int = 1) -> dict[str, Any]:
    return {
        "kind": "Choice",
        "prompt": prompt,
        "options": ["A", "B", "C"],
        "correct_option_index": correct,
    }


# Every skill in a map needs something to read (ADR 0012).
READING = [{"title": "Notes", "body": "## Basics\nThe basics."}]

OPEN = {"kind": "Open", "prompt": "Explain it.", "rubric": ["One", "Two", "Three", "Four"]}


def _map() -> dict[str, Any]:
    test = [_choice("Q1"), _choice("Q2"), OPEN]
    return {
        "title": "Software engineering path",
        "description": "From programming to distributed systems.",
        "skills": [
            {
                "key": "distributed",
                "title": "Distributed Systems",
                "requires": ["backend", "db"],
                "questions": test,
                "materials": READING,
            },
            {
                "key": "programming",
                "title": "Programming",
                "questions": [_choice("Only")],
                "materials": READING,
            },
            {
                "key": "backend",
                "title": "Backend",
                "requires": ["programming"],
                "questions": test,
                "materials": READING,
            },
            {
                "key": "db",
                "title": "Databases",
                "requires": ["programming"],
                "questions": test,
                "materials": READING,
            },
        ],
    }


async def _create_goal(client: AsyncClient) -> dict[str, Any]:
    chatgpt = _fresh(client)
    headers = await _token(client, ALL_LEARN)
    resp = await chatgpt.post(f"{API}/learning-goals", json=_map(), headers=headers)
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


def _skills(goal: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["title"]: s for s in goal["skills"]}


async def _answers(
    client: AsyncClient, skill_id: str, *, chosen: int = 1, text: str = "My answer"
) -> list[dict[str, Any]]:
    test = (await client.get(f"{API}/learning-skills/{skill_id}/test")).json()
    assert all("correct_option_index" not in q for q in test["questions"])
    return [
        {"question_id": q["id"], "chosen_option_index": chosen}
        if q["kind"] == "Choice"
        else {"question_id": q["id"], "text": text}
        for q in test["questions"]
    ]


async def _attempt(
    client: AsyncClient, skill_id: str, grader: str = "ChatGPT", **kwargs: Any
) -> dict[str, Any]:
    resp = await client.post(
        f"{API}/learning-skills/{skill_id}/attempts",
        json={"grader": grader, "answers": await _answers(client, skill_id, **kwargs)},
    )
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


async def _accepted(client: AsyncClient) -> dict[str, Any]:
    goal = await _create_goal(client)
    resp = await client.post(f"{API}/learning-goals/{goal['id']}/accept")
    assert resp.status_code == 200, resp.text
    return dict(resp.json())


async def test_chatgpt_creates_a_draft_the_user_accepts(authed_client: AsyncClient) -> None:
    goal = await _create_goal(authed_client)

    assert goal["status"] == "Draft"
    skills = _skills(goal)
    # Stored in dependency order, whatever order ChatGPT sent.
    assert [s["title"] for s in goal["skills"]][0] == "Programming"
    assert set(skills["Distributed Systems"]["prerequisite_ids"]) == {
        skills["Backend"]["id"],
        skills["Databases"]["id"],
    }
    assert {s["status"] for s in goal["skills"]} == {"Locked"}
    assert skills["Backend"]["max_points"] == 6

    accepted = (await authed_client.post(f"{API}/learning-goals/{goal['id']}/accept")).json()
    statuses = {s["title"]: s["status"] for s in accepted["skills"]}
    assert statuses == {
        "Programming": "Available",
        "Backend": "Locked",
        "Databases": "Locked",
        "Distributed Systems": "Locked",
    }
    listed = (await authed_client.get(f"{API}/learning-goals")).json()["items"]
    assert listed[0]["status"] == "Active"
    assert listed[0]["available_count"] == 1


async def test_map_is_replaceable_only_while_draft(authed_client: AsyncClient) -> None:
    goal = await _create_goal(authed_client)
    smaller = {
        "skills": [
            {
                "key": "only",
                "title": "Only skill",
                "questions": [_choice("Q")],
                "materials": READING,
            }
        ]
    }

    replaced = await authed_client.put(f"{API}/learning-goals/{goal['id']}/map", json=smaller)
    assert replaced.status_code == 200
    assert [s["title"] for s in replaced.json()["skills"]] == ["Only skill"]

    await authed_client.post(f"{API}/learning-goals/{goal['id']}/accept")
    again = await authed_client.put(f"{API}/learning-goals/{goal['id']}/map", json=smaller)
    assert again.status_code == 409


async def test_cyclic_map_is_rejected(authed_client: AsyncClient) -> None:
    body = _map()
    body["skills"][1]["requires"] = ["distributed"]
    resp = await authed_client.post(f"{API}/learning-goals", json=body)
    assert resp.status_code == 422


async def test_passing_unlocks_dependents(authed_client: AsyncClient) -> None:
    goal = await _accepted(authed_client)
    skills = _skills(goal)

    attempt = await _attempt(authed_client, skills["Programming"]["id"])
    assert attempt["status"] == "Passed"
    assert attempt["points"] == attempt["max_points"] == 1

    statuses = {
        s["title"]: s["status"]
        for s in (await authed_client.get(f"{API}/learning-goals/{goal['id']}")).json()["skills"]
    }
    assert statuses["Backend"] == statuses["Databases"] == "Available"
    assert statuses["Distributed Systems"] == "Locked"


async def test_locked_skill_test_cannot_be_taken(authed_client: AsyncClient) -> None:
    goal = await _accepted(authed_client)
    backend = _skills(goal)["Backend"]["id"]
    resp = await authed_client.post(
        f"{API}/learning-skills/{backend}/attempts",
        json={"grader": "Self", "answers": await _answers(authed_client, backend)},
    )
    assert resp.status_code == 409


async def test_every_question_must_be_answered(authed_client: AsyncClient) -> None:
    goal = await _accepted(authed_client)
    programming = _skills(goal)["Programming"]["id"]
    test = (await authed_client.get(f"{API}/learning-skills/{programming}/test")).json()
    resp = await authed_client.post(
        f"{API}/learning-skills/{programming}/attempts",
        json={
            "grader": "Self",
            "answers": [{"question_id": test["questions"][0]["id"], "chosen_option_index": 9}],
        },
    )
    assert resp.status_code == 422


async def _unlock_backend(client: AsyncClient) -> tuple[dict[str, Any], str]:
    goal = await _accepted(client)
    skills = _skills(goal)
    await _attempt(client, skills["Programming"]["id"])
    return goal, skills["Backend"]["id"]


async def test_hopeless_attempt_fails_without_queueing(authed_client: AsyncClient) -> None:
    _goal, backend = await _unlock_backend(authed_client)

    attempt = await _attempt(authed_client, backend, chosen=0)

    assert attempt["status"] == "Failed"
    assert attempt["resolved_at"] is not None
    queue = (await authed_client.get(f"{API}/learning-evaluations")).json()["items"]
    assert queue == []


async def test_chatgpt_scores_and_the_user_confirms(authed_client: AsyncClient) -> None:
    goal, backend = await _unlock_backend(authed_client)
    attempt = await _attempt(authed_client, backend, grader="ChatGPT")
    assert attempt["status"] == "Awaiting evaluation"
    skill = _skills((await authed_client.get(f"{API}/learning-goals/{goal['id']}")).json())
    assert skill["Backend"]["status"] == "Awaiting evaluation"

    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ["learn:evaluate"])
    queue = (
        await chatgpt.get(
            f"{API}/learning-evaluations", params={"grader": "ChatGPT"}, headers=headers
        )
    ).json()["items"]
    assert len(queue) == 1 and queue[0]["state"] == "pending"
    answer_id = queue[0]["answer"]["id"]

    wrong_count = await chatgpt.post(
        f"{API}/learning-answers/{answer_id}/chatgpt-evaluation",
        json={"rubric_ticks": [True], "feedback": "Short"},
        headers=headers,
    )
    assert wrong_count.status_code == 422

    scored = await chatgpt.post(
        f"{API}/learning-answers/{answer_id}/chatgpt-evaluation",
        json={"rubric_ticks": [True, True, True, False], "feedback": "Missing point four."},
        headers=headers,
    )
    assert scored.status_code == 200, scored.text
    # 2 auto + 3 open = 5 of 6: the score counts at once.
    assert scored.json()["status"] == "Passed"
    assert scored.json()["points"] == 5

    again = await chatgpt.post(
        f"{API}/learning-answers/{answer_id}/chatgpt-evaluation",
        json={"rubric_ticks": [True, True, True, True], "feedback": "x"},
        headers=headers,
    )
    assert again.status_code == 409

    waiting = (await authed_client.get(f"{API}/learning-evaluations")).json()["items"]
    assert [i["state"] for i in waiting] == ["scored_by_chatgpt"]
    confirmed = await authed_client.post(f"{API}/learning-answers/{answer_id}/confirm")
    assert confirmed.status_code == 200
    assert (await authed_client.get(f"{API}/learning-evaluations")).json()["items"] == []

    statuses = {
        s["title"]: s["status"]
        for s in (await authed_client.get(f"{API}/learning-goals/{goal['id']}")).json()["skills"]
    }
    assert statuses["Backend"] == "Completed"
    # Databases is still untested, so Distributed Systems stays locked.
    assert statuses["Distributed Systems"] == "Locked"


async def test_override_needs_changed_ticks_and_a_reason(authed_client: AsyncClient) -> None:
    _goal, backend = await _unlock_backend(authed_client)
    await _attempt(authed_client, backend, grader="ChatGPT")
    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ["learn:evaluate"])
    answer_id = (await chatgpt.get(f"{API}/learning-evaluations", headers=headers)).json()["items"][
        0
    ]["answer"]["id"]
    await chatgpt.post(
        f"{API}/learning-answers/{answer_id}/chatgpt-evaluation",
        json={"rubric_ticks": [True, True, True, False], "feedback": "Good"},
        headers=headers,
    )

    same = await authed_client.post(
        f"{API}/learning-answers/{answer_id}/override",
        json={"rubric_ticks": [True, True, True, False], "reason": "Same"},
    )
    assert same.status_code == 422
    no_reason = await authed_client.post(
        f"{API}/learning-answers/{answer_id}/override",
        json={"rubric_ticks": [True, False, False, False], "reason": ""},
    )
    assert no_reason.status_code == 422

    overridden = await authed_client.post(
        f"{API}/learning-answers/{answer_id}/override",
        json={"rubric_ticks": [True, False, False, False], "reason": "Points 2 and 3 are vague"},
    )
    assert overridden.status_code == 200
    body = overridden.json()
    # 2 auto + 1 open = 3 of 6: the override turns the pass into a fail.
    assert body["status"] == "Failed"
    answer = next(a for a in body["answers"] if a["kind"] == "Open")
    assert answer["chatgpt_ticks"] == [True, True, True, False]
    assert answer["rubric_ticks"] == [True, False, False, False]
    assert answer["override_reason"] == "Points 2 and 3 are vague"
    assert answer["evaluated_by"] == "Self"


async def test_chatgpt_answer_needs_switching_before_self_review(
    authed_client: AsyncClient,
) -> None:
    _goal, backend = await _unlock_backend(authed_client)
    attempt = await _attempt(authed_client, backend, grader="ChatGPT")
    answer_id = (await authed_client.get(f"{API}/learning-evaluations")).json()["items"][0][
        "answer"
    ]["id"]
    ticks = {"rubric_ticks": [True, True, True, True]}

    early = await authed_client.post(
        f"{API}/learning-answers/{answer_id}/self-evaluation", json=ticks
    )
    assert early.status_code == 409
    assert "self-review" in early.json()["detail"]

    switched = await authed_client.post(f"{API}/learning-attempts/{attempt['id']}/self-review")
    assert switched.status_code == 200, switched.text
    assert switched.json()["grader"] == "Self"
    again = await authed_client.post(f"{API}/learning-attempts/{attempt['id']}/self-review")
    assert again.status_code == 409

    # Gone from ChatGPT's queue, and ChatGPT can no longer score it.
    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ["learn:evaluate"])
    queue = await chatgpt.get(
        f"{API}/learning-evaluations", params={"grader": "ChatGPT"}, headers=headers
    )
    assert queue.json()["items"] == []
    refused = await chatgpt.post(
        f"{API}/learning-answers/{answer_id}/chatgpt-evaluation",
        json={**ticks, "feedback": "Too late"},
        headers=headers,
    )
    assert refused.status_code == 409

    graded = await authed_client.post(
        f"{API}/learning-answers/{answer_id}/self-evaluation", json=ticks
    )
    assert graded.status_code == 200
    assert graded.json()["status"] == "Passed"
    assert (await authed_client.get(f"{API}/learning-evaluations")).json()["items"] == []


async def test_switching_to_self_review_is_cookie_only(authed_client: AsyncClient) -> None:
    _goal, backend = await _unlock_backend(authed_client)
    attempt = await _attempt(authed_client, backend, grader="ChatGPT")
    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ALL_LEARN)
    resp = await chatgpt.post(
        f"{API}/learning-attempts/{attempt['id']}/self-review", headers=headers
    )
    assert resp.status_code == 401


async def test_attempt_history_keeps_old_questions(authed_client: AsyncClient) -> None:
    goal = await _accepted(authed_client)
    programming = _skills(goal)["Programming"]["id"]
    await _attempt(authed_client, programming, chosen=0)
    replaced = await authed_client.put(
        f"{API}/learning-skills/{programming}/questions",
        json={"questions": [_choice("A new question", correct=2)]},
    )
    assert replaced.status_code == 200
    await _attempt(authed_client, programming, chosen=2)

    attempts = (await authed_client.get(f"{API}/learning-skills/{programming}/attempts")).json()[
        "items"
    ]
    assert [a["status"] for a in attempts] == ["Passed", "Failed"]
    assert attempts[1]["answers"][0]["prompt"] == "Only"
    assert attempts[0]["answers"][0]["prompt"] == "A new question"
    skill = _skills((await authed_client.get(f"{API}/learning-goals/{goal['id']}")).json())[
        "Programming"
    ]
    assert skill["attempt_count"] == 2
    assert skill["best_points"] == 1
    assert skill["first_passed_at"] is not None


async def test_token_cannot_act_as_the_learner(authed_client: AsyncClient) -> None:
    goal = await _create_goal(authed_client)
    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ALL_LEARN)

    accept = await chatgpt.post(f"{API}/learning-goals/{goal['id']}/accept", headers=headers)
    assert accept.status_code == 401
    deleted = await chatgpt.delete(f"{API}/learning-goals/{goal['id']}", headers=headers)
    assert deleted.status_code == 401

    await authed_client.post(f"{API}/learning-goals/{goal['id']}/accept")
    programming = _skills(goal)["Programming"]["id"]
    attempt = await chatgpt.post(
        f"{API}/learning-skills/{programming}/attempts",
        json={"grader": "Self", "answers": await _answers(authed_client, programming)},
        headers=headers,
    )
    assert attempt.status_code == 401


async def test_chatgpt_score_route_refuses_the_session_cookie(
    authed_client: AsyncClient,
) -> None:
    _goal, backend = await _unlock_backend(authed_client)
    await _attempt(authed_client, backend, grader="ChatGPT")
    answer_id = (await authed_client.get(f"{API}/learning-evaluations")).json()["items"][0][
        "answer"
    ]["id"]
    resp = await authed_client.post(
        f"{API}/learning-answers/{answer_id}/chatgpt-evaluation",
        json={"rubric_ticks": [True, True, True, True], "feedback": "Pretending"},
    )
    assert resp.status_code == 403


async def test_scopes_are_enforced(authed_client: AsyncClient) -> None:
    chatgpt = _fresh(authed_client)
    read_only = await _token(authed_client, ["learn:read"])
    resp = await chatgpt.post(f"{API}/learning-goals", json=_map(), headers=read_only)
    assert resp.status_code == 403
    tickets = await _token(authed_client, ["tickets:read"])
    assert (await chatgpt.get(f"{API}/learning-goals", headers=tickets)).status_code == 403


async def test_other_users_goals_are_invisible(authed_client: AsyncClient) -> None:
    goal = await _create_goal(authed_client)
    other = _fresh(authed_client)
    resp = await other.post(f"{API}/users", json={"username": "other", "password": "password-123"})
    assert resp.status_code == 201, resp.text

    assert (await other.get(f"{API}/learning-goals")).json()["items"] == []
    assert (await other.get(f"{API}/learning-goals/{goal['id']}")).status_code == 404
    skill_id = goal["skills"][0]["id"]
    assert (await other.get(f"{API}/learning-skills/{skill_id}/test")).status_code == 404


async def test_low_first_score_keeps_the_other_answers_queued(authed_client: AsyncClient) -> None:
    """Regression: scoring one open answer low used to fail the attempt at once
    and drop the attempt's other open answers from the queue, unscored."""
    open_q = {"kind": "Open", "prompt": "Explain.", "rubric": ["One", "Two", "Three", "Four"]}
    body = {
        "title": "Two open questions",
        "skills": [
            {"key": "only", "title": "Only", "questions": [open_q, open_q], "materials": READING}
        ],
    }
    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ALL_LEARN)
    goal = (await chatgpt.post(f"{API}/learning-goals", json=body, headers=headers)).json()
    await authed_client.post(f"{API}/learning-goals/{goal['id']}/accept")
    attempt = await _attempt(authed_client, goal["skills"][0]["id"], grader="ChatGPT")
    assert attempt["status"] == "Awaiting evaluation"

    first, second = [
        i["answer"]["id"]
        for i in (await chatgpt.get(f"{API}/learning-evaluations", headers=headers)).json()["items"]
    ]
    low = await chatgpt.post(
        f"{API}/learning-answers/{first}/chatgpt-evaluation",
        json={"rubric_ticks": [False, False, False, False], "feedback": "Off topic."},
        headers=headers,
    )
    # 0 of 8 with 4 still open can't reach 70%, but the attempt keeps waiting.
    assert low.json()["status"] == "Awaiting evaluation"
    pending = (
        await chatgpt.get(
            f"{API}/learning-evaluations", params={"state": "pending"}, headers=headers
        )
    ).json()["items"]
    assert [i["answer"]["id"] for i in pending] == [second]

    last = await chatgpt.post(
        f"{API}/learning-answers/{second}/chatgpt-evaluation",
        json={"rubric_ticks": [True, True, True, True], "feedback": "Complete."},
        headers=headers,
    )
    assert last.status_code == 200, last.text
    assert last.json()["status"] == "Failed"
    assert last.json()["points"] == 4


async def test_owner_deletes_a_skill_and_its_dependents_lose_the_prerequisite(
    authed_client: AsyncClient,
) -> None:
    goal = await _create_goal(authed_client)
    skills = _skills(goal)
    chatgpt = _fresh(authed_client)
    headers = await _token(authed_client, ALL_LEARN)
    path = f"{API}/learning-skills/{skills['Backend']['id']}"

    assert (await chatgpt.delete(path, headers=headers)).status_code == 401
    resp = await authed_client.delete(path)

    assert resp.status_code == 200, resp.text
    after = {s["title"]: s for s in resp.json()["skills"]}
    assert set(after) == {"Programming", "Databases", "Distributed Systems"}
    assert sorted(s["position"] for s in after.values()) == [0, 1, 2]
    assert after["Distributed Systems"]["prerequisite_ids"] == [skills["Databases"]["id"]]
    # Its materials stay in the library.
    assert (await authed_client.get(f"{API}/materials")).json()["total"] == 4
    assert (await authed_client.get(f"{path}/test")).status_code == 404


async def test_the_last_skill_cannot_be_deleted(authed_client: AsyncClient) -> None:
    goal = await _create_goal(authed_client)
    ids = [s["id"] for s in goal["skills"]]
    for skill_id in ids[:-1]:
        assert (await authed_client.delete(f"{API}/learning-skills/{skill_id}")).status_code == 200

    last = await authed_client.delete(f"{API}/learning-skills/{ids[-1]}")

    assert last.status_code == 409
    assert "delete the goal" in last.json()["detail"]
