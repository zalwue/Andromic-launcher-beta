"""Tests for Andromic 3.0: 1.8.9+ support, version channels, Java selection, and UI cleanup."""
import json
import py_compile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from andromic.core import command, config, constants, java, loaders, paths, versions


class Version189AndChannelsTests(unittest.TestCase):
    def setUp(self):
        self.manifest = [
            {"id": "26w02a", "type": "snapshot"},
            {"id": "1.21.4", "type": "release"},
            {"id": "1.21.4-rc1", "type": "snapshot"},
            {"id": "1.21.4-pre1", "type": "snapshot"},
            {"id": "24w45a", "type": "snapshot"},
            {"id": "1.20.4", "type": "release"},
            {"id": "1.16.5", "type": "release"},
            {"id": "1.12.2", "type": "release"},
            {"id": "1.8.9", "type": "release"},
            {"id": "1.8.8", "type": "release"},
            {"id": "1.7.10", "type": "release"},
            {"id": "b1.7.3", "type": "old_beta"},
            {"id": "a1.2.6", "type": "old_alpha"},
        ]

    def test_min_version_is_1_8_9(self):
        self.assertEqual(constants.MIN_VERSION, "1.8.9")
        stable = versions.selectable_ids(self.manifest, channel="stable")
        self.assertIn("1.8.9", stable)
        self.assertIn("1.12.2", stable)
        self.assertIn("1.21.4", stable)
        self.assertNotIn("1.8.8", stable)
        self.assertNotIn("1.7.10", stable)

    def test_channel_filtering(self):
        self.assertEqual(
            versions.selectable_ids(self.manifest, channel="stable"),
            ["1.21.4", "1.20.4", "1.16.5", "1.12.2", "1.8.9"],
        )
        self.assertEqual(
            versions.selectable_ids(self.manifest, channel="snapshots"),
            ["26w02a", "24w45a"],
        )
        self.assertEqual(
            versions.selectable_ids(self.manifest, channel="pre_release"),
            ["1.21.4-rc1", "1.21.4-pre1"],
        )
        self.assertEqual(
            versions.selectable_ids(self.manifest, channel="experimental"),
            ["b1.7.3", "a1.2.6"],
        )
        all_ids = versions.selectable_ids(self.manifest, channel="all")
        self.assertIn("1.8.9", all_ids)
        self.assertIn("26w02a", all_ids)
        self.assertIn("1.21.4-pre1", all_ids)
        self.assertIn("b1.7.3", all_ids)
        self.assertNotIn("1.8.8", all_ids)

    def test_nonexistent_27_0_not_in_official_list(self):
        for ch in constants.VERSION_CHANNELS:
            self.assertNotIn("27.0", versions.selectable_ids(self.manifest, channel=ch))
        self.assertFalse(versions.is_official_version("27.0", self.manifest))
        self.assertTrue(versions.is_custom_test_version("27.0", self.manifest))

    def test_189_inherits_from_merges_minecraft_arguments_and_child_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp)
            (vdir / "1.8.9").mkdir()
            (vdir / "1.8.9-OptiFine_HD_U_M5").mkdir()
            (vdir / "1.8.9" / "1.8.9.json").write_text(json.dumps({
                "id": "1.8.9",
                "type": "release",
                "mainClass": "net.minecraft.client.main.Main",
                "minecraftArguments": "--username ${auth_player_name} --version ${version_name} --gameDir ${game_directory} --assetsDir ${assets_root} --assetIndex ${assets_index_name} --uuid ${auth_uuid} --accessToken ${auth_access_token} --userProperties ${user_properties} --userType ${user_type}",
                "libraries": [{"name": "com.mojang:realms:1.7.59"}],
            }), "utf-8")
            (vdir / "1.8.9-OptiFine_HD_U_M5" / "1.8.9-OptiFine_HD_U_M5.json").write_text(json.dumps({
                "id": "1.8.9-OptiFine_HD_U_M5",
                "inheritsFrom": "1.8.9",
                "mainClass": "net.minecraft.launchwrapper.Launch",
                "libraries": [{"name": "optifine:OptiFine:1.8.9_HD_U_M5"}],
                "arguments": {"game": ["--tweakClass", "optifine.OptiFineTweaker"], "jvm": []},
            }), "utf-8")

            with patch.object(versions, "VERSIONS", vdir):
                merged = versions.load_version("1.8.9-OptiFine_HD_U_M5")

            self.assertEqual(merged["_root"], "1.8.9")
            self.assertIn("arguments", merged)
            self.assertIn("--username", merged["arguments"]["game"])
            self.assertIn("--tweakClass", merged["arguments"]["game"])

            cmd = command.build_command(
                merged, "1.8.9-OptiFine_HD_U_M5", "java", {"ram": 2048},
                "Steve", Path(tmp) / "inst", [str(Path(tmp) / "client.jar")],
                Path(tmp) / "natives", "1.8",
            )
            self.assertTrue(any(a.startswith("-Djava.library.path=") for a in cmd))
            self.assertIn("-cp", cmd)
            self.assertIn("net.minecraft.launchwrapper.Launch", cmd)
            self.assertIn("--tweakClass", cmd)
            self.assertIn("Steve", cmd)


