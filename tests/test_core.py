"""Behavioral regression tests for reading Roblox XML without touching inputs."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from rbx_asset_check.core import ScanError, scan_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def item(value: str, *, name: str = "Example", class_name: str = "Sound",
         property_name: str = "SoundId", xml_type: str = "ContentId",
         child: str = "url") -> str:
    if xml_type == "string":
        property_value = escape(value)
    else:
        property_value = f"<{child}>{escape(value)}</{child}>"
    return (
        f"<Item class={quoteattr(class_name)}>"
        f"<Properties><string name=\"Name\">{escape(name)}</string>"
        f"<{xml_type} name={quoteattr(property_name)}>{property_value}</{xml_type}>"
        "</Properties></Item>"
    )


class CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, text: str, *, filename: str = "place.rbxlx",
              encoding: str = "utf-8") -> Path:
        path = self.root / filename
        path.write_text(text, encoding=encoding)
        return path

    def scan(self, items: str):
        return scan_file(self.write(f'<roblox version="4">{items}</roblox>'))

    def test_numeric_ids_are_recognized_across_supported_forms(self) -> None:
        values = (
            "rbxassetid://123456789",
            "https://www.roblox.com/asset/?id=123456789",
            "http://www.roblox.com/asset/?id=123456789",
            "https://assetdelivery.roblox.com/v1/asset?id=123456789",
            "123456789",
        )
        for value in values:
            with self.subTest(value=value):
                result = self.scan(item(value))
                self.assertEqual(len(result.references), 1)
                self.assertEqual(result.references[0].asset_id, "123456789")
                self.assertFalse(any(f.severity == "error" for f in result.findings))

    def test_large_asset_ids_keep_full_string_precision(self) -> None:
        asset_id = "900719925474099312345"
        result = self.scan(item(f"rbxassetid://{asset_id}"))
        self.assertEqual(result.references[0].asset_id, asset_id)
        self.assertIsInstance(result.references[0].asset_id, str)

    def test_recognized_malformed_ids_are_errors(self) -> None:
        for value in ("rbxassetid://-2", "rbxassetid://1.5", "rbxassetid://abc",
                      "rbxassetid://12trailing", "rbxassetid://"):
            with self.subTest(value=value):
                result = self.scan(item(value))
                self.assertTrue(any(f.severity == "error" for f in result.findings))
                self.assertIsNone(result.references[0].asset_id)

    def test_zero_placeholder_is_a_warning(self) -> None:
        result = self.scan(item("rbxassetid://0"))
        self.assertTrue(any(f.severity == "warning" for f in result.findings))
        self.assertFalse(any(f.severity == "error" for f in result.findings))
        self.assertIsNone(result.references[0].asset_id)

    def test_reuse_is_inventory_not_an_error(self) -> None:
        result = self.scan(item("rbxassetid://42", name="First") +
                           item("rbxassetid://42", name="Second"))
        self.assertEqual([r.asset_id for r in result.references], ["42", "42"])
        self.assertFalse(any(f.severity in ("error", "warning") for f in result.findings))

    def test_explicit_empty_is_info_but_absent_optional_fields_are_ignored(self) -> None:
        result = self.scan(
            '<Item class="ImageLabel"><Properties><string name="Name">Empty</string>'
            '<ContentId name="Image"><null/></ContentId></Properties></Item>'
            '<Item class="ImageLabel"><Properties><string name="Name">Omitted</string>'
            '</Properties></Item>'
        )
        self.assertEqual(len(result.references), 1)
        self.assertEqual(result.references[0].raw_value, "")
        self.assertTrue(result.findings)
        self.assertTrue(all(f.severity == "info" for f in result.findings))

    def test_builtin_and_thumbnail_uris_are_not_broken_asset_errors(self) -> None:
        values = (
            "rbxasset://textures/face.png",
            "rbxgameasset://Images/Logo",
            "rbxthumb://type=AvatarHeadShot&id=42&w=150&h=150",
        )
        for value in values:
            with self.subTest(value=value):
                result = self.scan(item(value))
                self.assertEqual(len(result.references), 1)
                self.assertFalse(any(f.severity == "error" for f in result.findings))
                self.assertIsNone(result.references[0].asset_id)

    def test_temporary_asset_warns_about_portability(self) -> None:
        result = self.scan(item("rbxtemp://preview.png"))
        self.assertTrue(any(f.severity == "warning" for f in result.findings))
        self.assertFalse(any(f.severity == "error" for f in result.findings))

    def test_unknown_external_content_is_not_claimed_to_be_broken(self) -> None:
        result = self.scan(item("https://example.test/unknown.png"))
        self.assertEqual(len(result.references), 1)
        self.assertFalse(any(f.severity == "error" for f in result.findings))
        self.assertIsNone(result.references[0].asset_id)

    def test_asset_host_lookalike_does_not_create_a_trusted_asset_id(self) -> None:
        result = self.scan(item("https://www.roblox.com.evil.example/asset/?id=123"))
        self.assertIsNone(result.references[0].asset_id)

    def test_nested_names_are_retained_without_running_script_source(self) -> None:
        nested = (
            '<Item class="Folder"><Properties><string name="Name">Ätna &amp; Fire</string>'
            '</Properties>' + item("rbxassetid://42", name="Blast <V>") +
            '<Item class="Script"><Properties><string name="Name">Script</string>'
            '<ProtectedString name="Source">print("rbxassetid://99")</ProtectedString>'
            '</Properties></Item></Item>'
        )
        result = self.scan(nested)
        self.assertEqual(result.instance_count, 3)
        self.assertEqual(len(result.references), 1)
        self.assertIn("Ätna & Fire", result.references[0].instance_path)
        self.assertIn("Blast <V>", result.references[0].instance_path)

    def test_known_asset_property_can_be_serialized_as_string(self) -> None:
        result = self.scan(item("rbxassetid://42", class_name="Animation",
                                property_name="AnimationId", xml_type="string"))
        self.assertEqual(result.references[0].asset_id, "42")

    def test_modern_content_uri_and_opaque_reference_are_retained(self) -> None:
        result = self.scan(
            item("rbxassetid://42", class_name="Decal", property_name="ColorMapContent",
                 xml_type="Content", child="uri") +
            item("RBX_EDITABLE_IMAGE", class_name="Decal", property_name="ColorMapContent",
                 xml_type="Content", child="Ref")
        )
        self.assertEqual(len(result.references), 2)
        self.assertEqual(result.references[0].asset_id, "42")
        self.assertIsNone(result.references[1].asset_id)
        self.assertTrue(result.findings)
        self.assertFalse(any(f.severity == "error" for f in result.findings))

    def test_unknown_content_serialization_is_retained_and_reported(self) -> None:
        result = self.scan(item("future-data", xml_type="Content", child="futureVariant"))
        self.assertEqual(len(result.references), 1)
        self.assertTrue(result.findings)
        self.assertIsNone(result.references[0].asset_id)

    def test_utf16_xml_and_source_bytes_are_preserved(self) -> None:
        xml = '<?xml version="1.0" encoding="utf-16"?><roblox version="4">' + \
              item("rbxassetid://42", name="爆発") + "</roblox>"
        path = self.write(xml, encoding="utf-16")
        before = path.read_bytes()
        result = scan_file(path)
        self.assertEqual(result.references[0].asset_id, "42")
        self.assertEqual(path.read_bytes(), before)

    def test_invalid_non_roblox_and_truncated_documents_fail(self) -> None:
        for xml in ("<not-roblox/>", "<roblox><Item>", "this is not XML"):
            with self.subTest(xml=xml), self.assertRaises(ScanError):
                scan_file(self.write(xml))

    def test_binary_exports_fail_with_actionable_message(self) -> None:
        path = self.root / "binary.rbxl"
        path.write_bytes(b"<roblox!\x89\xff\r\n\x1a\n")
        with self.assertRaises(ScanError) as error:
            scan_file(path)
        self.assertIn("rbxlx", str(error.exception).lower())

    def test_dtd_is_rejected_in_utf8_and_utf16(self) -> None:
        for encoding in ("utf-8", "utf-16"):
            xml = (
                f'<?xml version="1.0" encoding="{encoding}"?>'
                '<!DOCTYPE roblox [<!ENTITY fake "rbxassetid://42">]>'
                '<roblox version="4"><Item class="Sound"><Properties>'
                '<ContentId name="SoundId"><url>&fake;</url></ContentId>'
                '</Properties></Item></roblox>'
            )
            with self.subTest(encoding=encoding), self.assertRaises(ScanError):
                scan_file(self.write(xml, encoding=encoding))

    def test_deep_instance_hierarchy_does_not_use_python_recursion(self) -> None:
        depth = 1100
        start = '<Item class="Folder"><Properties><string name="Name">Nested</string></Properties>'
        xml = '<roblox version="4">' + start * depth + item("rbxassetid://42") + \
              "</Item>" * depth + "</roblox>"
        result = scan_file(self.write(xml))
        self.assertEqual(result.instance_count, depth + 1)
        self.assertEqual(result.references[0].asset_id, "42")

    def test_original_demo_has_expected_inventory(self) -> None:
        result = scan_file(PROJECT_ROOT / "examples" / "demo.rbxlx")
        self.assertEqual(result.instance_count, 10)
        self.assertEqual(len(result.references), 8)
        self.assertEqual({r.asset_id for r in result.references if r.asset_id},
                         {"123456789", "987654321"})
        self.assertEqual(sum(f.severity == "error" for f in result.findings), 1)
        self.assertGreaterEqual(sum(f.severity == "warning" for f in result.findings), 2)


if __name__ == "__main__":
    unittest.main()
