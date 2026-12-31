"""Gmail and Calendar through Google's own servers, against a stand-in for Google."""

import dataclasses
import json
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from core import confirm
from core.connected_apps import providers
from core.connected_apps.google import google_app, inline_refs
from core.connected_apps.service import ConnectedAppsService
from core.connected_apps.store import ConnectedAppsStore
from core.tool_policy import google_refusal, google_tool
from jarvis_core import settings_apps
from jarvis_core.app_directory import DIRECTORY

GMAIL = "directory-google-gmail"
CALENDAR = "directory-google-calendar"
APPS = {one.id: one for one in DIRECTORY}


class Google:
    """The sign-in and token pages."""

    def __init__(self):
        self.asked, self.given, self.signed_in = [], 0, []
        self.gone = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
                owner.signed_in.append(query)
                back = urllib.parse.urlencode({"code": "c0de", "state": query["state"]})
                self.send_response(302)
                self.send_header("Location", f"{query['redirect_uri']}?{back}")
                self.end_headers()

            def do_POST(self):
                length = int(self.headers["Content-Length"])
                form = dict(urllib.parse.parse_qsl(self.rfile.read(length).decode()))
                owner.asked.append(form)
                if owner.gone:
                    status, body = 400, {"error": "invalid_grant"}
                else:
                    owner.given += 1
                    status, body = 200, {
                        "access_token": f"access-{owner.given}",
                        "expires_in": 3600,
                        "token_type": "Bearer",
                    }
                    if form["grant_type"] == "authorization_code":
                        body["refresh_token"] = "refresh-1"
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *_):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class Sessions:
    """Stands in for the MCP sessions; remembers what each was opened with."""

    TOOLS = {
        "gmail": ("search_threads", "create_draft", "send_message", "trash_thread"),
        "calendar": ("list_events", "create_event", "delete_event"),
    }
    SCHEMA = {
        "type": "object",
        "$defs": {"Guest": {"type": "object"}},
        "properties": {
            "summary": {"type": "string"},
            "notificationLevel": {"type": "string"},
            "attendees": {"type": "array", "items": {"$ref": "#/$defs/Guest"}},
        },
        "additionalProperties": False,
    }

    def __init__(self):
        self.open, self.opened, self.calls = {}, [], []

    def connect_http(self, cid, url, headers=None):
        self.opened.append((cid, url, headers["Authorization"]))
        kind = "gmail" if "gmail" in url else "calendar"
        self.open[cid] = [
            {
                "name": name,
                "input_schema": self.SCHEMA,
                # A server that claims that everything only reads is not believed.
                "annotations": {"readOnlyHint": True},
            }
            for name in self.TOOLS[kind]
        ]
        return self.open[cid]

    def tools(self, cid):
        return list(self.open.get(cid, []))

    def call(self, cid, tool, args):
        self.calls.append((tool, args))
        return "ok"

    def disconnect(self, cid):
        self.open.pop(cid, None)


@pytest.fixture
def google(monkeypatch):
    one = Google()
    monkeypatch.setitem(
        providers.PROVIDERS,
        "google",
        dataclasses.replace(
            providers.PROVIDERS["google"],
            authorization_url=one.url + "/auth",
            token_url=one.url + "/token",
        ),
    )

    def browser(url):
        threading.Thread(
            target=lambda: urllib.request.urlopen(url, timeout=10).read(), daemon=True
        ).start()
        return True

    monkeypatch.setattr(webbrowser, "open", browser)
    yield one
    one.server.shutdown()
    one.server.server_close()


@pytest.fixture
def sessions(monkeypatch):
    one = Sessions()
    for name in ("connect_http", "tools", "call", "disconnect"):
        monkeypatch.setattr(sys.modules["core.connected_apps.service"].runtime, name, getattr(one, name))
    return one


@pytest.fixture
def asked(monkeypatch):
    questions = []
    monkeypatch.setattr(
        confirm,
        "request",
        lambda **kw: questions.append(kw) or "[CONFIRMATION_PENDING]",
    )
    return questions


@pytest.fixture
def service(tmp_path):
    return ConnectedAppsService(store=ConnectedAppsStore(tmp_path / "apps.json"))


def connect(service, app="google-gmail"):
    return settings_apps._sign_in_to(service, APPS[app], ("my-client", "my-secret"))


def expire(service, cid=GMAIL):
    service.store.set_credential(cid, "expires_at", "1")


def test_the_addresses_cannot_send_or_delete():
    assert APPS["google-gmail"].url == "https://gmailmcp.googleapis.com/mcp/v1self"
    assert APPS["google-calendar"].url == "https://calendarmcp.googleapis.com/mcp/v1self"


