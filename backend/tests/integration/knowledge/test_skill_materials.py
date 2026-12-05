"""Learning maps with reading lists and test questions that cite them (ADR 0012)."""

from __future__ import annotations

import uuid
from typing import Any

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
SCOPES = ["learn:read", "learn:write", "knowledge:read"]
BODY = "## Row versions\nAn UPDATE writes a new version.\n\n## The xmin horizon\nVACUUM waits."


def _fresh(client: AsyncClient) -> AsyncClient:
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def _chatgpt(client: AsyncClient) -> tuple[AsyncClient, dict[str, str]]:
    resp = await client.post(f"{API}/api-tokens", json={"name": "ChatGPT", "scopes": SCOPES})
    assert resp.status_code == 201, resp.text
    return _fresh(client), {"Authorization": f"Bearer {resp.json()['token']}"}


def _map(materials: list[dict[str, Any]], citation: dict[str, Any] | None) -> dict[str, Any]:
    question: dict[str, Any] = {
        "kind": "Choice",
        "prompt": "Who removes dead tuples?",
        "options": ["VACUUM", "ANALYZE"],
        "correct_option_index": 0,
    }
    if citation is not None:
        question["citation"] = citation
    return {
        "title": "Postgres internals",
        "skills": [
            {"key": "mvcc", "title": "MVCC", "questions": [question], "materials": materials}
        ],
    }


