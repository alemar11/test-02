import copy
import json
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Any

import requests

from test_02.client import MAX_BATCH_IDS, MAX_PAGE, ApiClient, ApiError


LEGACY_QUERY: dict[str, Any] = {
    "status": None,
    "category": None,
    "label": None,
    "q": None,
    "sort": None,
    "order": None,
    "page": 1,
    "limit": 20,
}


def collection_envelope(
    *,
    data: list[dict[str, Any]] | None = None,
    query: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "data": data if data is not None else [{"id": "item-1"}],
        "pagination": {"page": 1, "limit": 20, "total": 1, "totalPages": 1},
        "query": query
        if query is not None
        else dict(LEGACY_QUERY),
    }


def facet_envelope(
    *,
    total: int = 2,
    by_label: dict[str, int] | None = None,
    by_category: dict[str, int] | None = None,
    include_by_category: bool = False,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = {
        "total": total,
        "byLabel": by_label
        if by_label is not None
        else {"featured": 1, "read-only": 2, "support": 1},
    }
    if include_by_category:
        data["byCategory"] = by_category
    return {
        "data": data,
        "filters": filters
        if filters is not None
        else {
            "status": None,
            "category": None,
            "label": None,
            "q": None,
        },
    }


def summary_envelope(
    *,
    total: int = 2,
    by_status: dict[str, int] | None = None,
    by_category: dict[str, int] | None = None,
    global_total: int = 2,
    matching: int | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status_counts = by_status if by_status is not None else {"active": 2}
    category_counts = (
        by_category
        if by_category is not None
        else {"core-service": 1, "support-service": 1}
    )
    return {
        "data": {
            "total": total,
            "byStatus": status_counts,
            "byCategory": category_counts,
        },
        "insights": {
            "total": global_total,
            "matching": total if matching is None else matching,
            "filters": filters
            if filters is not None
            else {
                "status": None,
                "category": None,
                "label": None,
                "q": None,
            },
        },
    }


def batch_envelope(
    *,
    data: list[dict[str, Any]] | None = None,
    missing: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "data": data if data is not None else [{"id": "item-2"}],
        "missing": missing if missing is not None else ["missing"],
    }


def vocabulary_envelope(
    *,
    statuses: list[str] | None = None,
    categories: list[str] | None = None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "data": {
            "statuses": statuses if statuses is not None else ["active", "inactive"],
            "categories": (
                categories
                if categories is not None
                else ["core-service", "support-service"]
            ),
            "labels": (
                labels
                if labels is not None
                else ["featured", "read-only", "support"]
            ),
        }
    }


def related_entry(item_id: str, reasons: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "item": {
            "id": item_id,
            "name": "Example",
            "category": "core",
            "status": "active",
            "labels": ["export"],
            "priority": "low",
        },
        "reasons": reasons,
        "extra": True,
    }


def capability_manifest() -> dict[str, Any]:
    item_filter_controls = {
        "status": {
            "type": "string",
            "cardinality": "single",
            "nonBlank": True,
            "match": "exact",
        },
        "category": {
            "type": "string",
            "cardinality": "single",
            "nonBlank": True,
            "match": "exact",
        },
        "label": {
            "type": "string",
            "cardinality": "single",
            "nonBlank": True,
            "match": "exact-membership",
        },
        "q": {
            "type": "string",
            "cardinality": "single",
            "nonBlank": True,
            "match": "case-insensitive-substring",
            "normalize": ["trim", "lowercase"],
        },
    }
    return {
        "schemaVersion": 1,
        "capabilities": [
            {"id": "health", "method": "GET", "path": "/health"},
            {
                "id": "item-collection",
                "method": "GET",
                "path": "/api/items",
                "controls": {
                    **copy.deepcopy(item_filter_controls),
                    "sort": {
                        "type": "string",
                        "cardinality": "single",
                        "values": ["id", "name", "status"],
                    },
                    "order": {
                        "type": "string",
                        "cardinality": "single",
                        "values": ["asc", "desc"],
                        "default": "asc",
                        "requires": "sort",
                    },
                    "page": {
                        "type": "integer",
                        "cardinality": "single",
                        "minimum": 1,
                        "maximum": MAX_PAGE,
                        "default": 1,
                        "defaultWhen": "any-control",
                    },
                    "limit": {
                        "type": "integer",
                        "cardinality": "single",
                        "minimum": 1,
                        "maximum": 100,
                        "default": 20,
                        "defaultWhen": "any-control",
                    },
                },
            },
            {
                "id": "item-facets",
                "method": "GET",
                "path": "/api/items/facets",
                "controls": copy.deepcopy(item_filter_controls),
            },
            {
                "id": "item-batch",
                "method": "GET",
                "path": "/api/items/batch",
                "controls": {
                    "ids": {
                        "type": "string",
                        "cardinality": "single",
                        "nonBlank": True,
                        "minimum": 1,
                        "maximum": 50,
                    },
                },
            },
            {
                "id": "item-summary",
                "method": "GET",
                "path": "/api/items/summary",
                "controls": copy.deepcopy(item_filter_controls),
            },
            {
                "id": "capability-discovery",
                "method": "GET",
                "path": "/api/capabilities",
            },
        ],
    }


def capability_entry(manifest: dict[str, Any], capability_id: str) -> dict[str, Any]:
    return next(
        capability
        for capability in manifest["capabilities"]
        if capability["id"] == capability_id
    )


class FakeResponse:
    def __init__(
        self,
        payload: Any,
        *,
        status_code: int = 200,
        json_error: ValueError | None = None,
    ) -> None:
        self.payload = payload
        self.status_code = status_code
        self.json_error = json_error

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self) -> Any:
        if self.json_error is not None:
            raise self.json_error
        return self.payload


class FakeSession:
    def __init__(
        self,
        response: FakeResponse | None = None,
        *,
        error: requests.RequestException | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.calls: list[tuple[str, int | float, dict[str, str | int] | None]] = []

    def get(
        self,
        url: str,
        *,
        timeout: int | float,
        params: dict[str, str | int] | None = None,
    ) -> FakeResponse:
        self.calls.append((url, timeout, params))
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


class QueuedSession:
    def __init__(self, responses: list[FakeResponse | BaseException]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, float, dict[str, str | int] | None]] = []

    def get(
        self,
        url: str,
        *,
        timeout: float,
        params: dict[str, str | int] | None = None,
    ) -> FakeResponse:
        self.calls.append((url, timeout, params))
        if not self.responses:
            raise AssertionError("unexpected request")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def paged_collection_envelope(
    *,
    page: int,
    limit: int,
    total: int,
    total_pages: int,
    data: list[dict[str, Any]],
    query: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = collection_envelope(data=data, query=copy.deepcopy(query))
    response["pagination"] = {
        "page": page,
        "limit": limit,
        "total": total,
        "totalPages": total_pages,
    }
    response["query"].update(page=page, limit=limit)
    return response


class QueryString(str):
    pass


class UnhashableQueryString(str):
    __hash__ = None  # type: ignore[assignment]


class MisleadingQueryString(str):
    def strip(self, chars: str | None = None) -> str:
        return "not blank"


class ApiClientTests(unittest.TestCase):
    def test_health_uses_the_configured_base_url(self) -> None:
        session = FakeSession(FakeResponse({"status": "ok"}))
        client = ApiClient("http://api.example.test/", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.health(), {"status": "ok"})
        self.assertEqual(session.calls, [("http://api.example.test/health", 5.0, None)])

    def test_timeout_accepts_positive_numbers_and_preserves_the_value(self) -> None:
        for timeout in (2, 2.5):
            with self.subTest(timeout=timeout):
                session = FakeSession(FakeResponse({"status": "ok"}))
                client = ApiClient(
                    "http://api.example.test",
                    timeout=timeout,
                    session=session,  # type: ignore[arg-type]
                )

                self.assertEqual(client.health(), {"status": "ok"})
                self.assertEqual(session.calls[0][1], timeout)
                self.assertIs(type(session.calls[0][1]), type(timeout))

    def test_timeout_rejects_invalid_values_before_transport(self) -> None:
        invalid_timeouts = (
            True,
            False,
            None,
            "2.5",
            0,
            -1,
            float("nan"),
            float("inf"),
            float("-inf"),
        )

        for timeout in invalid_timeouts:
            with self.subTest(timeout=repr(timeout)):
                session = FakeSession(FakeResponse({"status": "ok"}))
                with self.assertRaisesRegex(
                    ApiError,
                    "timeout must be a finite positive number",
                ):
                    ApiClient(
                        "http://api.example.test",
                        timeout=timeout,  # type: ignore[arg-type]
                        session=session,  # type: ignore[arg-type]
                    )
                self.assertEqual(session.calls, [])

    def test_capabilities_validates_required_semantics_and_preserves_additions(
        self,
    ) -> None:
        manifest = capability_manifest()
        manifest["provider"] = {"name": "test-01"}
        collection = capability_entry(manifest, "item-collection")
        collection["documentation"] = {"stability": "stable"}
        collection["controls"]["limit"]["unit"] = "items"
        collection["controls"]["cursor"] = {"type": "string"}
        summary = capability_entry(manifest, "item-summary")
        summary["documentation"] = {"stability": "stable"}
        summary["controls"]["future-filter"] = {"type": "string"}
        manifest["capabilities"].append(
            {
                "id": "future-read-surface",
                "futureField": {"nested": True},
            }
        )
        session = FakeSession(FakeResponse(manifest))
        client = ApiClient("http://api.example.test/", session=session)  # type: ignore[arg-type]

        self.assertIs(client.capabilities(), manifest)
        self.assertEqual(
            session.calls,
            [("http://api.example.test/api/capabilities", 5.0, None)],
        )

    def test_capabilities_accepts_additive_reordered_supported_values(self) -> None:
        manifest = capability_manifest()
        controls = capability_entry(manifest, "item-collection")["controls"]
        controls["sort"]["values"] = [
            "future-sort",
            "status",
            "id",
            "name",
            "category",
        ]
        controls["order"]["values"] = ["desc", "future-order", "asc"]
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
        )

        self.assertIs(client.capabilities(), manifest)

    def test_capabilities_keeps_legacy_manifests_compatible_without_batch(self) -> None:
        manifest = capability_manifest()
        manifest["capabilities"] = [
            capability
            for capability in manifest["capabilities"]
            if capability["id"] != "item-batch"
        ]

        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
        )

        self.assertIs(client.capabilities(), manifest)

    def test_capabilities_accepts_and_validates_optional_vocabulary(self) -> None:
        manifest = capability_manifest()
        manifest["capabilities"].append(
            {
                "id": "item-vocabulary",
                "method": "GET",
                "path": "/api/items/vocabulary",
                "documentation": {"stability": "stable"},
            }
        )
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
        )

        self.assertIs(client.capabilities(), manifest)

    def test_capabilities_validates_batch_when_provider_advertises_it(self) -> None:
        manifest = capability_manifest()
        capability_entry(manifest, "item-batch")["controls"]["ids"]["maximum"] = 49
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
        )

        with self.assertRaisesRegex(ApiError, "capability 'item-batch'"):
            client.capabilities()

    def test_capabilities_rejects_incompatible_optional_vocabulary(self) -> None:
        manifest = capability_manifest()
        manifest["capabilities"].append(
            {
                "id": "item-vocabulary",
                "method": "GET",
                "path": "/api/items/vocabulary",
                "documentation": {"stability": "stable"},
            }
        )
        for field, value in (("method", "POST"), ("path", "/api/vocabulary")):
            with self.subTest(field=field):
                incompatible = copy.deepcopy(manifest)
                capability_entry(incompatible, "item-vocabulary")[field] = value
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(incompatible)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(
                    ApiError,
                    "returned incompatible capability 'item-vocabulary'",
                ):
                    client.capabilities()

    def test_capabilities_rejects_supported_values_missing_required_choices(
        self,
    ) -> None:
        for control_name, values in (
            ("sort", ["name", "status", "future-sort"]),
            ("order", ["asc", "future-order"]),
        ):
            with self.subTest(control=control_name):
                manifest = capability_manifest()
                capability_entry(manifest, "item-collection")["controls"][
                    control_name
                ]["values"] = values
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "missing required values"):
                    client.capabilities()

    def test_capabilities_accepts_provider_ranges_wider_than_consumer_ranges(
        self,
    ) -> None:
        manifest = capability_manifest()
        controls = capability_entry(manifest, "item-collection")["controls"]
        controls["page"]["minimum"] = 0
        controls["page"]["maximum"] = MAX_PAGE + 1
        controls["limit"]["minimum"] = 0
        controls["limit"]["maximum"] = 200
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
        )

        self.assertIs(client.capabilities(), manifest)

    def test_capabilities_rejects_unsupported_schema_versions(self) -> None:
        for schema_version in (None, True, "1", 2):
            with self.subTest(schema_version=schema_version):
                manifest = capability_manifest()
                if schema_version is None:
                    del manifest["schemaVersion"]
                else:
                    manifest["schemaVersion"] = schema_version
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "unsupported schema version"):
                    client.capabilities()

    def test_capabilities_rejects_malformed_entries_and_duplicate_ids(self) -> None:
        for capabilities in (None, {}, "health"):
            with self.subTest(capabilities=capabilities):
                manifest = capability_manifest()
                manifest["capabilities"] = capabilities
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "malformed field 'capabilities'"):
                    client.capabilities()

        malformed_cases: list[Any] = [None, "health", {}, {"id": ""}, {"id": " health "}]
        for malformed_entry in malformed_cases:
            with self.subTest(malformed_entry=malformed_entry):
                manifest = capability_manifest()
                manifest["capabilities"].append(malformed_entry)
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "malformed capability entry"):
                    client.capabilities()

        manifest = capability_manifest()
        manifest["capabilities"].append({"id": "health"})
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
        )

        with self.assertRaisesRegex(ApiError, "duplicate capability id 'health'"):
            client.capabilities()

    def test_capabilities_rejects_missing_required_capabilities(self) -> None:
        required_ids = (
            "health",
            "item-collection",
            "item-facets",
            "item-summary",
            "capability-discovery",
        )
        for missing_id in required_ids:
            with self.subTest(missing_id=missing_id):
                manifest = capability_manifest()
                manifest["capabilities"] = [
                    capability
                    for capability in manifest["capabilities"]
                    if capability["id"] != missing_id
                ]
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(
                    ApiError,
                    f"missing required capability '{missing_id}'",
                ):
                    client.capabilities()

    def test_capabilities_rejects_incompatible_required_semantics(self) -> None:
        cases: list[tuple[str, dict[str, Any]]] = []

        wrong_method = capability_manifest()
        capability_entry(wrong_method, "health")["method"] = "POST"
        cases.append(("method", wrong_method))

        wrong_path = capability_manifest()
        capability_entry(wrong_path, "item-summary")["path"] = "/api/summary"
        cases.append(("path", wrong_path))

        wrong_control = capability_manifest()
        capability_entry(wrong_control, "item-summary")["controls"]["label"][
            "match"
        ] = "exact"
        cases.append(("control", wrong_control))

        wrong_default = capability_manifest()
        capability_entry(wrong_default, "item-collection")["controls"]["order"][
            "default"
        ] = "desc"
        cases.append(("default", wrong_default))

        wrong_page_limit = capability_manifest()
        capability_entry(wrong_page_limit, "item-collection")["controls"]["page"][
            "maximum"
        ] = MAX_PAGE - 1
        cases.append(("page maximum", wrong_page_limit))

        wrong_result_limit = capability_manifest()
        capability_entry(wrong_result_limit, "item-collection")["controls"]["limit"][
            "maximum"
        ] = 99
        cases.append(("result limit", wrong_result_limit))

        wrong_page_minimum = capability_manifest()
        capability_entry(wrong_page_minimum, "item-collection")["controls"]["page"][
            "minimum"
        ] = 2
        cases.append(("page minimum", wrong_page_minimum))

        for name, manifest in cases:
            with self.subTest(name=name):
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(manifest)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "returned incompatible capability"):
                    client.capabilities()

    def test_capabilities_never_uses_cached_or_stale_manifest_data(self) -> None:
        manifest = capability_manifest()
        session = FakeSession(FakeResponse(manifest))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertIs(client.capabilities(), manifest)
        session.error = requests.ConnectionError("offline")

        with self.assertRaisesRegex(
            ApiError,
            "GET /api/capabilities transport failed",
        ):
            client.capabilities()

        self.assertEqual(len(session.calls), 2)

    def test_capabilities_preserves_transport_http_json_and_shape_errors(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/capabilities transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=503)),
                "GET /api/capabilities returned HTTP 503",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/capabilities returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/capabilities returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.capabilities()

    def test_list_items_preserves_the_data_only_contract(self) -> None:
        session = FakeSession(FakeResponse({"data": [{"id": "item-1"}]}))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.list_items(), [{"id": "item-1"}])
        self.assertEqual(
            session.calls,
            [("http://api.example.test/api/items", 5.0, None)],
        )

    def test_iter_items_is_lazy_and_fetches_validated_pages_in_order(self) -> None:
        query = {
            "status": "active",
            "category": "core-service",
            "label": "featured",
            "q": "first",
            "sort": "name",
            "order": "desc",
            "page": 1,
            "limit": 1,
        }
        session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=1,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-1", "name": "First item"}],
                        query=query,
                    )
                ),
                FakeResponse(
                    paged_collection_envelope(
                        page=2,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-2", "name": "Second item"}],
                        query=query,
                    )
                ),
            ]
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        items = client.iter_items(
            status="active",
            category="core-service",
            label="featured",
            q=" FIRST ",
            sort="name",
            order="desc",
            page_size=1,
            max_pages=5,
        )
        self.assertEqual(session.calls, [])
        self.assertEqual(next(items), {"id": "item-1", "name": "First item"})
        self.assertEqual(next(items), {"id": "item-2", "name": "Second item"})
        with self.assertRaises(StopIteration):
            next(items)

        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items",
                    5.0,
                    {
                        "status": "active",
                        "category": "core-service",
                        "label": "featured",
                        "q": " FIRST ",
                        "sort": "name",
                        "order": "desc",
                        "page": 1,
                        "limit": 1,
                    },
                ),
                (
                    "http://api.example.test/api/items",
                    5.0,
                    {
                        "status": "active",
                        "category": "core-service",
                        "label": "featured",
                        "q": " FIRST ",
                        "sort": "name",
                        "order": "desc",
                        "page": 2,
                        "limit": 1,
                    },
                ),
            ],
        )

    def test_iter_items_forwards_priority_options_on_every_page(self) -> None:
        for order, priorities in (
            (None, ("low", "normal", "high")),
            ("desc", ("high", "normal", "low")),
        ):
            with self.subTest(order=order):
                query = {**LEGACY_QUERY, "sort": "priority", "order": order or "asc"}
                items = [
                    {"id": f"item-{priority}", "priority": priority}
                    for priority in priorities
                ]
                session = QueuedSession(
                    [
                        FakeResponse(
                            paged_collection_envelope(
                                page=page,
                                limit=1,
                                total=3,
                                total_pages=3,
                                data=[item],
                                query=query,
                            )
                        )
                        for page, item in enumerate(items, start=1)
                    ]
                )
                client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

                self.assertEqual(
                    list(client.iter_items(sort="priority", order=order, page_size=1)),
                    items,
                )
                expected_params = {"sort": "priority"}
                if order is not None:
                    expected_params["order"] = order
                self.assertEqual(
                    [params for _, _, params in session.calls],
                    [{**expected_params, "page": page, "limit": 1} for page in (1, 2, 3)],
                )

    def test_iter_items_forwards_the_priority_filter_on_every_page(self) -> None:
        query = {**LEGACY_QUERY, "status": "active", "priority": "high"}
        items = [
            {"id": "item-1", "priority": "high"},
            {"id": "item-2", "priority": "high"},
        ]
        session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=page,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[item],
                        query=query,
                    )
                )
                for page, item in enumerate(items, start=1)
            ]
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(
            list(client.iter_items(priority="high", status="active", page_size=1)),
            items,
        )
        self.assertEqual(
            [params for _, _, params in session.calls],
            [
                {"status": "active", "priority": "high", "page": page, "limit": 1}
                for page in (1, 2)
            ],
        )

    def test_iter_items_rejects_a_later_page_with_an_inconsistent_priority(self) -> None:
        session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=page,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": f"item-{page}", "priority": priority}],
                        query={**LEGACY_QUERY, "priority": "high"},
                    )
                )
                for page, priority in ((1, "high"), (2, "low"))
            ]
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]
        items = client.iter_items(priority="high", page_size=1)

        self.assertEqual(next(items), {"id": "item-1", "priority": "high"})
        with self.assertRaisesRegex(ApiError, "item priority"):
            next(items)

    def test_iter_items_requests_once_for_empty_results(self) -> None:
        session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=1,
                        limit=2,
                        total=0,
                        total_pages=0,
                        data=[],
                    )
                )
            ]
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(list(client.iter_items(page_size=2)), [])
        self.assertEqual(
            session.calls,
            [("http://api.example.test/api/items", 5.0, {"page": 1, "limit": 2})],
        )

    def test_iter_items_rejects_reported_page_budget_before_yielding(self) -> None:
        session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=1,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-1"}],
                    )
                )
            ]
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]
        items = client.iter_items(page_size=1, max_pages=1)

        with self.assertRaisesRegex(ApiError, "exceeding max_pages 1"):
            next(items)
        self.assertEqual(len(session.calls), 1)

    def test_iter_items_validates_bounds_and_existing_options_before_http(self) -> None:
        invalid_options = (
            {"page_size": 0},
            {"page_size": 101},
            {"page_size": True},
            {"max_pages": 0},
            {"max_pages": -1},
            {"max_pages": True},
            {"sort": "created"},
            {"order": "asc"},
            {"label": "  "},
            {"priority": "urgent"},
        )

        for options in invalid_options:
            with self.subTest(options=options):
                session = QueuedSession([])
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )
                items = client.iter_items(**options)  # type: ignore[arg-type]

                with self.assertRaisesRegex(ApiError, "invalid"):
                    next(items)
                self.assertEqual(session.calls, [])

    def test_iter_items_rejects_ids_before_yielding_a_bad_page(self) -> None:
        invalid_data = [
            [{"id": ""}, {"id": "item-2"}],
            [{"id": "item-1"}, {"id": "item-1"}],
            [{"id": "item-1"}, {"id": 2}],
        ]

        for data in invalid_data:
            with self.subTest(data=data):
                session = QueuedSession(
                    [
                        FakeResponse(
                            paged_collection_envelope(
                                page=1,
                                limit=2,
                                total=2,
                                total_pages=1,
                                data=data,
                            )
                        )
                    ]
                )
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "item id"):
                    next(client.iter_items(page_size=2))
                self.assertEqual(len(session.calls), 1)

    def test_iter_items_rejects_cross_page_drift_and_duplicates_before_new_yields(
        self,
    ) -> None:
        drift_session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=1,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-1"}],
                    )
                ),
                FakeResponse(
                    paged_collection_envelope(
                        page=2,
                        limit=1,
                        total=3,
                        total_pages=3,
                        data=[{"id": "item-2"}],
                    )
                ),
            ]
        )
        drift_client = ApiClient(
            "http://api.example.test",
            session=drift_session,  # type: ignore[arg-type]
        )
        drift_items = drift_client.iter_items(page_size=1)
        self.assertEqual(next(drift_items), {"id": "item-1"})
        with self.assertRaisesRegex(ApiError, "totals that changed"):
            next(drift_items)
        self.assertEqual(len(drift_session.calls), 2)

        duplicate_session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=1,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-1"}],
                    )
                ),
                FakeResponse(
                    paged_collection_envelope(
                        page=2,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-1"}],
                    )
                ),
            ]
        )
        duplicate_client = ApiClient(
            "http://api.example.test",
            session=duplicate_session,  # type: ignore[arg-type]
        )
        duplicate_items = duplicate_client.iter_items(page_size=1)
        self.assertEqual(next(duplicate_items), {"id": "item-1"})
        with self.assertRaisesRegex(ApiError, "duplicate item id"):
            next(duplicate_items)
        self.assertEqual(len(duplicate_session.calls), 2)

    def test_iter_items_propagates_later_transport_failures_without_extra_fetches(
        self,
    ) -> None:
        session = QueuedSession(
            [
                FakeResponse(
                    paged_collection_envelope(
                        page=1,
                        limit=1,
                        total=2,
                        total_pages=2,
                        data=[{"id": "item-1"}],
                    )
                ),
                requests.ConnectionError("offline"),
            ]
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]
        items = client.iter_items(page_size=1)

        self.assertEqual(next(items), {"id": "item-1"})
        with self.assertRaisesRegex(ApiError, "GET /api/items transport failed"):
            next(items)
        self.assertEqual(len(session.calls), 2)

    def test_get_item_validates_data_and_encodes_one_exact_path_segment(self) -> None:
        item_id = "item/alpha?view=full#section%20"
        item = {
            "id": item_id,
            "name": "Alpha item",
            "status": "active",
            "category": "core-service",
            "labels": ["featured", "read-only"],
            "providerMetadata": {"source": "fixture"},
        }
        session = FakeSession(
            FakeResponse({"data": item, "metadata": {"version": 1}})
        )
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.get_item(item_id), item)
        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items/"
                    "item%2Falpha%3Fview%3Dfull%23section%2520",
                    5.0,
                    None,
                )
            ],
        )

    def test_get_item_preserves_dot_segments_on_real_http_transport(self) -> None:
        received_paths: list[str] = []
        known_item = {
            "id": "item-1",
            "name": "First item",
            "status": "active",
            "category": "core-service",
            "labels": ["featured", "read-only"],
        }

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                received_paths.append(self.path)
                if self.path == "/api/items/item-1":
                    response_body = json.dumps({"data": known_item}).encode()
                    self.send_response(200)
                else:
                    response_body = json.dumps(
                        {"error": {"code": "item_not_found"}}
                    ).encode()
                    self.send_response(404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)

            def log_message(self, _format: str, *_args: Any) -> None:
                return

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = ApiClient(
                f"http://127.0.0.1:{server.server_port}",
                session=requests.Session(),
            )
            self.assertEqual(client.get_item("item-1"), known_item)

            for item_id, encoded_id in ((".", "%2E"), ("..", "%2E%2E")):
                with self.subTest(item_id=item_id):
                    with self.assertRaisesRegex(
                        ApiError,
                        f"GET /api/items/{encoded_id} returned HTTP 404",
                    ):
                        client.get_item(item_id)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

        self.assertEqual(
            received_paths,
            ["/api/items/item-1", "/api/items/%2E", "/api/items/%2E%2E"],
        )

    def test_get_item_rejects_blank_non_string_and_invalid_unicode_ids_locally(
        self,
    ) -> None:
        session = FakeSession(FakeResponse({}))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        for item_id in (None, 42, "", "\t\u2003", "\ud800"):
            with self.subTest(item_id=repr(item_id)):
                with self.assertRaisesRegex(ApiError, "invalid item id"):
                    client.get_item(item_id)  # type: ignore[arg-type]

        self.assertEqual(session.calls, [])

    def test_get_item_rejects_malformed_or_mismatched_data(self) -> None:
        valid_item = {
            "id": "item-1",
            "name": "First item",
            "status": "active",
            "category": "core-service",
            "labels": ["featured"],
        }
        invalid_payloads: list[dict[str, Any]] = [
            {},
            {"data": None},
            {"data": []},
        ]

        for field in ("id", "name", "status", "category", "labels"):
            payload = {"data": copy.deepcopy(valid_item)}
            del payload["data"][field]
            invalid_payloads.append(payload)

        wrong_id = {"data": copy.deepcopy(valid_item)}
        wrong_id["data"]["id"] = "item-2"
        invalid_payloads.append(wrong_id)

        for field in ("name", "status", "category"):
            invalid_value = {"data": copy.deepcopy(valid_item)}
            invalid_value["data"][field] = 1
            invalid_payloads.append(invalid_value)

        invalid_labels = {"data": copy.deepcopy(valid_item)}
        invalid_labels["data"]["labels"] = ["featured", 1]
        invalid_payloads.append(invalid_labels)

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                session = FakeSession(FakeResponse(payload))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(
                    ApiError,
                    "GET /api/items/item-1 returned",
                ):
                    client.get_item("item-1")

    def test_get_item_preserves_transport_http_json_and_shape_errors(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/items/item-1 transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=404)),
                "GET /api/items/item-1 returned HTTP 404",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/items/item-1 returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/items/item-1 returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.get_item("item-1")


    def test_related_items_preserves_dot_segments_and_limit(self) -> None:
        urls = []

        class Recorder(requests.adapters.HTTPAdapter):
            def send(self, request, **kwargs):
                urls.append(request.url)
                response = requests.Response()
                response.status_code = 200
                response._content = b'{"data":[],"limit":3,"total":0}'
                return response

        with requests.Session() as session:
            session.mount("https://", Recorder())
            client = ApiClient("https://api.example.test", session=session)
            for item_id in (".", ".."):
                client.related_items(item_id, limit=3)
        self.assertEqual(urls, [
            "https://api.example.test/api/items/%2E/related?limit=3",
            "https://api.example.test/api/items/%2E%2E/related?limit=3",
        ])

    def test_related_items_preserves_ranked_and_additive_responses(self) -> None:
        category = {"type": "category", "value": "core"}
        label = {"type": "label", "value": "export", "extra": True}
        future = {"type": "future", "value": "export"}
        entries = [
            related_entry("z", [category, label, future]),
            related_entry("\U00010000", [category]),
            related_entry("\ue000", [label]),
        ]
        for options, data, total in (
            ({}, entries, 3),
            ({"limit": 1}, entries[:1], 3),
            ({"limit": 100}, [], 0),
        ):
            with self.subTest(options=options):
                limit = options.get("limit", 5)
                payload = {"total": total, "limit": limit, "data": data, "extra": 1}
                session = FakeSession(FakeResponse(copy.deepcopy(payload)))
                client = ApiClient("https://api.example.test", session=session)
                self.assertEqual(client.related_items("a/b?", **options), payload)
                self.assertEqual(session.calls, [
                    ("https://api.example.test/api/items/a%2Fb%3F/related", 5.0, {"limit": limit})
                ])

    def test_related_items_rejects_bad_inputs_before_http(self) -> None:
        session = FakeSession()
        client = ApiClient("https://api.example.test", session=session)
        for item_id in (None, 1, "", " \ufeff", "\ud800"):
            with self.subTest(item_id=item_id), self.assertRaises(ApiError):
                client.related_items(item_id)
        for limit in (None, True, 1.0, "5", 0, 101):
            with self.subTest(limit=limit), self.assertRaises(ApiError):
                client.related_items("target", limit=limit)
        self.assertEqual(session.calls, [])

    def test_related_items_rejects_inconsistent_envelopes(self) -> None:
        label = {"type": "label", "value": "export"}
        a = related_entry("a", [label])
        b = related_entry("b", [label])
        invalid = [
            {},
            {"data": [], "total": 0},
            {"data": [], "limit": 1},
            {"total": 0, "limit": 1},
            {"data": {}, "total": 0, "limit": 1},
            {"data": [], "total": -1, "limit": 1},
            {"data": [], "total": 1, "limit": 1},
            {"data": [a], "total": 0, "limit": 1},
            {"data": [a], "total": True, "limit": 1},
            {"data": [a], "total": 1.0, "limit": 1},
            {"data": [a], "total": 1, "limit": 2},
            {"data": [a], "total": 1, "limit": 1.0},
            {"data": [a], "total": 1, "limit": True},
            {"data": [a, b], "total": 2, "limit": 1},
        ]
        for payload in invalid:
            with self.subTest(payload=payload):
                session = FakeSession(FakeResponse(payload))
                client = ApiClient("https://api.example.test", session=session)
                with self.assertRaises(ApiError):
                    client.related_items("target", limit=1)

    def test_related_items_rejects_invalid_entries_and_order(self) -> None:
        label = {"type": "label", "value": "export"}
        a = related_entry("a", [label])
        b = related_entry("b", [label])
        two = related_entry("c", [label, {"type": "category", "value": "core"}])
        bad_lists = [
            [a, a], [b, a], [a, two], [None], [{}],
            [{"item": a["item"]}], [{"reasons": [label]}],
        ]
        for field in ("id", "name", "category", "status", "labels"):
            item = a["item"].copy()
            del item[field]
            bad_lists.append([{**a, "item": item}])
            bad_lists.append([{**a, "item": {**item, field: 1}}])
        bad_lists.append([{**a, "item": {**a["item"], "labels": ["export", 1]}}])
        for item_id in ("target", " "):
            bad_lists.append([related_entry(item_id, [label])])
        for reasons in (
            None, {}, [], [None], [{}], [label, {**label, "extra": True}],
            [{"value": "export"}], [{"type": "future"}],
            [{"type": " ", "value": "export"}], [{"type": 1, "value": ""}],
            [{"type": "future", "value": 1}], [{"type": "category", "value": "export"}],
            [{"type": "label", "value": "core"}],
        ):
            bad_lists.append([{**a, "reasons": reasons}])
        for data in bad_lists:
            with self.subTest(data=data):
                payload = {"data": data, "total": len(data), "limit": 5}
                session = FakeSession(FakeResponse(payload))
                client = ApiClient("https://api.example.test", session=session)
                with self.assertRaises(ApiError):
                    client.related_items("target")

    def test_related_capability_is_optional_and_checked_when_present(self) -> None:
        manifest = capability_manifest()
        client = ApiClient("https://api.example.test", session=FakeSession(FakeResponse(manifest)))
        self.assertEqual(client.capabilities(), manifest)
        limit = {
            "type": "integer", "cardinality": "single", "minimum": 1,
            "maximum": 100, "default": 5,
        }
        manifest["capabilities"].append({
            "id": "item-related", "method": "GET", "path": "/api/items/:id/related",
            "controls": {"limit": limit},
        })
        self.assertEqual(client.capabilities(), manifest)
        limit["default"] = 20
        with self.assertRaisesRegex(ApiError, "item-related"):
            client.capabilities()

    def test_get_items_returns_ordered_found_and_missing_partitions(self) -> None:
        response = batch_envelope(
            data=[{"id": "item-2", "name": "Second item"}, {"id": "item-1"}],
            missing=["missing"],
        )
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(
            client.get_items(["item-2", "missing", "item-1"]),
            response,
        )
        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items/batch",
                    5.0,
                    {"ids": "item-2,missing,item-1"},
                )
            ],
        )

    def test_get_items_accepts_all_known_and_all_missing_batches(self) -> None:
        for response, ids in (
            (
                batch_envelope(
                    data=[{"id": "item-1"}, {"id": "item-2"}],
                    missing=[],
                ),
                ["item-1", "item-2"],
            ),
            (
                batch_envelope(data=[], missing=["missing-a", "missing-b"]),
                ["missing-a", "missing-b"],
            ),
        ):
            with self.subTest(response=response):
                session = FakeSession(FakeResponse(response))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                self.assertEqual(client.get_items(ids), response)

    def test_invalid_batch_ids_fail_before_a_request(self) -> None:
        invalid_ids: tuple[Any, ...] = (
            None,
            (),
            "item-1",
            [],
            [""],
            ["item 1"],
            ["item-1", "item-1"],
            ["item-1", 1],
            ["item-1", "bad,id"],
            ["item-1"] * (MAX_BATCH_IDS + 1),
        )

        for ids in invalid_ids:
            with self.subTest(ids=ids):
                session = FakeSession(FakeResponse(batch_envelope()))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "invalid batch"):
                    client.get_items(ids)  # type: ignore[arg-type]

                self.assertEqual(session.calls, [])

    def test_get_items_rejects_malformed_or_inconsistent_partitions(self) -> None:
        requested_ids = ["item-2", "missing", "item-1"]
        invalid_responses = []

        missing_data = batch_envelope()
        del missing_data["data"]
        invalid_responses.append(missing_data)

        extra_field = batch_envelope()
        extra_field["extra"] = True
        invalid_responses.append(extra_field)

        invalid_item = batch_envelope(data=[{"name": "missing id"}], missing=["item-1", "item-2"])
        invalid_responses.append(invalid_item)

        unknown_item = batch_envelope(data=[{"id": "item-3"}], missing=["missing", "item-1"])
        invalid_responses.append(unknown_item)

        duplicate_item = batch_envelope(
            data=[{"id": "item-2"}, {"id": "item-2"}],
            missing=["missing", "item-1"],
        )
        invalid_responses.append(duplicate_item)

        unknown_missing = batch_envelope(
            data=[{"id": "item-2"}, {"id": "item-1"}],
            missing=["other"],
        )
        invalid_responses.append(unknown_missing)

        duplicate_missing = batch_envelope(
            data=[{"id": "item-2"}, {"id": "item-1"}],
            missing=["missing", "missing"],
        )
        invalid_responses.append(duplicate_missing)

        overlap = batch_envelope(data=[{"id": "item-2"}], missing=["item-2", "missing", "item-1"])
        invalid_responses.append(overlap)

        wrong_found_order = batch_envelope(
            data=[{"id": "item-1"}, {"id": "item-2"}],
            missing=["missing"],
        )
        invalid_responses.append(wrong_found_order)

        wrong_missing_order = batch_envelope(
            data=[{"id": "item-1"}],
            missing=["missing", "item-2"],
        )
        invalid_responses.append(wrong_missing_order)

        for response in invalid_responses:
            with self.subTest(response=response):
                session = FakeSession(FakeResponse(copy.deepcopy(response)))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "GET /api/items/batch returned"):
                    client.get_items(requested_ids)

    def test_get_items_preserves_transport_http_json_and_shape_errors(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/items/batch transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=422)),
                "GET /api/items/batch returned HTTP 422",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/items/batch returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/items/batch returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.get_items(["item-1"])

    def test_discover_items_transports_all_supported_query_controls(self) -> None:
        expected_query = {
            "status": "active",
            "category": "core-service",
            "label": "featured",
            "q": "first",
            "sort": "name",
            "order": "desc",
            "page": 1,
            "limit": 1,
        }
        response = collection_envelope(
            data=[
                {
                    "id": "item-1",
                    "name": "First item",
                    "status": "active",
                    "category": "core-service",
                    "labels": ["featured", "read-only"],
                }
            ],
            query=expected_query,
        )
        response["pagination"]["limit"] = 1
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(
            client.discover_items(
                status="active",
                category="core-service",
                label="featured",
                q="\ufeff FIRST \ufeff",
                sort="name",
                order="desc",
                page=1,
                limit=1,
            ),
            response,
        )
        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items",
                    5.0,
                    {
                        "status": "active",
                        "category": "core-service",
                        "label": "featured",
                        "q": "\ufeff FIRST \ufeff",
                        "sort": "name",
                        "order": "desc",
                        "page": 1,
                        "limit": 1,
                    },
                )
            ],
        )

    def test_discover_items_accepts_category_sort_and_validates_metadata(self) -> None:
        expected_query = {
            "status": "active",
            "category": None,
            "label": None,
            "q": "item",
            "sort": "category",
            "order": "desc",
            "page": 1,
            "limit": 1,
        }
        response = collection_envelope(
            data=[
                {
                    "id": "item-2",
                    "name": "Second item",
                    "status": "active",
                    "category": "support-service",
                    "labels": ["read-only", "support"],
                }
            ],
            query=expected_query,
        )
        response["pagination"].update(limit=1, total=2, totalPages=2)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(
            client.discover_items(
                status="active",
                q=" ITEM ",
                sort="category",
                order="desc",
                page=1,
                limit=1,
            ),
            response,
        )
        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items",
                    5.0,
                    {
                        "status": "active",
                        "q": " ITEM ",
                        "sort": "category",
                        "order": "desc",
                        "page": 1,
                        "limit": 1,
                    },
                )
            ],
        )

    def test_discover_items_filters_by_priority_and_preserves_additive_data(self) -> None:
        for priority in ("low", "normal", "high"):
            with self.subTest(priority=priority):
                response = collection_envelope(
                    data=[{"id": "item-1", "priority": priority, "owner": "team-a"}],
                    query={**LEGACY_QUERY, "status": "active", "priority": priority},
                )
                session = FakeSession(FakeResponse(copy.deepcopy(response)))
                client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

                self.assertEqual(
                    client.discover_items(
                        priority=UnhashableQueryString(priority),
                        status="active",
                    ),
                    response,
                )
                self.assertEqual(
                    session.calls,
                    [
                        (
                            "http://api.example.test/api/items",
                            5.0,
                            {
                                "status": "active",
                                "priority": priority,
                                "page": 1,
                                "limit": 20,
                            },
                        )
                    ],
                )
                self.assertIs(type(session.calls[0][2]["priority"]), str)

    def test_discover_items_accepts_an_empty_priority_result(self) -> None:
        response = collection_envelope(
            data=[],
            query={**LEGACY_QUERY, "priority": "normal"},
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(copy.deepcopy(response)))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(priority="normal"), response)

    def test_discover_items_keeps_the_provider_order_for_priority_sort(self) -> None:
        response = collection_envelope(
            data=[
                {"id": "item-2", "priority": "low"},
                {"id": "item-3", "priority": "normal"},
                {"id": "item-1", "priority": "high"},
            ],
            query={**LEGACY_QUERY, "sort": "priority", "order": "asc"},
        )
        response["pagination"]["total"] = 3
        session = FakeSession(FakeResponse(copy.deepcopy(response)))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(sort="priority"), response)
        self.assertEqual(
            session.calls[0][2],
            {"sort": "priority", "page": 1, "limit": 20},
        )

    def test_discover_items_requires_exact_priority_query_metadata(self) -> None:
        sorted_query = {**LEGACY_QUERY, "sort": "priority", "order": "asc"}
        cases = (
            ("missing filter", {"priority": "high"}, LEGACY_QUERY),
            (
                "different filter",
                {"priority": "high"},
                {**LEGACY_QUERY, "priority": "low"},
            ),
            (
                "null filter",
                {"priority": "high"},
                {**LEGACY_QUERY, "priority": None},
            ),
            (
                "unrequested filter with sort",
                {"sort": "priority"},
                {**sorted_query, "priority": None},
            ),
            ("missing sort", {"sort": "priority"}, LEGACY_QUERY),
            ("unrequested filter", {}, {**LEGACY_QUERY, "priority": None}),
        )
        for name, options, query in cases:
            with self.subTest(name=name):
                response = collection_envelope(
                    data=[{"id": "item-1", "priority": "high"}],
                    query=query,
                )
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(response)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "query metadata"):
                    client.discover_items(**options)  # type: ignore[arg-type]

    def test_discover_items_rejects_invalid_priorities_when_requested(self) -> None:
        requests_and_queries = (
            ({"priority": "high"}, {**LEGACY_QUERY, "priority": "high"}),
            (
                {"sort": "priority"},
                {**LEGACY_QUERY, "sort": "priority", "order": "asc"},
            ),
        )
        invalid_items = (
            {"id": "item-2"},
            {"id": "item-2", "priority": None},
            {"id": "item-2", "priority": "urgent"},
            {"id": "item-2", "priority": "HIGH"},
            {"id": "item-2", "priority": ["high"]},
        )
        cases = [
            (options, query, item)
            for options, query in requests_and_queries
            for item in invalid_items
        ]
        cases.append((*requests_and_queries[0], {"id": "item-2", "priority": "low"}))
        for options, query, item in cases:
            with self.subTest(options=options, item=item):
                response = collection_envelope(
                    data=[{"id": "item-1", "priority": "high"}, item],
                    query=query,
                )
                response["pagination"]["total"] = 2
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(response)),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "item priority"):
                    client.discover_items(**options)  # type: ignore[arg-type]

    def test_existing_discovery_calls_do_not_require_item_priority(self) -> None:
        for item in (
            {"id": "item-1"},
            {"id": "item-1", "priority": "high"},
            {"id": "item-1", "priority": "future-value"},
        ):
            for options, query in (
                ({}, LEGACY_QUERY),
                (
                    {"sort": "category"},
                    {**LEGACY_QUERY, "sort": "category", "order": "asc"},
                ),
            ):
                with self.subTest(item=item, options=options):
                    response = collection_envelope(data=[item], query=query)
                    session = FakeSession(FakeResponse(copy.deepcopy(response)))
                    client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

                    self.assertEqual(client.discover_items(**options), response)  # type: ignore[arg-type]
                    self.assertEqual(
                        session.calls[0][2],
                        {**options, "page": 1, "limit": 20},
                    )

    def test_discover_items_requests_an_envelope_with_pagination_defaults(self) -> None:
        response = collection_envelope()
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(), response)
        self.assertEqual(
            session.calls,
            [("http://api.example.test/api/items", 5.0, {"page": 1, "limit": 20})],
        )

    def test_item_facets_transports_supported_filters_and_validates_metadata(self) -> None:
        response = facet_envelope(
            total=1,
            by_label={"featured": 1, "read-only": 1},
            filters={
                "status": "active",
                "category": "core-service",
                "label": "featured",
                "q": "first",
            },
        )
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(
            client.item_facets(
                status="active",
                category="core-service",
                label="featured",
                q="\ufeff FIRST \ufeff",
            ),
            response,
        )
        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items/facets",
                    5.0,
                    {
                        "status": "active",
                        "category": "core-service",
                        "label": "featured",
                        "q": "\ufeff FIRST \ufeff",
                    },
                )
            ],
        )

    def test_item_facets_accepts_empty_and_multi_label_results(self) -> None:
        valid_responses = (
            facet_envelope(total=0, by_label={}),
            facet_envelope(
                total=2,
                by_label={"featured": 1, "read-only": 2, "support": 1},
            ),
            facet_envelope(
                total=2,
                by_label={"featured": 1, "read-only": 2, "support": 1},
                by_category={"core-service": 1, "support-service": 1},
                include_by_category=True,
            ),
        )

        for response in valid_responses:
            with self.subTest(response=response):
                session = FakeSession(FakeResponse(response))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                self.assertEqual(client.item_facets(), response)
                self.assertEqual(
                    session.calls,
                    [("http://api.example.test/api/items/facets", 5.0, {})],
                )

    def test_item_facets_preserves_additive_envelope_fields(self) -> None:
        response = facet_envelope(
            by_category={"core-service": 1, "support-service": 1},
            include_by_category=True,
        )
        response["provider"] = {"version": 1}
        response["data"]["futureAggregate"] = {"core-service": 1}
        response["filters"]["futureFilter"] = None
        session = FakeSession(FakeResponse(response))
        client = ApiClient(
            "http://api.example.test",
            session=session,  # type: ignore[arg-type]
        )

        self.assertEqual(client.item_facets(), response)

    def test_item_summary_transports_supported_filters_and_validates_insights(
        self,
    ) -> None:
        response = summary_envelope(
            total=1,
            by_status={"active": 1},
            by_category={"core-service": 1},
            global_total=2,
            filters={
                "status": "active",
                "category": "core-service",
                "label": "featured",
                "q": "first",
            },
        )
        session = FakeSession(FakeResponse(response))
        client = ApiClient(
            "http://api.example.test",
            session=session,  # type: ignore[arg-type]
        )

        self.assertEqual(
            client.item_summary(
                status="active",
                category="core-service",
                label="featured",
                q="\ufeff FIRST \ufeff",
            ),
            response,
        )
        self.assertEqual(
            session.calls,
            [
                (
                    "http://api.example.test/api/items/summary",
                    5.0,
                    {
                        "status": "active",
                        "category": "core-service",
                        "label": "featured",
                        "q": "\ufeff FIRST \ufeff",
                    },
                )
            ],
        )

    def test_item_summary_accepts_full_empty_and_additive_envelopes(self) -> None:
        full = summary_envelope()
        full["provider"] = {"version": 1}
        full["data"]["futureAggregate"] = {"active": 2}
        full["insights"]["futureInsight"] = True
        full["insights"]["filters"]["futureFilter"] = None

        empty = summary_envelope(
            total=0,
            by_status={},
            by_category={},
            global_total=2,
            filters={
                "status": None,
                "category": None,
                "label": None,
                "q": "missing",
            },
        )

        with_insight_status = summary_envelope()
        with_insight_status["insights"]["byStatus"] = {"active": 2}

        for response, options in (
            (full, {}),
            (empty, {"q": "missing"}),
            (with_insight_status, {}),
        ):
            with self.subTest(response=response):
                session = FakeSession(FakeResponse(response))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                self.assertEqual(client.item_summary(**options), response)

    def test_item_vocabulary_preserves_the_full_sorted_envelope(self) -> None:
        response = vocabulary_envelope()
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertIs(client.item_vocabulary(), response)
        self.assertEqual(
            session.calls,
            [("http://api.example.test/api/items/vocabulary", 5.0, None)],
        )

    def test_item_vocabulary_accepts_empty_arrays(self) -> None:
        response = vocabulary_envelope(statuses=[], categories=[], labels=[])
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(response)),  # type: ignore[arg-type]
        )

        self.assertIs(client.item_vocabulary(), response)

    def test_item_vocabulary_uses_javascript_ordinal_sorting(self) -> None:
        response = vocabulary_envelope(
            statuses=["a", "\U0001f600"],
            categories=["a", "\ue000"],
            labels=["A", "a"],
        )
        client = ApiClient(
            "http://api.example.test",
            session=FakeSession(FakeResponse(response)),  # type: ignore[arg-type]
        )

        self.assertIs(client.item_vocabulary(), response)

    def test_item_vocabulary_rejects_malformed_arrays_duplicates_and_order(self) -> None:
        invalid_responses = []

        missing_data = vocabulary_envelope()
        del missing_data["data"]
        invalid_responses.append(missing_data)

        extra_field = vocabulary_envelope()
        extra_field["provider"] = {"version": 1}
        invalid_responses.append(extra_field)

        incomplete_data = vocabulary_envelope()
        del incomplete_data["data"]["labels"]
        invalid_responses.append(incomplete_data)

        for name, values in (
            ("statuses", None),
            ("categories", ["core-service", 1]),
            ("labels", ["support", " "]),
            ("statuses", ["active", "active"]),
            ("categories", ["support-service", "core-service"]),
            ("labels", ["\ue000", "\U0001f600"]),
        ):
            response = vocabulary_envelope()
            response["data"][name] = values
            invalid_responses.append(response)

        for response in invalid_responses:
            with self.subTest(response=response):
                client = ApiClient(
                    "http://api.example.test",
                    session=FakeSession(FakeResponse(copy.deepcopy(response))),  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(
                    ApiError,
                    "GET /api/items/vocabulary returned",
                ):
                    client.item_vocabulary()

    def test_item_vocabulary_preserves_transport_http_json_and_shape_errors(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/items/vocabulary transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=422)),
                "GET /api/items/vocabulary returned HTTP 422",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/items/vocabulary returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/items/vocabulary returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.item_vocabulary()

    def test_discover_items_normalizes_string_subclasses_to_json_strings(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": "active",
                "category": "core-service",
                "label": "featured",
                "q": "first",
                "sort": "name",
                "order": "desc",
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(
            client.discover_items(
                status=QueryString("active"),
                category=QueryString("core-service"),
                label=QueryString("featured"),
                q=QueryString("FIRST"),
                sort=UnhashableQueryString("name"),
                order=UnhashableQueryString("desc"),
            ),
            response,
        )
        sent_params = session.calls[0][2]
        assert sent_params is not None
        self.assertTrue(all(type(value) in {str, int} for value in sent_params.values()))

    def test_discover_items_accepts_provider_unicode_case_normalization(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": None,
                "category": None,
                "label": None,
                "q": "\u1c8a",
                "sort": None,
                "order": None,
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(q="\u1c89"), response)

    def test_discover_items_accepts_contextual_provider_case_normalization(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": None,
                "category": None,
                "label": None,
                "q": "\u1c8a\u03c2",
                "sort": None,
                "order": None,
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(q="\u1c89\u03a3"), response)

    def test_discover_items_accepts_intermediate_provider_unicode_table(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": None,
                "category": None,
                "label": None,
                "q": "\u1c8a\U00016ea0",
                "sort": None,
                "order": None,
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(q="\u1c89\U00016ea0"), response)

    def test_discover_items_preserves_provider_final_sigma_boundaries(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": None,
                "category": None,
                "label": None,
                "q": "\u1c8a \u03c3",
                "sort": None,
                "order": None,
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(q="\u1c89 \u03a3"), response)

    def test_discover_items_tracks_provider_case_ignorable_additions(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": None,
                "category": None,
                "label": None,
                "q": "a\u0897\u03c2",
                "sort": None,
                "order": None,
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        self.assertEqual(client.discover_items(q="A\u0897\u03a3"), response)

    def test_discover_items_rejects_unrelated_unicode_query_metadata(self) -> None:
        response = collection_envelope(
            data=[],
            query={
                "status": None,
                "category": None,
                "label": None,
                "q": "wrong",
                "sort": None,
                "order": None,
                "page": 1,
                "limit": 20,
            },
        )
        response["pagination"].update(total=0, totalPages=0)
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        with self.assertRaisesRegex(ApiError, "query metadata"):
            client.discover_items(q="\u00e9")

        response["query"]["q"] = "x"
        session = FakeSession(FakeResponse(response))
        client = ApiClient("http://api.example.test", session=session)  # type: ignore[arg-type]

        with self.assertRaisesRegex(ApiError, "query metadata"):
            client.discover_items(q="\u0378")

    def test_invalid_discovery_options_fail_before_a_request(self) -> None:
        invalid_options = (
            {"label": "  "},
            {"label": "\ufeff"},
            {"label": MisleadingQueryString(" ")},
            {"q": ""},
            {"q": "\ud800"},
            {"priority": ""},
            {"priority": " high "},
            {"priority": "HIGH"},
            {"priority": "urgent"},
            {"priority": 1},
            {"priority": ["high"]},
            {"sort": "created"},
            {"sort": []},
            {"order": "descending"},
            {"order": {}},
            {"order": "asc"},
            {"page": 0},
            {"page": True},
            {"page": MAX_PAGE + 1},
            {"limit": 101},
        )

        for options in invalid_options:
            with self.subTest(options=options):
                session = FakeSession(FakeResponse(collection_envelope()))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "invalid discovery option"):
                    client.discover_items(**options)  # type: ignore[arg-type]

                self.assertEqual(session.calls, [])

    def test_invalid_and_unsupported_facet_options_fail_before_a_request(self) -> None:
        invalid_options = (
            {"status": ""},
            {"category": "  "},
            {"label": "\ufeff"},
            {"q": "\ud800"},
            {"status": 1},
        )

        for options in invalid_options:
            with self.subTest(options=options):
                session = FakeSession(FakeResponse(facet_envelope()))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "invalid facet option"):
                    client.item_facets(**options)  # type: ignore[arg-type]

                self.assertEqual(session.calls, [])

    def test_invalid_and_unsupported_summary_options_fail_before_a_request(
        self,
    ) -> None:
        invalid_options = (
            {"status": ""},
            {"category": "  "},
            {"label": "\ufeff"},
            {"q": "\ud800"},
            {"status": 1},
        )

        for options in invalid_options:
            with self.subTest(options=options):
                session = FakeSession(FakeResponse(summary_envelope()))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "invalid summary option"):
                    client.item_summary(**options)  # type: ignore[arg-type]

                self.assertEqual(session.calls, [])

        for options in ({"sort": "name"}, {"page": 1}, {"limit": 20}):
            with self.subTest(options=options):
                session = FakeSession(FakeResponse(summary_envelope()))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaises(TypeError):
                    client.item_summary(**options)  # type: ignore[arg-type]

                self.assertEqual(session.calls, [])

        for options in ({"sort": "name"}, {"page": 1}, {"limit": 20}):
            with self.subTest(options=options):
                session = FakeSession(FakeResponse(facet_envelope()))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaises(TypeError):
                    client.item_facets(**options)  # type: ignore[arg-type]

                self.assertEqual(session.calls, [])

    def test_discover_items_rejects_incomplete_or_inconsistent_envelopes(self) -> None:
        invalid_envelopes = []

        missing_query = collection_envelope()
        del missing_query["query"]
        invalid_envelopes.append(missing_query)

        non_object_item = collection_envelope()
        non_object_item["data"] = ["item-1"]
        invalid_envelopes.append(non_object_item)

        drifted_query = collection_envelope()
        drifted_query["query"]["label"] = "unexpected"
        invalid_envelopes.append(drifted_query)

        boolean_page = collection_envelope()
        boolean_page["query"]["page"] = True
        invalid_envelopes.append(boolean_page)

        inconsistent_total = collection_envelope()
        inconsistent_total["pagination"]["totalPages"] = 2
        invalid_envelopes.append(inconsistent_total)

        for envelope in invalid_envelopes:
            with self.subTest(envelope=envelope):
                session = FakeSession(FakeResponse(copy.deepcopy(envelope)))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "GET /api/items returned"):
                    client.discover_items()

    def test_item_facets_rejects_incomplete_or_invalid_envelopes(self) -> None:
        invalid_envelopes = []

        missing_filters = facet_envelope()
        del missing_filters["filters"]
        invalid_envelopes.append(missing_filters)

        incomplete_data = facet_envelope()
        del incomplete_data["data"]["byLabel"]
        invalid_envelopes.append(incomplete_data)

        boolean_total = facet_envelope()
        boolean_total["data"]["total"] = True
        invalid_envelopes.append(boolean_total)

        invalid_count = facet_envelope()
        invalid_count["data"]["byLabel"]["featured"] = 0
        invalid_envelopes.append(invalid_count)

        boolean_count = facet_envelope()
        boolean_count["data"]["byLabel"]["featured"] = True
        invalid_envelopes.append(boolean_count)

        count_above_total = facet_envelope(
            total=1,
            by_label={"featured": 2},
        )
        invalid_envelopes.append(count_above_total)

        counts_below_total = facet_envelope(
            total=2,
            by_label={"featured": 1},
        )
        invalid_envelopes.append(counts_below_total)

        labels_for_zero_matches = facet_envelope(
            total=0,
            by_label={"featured": 1},
        )
        invalid_envelopes.append(labels_for_zero_matches)

        invalid_category_map = facet_envelope(
            by_category=None,
            include_by_category=True,
        )
        invalid_envelopes.append(invalid_category_map)

        blank_category = facet_envelope(
            by_category={" ": 2},
            include_by_category=True,
        )
        invalid_envelopes.append(blank_category)

        boolean_category_count = facet_envelope(
            by_category={"core-service": True},  # type: ignore[dict-item]
            include_by_category=True,
        )
        invalid_envelopes.append(boolean_category_count)

        zero_category_count = facet_envelope(
            by_category={"core-service": 0},
            include_by_category=True,
        )
        invalid_envelopes.append(zero_category_count)

        negative_category_count = facet_envelope(
            by_category={"core-service": -1},
            include_by_category=True,
        )
        invalid_envelopes.append(negative_category_count)

        category_counts_above_total = facet_envelope(
            total=1,
            by_label={"featured": 1},
            by_category={"core-service": 2},
            include_by_category=True,
        )
        invalid_envelopes.append(category_counts_above_total)

        category_counts_below_total = facet_envelope(
            by_category={"core-service": 1},
            include_by_category=True,
        )
        invalid_envelopes.append(category_counts_below_total)

        categories_for_zero_matches = facet_envelope(
            total=0,
            by_label={},
            by_category={"core-service": 1},
            include_by_category=True,
        )
        invalid_envelopes.append(categories_for_zero_matches)

        incomplete_filters = facet_envelope()
        del incomplete_filters["filters"]["category"]
        invalid_envelopes.append(incomplete_filters)

        drifted_filters = facet_envelope()
        drifted_filters["filters"]["label"] = "unexpected"
        invalid_envelopes.append(drifted_filters)

        for envelope in invalid_envelopes:
            with self.subTest(envelope=envelope):
                session = FakeSession(FakeResponse(copy.deepcopy(envelope)))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, "GET /api/items/facets returned"):
                    client.item_facets()

        missing_requested_label = facet_envelope(
            total=1,
            by_label={"read-only": 1},
            filters={
                "status": None,
                "category": None,
                "label": "featured",
                "q": None,
            },
        )
        session = FakeSession(FakeResponse(missing_requested_label))
        client = ApiClient(
            "http://api.example.test",
            session=session,  # type: ignore[arg-type]
        )

        with self.assertRaisesRegex(ApiError, "inconsistent with the request"):
            client.item_facets(label="featured")

        category_mismatch = facet_envelope(
            by_category={"core-service": 1, "support-service": 1},
            include_by_category=True,
            filters={
                "status": None,
                "category": "core-service",
                "label": None,
                "q": None,
            },
        )
        session = FakeSession(FakeResponse(category_mismatch))
        client = ApiClient(
            "http://api.example.test",
            session=session,  # type: ignore[arg-type]
        )

        with self.assertRaisesRegex(ApiError, "inconsistent with the request"):
            client.item_facets(category="core-service")

    def test_item_facets_preserves_transport_http_json_and_shape_errors(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/items/facets transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=422)),
                "GET /api/items/facets returned HTTP 422",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/items/facets returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/items/facets returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.item_facets()

    def test_item_summary_rejects_incomplete_or_inconsistent_envelopes(self) -> None:
        invalid_envelopes = []

        missing_insights = summary_envelope()
        del missing_insights["insights"]
        invalid_envelopes.append(missing_insights)

        incomplete_data = summary_envelope()
        del incomplete_data["data"]["byCategory"]
        invalid_envelopes.append(incomplete_data)

        boolean_total = summary_envelope()
        boolean_total["data"]["total"] = True
        invalid_envelopes.append(boolean_total)

        negative_count = summary_envelope()
        negative_count["data"]["byStatus"]["active"] = -1
        invalid_envelopes.append(negative_count)

        inconsistent_status_total = summary_envelope()
        inconsistent_status_total["data"]["byStatus"]["active"] = 1
        invalid_envelopes.append(inconsistent_status_total)

        inconsistent_category_total = summary_envelope()
        inconsistent_category_total["data"]["byCategory"] = {"core-service": 1}
        invalid_envelopes.append(inconsistent_category_total)

        inconsistent_matching = summary_envelope(matching=1)
        invalid_envelopes.append(inconsistent_matching)

        global_below_matching = summary_envelope(global_total=1)
        invalid_envelopes.append(global_below_matching)

        incomplete_filters = summary_envelope()
        del incomplete_filters["insights"]["filters"]["label"]
        invalid_envelopes.append(incomplete_filters)

        for envelope in invalid_envelopes:
            with self.subTest(envelope=envelope):
                session = FakeSession(FakeResponse(copy.deepcopy(envelope)))
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(
                    ApiError,
                    "GET /api/items/summary returned",
                ):
                    client.item_summary()

        drifted_filters = summary_envelope(
            total=1,
            by_status={"active": 1},
            by_category={"core-service": 1},
            filters={
                "status": "unexpected",
                "category": None,
                "label": None,
                "q": None,
            },
        )
        session = FakeSession(FakeResponse(drifted_filters))
        client = ApiClient(
            "http://api.example.test",
            session=session,  # type: ignore[arg-type]
        )

        with self.assertRaisesRegex(ApiError, "does not match the request"):
            client.item_summary(status="active")

    def test_item_summary_preserves_transport_http_json_and_shape_errors(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/items/summary transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=422)),
                "GET /api/items/summary returned HTTP 422",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/items/summary returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/items/summary returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.item_summary()

    def test_transport_http_json_and_top_level_shape_errors_are_distinct(self) -> None:
        cases = (
            (
                FakeSession(error=requests.ConnectionError("offline")),
                "GET /api/items transport failed",
            ),
            (
                FakeSession(FakeResponse({}, status_code=422)),
                "GET /api/items returned HTTP 422",
            ),
            (
                FakeSession(FakeResponse({}, json_error=ValueError("bad json"))),
                "GET /api/items returned invalid JSON",
            ),
            (
                FakeSession(FakeResponse([])),
                "GET /api/items returned a non-object JSON payload",
            ),
        )

        for session, message in cases:
            with self.subTest(message=message):
                client = ApiClient(
                    "http://api.example.test",
                    session=session,  # type: ignore[arg-type]
                )

                with self.assertRaisesRegex(ApiError, message):
                    client.discover_items()


if __name__ == "__main__":
    unittest.main()
