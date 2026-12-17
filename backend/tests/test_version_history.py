"""Version numbers and field diffs for requirements and blueprints."""

from backend.services.version_diff import field_diff, line_diff


def _changes(lines):
    return [(line["type"], line["text"]) for line in lines if line["type"] != "unchanged"]


def test_lines_that_look_like_diff_headers_are_kept():
    before = ["SELECT 1;", "-- old note", "keep"]
    after = ["SELECT 1;", "++ new note", "keep", "@@ marker"]
    assert _changes(line_diff(before, after)) == [
        ("removed", "-- old note"),
        ("added", "++ new note"),
        ("added", "@@ marker"),
    ]


def test_acceptance_criteria_are_diffed_item_by_item():
    fields = field_diff(
        {"acceptance_criteria": ["When A, the system shall B.", "export should be fast"]},
        {"acceptance_criteria": ["When A, the system shall B.", "When asked, the system shall export within 2 s."]},
    )
    [entry] = fields
    assert entry["changed"] is True
    assert _changes(entry["lines_diff"]) == [
        ("removed", "export should be fast"),
        ("added", "When asked, the system shall export within 2 s."),
    ]


def test_added_and_removed_fields():
    fields = {f["field"]: f for f in field_diff({"title": "Old", "gone": "x"}, {"title": "Old", "description": "New\ntext"})}
    assert fields["title"]["changed"] is False
    assert fields["title"]["lines_diff"] == []
    assert _changes(fields["gone"]["lines_diff"]) == [("removed", "x")]
    assert _changes(fields["description"]["lines_diff"]) == [("added", "New"), ("added", "text")]


def test_values_without_a_line_form_get_no_line_diff():
    [entry] = field_diff({"meta": {"a": 1}}, {"meta": {"a": 2}})
    assert entry["changed"] is True
    assert "lines_diff" not in entry


def test_non_object_snapshots_are_treated_as_empty():
    assert field_diff([], None) == []


def test_requirement_versions_number_and_diff(client, auth, project):
    base = f"/projects/{project['id']}/requirements"
    created = client.post(
        base,
        json={"title": "Export", "description": "-- draft", "acceptance_criteria": ["export should be fast"]},
        headers=auth,
    ).json()
    for criteria in (["When asked, the system shall export a CSV."], ["When asked, the system shall export a PDF."]):
        updated = client.put(
            f"{base}/{created['id']}",
            json={"title": "Export", "description": "final", "acceptance_criteria": criteria},
            headers=auth,
        )
        assert updated.status_code == 200, updated.text

    versions = client.get(f"/versions/requirement/{created['id']}", headers=auth).json()
    assert [v["version_number"] for v in versions] == [3, 2, 1]

    diff = client.get(f"/versions/requirement/{created['id']}/diff?v1=1&v2=3", headers=auth)
    assert diff.status_code == 200, diff.text
    fields = {f["field"]: f for f in diff.json()["fields"]}
    assert ("removed", "-- draft") in _changes(fields["description"]["lines_diff"])
    assert _changes(fields["acceptance_criteria"]["lines_diff"]) == [
        ("removed", "export should be fast"),
        ("added", "When asked, the system shall export a PDF."),
    ]
