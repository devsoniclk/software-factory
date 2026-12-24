"""The blueprint DSL parser: declared nodes and the references between them."""

from backend.services.blueprint_parser import parse_dsl

DSL = """## Component: Auth_Service
**Depends on:** #User_Store, `Session_Token`, @Use_JWT

## Component: User_Store
**Technology:** SQLite

## Model: Session_Token
**Fields:** id (UUID)

## ADR: @Use_JWT
**Decision:** JWT tokens
"""


def test_references_with_underscores_resolve_to_their_nodes():
    parsed = parse_dsl(DSL, "p1", "b1")
    node_ids = {n["id"] for n in parsed["nodes"]}
    targets = {e["target_id"] for e in parsed["edges"]}

    assert targets == {
        "p1:component:user-store",
        "p1:model:session-token",
        "p1:adr:use-jwt",
    }
    assert targets <= node_ids
    assert parsed["unresolved"] == []


def test_a_reference_to_an_undeclared_node_is_unresolved():
    parsed = parse_dsl("## Component: Api\n**Depends on:** #Cache\n", "p1", "b1")
    assert parsed["unresolved"] == ["p1:component:cache"]
