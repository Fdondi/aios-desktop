"""Workspaces: each holds its own projects (and so their conversations); the menu switches
between them. A workspace's projects, conversations and search results never show in another one,
and a conversation's answer only ever reads that conversation."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.conftest import FakeAnswers

from aios_backend.config import Settings
from db import migrate
from db.session import Database


def new_workspace(client: TestClient, name: str, first: str = "First project") -> dict:
    resp = client.post("/workspaces", json={"name": name, "first_project_name": first})
    assert resp.status_code == 201, resp.text
    return resp.json()


def project_names(client: TestClient, workspace_id: str) -> list[str]:
    resp = client.get("/projects", params={"workspace_id": workspace_id})
    assert resp.status_code == 200
    return [p["name"] for p in resp.json()]


def ask(client: TestClient, project_id: str, question: str) -> dict:
    conv = client.post(f"/projects/{project_id}/conversations", json={}).json()
    client.post(f"/conversations/{conv['id']}/messages", json={"text": question})
    return conv


# ------------------------------------------------------------------ create, list, rename
def test_a_new_workspace_comes_with_its_first_project(client: TestClient) -> None:
    out = new_workspace(client, "  Clients ", "Acme onboarding")
    ws, project = out["workspace"], out["project"]
    assert ws["name"] == "Clients"
    assert project["name"] == "Acme onboarding" and project["workspace_id"] == ws["id"]
    assert project["classification"] == "restricted"  # M-04: Restricted unless chosen
    assert [w["name"] for w in client.get("/workspaces").json()] == ["Clients"]
    assert project_names(client, ws["id"]) == ["Acme onboarding"]
    types = [e["event_type"] for e in client.get("/evidence").json()]
    assert types == ["project_created"]  # the project is recorded as before


def test_both_names_are_required(client: TestClient) -> None:
    for body in (
        {"name": " ", "first_project_name": "P"},
        {"name": "W", "first_project_name": "  "},
        {"name": "W"},
    ):
        assert client.post("/workspaces", json=body).status_code == 422
    assert client.get("/workspaces").json() == []


def test_workspace_names_are_unique(client: TestClient) -> None:
    new_workspace(client, "Clients")
    resp = client.post("/workspaces", json={"name": "clients", "first_project_name": "P"})
    assert resp.status_code == 409 and resp.json() == {"error": "workspace_name_taken"}


def test_rename_a_workspace(client: TestClient) -> None:
    ws = new_workspace(client, "Clients")["workspace"]
    other = new_workspace(client, "Internal")["workspace"]
    renamed = client.patch(f"/workspaces/{ws['id']}", json={"name": " Customers "})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Customers"
    # Its own name in other letters is fine; another workspace's name is not.
    assert client.patch(f"/workspaces/{ws['id']}", json={"name": "CUSTOMERS"}).status_code == 200
    taken = client.patch(f"/workspaces/{ws['id']}", json={"name": other["name"]})
    assert taken.status_code == 409 and taken.json() == {"error": "workspace_name_taken"}
    assert client.patch(f"/workspaces/{ws['id']}", json={"name": "  "}).status_code == 422
    missing = client.patch("/workspaces/nope", json={"name": "X"})
    assert missing.status_code == 404 and missing.json() == {"error": "workspace_not_found"}


def test_workspaces_are_listed_oldest_first(client: TestClient) -> None:
    for name in ("B", "A", "C"):
        new_workspace(client, name)
    assert [w["name"] for w in client.get("/workspaces").json()] == ["B", "A", "C"]


# ------------------------------------------------------------------ projects belong to one
def test_each_workspace_sees_only_its_own_projects(client: TestClient) -> None:
    a = new_workspace(client, "A", "A first")["workspace"]
    b = new_workspace(client, "B", "B first")["workspace"]
    made = client.post(
        "/projects",
        json={"name": "A second", "classification": "internal", "workspace_id": a["id"]},
    )
    assert made.status_code == 201 and made.json()["workspace_id"] == a["id"]
    assert sorted(project_names(client, a["id"])) == ["A first", "A second"]
    assert project_names(client, b["id"]) == ["B first"]
    unknown = client.get("/projects", params={"workspace_id": "nope"})
    assert unknown.status_code == 404 and unknown.json() == {"error": "workspace_not_found"}
    bad = client.post("/projects", json={"name": "X", "workspace_id": "nope"})
    assert bad.status_code == 404 and bad.json() == {"error": "workspace_not_found"}


def test_a_project_without_a_workspace_goes_to_the_first_one(client: TestClient) -> None:
    """Older callers (and first run) name no workspace: the first one, made if there is none."""
    p = client.post("/projects", json={"name": "Loose"}).json()
    workspaces = client.get("/workspaces").json()
    assert [w["name"] for w in workspaces] == ["My Workspace"]
    assert p["workspace_id"] == workspaces[0]["id"]
    later = new_workspace(client, "Later")["workspace"]
    q = client.post("/projects", json={"name": "Also loose"}).json()
    assert q["workspace_id"] == workspaces[0]["id"] != later["id"]


def test_a_reviewed_copy_stays_in_its_workspace(chat: TestClient) -> None:
    ws = new_workspace(chat, "Legal", "Contracts")
    project = ws["project"]
    ask(chat, project["id"], "question")
    out = chat.post(f"/projects/{project['id']}/reclassify", json={"to": "internal"}).json()
    assert out["reviewed_copy"] is True
    assert out["project"]["workspace_id"] == ws["workspace"]["id"]


def test_import_goes_into_the_chosen_workspace(chat: TestClient, tmp_path: Path) -> None:
    a = new_workspace(chat, "A", "Supplier FAQ")
    b = new_workspace(chat, "B", "Other")["workspace"]
    ask(chat, a["project"]["id"], "Payment terms?")
    target = tmp_path / "supplier.aiosproj"
    exported = chat.post(
        f"/projects/{a['project']['id']}/export", json={"path": str(target), "confirmed": True}
    )
    assert exported.status_code == 200

    into_b = chat.post("/projects/import", json={"path": str(target), "workspace_id": b["id"]})
    imported = into_b.json()
    # The name is only taken in A, so in B it is kept as it is.
    assert imported["project_name"] == "Supplier FAQ"
    assert chat.get(f"/projects/{imported['project_id']}").json()["workspace_id"] == b["id"]

    into_a = chat.post(
        "/projects/import", json={"path": str(target), "workspace_id": a["workspace"]["id"]}
    ).json()
    assert into_a["project_name"] == "Supplier FAQ (imported)"
    wrong = chat.post("/projects/import", json={"path": str(target), "workspace_id": "nope"})
    assert wrong.status_code == 404 and wrong.json() == {"error": "workspace_not_found"}


# ------------------------------------------------------------------ conversations and search
def test_search_stays_inside_the_workspace(chat: TestClient) -> None:
    a = new_workspace(chat, "A", "PA")
    b = new_workspace(chat, "B", "PB")
    ask(chat, a["project"]["id"], "the zebra invoice")
    ask(chat, b["project"]["id"], "the zebra contract")

    def found(workspace_id: str) -> list[str]:
        hits = chat.get("/search", params={"q": "zebra", "workspace_id": workspace_id}).json()
        return sorted(h["snippet"] for h in hits if h["role"] == "user")

    assert found(a["workspace"]["id"]) == ["the zebra invoice"]
    assert found(b["workspace"]["id"]) == ["the zebra contract"]
    assert len(chat.get("/search", params={"q": "zebra"}).json()) == 2  # no filter: everything
    missing = chat.get("/search", params={"q": "zebra", "workspace_id": "nope"})
    assert missing.status_code == 404 and missing.json() == {"error": "workspace_not_found"}


def test_an_answer_reads_only_its_own_conversation(chat: TestClient, answers: FakeAnswers) -> None:
    """Conversations never see each other: not in another project, not in another workspace."""
    a = new_workspace(chat, "A", "PA")
    b = new_workspace(chat, "B", "PB")
    ask(chat, a["project"]["id"], "secret alpha from workspace A")
    sibling = chat.post(
        "/projects", json={"name": "PA2", "workspace_id": a["workspace"]["id"]}
    ).json()
    ask(chat, sibling["id"], "secret beta from another project")
    ask(chat, b["project"]["id"], "what do you know?")

    sent = " ".join(m["content"] for m in answers.calls[-1]["messages"])
    assert "what do you know?" in sent
    assert "alpha" not in sent and "beta" not in sent


# ------------------------------------------------------------------ first run and upgrades
def test_first_run_puts_the_default_project_in_a_workspace(client: TestClient) -> None:
    client.post("/setup/store")
    done = client.post("/setup/complete").json()
    workspaces = client.get("/workspaces").json()
    assert [w["name"] for w in workspaces] == ["My Workspace"]
    project = client.get(f"/projects/{done['default_project_id']}").json()
    assert project["name"] == "My Project"
    assert project["workspace_id"] == workspaces[0]["id"]


def test_upgrade_moves_existing_projects_into_my_workspace(settings: Settings) -> None:
    db = Database(settings)
    migrate.upgrade(db, "0018")
    now = "2026-11-01 10:00:00.000000"
    with db.engine.begin() as conn:
        for pid in ("p1", "p2"):
            conn.execute(
                text(
                    "INSERT INTO projects (id, name, classification, classification_source,"
                    " company_ai_enabled, archived, created_at, updated_at)"
                    " VALUES (:id, :id, 'public', 'project', 0, 0, :t, :t)"
                ),
                {"id": pid, "t": now},
            )
        conn.execute(
            text(
                "INSERT INTO conversations (id, project_id, title, classification_effective,"
                " classification_source, provider_mode, current_provider, archived, created_at,"
                " updated_at) VALUES ('c1', 'p1', 'T', 'public', 'project', 'local', 'local', 0,"
                " :t, :t)"
            ),
            {"t": now},
        )
        conn.execute(
            text(
                "INSERT INTO messages (id, conversation_id, position, role, content,"
                " classification_effective, classification_source, status, provider,"
                " prompt_tokens, completion_tokens, created_at) VALUES ('m1', 'c1', 0, 'user',"
                " 'kept through the upgrade', 'public', 'project', 'complete', 'local', 0, 0, :t)"
            ),
            {"t": now},
        )

    def counts() -> list[int | None]:
        with db.engine.begin() as conn:
            return [
                conn.execute(text("SELECT count(*) FROM projects")).scalar(),
                conn.execute(text("SELECT count(*) FROM conversations")).scalar(),
                conn.execute(text("SELECT count(*) FROM messages")).scalar(),
            ]

    # Adding the column rebuilds the projects table: its conversations and messages must stay
    # (dropping the old table must never run ON DELETE CASCADE).
    migrate.upgrade(db)
    assert counts() == [2, 1, 1]
    with db.engine.begin() as conn:
        workspaces = conn.execute(text("SELECT id, name FROM workspaces")).all()
        owners = conn.execute(text("SELECT DISTINCT workspace_id FROM projects")).scalars().all()
        foreign_keys = conn.execute(text("PRAGMA foreign_keys")).scalar()
    assert [w.name for w in workspaces] == ["My Workspace"]
    assert owners == [workspaces[0].id]
    assert foreign_keys == 1  # back on after migrating
    migrate.downgrade(db, "0018")  # and back, for a rollback to the previous installer
    assert counts() == [2, 1, 1]


def test_upgrade_of_an_empty_store_makes_no_workspace(settings: Settings) -> None:
    db = Database(settings)
    migrate.upgrade(db)
    with db.engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM workspaces")).scalar() == 0
