import io
import json
import subprocess
import unittest
import urllib.error
from unittest import mock

import azdo_tasks


class JsonResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def response(value):
    return JsonResponse(json.dumps(value).encode())


class KeyringTests(unittest.TestCase):
    @mock.patch("azdo_tasks.subprocess.run")
    def test_load_token_uses_requested_keyring_attributes(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "secret\n", "")

        self.assertEqual(azdo_tasks.load_token("Example Org"), "secret")
        self.assertEqual(
            run.call_args.args[0],
            [
                "secret-tool",
                "lookup",
                "service",
                "azure-devops",
                "account",
                "Example Org",
            ],
        )

    @mock.patch("azdo_tasks.subprocess.run")
    def test_load_token_reports_missing_secret(self, run):
        run.return_value = subprocess.CompletedProcess([], 1, "", "")
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "No Azure DevOps PAT"):
            azdo_tasks.load_token("Example")

    @mock.patch("azdo_tasks.subprocess.run")
    @mock.patch("azdo_tasks.getpass.getpass", return_value="secret")
    def test_store_token_passes_secret_over_stdin(self, getpass, run):
        run.return_value = subprocess.CompletedProcess([], 0)
        azdo_tasks.store_token("Example")

        self.assertEqual(run.call_args.kwargs["input"], "secret")
        self.assertNotIn("secret", run.call_args.args[0])
        self.assertIn("--label=Azure DevOps PAT", run.call_args.args[0])
        self.assertEqual(run.call_args.args[0][-4:], ["service", "azure-devops", "account", "Example"])