async def _goal(client: AsyncClient, payload: dict[str, Any]) -> dict[str, Any]:
    chatgpt, headers = await _chatgpt(client)
    resp = await chatgpt.post(f"{API}/learning-goals", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


async def test_a_map_gives_each_skill_a_reading_list_and_cites_it(
    authed_client: AsyncClient,
) -> None:
    existing = (
        await authed_client.post(f"{API}/materials", json={"title": "Concurrency docs"})
    ).json()
    goal = await _goal(
        authed_client,
        _map(
            [
                {"material_id": existing["id"]},
                {"title": "MVCC and vacuum", "body": BODY, "tags": ["postgres"]},
            ],
            {"material": 1, "section": "The xmin horizon"},
        ),
    )
    skill_id = goal["skills"][0]["id"]

    reading = (
        await authed_client.get(f"{API}/materials", params={"learning_skill_id": skill_id})
    ).json()
    assert [m["title"] for m in reading["items"]] == ["Concurrency docs", "MVCC and vacuum"]
    assert [m["origin"] for m in reading["items"]] == ["Owner", "ChatGPT"]

    test = (await authed_client.get(f"{API}/learning-skills/{skill_id}/test")).json()
    citation = test["questions"][0]["citation"]
    assert citation["material_title"] == "MVCC and vacuum"
    assert citation["section"] == "the-xmin-horizon"
    assert citation["excerpt"] == "VACUUM waits."

    new_id = reading["items"][1]["id"]
    detail = (await authed_client.get(f"{API}/materials/{new_id}")).json()
    assert detail["skills"] == [
        {
            "id": skill_id,
            "title": "MVCC",
            "learning_goal_id": goal["id"],
            "goal_title": "Postgres internals",
        }
    ]
    assert detail["citations"] == [
        {
            "learning_skill_id": skill_id,
            "skill_title": "MVCC",
            "question_number": 1,
            "section": "the-xmin-horizon",
            "section_title": "The xmin horizon",
        }
    ]


async def test_an_attempt_keeps_the_citation_after_the_material_changes(
    authed_client: AsyncClient,
) -> None:
    goal = await _goal(
        authed_client,
        _map(
            [{"title": "MVCC and vacuum", "body": BODY}], {"material": 0, "section": "row-versions"}
        ),
    )
    skill_id = goal["skills"][0]["id"]
    await authed_client.post(f"{API}/learning-goals/{goal['id']}/accept")
    test = (await authed_client.get(f"{API}/learning-skills/{skill_id}/test")).json()
    material_id = test["questions"][0]["citation"]["material_id"]
    attempt = await authed_client.post(
        f"{API}/learning-skills/{skill_id}/attempts",
        json={
            "grader": "Self",
            "answers": [{"question_id": test["questions"][0]["id"], "chosen_option_index": 1}],
        },
    )
    assert attempt.status_code == 201, attempt.text

    await authed_client.patch(f"{API}/materials/{material_id}", json={"body": "Rewritten."})

    attempts = (await authed_client.get(f"{API}/learning-skills/{skill_id}/attempts")).json()
    answer = attempts["items"][0]["answers"][0]
    assert answer["points"] == 0
    assert answer["citation"]["section_title"] == "Row versions"
    assert answer["citation"]["excerpt"] == "An UPDATE writes a new version."


async def test_a_bad_citation_or_unknown_material_saves_nothing(
    authed_client: AsyncClient,
) -> None:
    chatgpt, headers = await _chatgpt(authed_client)

    missing_section = await chatgpt.post(
        f"{API}/learning-goals",
        json=_map([{"title": "MVCC", "body": BODY}], {"material": 0, "section": "Locks"}),
        headers=headers,
    )
    unknown = await chatgpt.post(
        f"{API}/learning-goals",
        json=_map([{"material_id": str(uuid.uuid4())}], None),
        headers=headers,
    )
    no_reading = await chatgpt.post(f"{API}/learning-goals", json=_map([], None), headers=headers)
    past_the_list = await chatgpt.post(
        f"{API}/learning-goals",
        json=_map([{"title": "MVCC"}], {"material": 3}),
        headers=headers,
    )

    assert missing_section.status_code == 422
    assert "row-versions" in missing_section.json()["detail"]
    assert unknown.status_code == 422
    assert past_the_list.status_code == 422
    # Every skill needs something to read before its test.
    assert no_reading.status_code == 422
    assert "materials" in no_reading.text
    assert (await authed_client.get(f"{API}/learning-goals")).json()["items"] == []
    assert (await authed_client.get(f"{API}/materials")).json()["total"] == 0


async def test_a_new_test_cites_the_skills_current_reading_list(
    authed_client: AsyncClient,
) -> None:
    goal = await _goal(authed_client, _map([{"title": "Intro"}], None))
    skill_id = goal["skills"][0]["id"]
    material = (
        await authed_client.post(f"{API}/materials", json={"title": "MVCC", "body": BODY})
    ).json()
    assert (
        await authed_client.put(f"{API}/learning-skills/{skill_id}/materials/{material['id']}")
    ).status_code == 204
    chatgpt, headers = await _chatgpt(authed_client)
    question = {
        "kind": "Open",
        "prompt": "Explain the horizon.",
        "rubric": ["Long transactions"],
        # The linked material comes after the map's own, at index 1.
        "citation": {"material": 1, "section": "the-xmin-horizon"},
    }

    replaced = await chatgpt.put(
        f"{API}/learning-skills/{skill_id}/questions",
        json={"questions": [question]},
        headers=headers,
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["questions"][0]["citation"]["material_id"] == material["id"]

    question["citation"] = {"material": 2}
    beyond = await chatgpt.put(
        f"{API}/learning-skills/{skill_id}/questions",
        json={"questions": [question]},
        headers=headers,
    )
    assert beyond.status_code == 422


async def test_revising_a_draft_keeps_its_materials_in_the_library(
    authed_client: AsyncClient,
) -> None:
    goal = await _goal(authed_client, _map([{"title": "MVCC", "body": BODY}], None))
    chatgpt, headers = await _chatgpt(authed_client)

    revised = await chatgpt.put(
        f"{API}/learning-goals/{goal['id']}/map",
        json={"skills": _map([{"title": "Indexes"}], None)["skills"]},
        headers=headers,
    )

    assert revised.status_code == 200, revised.text
    library = (await authed_client.get(f"{API}/materials")).json()["items"]
    assert [(m["title"], m["skill_count"]) for m in library] == [("Indexes", 1), ("MVCC", 0)]


async def test_linking_a_skill_takes_the_browser_and_an_owned_skill(
    authed_client: AsyncClient,
) -> None:
    goal = await _goal(authed_client, _map([{"title": "Intro"}], None))
    skill_id = goal["skills"][0]["id"]
    material = (await authed_client.post(f"{API}/materials", json={"title": "MVCC"})).json()
    chatgpt, headers = await _chatgpt(authed_client)
    path = f"{API}/learning-skills/{skill_id}/materials/{material['id']}"

    assert (await chatgpt.put(path, headers=headers)).status_code == 401
    missing = f"{API}/learning-skills/{uuid.uuid4()}/materials/{material['id']}"
    assert (await authed_client.put(missing)).status_code == 404
    assert (await authed_client.put(path)).status_code == 204
    assert (await authed_client.delete(path)).status_code == 204
    reading = await authed_client.get(f"{API}/materials", params={"learning_skill_id": skill_id})
    assert [m["title"] for m in reading.json()["items"]] == ["Intro"]


async def test_a_goal_filter_covers_every_skills_reading(authed_client: AsyncClient) -> None:
    payload = _map([{"title": "MVCC"}], None)
    second = dict(payload["skills"][0], key="vacuum", title="Vacuum")
    second["materials"] = [{"title": "Vacuum notes"}]
    payload["skills"].append(second)
    goal = await _goal(authed_client, payload)
    await authed_client.post(f"{API}/materials", json={"title": "Not in the goal"})

    listed = await authed_client.get(f"{API}/materials", params={"learning_goal_id": goal["id"]})

    assert sorted(m["title"] for m in listed.json()["items"]) == ["MVCC", "Vacuum notes"]


async def test_deleting_a_goal_deletes_the_reading_its_map_wrote_unless_used_elsewhere(
    authed_client: AsyncClient,
) -> None:
    existing = (await authed_client.post(f"{API}/materials", json={"title": "Docs"})).json()
    goal = await _goal(
        authed_client,
        _map(
            [
                {"material_id": existing["id"]},
                {"title": "Written for the goal"},
                {"title": "Also used"},
            ],
            None,
        ),
    )
    skill_id = goal["skills"][0]["id"]
    reading = (
        await authed_client.get(f"{API}/materials", params={"learning_skill_id": skill_id})
    ).json()["items"]
    written, also_used = reading[1]["id"], reading[2]["id"]
    detail = (await authed_client.get(f"{API}/materials/{written}")).json()
    assert detail["created_for"] == {
        "kind": "goal",
        "id": goal["id"],
        "title": "Postgres internals",
    }
    ticket = (await authed_client.post(f"{API}/tickets", json={"title": "Use it"})).json()
    await authed_client.put(f"{API}/tickets/{ticket['id']}/materials/{also_used}")

    assert (await authed_client.delete(f"{API}/learning-goals/{goal['id']}")).status_code == 204

    library = (await authed_client.get(f"{API}/materials")).json()["items"]
    assert sorted(m["title"] for m in library) == ["Also used", "Docs"]


async def test_deleting_a_skill_keeps_the_goals_materials(authed_client: AsyncClient) -> None:
    payload = _map([{"title": "MVCC"}], None)
    payload["skills"].append(
        dict(payload["skills"][0], key="vacuum", title="Vacuum", materials=[{"title": "Vacuum"}])
    )
    goal = await _goal(authed_client, payload)

    await authed_client.delete(f"{API}/learning-skills/{goal['skills'][1]['id']}")

    titles = [m["title"] for m in (await authed_client.get(f"{API}/materials")).json()["items"]]
    assert sorted(titles) == ["MVCC", "Vacuum"]
