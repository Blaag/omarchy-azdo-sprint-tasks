#!/usr/bin/env python3
"""Fetch current-sprint Azure DevOps tasks without persisting credentials."""

from __future__ import annotations

import argparse
import base64
import getpass
import http.client
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable


API_VERSION = "7.1"
DEFAULT_ORGANIZATION = ""
DEFAULT_PROJECT = ""
DEFAULT_TEAM = ""
DEFAULT_ASSIGNED_TO = ""
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_TASKS = 1000
MAX_TITLE_LENGTH = 1000
MAX_STATE_LENGTH = 100
FIELDS = ["System.Id", "System.Title", "System.State", "System.WorkItemType"]


class AzdoError(RuntimeError):
    """An error safe to display in the plugin UI."""


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Keep Basic credentials on the original Azure request only."""

    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


AZURE_OPENER = urllib.request.build_opener(NoRedirectHandler())


def open_azure(request: urllib.request.Request, timeout: int):
    return AZURE_OPENER.open(request, timeout=timeout)


def default_account() -> str:
    return os.environ.get("USER") or getpass.getuser()


def keyring_attributes(account: str) -> list[str]:
    return ["service", "azure-devops", "account", account]


def missing_token_error(account: str) -> AzdoError:
    return AzdoError(
        f"No Azure DevOps PAT found for account {account}. "
        'Run: secret-tool store --label="Azure DevOps PAT" '
        'service azure-devops account "$USER"'
    )


def load_token(account: str) -> str:
    try:
        result = subprocess.run(
            ["secret-tool", "lookup", *keyring_attributes(account)],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as error:
        raise AzdoError("secret-tool is not installed") from error

    token = result.stdout.rstrip("\n")
    if result.returncode != 0:
        detail = result.stderr.strip()
        if not detail:
            raise missing_token_error(account)
        raise AzdoError(f"Could not read Azure DevOps PAT: {detail}")
    if not token:
        raise missing_token_error(account)
    return token


def store_token(account: str) -> None:
    token = getpass.getpass("Azure DevOps PAT: ").strip()
    if not token:
        raise AzdoError("PAT cannot be empty")

    try:
        result = subprocess.run(
            [
                "secret-tool",
                "store",
                "--label=Azure DevOps PAT",
                *keyring_attributes(account),
            ],
            input=token,
            text=True,
            check=False,
        )
    except FileNotFoundError as error:
        raise AzdoError("secret-tool is not installed") from error
    finally:
        token = ""

    if result.returncode != 0:
        raise AzdoError("Could not store the PAT in the keyring")


def clear_token(account: str) -> None:
    try:
        result = subprocess.run(
            ["secret-tool", "clear", *keyring_attributes(account)],
            check=False,
        )
    except FileNotFoundError as error:
        raise AzdoError("secret-tool is not installed") from error
    if result.returncode != 0:
        raise AzdoError("No matching PAT was found in the keyring")


def encode_segment(value: str) -> str:
    return urllib.parse.quote(value, safe="")


def wiql_string(value: str) -> str:
    return value.replace("'", "''")


def validate_context(organization: str, project: str, team: str) -> None:
    missing = [
        name
        for name, value in (
            ("organization", organization),
            ("project", project),
            ("team", team),
        )
        if not value.strip()
    ]
    if missing:
        raise AzdoError(
            "Configure Azure DevOps " + ", ".join(missing) + " in the widget settings."
        )


@dataclass
class AzdoClient:
    organization: str
    project: str
    team: str
    token: str
    opener: Callable[..., Any] = open_azure
    assigned_to: str = ""

    def __post_init__(self) -> None:
        self.organization = self.organization.strip()
        self.project = self.project.strip()
        self.team = self.team.strip()
        self.assigned_to = self.assigned_to.strip()
        validate_context(self.organization, self.project, self.team)
        if not self.token:
            raise AzdoError("Azure DevOps PAT cannot be empty")

    @property
    def organization_url(self) -> str:
        return f"https://dev.azure.com/{encode_segment(self.organization)}"

    @property
    def team_url(self) -> str:
        return "/".join(
            [
                self.organization_url,
                encode_segment(self.project),
                encode_segment(self.team),
            ]
        )

    def request_json(
        self, method: str, url: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        credentials = base64.b64encode(f":{self.token}".encode()).decode("ascii")
        request = urllib.request.Request(
            url,
            data=payload,
            method=method,
            headers={
                "Accept": "application/json",
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/json",
            },
        )
        try:
            with self.opener(request, timeout=15) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise AzdoError("Azure DevOps returned an unexpectedly large response")
                decoded = json.loads(raw)
                if not isinstance(decoded, dict):
                    raise AzdoError("Azure DevOps returned an invalid response")
                return decoded
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            if status in (401, 403):
                raise AzdoError(
                    "Azure DevOps rejected the PAT. Check that it is valid and has Work Items (Read) access."
                ) from error
            if status == 404:
                raise AzdoError(
                    "Azure DevOps could not find the configured organization, project, or team."
                ) from error
            if status == 429:
                raise AzdoError("Azure DevOps rate-limited the request; try again later") from error
            raise AzdoError(f"Azure DevOps request failed with HTTP {status}") from error
        except urllib.error.URLError as error:
            reason = str(error.reason) if error.reason else "network error"
            raise AzdoError(f"Could not reach Azure DevOps: {reason}") from error
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
            raise AzdoError("Azure DevOps returned an invalid response") from error
        except http.client.HTTPException as error:
            raise AzdoError("Could not complete the Azure DevOps request") from error
        except TimeoutError as error:
            raise AzdoError("Azure DevOps request timed out") from error
        except OSError as error:
            raise AzdoError("Could not complete the Azure DevOps request") from error

    def current_iteration(self) -> dict[str, Any]:
        url = (
            f"{self.team_url}/_apis/work/teamsettings/iterations"
            f"?%24timeframe=current&api-version={API_VERSION}"
        )
        response = self.request_json("GET", url)
        iterations = response.get("value", response.get("values", []))
        if not isinstance(iterations, list):
            raise AzdoError("Azure DevOps returned invalid sprint data")
        if not iterations:
            raise AzdoError(f"No current sprint is configured for {self.team}")
        iteration = iterations[0]
        if not isinstance(iteration, dict) or not iteration.get("path"):
            raise AzdoError("The current sprint response did not include an iteration path")
        return iteration

    def task_ids(self, iteration_path: str) -> list[int]:
        assigned_filter = ""
        if self.assigned_to.strip():
            assigned_filter = (
                f"AND [System.AssignedTo] = '{wiql_string(self.assigned_to.strip())}' "
            )
        query = (
            "SELECT [System.Id] FROM WorkItems "
            "WHERE [System.TeamProject] = @project "
            "AND [System.WorkItemType] = 'Task' "
            f"{assigned_filter}"
            f"AND [System.IterationPath] = '{wiql_string(iteration_path)}' "
            "ORDER BY [System.Id]"
        )
        url = f"{self.team_url}/_apis/wit/wiql?api-version={API_VERSION}"
        response = self.request_json("POST", url, {"query": query})
        work_items = response.get("workItems", [])
        if not isinstance(work_items, list):
            raise AzdoError("Azure DevOps returned invalid work-item data")
        if len(work_items) > MAX_TASKS:
            raise AzdoError(f"Azure DevOps returned more than {MAX_TASKS} tasks")
        ids: list[int] = []
        for item in work_items:
            if (
                not isinstance(item, dict)
                or type(item.get("id")) is not int
                or item["id"] <= 0
            ):
                raise AzdoError("Azure DevOps returned an invalid work-item ID")
            ids.append(item["id"])
        if len(set(ids)) != len(ids):
            raise AzdoError("Azure DevOps returned duplicate work-item IDs")
        return ids

    def work_items(self, ids: list[int]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        url = (
            f"{self.organization_url}/{encode_segment(self.project)}"
            f"/_apis/wit/workitemsbatch?api-version={API_VERSION}"
        )
        for offset in range(0, len(ids), 200):
            requested_ids = ids[offset : offset + 200]
            response = self.request_json(
                "POST",
                url,
                {
                    "ids": requested_ids,
                    "fields": FIELDS,
                    "errorPolicy": "Omit",
                },
            )
            batch = response.get("value", [])
            if not isinstance(batch, list):
                raise AzdoError("Azure DevOps returned invalid work-item details")
            if not all(isinstance(item, dict) for item in batch):
                raise AzdoError("Azure DevOps returned invalid work-item details")
            batch_ids = [item.get("id") for item in batch]
            if (
                len(batch) > len(requested_ids)
                or any(type(item_id) is not int for item_id in batch_ids)
                or not set(batch_ids).issubset(requested_ids)
                or len(set(batch_ids)) != len(batch_ids)
            ):
                raise AzdoError("Azure DevOps returned unexpected work-item details")
            items.extend(batch)
        if len(items) > MAX_TASKS:
            raise AzdoError(f"Azure DevOps returned more than {MAX_TASKS} tasks")
        return items

    def browser_url(self, item_id: int) -> str:
        return (
            f"{self.organization_url}/{encode_segment(self.project)}"
            f"/_workitems/edit/{item_id}"
        )

    def fetch_tasks(self) -> dict[str, Any]:
        iteration = self.current_iteration()
        ids = self.task_ids(str(iteration["path"]))
        work_items = self.work_items(ids) if ids else []
        tasks = []
        for item in work_items:
            fields = item.get("fields", {})
            if not isinstance(fields, dict):
                raise AzdoError("Azure DevOps returned invalid work-item fields")
            try:
                item_id = int(item["id"])
            except (KeyError, TypeError, ValueError) as error:
                raise AzdoError("Azure DevOps returned an invalid work-item ID") from error
            title = fields.get("System.Title", "Untitled task")
            state = fields.get("System.State", "Unknown")
            if not isinstance(title, str) or not isinstance(state, str):
                raise AzdoError("Azure DevOps returned invalid work-item fields")
            tasks.append(
                {
                    "id": item_id,
                    "title": title[:MAX_TITLE_LENGTH],
                    "state": state[:MAX_STATE_LENGTH],
                    "url": self.browser_url(item_id),
                }
            )
        return {
            "sprint": {
                "id": str(iteration.get("id", "")),
                "name": str(iteration.get("name", iteration["path"])),
                "path": str(iteration["path"]),
            },
            "tasks": tasks,
        }


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument(
        "command", choices=("fetch", "store-token", "clear-token"), nargs="?", default="fetch"
    )
    result.add_argument("--organization", default=DEFAULT_ORGANIZATION)
    result.add_argument("--project", default=DEFAULT_PROJECT)
    result.add_argument("--team", default=DEFAULT_TEAM)
    result.add_argument("--assigned-to", default=DEFAULT_ASSIGNED_TO)
    result.add_argument("--account", default=default_account())
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "store-token":
            store_token(args.account)
            print(f"Stored Azure DevOps PAT for account {args.account} in the keyring.")
        elif args.command == "clear-token":
            clear_token(args.account)
            print(f"Removed Azure DevOps PAT for account {args.account} from the keyring.")
        else:
            validate_context(args.organization, args.project, args.team)
            token = load_token(args.account)
            client = AzdoClient(
                args.organization,
                args.project,
                args.team,
                token,
                assigned_to=args.assigned_to,
            )
            print(json.dumps(client.fetch_tasks(), separators=(",", ":")))
        return 0
    except AzdoError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
