"""Well-known apps with an MCP server of their own that is reached by one button.

Each address belongs to the maker of the app. It was asked on 2026-12-26 how one
signs in there: "browser" servers take a new program by themselves, so that the
person only presses "Allow" on the page of the app; "none" need no account.
What an app may read or change is decided on that page and by its switches here.

Google's two ("google") do not take new programs by themselves: the person makes
a client in Google Cloud once and types its ID and secret (docs/google.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class DirectoryApp:
    id: str
    name: str
    about: str
    url: str
    sign_in: Literal["browser", "none", "google"] = "browser"
    scopes: tuple[str, ...] = ()  # () asks for what the server itself names


_GOOGLE = "https://www.googleapis.com/auth/"

DIRECTORY: tuple[DirectoryApp, ...] = (
    DirectoryApp(
        "google-gmail",
        "Gmail (Google's connection)",
        "Reads your mail and writes drafts; you send them yourself.",
        # The toolset of Google that has no way to send.
        "https://gmailmcp.googleapis.com/mcp/v1self",
        "google",
        (_GOOGLE + "gmail.readonly", _GOOGLE + "gmail.compose"),
    ),
    DirectoryApp(
        "google-calendar",
        "Google Calendar (Google's connection)",
        "Shows your appointments and adds or changes them.",
        # The toolset of Google that cannot delete.
        "https://calendarmcp.googleapis.com/mcp/v1self",
        "google",
        (
            _GOOGLE + "calendar.calendarlist.readonly",
            _GOOGLE + "calendar.events.freebusy",
            _GOOGLE + "calendar.events.readonly",
            _GOOGLE + "calendar.events",
        ),
    ),
    DirectoryApp(
        "notion",
        "Notion",
        "Finds, reads and writes your pages and databases.",
        "https://mcp.notion.com/mcp",
    ),
    DirectoryApp(
        "todoist",
        "Todoist",
        "Shows, adds and completes your tasks.",
        "https://ai.todoist.net/mcp",
    ),
    DirectoryApp(
        "canva",
        "Canva",
        "Finds your designs and makes new ones.",
        "https://mcp.canva.com/mcp",
    ),
    DirectoryApp(
        "dropbox",
        "Dropbox",
        "Finds and reads your files in the cloud.",
        "https://mcp.dropbox.com/mcp",
    ),
    DirectoryApp(
        "miro",
        "Miro",
        "Reads and fills your boards.",
        "https://mcp.miro.com/",
        scopes=("boards:read", "boards:write"),
    ),
    DirectoryApp(
        "monday",
        "monday.com",
        "Works with the boards and tasks of your team.",
        "https://mcp.monday.com/mcp",
    ),
    DirectoryApp(
        "linear",
        "Linear",
        "Finds, creates and changes the issues of your projects.",
        "https://mcp.linear.app/mcp",
    ),
    DirectoryApp(
        "zapier",
        "Zapier",
        "Reaches thousands of other apps that you have set up in Zapier.",
        "https://mcp.zapier.com/api/mcp/mcp",
    ),
    DirectoryApp(
        "sentry",
        "Sentry",
        "Shows the errors of your programs and what causes them.",
        "https://mcp.sentry.dev/mcp",
    ),
    DirectoryApp(
        "hugging-face",
        "Hugging Face",
        "Searches models, datasets and papers.",
        "https://huggingface.co/mcp",
        "none",
    ),
    DirectoryApp(
        "microsoft-learn",
        "Microsoft Learn",
        "Searches the official documentation of Microsoft.",
        "https://learn.microsoft.com/api/mcp",
        "none",
    ),
    DirectoryApp(
        "context7",
        "Context7",
        "Fresh documentation of programming libraries.",
        "https://mcp.context7.com/mcp",
        "none",
    ),
    DirectoryApp(
        "deepwiki",
        "DeepWiki",
        "Answers questions about public GitHub projects.",
        "https://mcp.deepwiki.com/mcp",
        "none",
    ),
)


def connection_id(app: DirectoryApp) -> str:
    return f"directory-{app.id}"