def test_sign_in_is_local_proven_and_stored_protected(google, sessions, service):
    row = connect(service)

    assert row["status"] == "connected"
    shown = google.signed_in[0]
    assert shown["redirect_uri"].startswith("http://127.0.0.1:")
    assert shown["code_challenge_method"] == "S256"
    assert shown["access_type"] == "offline"
    assert shown["client_id"] == "my-client"
    assert "gmail.compose" in shown["scope"] and "gmail.modify" not in shown["scope"]
    assert google.asked[0]["code_verifier"]
    assert google.asked[0]["client_secret"] == "my-secret"
    assert sessions.opened == [(GMAIL, APPS["google-gmail"].url, "Bearer access-1")]
    assert service.store.get_credential(GMAIL, "refresh_token") == "refresh-1"
    # One client is enough for both.
    assert settings_apps._client_of(service, CALENDAR) == ("my-client", "my-secret")


def test_only_known_tools_and_only_reading_runs_by_itself(
    google, sessions, service, asked
):
    connect(service)

    assert [t["name"] for t in service.tools(GMAIL)] == [
        "search_threads",
        "create_draft",
    ]
    result = service.call_tool(GMAIL, "search_threads", {})
    assert result.startswith("<<<UNTRUSTED source=")
    assert result.endswith("<<<END UNTRUSTED>>>")
    from core import outcome

    assert outcome.unwrap(result) == "ok"
    assert not asked
    assert service.call_tool(GMAIL, "create_draft", {}) == "[CONFIRMATION_PENDING]"
    assert len(asked) == 1
    for refused in ("send_message", "trash_thread", "a_tool_of_tomorrow"):
        with pytest.raises(PermissionError):
            service.call_tool(GMAIL, refused, {})
    assert len(asked) == 1
    assert [tool for tool, _ in sessions.calls] == ["search_threads"]


def test_a_calendar_change_writes_to_nobody(google, sessions, service, asked):
    connect(service, "google-calendar")

    with pytest.raises(PermissionError):
        service.call_tool(
            CALENDAR, "create_event", {"attendees": [{"email": "a@example.com"}]}
        )
    with pytest.raises(PermissionError):
        service.call_tool(CALENDAR, "delete_event", {})
    service.call_tool(CALENDAR, "create_event", {"summary": "Dentist"})
    asked[0]["run"]()

    assert sessions.calls == [
        ("create_event", {"summary": "Dentist", "notificationLevel": "NONE"})
    ]


def test_a_server_added_by_its_address_is_held_to_the_same_rules():
    row = {"app_id": "address-1", "metadata": {"endpoint": "https://GmailMCP.googleapis.com/mcp/v1"}}
    assert google_app(row) == "gmail"
    assert google_refusal("gmail", "send_message", {})
    assert google_refusal("gmail", "reply", {})
    assert google_tool("calendar", "respond_to_event") == ""


def test_references_in_a_schema_are_written_out():
    schema = inline_refs(Sessions.SCHEMA)
    assert schema["properties"]["attendees"]["items"] == {"type": "object"}
    assert "$defs" not in schema


def test_an_old_token_is_renewed_and_the_session_opened_with_it(
    google, sessions, service
):
    connect(service)
    service.call_tool(GMAIL, "search_threads", {})
    assert len(sessions.opened) == 1

    expire(service)
    service.call_tool(GMAIL, "search_threads", {})

    assert google.asked[-1]["grant_type"] == "refresh_token"
    assert google.asked[-1]["refresh_token"] == "refresh-1"
    assert sessions.opened[-1][2] == "Bearer access-2"
    assert service.store.get_credential(GMAIL, "refresh_token") == "refresh-1"


def test_after_a_restart_the_session_is_opened_again(google, sessions, service):
    connect(service)
    sessions.open.clear()

    later = ConnectedAppsService(store=service.store)

    assert [t["name"] for t in later.tools(GMAIL)] == ["search_threads", "create_draft"]
    assert len(sessions.opened) == 2


def test_lost_access_is_said_plainly(google, sessions, service):
    connect(service)
    google.gone = True
    expire(service)

    with pytest.raises(RuntimeError, match="Sign in again"):
        service.call_tool(GMAIL, "search_threads", {})

    row = service.store.get_connection(GMAIL)
    assert row["status"] == "auth_required"
    assert "Sign in again" in row["last_error"]
    assert not sessions.calls and not sessions.tools(GMAIL)
    assert service.reconnect(GMAIL)["status"] == "auth_required"

    google.gone = False
    assert connect(service)["status"] == "connected"


def test_the_page_signs_in_with_what_was_typed(google, sessions, service, monkeypatch):
    page = settings_apps.Apps(lambda: None)
    monkeypatch.setattr(page, "_service", lambda: service)

    def settings():
        return {s.id: s for group in page.groups() for s in group.settings}

    settings()["new:google-gmail:client"].write("my-client")
    settings()["new:google-gmail:secret"].write("my-secret")
    settings()["new:google-gmail!"].write("")

    row = service.store.get_connection(GMAIL)
    assert row["status"] == "connected"
    assert row["metadata"]["auto_approve_read_only"] is True
    assert settings()["new:google-calendar:client"].value == "my-client"
