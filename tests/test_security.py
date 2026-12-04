"""Security unit tests for Andromic Launcher 3.0."""
import http.server
import json
import ssl
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from andromic.core import assets, command, constants, customization, java, libraries, net, paths, reporter


class _TamperedHandler(http.server.BaseHTTPRequestHandler):
    payload = b"tampered-binary-payload"

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def log_message(self, *_args):
        pass


class SecurityTests(unittest.TestCase):
    def test_tampered_sha1_and_sha256_hashes_are_blocked(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _TamperedHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "client.jar"
                with self.assertRaises(net.ChecksumMismatch):
                    net.download(
                        f"http://127.0.0.1:{port}/client.jar",
                        dest,
                        sha1="0" * 40,
                        retries=1,
                    )
                self.assertFalse(dest.exists())
                self.assertFalse(dest.with_name("client.jar.part").exists())

                with self.assertRaises(net.ChecksumMismatch):
                    net.download(
                        f"http://127.0.0.1:{port}/client.jar",
                        dest,
                        sha256="f" * 64,
                        retries=1,
                    )
                self.assertFalse(dest.exists())
        finally:
            server.shutdown()
            server.server_close()

    def test_assets_require_valid_sha1_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "indexes").mkdir(parents=True, exist_ok=True)
            idx_path = Path(tmp) / "indexes" / "1.8.json"
            idx_path.write_text(json.dumps({
                "objects": {"evil.ogg": {"hash": "not-a-valid-sha1", "size": 10}}
            }), "utf-8")
            with patch.object(assets, "ASSETS", Path(tmp)), \
                 patch.object(assets, "download", return_value=idx_path):
                with self.assertRaises(ValueError):
                    assets.install_assets({
                        "assetIndex": {"id": "1.8", "url": "https://piston-meta.mojang.com/1.8.json"}
                    }, reporter.Reporter())

    def test_path_traversal_blocked_in_safe_path_and_extractors(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "game"
            base.mkdir()
            for bad in ("../../Windows/System32/cmd.exe", "../escape.txt", "/etc/passwd", "a\x00b"):
                with self.assertRaises(ValueError):
                    paths.safe_path(base, bad)

            # Zip Slip blocked in Java archive extractor
            evil_zip = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../../outside.txt", "pwned")
            with self.assertRaises(ValueError):
                java._safe_extract_zip(evil_zip, base)
            self.assertFalse((Path(tmp) / "outside.txt").exists())

            # Path traversal blocked in library resolution
            with self.assertRaises(ValueError):
                libraries.lib_files({
                    "name": "evil:pkg:1.0",
                    "downloads": {"artifact": {"path": "../../evil.jar", "url": "https://libraries.minecraft.net/x.jar"}},
                })

    def test_dangerous_jvm_args_and_command_injection_blocked(self):
        for bad_args in (
            "-XX:OnOutOfMemoryError=calc.exe",
            "-XX:OnError=\"rm -rf /\"",
            "-javaagent:/tmp/evil.jar",
            "-agentpath:/tmp/evil.so",
            "-agentlib:jdwp=transport=dt_socket",
            "-Xmx2G; whoami",
            "-Xmx2G && id",
            "-Dfoo=$(id)",
            "-Dfoo=bar\n-Dbar=baz",
        ):
            with self.assertRaises(ValueError, msg=f"Should block: {bad_args}"):
                command.sanitize_jvm_args(bad_args)

        safe = command.sanitize_jvm_args('-XX:+UnlockExperimentalVMOptions -Dfoo="hello world"')
        self.assertEqual(safe, ["-XX:+UnlockExperimentalVMOptions", "-Dfoo=hello world"])

        with self.assertRaises(ValueError):
            command.build_command(
                {"mainClass": "net.minecraft.client.main.Main", "minecraftArguments": "--username ${auth_player_name}"},
                "1.8.9", "java", {"ram": 2048, "jvm_args": "-javaagent:/tmp/evil.jar"},
                "Steve", Path("/tmp/game"), ["/tmp/client.jar"], Path("/tmp/natives"), "1.8",
            )

    def test_url_allowlist_and_strict_ssl_context(self):
        ctx = net.strict_ssl_context()
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)

        # Untrusted domains and insecure schemes must be blocked
        for bad_url in (
            "file:///etc/passwd",
            "ftp://example.com/file.jar",
            "http://piston-meta.mojang.com/mc/game/version_manifest_v2.json",
            "https://evil.example.com/payload.jar",
            "https://mojang.com.evil.org/payload.jar",
        ):
            with self.assertRaises(ValueError, msg=f"Should reject URL: {bad_url}"):
                net.validate_url(bad_url, allow_local=True, allowed_domains=constants.OFFICIAL_DOMAINS)

        for ok_url in (
            "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",
            "https://resources.download.minecraft.net/ab/abcdef",
            "https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml",
            "https://meta.fabricmc.net/v2/versions/loader/1.21.4",
            "https://api.adoptium.net/v3/assets/latest/21/hotspot",
        ):
            self.assertEqual(
                net.validate_url(ok_url, allow_local=True, allowed_domains=constants.OFFICIAL_DOMAINS),
                ok_url,
            )

    def test_tokens_masked_in_logs_and_stripped_from_customization(self):
        masked = reporter.mask_secrets(
            'Auth ok --accessToken super_secret_token_123 "clientToken": "abc987" Bearer my.jwt.tok'
        )
        self.assertNotIn("super_secret_token_123", masked)
        self.assertNotIn("abc987", masked)
        self.assertNotIn("my.jwt.tok", masked)
        self.assertIn("***", masked)

        exported = customization.export_theme({
            "preset": "andromic",
            "theme": "dark",
            "accent_color": "#6AA8FF",
            "accessToken": "leak-me",
            "clientToken": "leak-me-2",
            "password": "secret",
        })
        self.assertNotIn("leak-me", exported)
        self.assertNotIn("password", exported)
