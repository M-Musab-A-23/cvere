"""No endpoint returns password hashes, token hashes or session data (OWASP A01, A02).

Two checks. This file walks every response schema in the OpenAPI document, following every
$ref, and fails on a property that names a secret. The schema only covers routes that declare a
response model, so conftest.py also scans the body of every JSON response any test receives
(`_no_secrets_in_responses`); the last two tests here show that scan works.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.main import app

from .conftest import SECRET_KEYS, secret_findings


def response_schemas(document: dict) -> list[tuple[str, dict]]:
    """(where, schema) for every schema a response can contain, $refs followed."""
    components = document.get("components", {}).get("schemas", {})
    found, seen = [], set()

    def walk(schema, where):
        if isinstance(schema, dict):
            ref = schema.get("$ref")
            if ref:
                name = ref.rsplit("/", 1)[-1]
                if name not in seen:
                    seen.add(name)
                    walk(components[name], name)
                return
            found.append((where, schema))
            for key, value in schema.items():
                if key == "properties":
                    for prop, sub in value.items():
                        walk(sub, f"{where}.{prop}")
                elif isinstance(value, dict | list):
                    walk(value, where)
        elif isinstance(schema, list):
            for item in schema:
                walk(item, where)

    for path, methods in document["paths"].items():
        for method, operation in methods.items():
            for status, response in operation.get("responses", {}).items():
                for content in response.get("content", {}).values():
                    walk(content.get("schema", {}), f"{method.upper()} {path} {status}")
    return found


def forbidden_properties(document: dict) -> list[str]:
    bad = []
    for where, schema in response_schemas(document):
        for prop in schema.get("properties", {}):
            name = prop.lower()
            if name in SECRET_KEYS or name.endswith("_hash"):
                bad.append(f"{where}.{prop}")
    return bad


def test_no_response_schema_names_a_secret():
    document = app.openapi()
    assert len(response_schemas(document)) > 50  # the walk reaches the real schemas
    assert forbidden_properties(document) == []


def test_the_schema_check_finds_a_leaking_model():
    from pydantic import BaseModel

    class Leaky(BaseModel):
        id: int
        password_hash: str

    class Wrapper(BaseModel):
        items: list[Leaky]

    leaky = FastAPI()

    @leaky.get("/users", response_model=Wrapper)
    def users():
        return {"items": []}

    assert forbidden_properties(leaky.openapi()) == ["Leaky.password_hash"]


def test_the_user_schemas_carry_no_password():
    document = app.openapi()
    user = document["components"]["schemas"]["UserOut"]["properties"]
    assert "password_hash" not in user and "must_change_password" in user


@pytest.mark.parametrize(
    "body, found",
    [
        ({"id": 1, "token_hash": "ab"}, ["$.token_hash"]),
        ({"user": {"sessions": []}}, ["$.user.sessions"]),
        ([{"note": "$argon2id$v=19$m=65536"}], ["$[0].note (a password hash)"]),
        ({"one_time_password": "shown once", "must_change_password": True}, []),
    ],
)
def test_secret_findings(body, found):
    assert secret_findings(body) == found


def test_every_test_response_is_scanned():
    leaky = FastAPI()

    @leaky.get("/me")
    def me():
        return {"email": "a@example.com", "password_hash": "$argon2id$..."}

    with pytest.raises(AssertionError, match="secret data in the response"):
        TestClient(leaky).get("/me")
