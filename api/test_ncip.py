"""Tests unitaires du serveur NCIP (Z39.83) — sans base réelle.

Valident le parseur defusedxml insensible à l'espace de noms, les builders XML
NCIP namespacés, le routage des messages et les réponses Problem. Les handlers
qui touchent la base sont testés via une connexion factice (FakeConn) qui rejoue
des lignes canned — aucune base ni automate requis.

Usage : depuis le container API,
    docker exec quadrisigb-api python -m unittest test_ncip.py
"""
import unittest
import xml.etree.ElementTree as ET

from routers import ncip_router as N

NS = N.NCIP_NS


def _wrap(inner_xml: str) -> bytes:
    return (
        f'<NCIPMessage xmlns="{NS}" version="x">{inner_xml}</NCIPMessage>'
    ).encode()


class FakeCursor:
    """Curseur factice : renvoie des lignes scriptées selon l'ordre des execute."""
    def __init__(self, rows):
        self._rows = list(rows)
        self._last = None

    def execute(self, sql, params=None):
        self._last = self._rows.pop(0) if self._rows else None

    def fetchone(self):
        return self._last

    def close(self):
        pass


class FakeConn:
    def __init__(self, rows):
        self._rows = rows

    def cursor(self):
        return FakeCursor(self._rows)


class TestParserHelpers(unittest.TestCase):
    def test_localname_strips_namespace(self):
        self.assertEqual(N._localname(f"{{{NS}}}CheckOutItem"), "CheckOutItem")
        self.assertEqual(N._localname("PlainTag"), "PlainTag")

    def test_text_path_ignores_namespace(self):
        root = ET.fromstring(_wrap(
            "<CheckOutItem><UserId><UserIdentifierValue>C1</UserIdentifierValue></UserId>"
            "<ItemId><ItemIdentifierValue>B1</ItemIdentifierValue></ItemId></CheckOutItem>"
        ).decode())
        msg = list(root)[0]
        self.assertEqual(N._text(msg, "UserId", "UserIdentifierValue"), "C1")
        self.assertEqual(N._text(msg, "ItemId", "ItemIdentifierValue"), "B1")
        self.assertIsNone(N._text(msg, "UserId", "Absent"))


class TestBuilders(unittest.TestCase):
    def test_problem_is_namespaced(self):
        resp = N._problem("CheckOutItem", "Check Out Not Allowed", "quota", "B1")
        root = N._message_root(resp)
        xml = N._serialize(root)
        parsed = ET.fromstring(xml)
        self.assertEqual(parsed.tag, f"{{{NS}}}NCIPMessage")
        self.assertEqual(N._localname(list(parsed)[0].tag), "CheckOutItemResponse")
        self.assertEqual(N._text(list(parsed)[0], "Problem", "ProblemType"), "Check Out Not Allowed")
        self.assertEqual(N._text(list(parsed)[0], "Problem", "ProblemValue"), "B1")


class TestDispatchRouting(unittest.TestCase):
    def test_invalid_xml(self):
        out = N.dispatch(b"<not closed", FakeConn([]))
        self.assertIn(b"Invalid Message Syntax", out)

    def test_bad_root(self):
        out = N.dispatch(b'<Foo/>', FakeConn([]))
        self.assertIn(b"Invalid Message Syntax", out)

    def test_unsupported_service(self):
        out = N.dispatch(_wrap("<AcceptItem/>"), FakeConn([]))
        self.assertIn(b"Unsupported Service", out)
        self.assertIn(b"AcceptItemResponse", out)

    def test_lookup_user_missing_id(self):
        out = N.dispatch(_wrap("<LookupUser/>"), FakeConn([]))
        self.assertIn(b"Needed Data Missing", out)

    def test_lookup_user_unknown(self):
        # _resolve_usager renvoie None (première ligne canned = None)
        out = N.dispatch(_wrap(
            "<LookupUser><UserId><UserIdentifierValue>X</UserIdentifierValue></UserId></LookupUser>"
        ), FakeConn([None]))
        self.assertIn(b"Unknown User", out)

    def test_lookup_user_ok(self):
        # rows : _resolve_usager, COUNT prets, COUNT resas
        rows = [
            (7, "U0007", "Durand", "Marie", 1, None, 0),  # usager actif
            (3,),  # nb_prets
            (1,),  # nb_resas
        ]
        out = N.dispatch(_wrap(
            "<LookupUser><UserId><UserIdentifierValue>U0007</UserIdentifierValue></UserId></LookupUser>"
        ), FakeConn(rows))
        parsed = ET.fromstring(out)
        msg = list(parsed)[0]
        self.assertEqual(N._localname(msg.tag), "LookupUserResponse")
        self.assertEqual(N._text(msg, "UserId", "UserIdentifierValue"), "U0007")
        self.assertEqual(
            N._text(msg, "UserOptionalFields", "NameInformation",
                    "PersonalNameInformation", "StructuredPersonalUserName", "Surname"),
            "Durand",
        )
        self.assertEqual(N._text(msg, "UserOptionalFields", "LoanedItemsCount"), "3")


if __name__ == "__main__":
    unittest.main()
