import csv
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from test_02.cli import main
from test_02.client import ApiError


def items_envelope(
    data: list[dict[str, object]],
    query: dict[str, object],
) -> dict[str, object]:
    return {
        "data": data,
        "pagination": {
            "page": 1,
            "limit": 20,
            "total": len(data),
            "totalPages": 1 if data else 0,
        },
        "query": {
            "status": None,
            "category": None,
            "label": None,
            "q": None,
            "sort": None,
            "order": None,
            "page": 1,
            "limit": 20,
            **query,
        },
    }


def run_cli(arguments: list[str]) -> tuple[int, str, str]:
    output = io.StringIO()
    errors = io.StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        result = main(arguments)
    return result, output.getvalue(), errors.getvalue()


class CliTests(unittest.TestCase):
    @patch("test_02.cli.ApiClient")
    def test_related_prints_sorted_envelope(self, client_class) -> None:
        method = client_class.return_value.related_items
        for options, limit in (([], 5), (["--limit", "100"], 100)):
            with self.subTest(options=options):
                payload = {"total": 0, "limit": limit, "data": [], "extra": {"z": 1, "a": 2}}
                method.return_value = payload
                result = run_cli(["related", "item-1", *options])
                method.assert_called_once_with("item-1", limit=limit)
                expected = json.dumps(payload, indent=2, sort_keys=True) + "\n"
                self.assertEqual(result, (0, expected, ""))
                method.reset_mock()

    @patch("test_02.client.requests.Session.get")
    def test_related_rejects_bad_limits_without_http(self, get) -> None:
        for value in ("0", "101", "1.5"):
            with self.subTest(value=value):
                code, output, errors = run_cli(["related", "item-1", "--limit", value])
                self.assertEqual((code, output), (1, ""))
                self.assertRegex(errors, r"^error: invalid related limit: .+\n$")
        get.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_related_reports_one_error_line(self, client_class) -> None:
        message = "GET /api/items/missing/related returned HTTP 404"
        client_class.return_value.related_items.side_effect = ApiError(message)
        self.assertEqual(run_cli(["related", "missing"]), (1, "", f"error: {message}\n"))

    @patch("test_02.cli.ApiClient")
    def test_capabilities_prints_deterministic_sorted_key_json(self, client_class) -> None:
        manifest = {
            "schemaVersion": 1,
            "capabilities": [
                {"path": "/health", "method": "GET", "id": "health"},
            ],
        }
        client_class.return_value.capabilities.return_value = manifest
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "capabilities",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.capabilities.assert_called_once_with()
        self.assertEqual(
            output.getvalue(),
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_item_prints_deterministic_data_for_an_exact_id(self, client_class) -> None:
        item_id = "item/alpha?view=full#section"
        item = {
            "labels": ["featured", "read-only"],
            "id": item_id,
            "category": "core-service",
            "status": "active",
            "name": "Alpha item",
        }
        client_class.return_value.get_item.return_value = item

        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "item",
                    item_id,
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.get_item.assert_called_once_with(item_id)
        self.assertEqual(
            output.getvalue(),
            json.dumps(item, indent=2, sort_keys=True) + "\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_vocabulary_prints_deterministic_sorted_key_json(self, client_class) -> None:
        envelope = {
            "data": {
                "labels": ["featured", "read-only", "support"],
                "categories": ["core-service", "support-service"],
                "statuses": ["active"],
            }
        }
        client_class.return_value.item_vocabulary.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "vocabulary",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.item_vocabulary.assert_called_once_with()
        self.assertEqual(
            output.getvalue(),
            json.dumps(envelope, indent=2, sort_keys=True) + "\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_items_prints_the_deterministic_discovery_envelope(self, client_class) -> None:
        envelope = {
            "data": [{"labels": ["featured"], "id": "item-1"}],
            "pagination": {"totalPages": 1, "total": 1, "page": 1, "limit": 5},
            "query": {
                "status": "active",
                "category": "core-service",
                "label": "featured",
                "q": "first",
                "sort": "name",
                "order": "desc",
                "page": 1,
                "limit": 5,
            },
        }
        client_class.return_value.discover_items.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "items",
                    "--status",
                    "active",
                    "--category",
                    "core-service",
                    "--label",
                    "featured",
                    "--q",
                    "first",
                    "--sort",
                    "name",
                    "--order",
                    "desc",
                    "--limit",
                    "5",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.discover_items.assert_called_once_with(
            status="active",
            category="core-service",
            label="featured",
            q="first",
            priority=None,
            sort="name",
            order="desc",
            page=1,
            limit=5,
        )
        self.assertEqual(output.getvalue(), json.dumps(envelope, indent=2, sort_keys=True) + "\n")

    @patch("test_02.cli.ApiClient")
    def test_items_accepts_category_sort(self, client_class) -> None:
        envelope = {
            "data": [{"category": "core-service", "id": "item-1"}],
            "pagination": {"totalPages": 2, "total": 2, "page": 1, "limit": 1},
            "query": {
                "status": None,
                "category": None,
                "label": None,
                "q": None,
                "sort": "category",
                "order": "asc",
                "page": 1,
                "limit": 1,
            },
        }
        client_class.return_value.discover_items.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["items", "--sort", "category", "--limit", "1"])

        self.assertEqual(result, 0)
        client_class.return_value.discover_items.assert_called_once_with(
            status=None,
            category=None,
            label=None,
            q=None,
            priority=None,
            sort="category",
            order=None,
            page=1,
            limit=1,
        )
        self.assertEqual(output.getvalue(), json.dumps(envelope, indent=2, sort_keys=True) + "\n")

    def test_items_sends_priority_options_and_prints_sorted_json(self) -> None:
        cases = (
            (
                ["--sort", "priority"],
                {"sort": "priority"},
                {"sort": "priority", "order": "asc"},
                [{"priority": "low", "id": "item-2"}, {"priority": "high", "id": "item-1"}],
            ),
            (
                ["--sort", "priority", "--order", "desc"],
                {"sort": "priority", "order": "desc"},
                {"sort": "priority", "order": "desc"},
                [{"priority": "high", "id": "item-1"}, {"priority": "low", "id": "item-2"}],
            ),
            (
                ["--priority", "high", "--status", "active"],
                {"priority": "high", "status": "active"},
                {"priority": "high", "status": "active"},
                [{"priority": "high", "id": "item-1"}],
            ),
            (
                ["--priority", "normal"],
                {"priority": "normal"},
                {"priority": "normal"},
                [],
            ),
        )
        for arguments, params, query, data in cases:
            with self.subTest(arguments=arguments):
                envelope = items_envelope(data, query)

                with patch("test_02.client.requests.Session") as session_class:
                    session_class.return_value.get.return_value.json.return_value = envelope
                    result, output, errors = run_cli(["items", *arguments])

                self.assertEqual(result, 0)
                self.assertEqual(errors, "")
                self.assertEqual(
                    output,
                    json.dumps(envelope, indent=2, sort_keys=True) + "\n",
                )
                session_class.return_value.get.assert_called_once_with(
                    "http://127.0.0.1:3000/api/items",
                    timeout=5.0,
                    params={**params, "page": 1, "limit": 20},
                )

    def test_items_reports_inconsistent_priority_responses_on_stderr(self) -> None:
        cases = (
            (
                items_envelope([{"id": "item-1", "priority": "low"}], {"priority": "high"}),
                "invalid item priority",
            ),
            (
                items_envelope([{"id": "item-1", "priority": "high"}], {}),
                "invalid query metadata",
            ),
        )
        for envelope, message in cases:
            with self.subTest(message=message):
                with patch("test_02.client.requests.Session") as session_class:
                    session_class.return_value.get.return_value.json.return_value = envelope
                    result, output, errors = run_cli(["items", "--priority", "high"])

                self.assertEqual(result, 1)
                self.assertEqual(output, "")
                self.assertEqual(errors, f"error: GET /api/items returned {message}\n")

    @patch("test_02.cli.ApiClient")
    def test_items_keeps_the_page_abbreviation_next_to_priority(self, client_class) -> None:
        client_class.return_value.discover_items.return_value = {}
        for arguments, priority in (
            (["--p", "2"], None),
            (["--p=2"], None),
            (["--page", "2"], None),
            (["--p", "2", "--priority", "high"], "high"),
        ):
            with self.subTest(arguments=arguments):
                client_class.return_value.discover_items.reset_mock()

                result, _, errors = run_cli(["items", *arguments])

                self.assertEqual((result, errors), (0, ""))
                options = client_class.return_value.discover_items.call_args.kwargs
                self.assertEqual(options["page"], 2)
                self.assertEqual(options["priority"], priority)

    @patch("test_02.cli.ApiClient")
    def test_priority_is_rejected_before_client_creation_when_unsupported(
        self,
        client_class,
    ) -> None:
        cases = (
            (["items", "--priority", "urgent"], "argument --priority: invalid choice"),
            (["items", "--priority", "HIGH"], "argument --priority: invalid choice"),
            (["items", "--priority", ""], "argument --priority: invalid choice"),
            (["items", "--priority"], "argument --priority: expected one argument"),
            (["facets", "--priority", "high"], "unrecognized arguments"),
            (["summary", "--priority", "high"], "unrecognized arguments"),
            (["export", "--priority", "high"], "unrecognized arguments"),
            (["export", "--sort", "priority"], "argument --sort: invalid choice"),
        )
        for arguments, message in cases:
            with self.subTest(arguments=arguments):
                output = io.StringIO()
                errors = io.StringIO()

                with (
                    redirect_stdout(output),
                    redirect_stderr(errors),
                    self.assertRaises(SystemExit) as raised,
                ):
                    main(arguments)

                self.assertEqual(raised.exception.code, 2)
                self.assertEqual(output.getvalue(), "")
                self.assertIn(message, errors.getvalue())

        client_class.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_facets_prints_deterministic_filtered_label_counts(self, client_class) -> None:
        envelope = {
            "data": {
                "total": 2,
                "byLabel": {"support": 1, "read-only": 2, "featured": 1},
                "byCategory": {"core-service": 1, "support-service": 1},
            },
            "filters": {
                "status": "active",
                "category": "core-service",
                "label": "featured",
                "q": "item",
            },
            "provider": {"version": 1},
        }
        client_class.return_value.item_facets.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "facets",
                    "--status",
                    "active",
                    "--category",
                    "core-service",
                    "--label",
                    "featured",
                    "--q",
                    "ITEM",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.item_facets.assert_called_once_with(
            status="active",
            category="core-service",
            label="featured",
            q="ITEM",
        )
        self.assertEqual(
            output.getvalue(),
            json.dumps(envelope, indent=2, sort_keys=True) + "\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_summary_prints_deterministic_unfiltered_json(self, client_class) -> None:
        envelope = {
            "insights": {
                "total": 2,
                "matching": 2,
                "filters": {
                    "status": None,
                    "category": None,
                    "label": None,
                    "q": None,
                },
            },
            "data": {
                "total": 2,
                "byStatus": {"inactive": 1, "active": 1},
                "byCategory": {"support-service": 1, "core-service": 1},
            },
        }
        client_class.return_value.item_summary.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["summary"])

        self.assertEqual(result, 0)
        client_class.return_value.item_summary.assert_called_once_with(
            status=None,
            category=None,
            label=None,
            q=None,
        )
        self.assertEqual(
            output.getvalue(),
            json.dumps(envelope, indent=2, sort_keys=True) + "\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_summary_delegates_filtered_options_without_recounting(
        self,
        client_class,
    ) -> None:
        envelope = {
            "data": {
                "total": 1,
                "byStatus": {"active": 1},
                "byCategory": {"support-service": 1},
            },
            "insights": {
                "total": 2,
                "matching": 1,
                "filters": {
                    "status": "active",
                    "category": "support-service",
                    "label": "support",
                    "q": "second",
                },
            },
        }
        client_class.return_value.item_summary.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "summary",
                    "--status",
                    "active",
                    "--category",
                    "support-service",
                    "--label",
                    "support",
                    "--q",
                    " SECOND ",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.item_summary.assert_called_once_with(
            status="active",
            category="support-service",
            label="support",
            q=" SECOND ",
        )
        self.assertEqual(
            output.getvalue(),
            json.dumps(envelope, indent=2, sort_keys=True) + "\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_export_prints_quoted_rows_and_delegates_iterator_options(
        self,
        client_class,
    ) -> None:
        items = [
            {
                "id": "item,1",
                "name": 'Name "quoted"\nnext',
                "status": "active",
                "category": "service,one",
                "labels": ["featured", "read-only"],
            }
        ]
        client_class.return_value.iter_items.return_value = items
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "export",
                    "--status",
                    "active",
                    "--category",
                    "service,one",
                    "--label",
                    "featured",
                    "--q",
                    " SECOND ",
                    "--sort",
                    "name",
                    "--order",
                    "desc",
                    "--page-size",
                    "1",
                    "--max-pages",
                    "10",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with(
            "http://127.0.0.1:3000",
            timeout=5.0,
        )
        client_class.return_value.iter_items.assert_called_once_with(
            status="active",
            category="service,one",
            label="featured",
            q=" SECOND ",
            sort="name",
            order="desc",
            page_size=1,
            max_pages=10,
        )
        self.assertNotIn("\r\n", output.getvalue())
        self.assertEqual(
            list(csv.reader(io.StringIO(output.getvalue()))),
            [
                ["id", "name", "status", "category", "labels"],
                [
                    "item,1",
                    'Name "quoted"\nnext',
                    "active",
                    "service,one",
                    '["featured","read-only"]',
                ],
            ],
        )

    @patch("test_02.cli.ApiClient")
    def test_export_emits_header_only_for_empty_results(self, client_class) -> None:
        client_class.return_value.iter_items.return_value = []
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["export"])

        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue(), "id,name,status,category,labels\n")
        client_class.return_value.iter_items.assert_called_once_with(
            status=None,
            category=None,
            label=None,
            q=None,
            sort=None,
            order=None,
            page_size=100,
            max_pages=1000,
        )

    @patch("test_02.cli.ApiClient")
    def test_export_buffers_later_page_failures_before_writing_stdout(
        self,
        client_class,
    ) -> None:
        def failing_items():
            yield {
                "id": "item-1",
                "name": "First item",
                "status": "active",
                "category": "core-service",
                "labels": [],
            }
            raise ApiError("GET /api/items transport failed")

        client_class.return_value.iter_items.return_value = failing_items()
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["export"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(errors.getvalue(), "error: GET /api/items transport failed\n")

    @patch("test_02.cli.ApiClient")
    def test_export_rejects_malformed_later_records_before_writing_stdout(
        self,
        client_class,
    ) -> None:
        client_class.return_value.iter_items.return_value = [
            {
                "id": "item-1",
                "name": "First item",
                "status": "active",
                "category": "core-service",
                "labels": [],
            },
            {"id": "item-2"},
        ]
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["export"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: export item field 'name' must be a string\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_export_rejects_invalid_bounds_and_order_before_client_creation(
        self,
        client_class,
    ) -> None:
        for arguments, expected_error in (
            (("--page-size", "101"), "expected an integer from 1 to 100"),
            (("--max-pages", "0"), "expected a positive integer"),
            (("--order", "asc"), "--order requires --sort"),
        ):
            with self.subTest(arguments=arguments):
                errors = io.StringIO()

                with redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
                    main(["export", *arguments])

                self.assertEqual(raised.exception.code, 2)
                self.assertIn(expected_error, errors.getvalue())

        client_class.assert_not_called()


    @patch("test_02.cli.ApiClient")
    def test_batch_prints_ordered_found_and_missing_json(self, client_class) -> None:
        envelope = {
            "data": [
                {"id": "item-2", "name": "Second item"},
                {"id": "item-1", "name": "First item"},
            ],
            "missing": ["missing"],
        }
        client_class.return_value.get_items.return_value = envelope
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--base-url",
                    "http://api.example.test",
                    "batch",
                    "item-2",
                    "missing",
                    "item-1",
                ]
            )

        self.assertEqual(result, 0)
        client_class.assert_called_once_with("http://api.example.test", timeout=5.0)
        client_class.return_value.get_items.assert_called_once_with(
            ["item-2", "missing", "item-1"]
        )
        self.assertEqual(
            output.getvalue(),
            json.dumps(envelope, indent=2, sort_keys=True) + "\n",
        )


    @patch("test_02.cli.ApiClient")
    def test_health_keeps_the_existing_command_behavior(self, client_class) -> None:
        client_class.return_value.health.return_value = {"status": "ok"}
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["health"])

        self.assertEqual(result, 0)
        client_class.assert_called_once_with(
            "http://127.0.0.1:3000",
            timeout=5.0,
        )
        self.assertEqual(output.getvalue(), '{\n  "status": "ok"\n}\n')

    @patch("test_02.cli.ApiClient")
    def test_global_timeout_is_passed_to_every_command(self, client_class) -> None:
        for command, method_name in (
            ("health", "health"),
            ("capabilities", "capabilities"),
            ("items", "discover_items"),
            ("facets", "item_facets"),
            ("summary", "item_summary"),
        ):
            with self.subTest(command=command):
                client_class.reset_mock()
                getattr(client_class.return_value, method_name).return_value = {}
                output = io.StringIO()

                with redirect_stdout(output):
                    result = main(
                        [
                            "--base-url",
                            "http://api.example.test",
                            "--timeout",
                            "1.25",
                            command,
                        ]
                    )

                self.assertEqual(result, 0)
                client_class.assert_called_once_with(
                    "http://api.example.test",
                    timeout=1.25,
                )

    @patch("test_02.cli.ApiClient")
    def test_invalid_timeout_is_rejected_before_client_creation(self, client_class) -> None:
        for timeout in ("not-a-number", "0", "-1", "nan", "inf", "-inf", "1e309"):
            with self.subTest(timeout=timeout):
                errors = io.StringIO()

                with redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
                    main([f"--timeout={timeout}", "health"])

                self.assertEqual(raised.exception.code, 2)
                self.assertIn("expected a finite positive number", errors.getvalue())
                client_class.assert_not_called()
                client_class.reset_mock()

    @patch("test_02.cli.ApiClient")
    def test_order_without_sort_is_rejected_before_client_creation(self, client_class) -> None:
        errors = io.StringIO()

        with redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
            main(["items", "--order", "asc"])

        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--order requires --sort", errors.getvalue())
        client_class.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_invalid_pagination_is_rejected_before_client_creation(self, client_class) -> None:
        errors = io.StringIO()

        with redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
            main(["items", "--limit", "101"])

        self.assertEqual(raised.exception.code, 2)
        self.assertIn("expected an integer from 1 to 100", errors.getvalue())
        client_class.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_unsafe_page_is_rejected_before_client_creation(self, client_class) -> None:
        errors = io.StringIO()

        with redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
            main(["items", "--page", "9007199254740992"])

        self.assertEqual(raised.exception.code, 2)
        self.assertIn("expected an integer from 1 to 9007199254740991", errors.getvalue())
        client_class.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_facets_rejects_unsupported_controls_before_client_creation(
        self,
        client_class,
    ) -> None:
        for option in (("--sort", "name"), ("--page", "1"), ("--limit", "20")):
            with self.subTest(option=option):
                errors = io.StringIO()

                with redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
                    main(["facets", *option])

                self.assertEqual(raised.exception.code, 2)
                self.assertIn("unrecognized arguments", errors.getvalue())

        client_class.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_summary_rejects_unsupported_controls_before_client_creation(
        self,
        client_class,
    ) -> None:
        for option in (
            ("--sort", "name"),
            ("--order", "asc"),
            ("--page", "1"),
            ("--limit", "20"),
        ):
            with self.subTest(option=option):
                output = io.StringIO()
                errors = io.StringIO()

                with (
                    redirect_stdout(output),
                    redirect_stderr(errors),
                    self.assertRaises(SystemExit) as raised,
                ):
                    main(["summary", *option])

                self.assertEqual(raised.exception.code, 2)
                self.assertEqual(output.getvalue(), "")
                self.assertIn("unrecognized arguments", errors.getvalue())

        client_class.assert_not_called()

    @patch("test_02.cli.ApiClient")
    def test_api_errors_are_reported_without_json_output(self, client_class) -> None:
        client_class.return_value.discover_items.side_effect = ApiError("transport failed")
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["items", "--label", "featured"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(errors.getvalue(), "error: transport failed\n")

    @patch("test_02.cli.ApiClient")
    def test_item_api_errors_use_the_existing_cli_error_contract(self, client_class) -> None:
        client_class.return_value.get_item.side_effect = ApiError(
            "GET /api/items/missing returned HTTP 404"
        )
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["item", "missing"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: GET /api/items/missing returned HTTP 404\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_capability_errors_use_the_existing_cli_error_contract(
        self,
        client_class,
    ) -> None:
        client_class.return_value.capabilities.side_effect = ApiError(
            "GET /api/capabilities returned unsupported schema version 2; expected 1"
        )
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["capabilities"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: GET /api/capabilities returned unsupported schema version 2; "
            "expected 1\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_vocabulary_errors_use_the_existing_cli_error_contract(self, client_class) -> None:
        client_class.return_value.item_vocabulary.side_effect = ApiError(
            "GET /api/items/vocabulary returned unordered vocabulary statuses"
        )
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["vocabulary"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: GET /api/items/vocabulary returned unordered vocabulary statuses\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_facet_errors_use_the_existing_cli_error_contract(self, client_class) -> None:
        client_class.return_value.item_facets.side_effect = ApiError(
            "GET /api/items/facets returned invalid facet data"
        )
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["facets", "--label", "featured"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: GET /api/items/facets returned invalid facet data\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_summary_errors_use_the_existing_cli_error_contract(self, client_class) -> None:
        client_class.return_value.item_summary.side_effect = ApiError(
            "GET /api/items/summary returned invalid summary data"
        )
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["summary", "--label", "support"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: GET /api/items/summary returned invalid summary data\n",
        )

    @patch("test_02.cli.ApiClient")
    def test_batch_errors_use_the_existing_cli_error_contract(self, client_class) -> None:
        client_class.return_value.get_items.side_effect = ApiError(
            "GET /api/items/batch returned invalid batch data"
        )
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main(["batch", "item-1"])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            errors.getvalue(),
            "error: GET /api/items/batch returned invalid batch data\n",
        )


if __name__ == "__main__":
    unittest.main()
