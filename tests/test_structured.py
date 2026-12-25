"""Shared JSON/XML parsing tests for files and structured helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pymorph.sources import DATA_EXTENSIONS, load_table
from pymorph.structured import json_to_table, unique_headers, xml_to_table
from pymorph.table import StepError


class UniqueHeadersTests(unittest.TestCase):
    def test_clean_duplicates_and_blanks(self):
        self.assertEqual(unique_headers(["a", "b", "a", "a_2", None, "  "]), ["a", "b", "a_2", "a_2_2", "Column 5", "Column 6"])


class JsonTableTests(unittest.TestCase):
    def test_wrapper_and_single_object(self):
        table = json_to_table({"rows": [{"a": 1}, {"a": 2, "b": "x"}]})
        self.assertEqual(table.columns, ["a", "b"])
        self.assertEqual(table.rows, [[1, None], [2, "x"]])
        solo = json_to_table({"id": 1, "name": "Ada"})
        self.assertEqual(solo.columns, ["id", "name"])
        self.assertEqual(solo.rows, [[1, "Ada"]])

    def test_scalar_list_uses_value_column(self):
        table = json_to_table([1, "two", True, None])
        self.assertEqual(table.columns, ["value"])
        self.assertEqual(table.rows, [[1], ["two"], [True], [None]])

    def test_records_path_and_flatten(self):
        payload = {
            "data": {
                "items": [
                    {"id": 1, "meta": {"x": 1, "deep": {"y": True}}, "tags": ["a", "b"]},
                    {"id": 2, "meta": {"x": 2, "deep": {}}},
                ]
            }
        }
        flat = json_to_table(payload, "data.items", flatten=True)
        self.assertEqual(flat.columns, ["id", "meta.x", "meta.deep.y", "tags", "meta.deep"])
        self.assertEqual(flat.rows, [[1, 1, True, '["a","b"]', None], [2, 2, None, None, "{}"]])

        plain = json_to_table(payload, "$.data.items", flatten=False)
        self.assertEqual(plain.columns, ["id", "meta", "tags"])
        self.assertEqual(plain.rows[0], [1, '{"x":1,"deep":{"y":true}}', '["a","b"]'])

    def test_bracket_index_path(self):
        payload = {"data": {"items": [{"rows": [{"v": 1}, {"v": 2}]}]}}
        table = json_to_table(payload, "data.items[0].rows")
        self.assertEqual(table.columns, ["v"])
        self.assertEqual(table.rows, [[1], [2]])

    def test_json_errors(self):
        with self.assertRaisesRegex(StepError, "was not found"):
            json_to_table({"data": {}}, "data.items")
        with self.assertRaisesRegex(StepError, "list index"):
            json_to_table({"data": [1]}, "data.first")
        with self.assertRaisesRegex(StepError, "past the end"):
            json_to_table({"data": [1]}, "data[4]")
        with self.assertRaisesRegex(StepError, "plain value"):
            json_to_table({"data": 5}, "data.items")
        with self.assertRaisesRegex(StepError, "no records"):
            json_to_table([])
        with self.assertRaisesRegex(StepError, "must be objects"):
            json_to_table([{"a": 1}, 2])
        with self.assertRaisesRegex(StepError, "not a list or object"):
            json_to_table("text")
        with self.assertRaisesRegex(StepError, "no fields"):
            json_to_table([{}])


class XmlTableTests(unittest.TestCase):
    XML = (
        '<?xml version="1.0"?>'
        '<orders xmlns="urn:shop">'
        '<order id="1"><customer><name>Ann</name></customer><items><item>a</item><item>b</item></items><amount>12.50</amount></order>'
        '<order id="2"><customer><name>Bob</name></customer></order>'
        "</orders>"
    )

    def test_auto_repeated_rows_namespaces_attributes_and_flattening(self):
        table = xml_to_table(self.XML)
        self.assertEqual(table.columns, ["@id", "customer.name", "items.item", "amount"])
        self.assertEqual(table.rows, [["1", "Ann", '["a","b"]', "12.50"], ["2", "Bob", None, None]])

    def test_row_paths(self):
        for path in ("orders/order", "/orders/order", "//order", "*/order"):
            table = xml_to_table(self.XML, path)
            self.assertEqual(table.columns, ["@id", "customer.name", "items.item", "amount"], path)
            self.assertEqual(len(table.rows), 2, path)

    def test_single_root_and_value_rows(self):
        solo = xml_to_table('<order id="9"><name>Zed</name></order>')
        self.assertEqual(solo.columns, ["@id", "name"])
        self.assertEqual(solo.rows, [["9", "Zed"]])
        values = xml_to_table("<items><item>1</item><item>2</item></items>")
        self.assertEqual(values.columns, ["value"])
        self.assertEqual(values.rows, [["1"], ["2"]])

    def test_repeated_structured_children_stay_as_json(self):
        table = xml_to_table('<rows><row><line sku="a">2</line><line sku="b">3</line></row></rows>', "row")
        self.assertEqual(table.columns, ["line"])
        self.assertEqual(table.rows, [['[{"@sku":"a","value":"2"},{"@sku":"b","value":"3"}]']])

    def test_xml_errors(self):
        with self.assertRaisesRegex(StepError, "No XML elements match"):
            xml_to_table(self.XML, "orders/invoice")
        with self.assertRaisesRegex(StepError, "Invalid XML"):
            xml_to_table("<a><b></a>")


class SourceFileFormatTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def test_xml_extension_is_supported_for_auto_detection(self):
        self.assertIn(".xml", DATA_EXTENSIONS)
        path = self.tmp / "orders.xml"
        path.write_text(XmlTableTests.XML, encoding="utf-8")
        table = load_table(str(path), {"format": "auto"}, str(self.tmp))
        self.assertEqual(table.columns, ["@id", "customer.name", "items.item", "amount"])
        by_path = load_table("orders.xml", {"format": "xml", "row_path": "order"}, str(self.tmp))
        self.assertEqual(len(by_path.rows), 2)

    def test_json_file_record_path_and_flatten(self):
        path = self.tmp / "nested.json"
        path.write_text('{"data":{"items":[{"id":1,"meta":{"x":2},"tags":["a"]}]}}', encoding="utf-8")
        plain = load_table("nested.json", {"format": "auto"}, str(self.tmp))
        self.assertEqual(plain.columns, ["data"])
        self.assertEqual(plain.rows, [['{"items":[{"id":1,"meta":{"x":2},"tags":["a"]}]}']])
        selected = load_table("nested.json", {"record_path": "data.items", "flatten": True}, str(self.tmp))
        self.assertEqual(selected.columns, ["id", "meta.x", "tags"])
        self.assertEqual(selected.rows, [[1, 2, '["a"]']])

    def test_invalid_xml_file_message_has_file_name(self):
        path = self.tmp / "bad.xml"
        path.write_text("<a><b></a>", encoding="utf-8")
        with self.assertRaisesRegex(StepError, r"Invalid XML.*bad\.xml"):
            load_table("bad.xml", {"format": "auto"}, str(self.tmp))


if __name__ == "__main__":
    unittest.main()