class ClientTests(unittest.TestCase):
    def client(self, opener):
        return azdo_tasks.AzdoClient(
            "Example Org",
            "Example Project",
            "Example Team",
            "secret",
            opener,
            "person@example.com",
        )

    def test_current_iteration_encodes_team_and_uses_current_timeframe(self):
        requests = []

        def opener(request, timeout):
            requests.append(request)
            return response({"value": [{"id": "1", "name": "Sprint 3", "path": "Infra\\Sprint 3"}]})

        iteration = self.client(opener).current_iteration()

        self.assertEqual(iteration["name"], "Sprint 3")
        self.assertIn("Example%20Team", requests[0].full_url)
        self.assertIn("%24timeframe=current", requests[0].full_url)

    def test_task_query_filters_type_and_escapes_iteration(self):
        requests = []

        def opener(request, timeout):
            requests.append(request)
            return response({"workItems": [{"id": 9}]})

        ids = self.client(opener).task_ids("Infra\\Team's Sprint")
        body = json.loads(requests[0].data)

        self.assertEqual(ids, [9])
        self.assertIn("[System.WorkItemType] = 'Task'", body["query"])
        self.assertIn(
            "[System.AssignedTo] = 'person@example.com'", body["query"]
        )
        self.assertIn("Team''s Sprint", body["query"])

    def test_empty_identity_omits_assigned_to_filter(self):
        requests = []

        def opener(request, timeout):
            requests.append(request)
            return response({"workItems": []})

        client = self.client(opener)
        client.assigned_to = ""
        client.task_ids("Infra\\Sprint")

        self.assertNotIn("System.AssignedTo", json.loads(requests[0].data)["query"])

    def test_work_item_requests_are_batched_at_200(self):
        calls = []

        def opener(request, timeout):
            body = json.loads(request.data)
            calls.append(body)
            return response({"value": [{"id": item_id, "fields": {}} for item_id in body["ids"]]})

        items = self.client(opener).work_items(list(range(1, 202)))

        self.assertEqual([len(call["ids"]) for call in calls], [200, 1])
        self.assertEqual(len(items), 201)

    def test_work_item_batch_cannot_add_unrequested_tasks(self):
        client = self.client(
            lambda request, timeout: response({"value": [{"id": 1}, {"id": 2}]})
        )
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "unexpected"):
            client.work_items([1])

    def test_fetch_tasks_returns_normalized_payload(self):
        replies = iter(
            [
                {"value": [{"id": "iteration", "name": "Sprint 7", "path": "Infra\\Sprint 7"}]},
                {"workItems": [{"id": 42}]},
                {
                    "value": [
                        {
                            "id": 42,
                            "fields": {
                                "System.Title": "Rotate credentials",
                                "System.State": "In Progress",
                                "System.WorkItemType": "Task",
                            },
                        }
                    ]
                },
            ]
        )

        payload = self.client(lambda request, timeout: response(next(replies))).fetch_tasks()

        self.assertEqual(payload["sprint"]["name"], "Sprint 7")
        self.assertEqual(payload["tasks"][0]["id"], 42)
        self.assertEqual(payload["tasks"][0]["state"], "In Progress")
        self.assertEqual(
            payload["tasks"][0]["url"],
            "https://dev.azure.com/Example%20Org/Example%20Project/_workitems/edit/42",
        )

    def test_no_tasks_skips_batch_request(self):
        replies = iter(
            [
                {"value": [{"name": "Sprint", "path": "Infra\\Sprint"}]},
                {"workItems": []},
            ]
        )
        calls = []

        def opener(request, timeout):
            calls.append(request)
            return response(next(replies))

        payload = self.client(opener).fetch_tasks()
        self.assertEqual(payload["tasks"], [])
        self.assertEqual(len(calls), 2)

    def test_http_auth_error_has_actionable_message(self):
        def opener(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)

        with self.assertRaisesRegex(azdo_tasks.AzdoError, r"Work Items \(Read\)"):
            self.client(opener).current_iteration()

    def test_authorization_header_does_not_contain_plain_token(self):
        requests = []

        def opener(request, timeout):
            requests.append(request)
            return response({"value": [{"path": "Sprint"}]})

        self.client(opener).current_iteration()
        header = requests[0].get_header("Authorization")
        self.assertNotIn("secret", header)
        self.assertTrue(header.startswith("Basic "))

    def test_redirects_are_disabled_to_protect_authorization(self):
        handler = azdo_tasks.NoRedirectHandler()
        request = urllib.request.Request(
            "https://dev.azure.com/example",
            headers={"Authorization": "Basic secret"},
        )
        self.assertIsNone(
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://example.com/collect"
            )
        )

    def test_missing_configuration_fails_before_request(self):
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "organization"):
            azdo_tasks.AzdoClient("", "Project", "Team", "secret", mock.Mock())

    def test_non_object_response_is_rejected(self):
        client = self.client(lambda request, timeout: response([]))
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "invalid response"):
            client.current_iteration()

    def test_oversized_response_is_rejected(self):
        client = self.client(
            lambda request, timeout: JsonResponse(b" " * (azdo_tasks.MAX_RESPONSE_BYTES + 1))
        )
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "unexpectedly large"):
            client.current_iteration()

    def test_malformed_work_item_id_is_rejected(self):
        client = self.client(
            lambda request, timeout: response({"workItems": [{"unexpected": 1}]})
        )
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "invalid work-item ID"):
            client.task_ids("Example Sprint")

    def test_task_count_is_bounded(self):
        items = [{"id": item_id + 1} for item_id in range(azdo_tasks.MAX_TASKS + 1)]
        client = self.client(lambda request, timeout: response({"workItems": items}))
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "more than"):
            client.task_ids("Example Sprint")

    def test_duplicate_work_item_ids_are_rejected(self):
        client = self.client(
            lambda request, timeout: response({"workItems": [{"id": 1}, {"id": 1}]})
        )
        with self.assertRaisesRegex(azdo_tasks.AzdoError, "duplicate"):
            client.task_ids("Example Sprint")


class CliTests(unittest.TestCase):
    @mock.patch("azdo_tasks.load_token", return_value="secret")
    @mock.patch("azdo_tasks.AzdoClient.fetch_tasks", return_value={"sprint": {}, "tasks": []})
    def test_fetch_prints_machine_readable_json(self, fetch, load):
        stdout = io.StringIO()
        with mock.patch("sys.stdout", stdout):
            code = azdo_tasks.main(
                [
                    "fetch",
                    "--organization",
                    "Example Org",
                    "--project",
                    "Example Project",
                    "--team",
                    "Example Team",
                ]
            )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue()), {"sprint": {}, "tasks": []})

    @mock.patch("azdo_tasks.load_token")
    def test_missing_configuration_does_not_read_token(self, load):
        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            code = azdo_tasks.main(["fetch"])
        self.assertEqual(code, 1)
        self.assertIn("Configure Azure DevOps", stderr.getvalue())
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
