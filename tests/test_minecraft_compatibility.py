"""Offline regression tests for version coverage and CI failure detection."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import minecraft_compatibility as compatibility


def build(number=1, channel="STABLE"):
    return {
        "id": number,
        "channel": channel,
        "downloads": {
            "server:default": {
                "url": "https://fill-data.papermc.io/server.jar",
                "checksums": {"sha256": "a" * 64},
            }
        },
    }


class MatrixTests(unittest.TestCase):
    def test_bounds_and_pre_releases(self):
        for version in (
            "1.21.1",
            "1.21.10",
            "1.21.11",
            "26.1.1",
            "26.1.2",
            "26.2",
            "26.3",
        ):
            with self.subTest(version=version):
                self.assertTrue(compatibility.in_range(version))

        for version in (
            "1.21",
            "1.20.6",
            "26.4",
            "26.3.1",
            "26.2-beta",
            "26.1-alpha",
            "26.3-rc-1",
            "26.3-pre1",
            "26w01a",
        ):
            with self.subTest(version=version):
                self.assertFalse(compatibility.in_range(version))

    @patch.object(compatibility, "request_json")
    def test_discovery_includes_all_available_patch_releases_for_both_platforms(
        self, request
    ):
        def response(url):
            if url.endswith("/paper"):
                return {
                    "versions": {
                        "1.21": ["1.21.11", "1.21.10", "1.21.1", "1.21"],
                        "26.3": ["26.3", "26.3-rc-1"],
                    }
                }

            if url.endswith("/folia"):
                return {"versions": {"1.21": ["1.21.11"], "26.3": ["26.3"]}}

            return [build()]

        request.side_effect = response
        rows = compatibility.discover()["include"]

        self.assertEqual(
            [(r["project"], r["minecraft"]) for r in rows],
            [
                ("paper", "1.21.1"),
                ("paper", "1.21.10"),
                ("paper", "1.21.11"),
                ("paper", "26.3"),
                ("folia", "1.21.11"),
                ("folia", "26.3"),
            ],
        )

        self.assertEqual(
            [r["java"] for r in rows], ["21", "21", "21", "25", "21", "25"]
        )

    @patch.object(
        compatibility,
        "request_json",
        return_value=[build(11, "ALPHA"), build(10), build(9)],
    )
    def test_prefers_stable_build_without_changing_minecraft_version(self, request):
        self.assertEqual(compatibility.select_build("paper", "26.3")["build"], 10)

    @patch.object(
        compatibility,
        "request_json",
        return_value=[build(9, "ALPHA"), build(8, "BETA")],
    )
    def test_excludes_versions_without_stable_builds(self, request):
        self.assertIsNone(compatibility.select_build("folia", "26.2"))

    @patch.object(compatibility, "request_json", return_value=[])
    def test_missing_build_is_failure_instead_of_silent_skip(self, request):
        with self.assertRaises(ValueError):
            compatibility.select_build("paper", "26.3")

    @patch.object(compatibility, "request_json", side_effect=OSError("unavailable"))
    def test_metadata_failure_stops_discovery(self, request):
        with self.assertRaises(OSError):
            compatibility.discover()

    @patch.object(compatibility, "request_json")
    def test_invalid_checksum_rejected(self, request):
        broken = build()
        broken["downloads"]["server:default"]["checksums"]["sha256"] = "bad"
        request.return_value = [broken]
        with self.assertRaises(ValueError):
            compatibility.select_build("paper", "26.3")


class RunnerTests(unittest.TestCase):
    def simulate(self, result, returncode=0):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plugin = root / "probe.jar"
            with zipfile.ZipFile(plugin, "w") as jar:
                jar.writestr("settings.yml", "check-for-updates: true")

            directory = root / "server"
            process = Mock(returncode=returncode)
            process.poll.return_value = None if result else returncode

            def start(*args, **kwargs):
                if result is not None:
                    output = (
                        directory
                        / "plugins/AliienItemBlacklistCompatibility/result.json"
                    )
                    output.parent.mkdir()
                    result.setdefault(
                        "checks",
                        dict.fromkeys(
                            ("enabled", "command", "blocked", "allowed"), True
                        ),
                    )
                    output.write_text(json.dumps(result))
                return process

            with (
                patch.object(compatibility, "download_server"),
                patch.object(compatibility.subprocess, "Popen", side_effect=start),
            ):
                compatibility.run_server(
                    {"minecraft": "26.3", "project": "paper"},
                    plugin,
                    plugin,
                    directory,
                    "java",
                    1,
                )

    def test_accepts_completed_probe_on_expected_runtime(self):
        self.simulate({"success": True, "minecraft": "26.3", "folia": False})

    def test_rejects_missing_result_wrong_runtime_wrong_platform_and_nonzero_exit(self):
        for result, code in [
            (None, 0),
            ({"success": True, "minecraft": "26.3", "folia": False, "checks": {}}, 0),
            ({"success": False}, 0),
            ({"success": True, "minecraft": "1.21.1", "folia": False}, 0),
            ({"success": True, "minecraft": "26.3", "folia": True}, 0),
            ({"success": True, "minecraft": "26.3", "folia": False}, 1),
        ]:
            with (
                self.subTest(result=result, code=code),
                self.assertRaises(RuntimeError),
            ):
                self.simulate(result, code)


if __name__ == "__main__":
    unittest.main()
