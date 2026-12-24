"""Placeholder cards for crawled screens are safe to render as markup."""

import xml.etree.ElementTree as ET

from backend.services.simulator_service import _placeholder_svg


def test_a_crawled_route_and_title_cannot_inject_markup():
    route = '/<img src=x onerror="alert(1)">'
    root = ET.fromstring(_placeholder_svg(route, "Fish & Chips"))

    # The route and title stay text inside the card, with no element of their own.
    assert {el.tag.split("}")[1] for el in root.iter()} == {"svg", "rect", "text", "circle"}
    assert [el.text for el in root.iter() if el.tag.endswith("text")] == [route, "Fish & Chips"]