class JavaSelectionAndLoaderCompatTests(unittest.TestCase):
    def test_java_major_for_old_new_and_snapshots(self):
        self.assertEqual(java.guess_major("1.8.9"), 8)
        self.assertEqual(java.guess_major("1.12.2"), 8)
        self.assertEqual(java.guess_major("1.16.5"), 8)
        self.assertEqual(java.guess_major("1.17.1"), 17)
        self.assertEqual(java.guess_major("1.20.4"), 17)
        self.assertEqual(java.guess_major("1.20.5"), 21)
        self.assertEqual(java.guess_major("1.21.4"), 21)
        self.assertEqual(java.guess_major("26.1"), 25)
        self.assertEqual(java.guess_major("27.0"), 25)
        self.assertEqual(java.guess_major("15w14a"), 8)
        self.assertEqual(java.guess_major("21w19a"), 17)
        self.assertEqual(java.guess_major("24w14a"), 21)
        self.assertEqual(java.guess_major("26w01a"), 25)

    def test_recommended_java_major_prefers_manifest_metadata(self):
        self.assertEqual(java.recommended_java_major({"id": "1.8.9", "javaVersion": {"majorVersion": 8}}), 8)
        self.assertEqual(java.recommended_java_major({"id": "1.21.4", "javaVersion": {"majorVersion": 21}}), 21)
        self.assertEqual(java.recommended_java_major({"id": "1.8.9"}), 8)

    def test_no_fake_loader_compatibility_for_1_8_9(self):
        self.assertEqual(loaders.loader_versions("Fabric", "1.8.9"), [])
        self.assertEqual(loaders.loader_versions("Quilt", "1.8.9"), [])
        self.assertEqual(loaders.loader_versions("NeoForge", "1.8.9"), [])
        self.assertEqual(loaders.loader_versions("NeoForge", "1.19.2"), [])


class LiquidGlassRemovalAndConfigTests(unittest.TestCase):
    def test_no_liquid_glass_module_or_references_in_ui(self):
        root = Path(__file__).resolve().parents[1]
        self.assertFalse((root / "andromic" / "ui" / "glass.py").exists())
        ui_dir = root / "andromic" / "ui"
        for py_file in ui_dir.rglob("*.py"):
            content = py_file.read_text("utf-8")
            self.assertNotIn("QGraphicsBlurEffect", content, str(py_file))
            self.assertNotIn("QGraphicsDropShadowEffect", content, str(py_file))
            self.assertNotIn("WA_TranslucentBackground", content, str(py_file))
            self.assertNotIn("apply_system_backdrop", content, str(py_file))

    def test_all_python_files_compile(self):
        root = Path(__file__).resolve().parents[1]
        for py_file in list((root / "andromic").rglob("*.py")) + list((root / "tests").rglob("*.py")):
            py_compile.compile(str(py_file), doraise=True)

    def test_legacy_settings_preserved_on_migration(self):
        legacy = {
            "ram": 6144,
            "java_path": "/opt/jdk-8/bin/java",
            "lang": "ru",
            "instances": [{"name": "Old189", "mc": "1.8.9", "loader": "Vanilla", "lv": ""}],
            "instance": "Old189",
            "accounts": [{"id": "acc1", "nick": "Tester", "type": "offline", "slim": False}],
            "account": "acc1",
            "frosted_glass": True,
        }
        migrated = config.migrate_config(dict(legacy))
        self.assertEqual(migrated["ram"], 6144)
        self.assertEqual(migrated["java_path"], "/opt/jdk-8/bin/java")
        self.assertEqual(migrated["instances"][0]["mc"], "1.8.9")
        self.assertEqual(migrated["account"], "acc1")
