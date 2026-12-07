import orjson

from zerver.lib.test_classes import ZulipTestCase


class WebAppManifestTest(ZulipTestCase):
    def test_manifest_without_login(self) -> None:
        # Browsers fetch the manifest without cookies.
        result = self.client_get("/manifest.webmanifest")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result["Content-Type"], "application/manifest+json")

        manifest = orjson.loads(result.content)
        self.assertEqual(manifest["name"], "Uway Chat")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")

        icons = {
            (icon["sizes"], icon.get("purpose", "any")): icon["src"] for icon in manifest["icons"]
        }
        self.assertTrue(
            icons[("512x512", "maskable")].endswith(
                "/static/images/logo/uway-chat-icon-maskable-512x512.png"
            )
        )
        self.assertTrue(
            icons[("512x512", "any")].endswith("/static/images/logo/zulip-icon-512x512.png")
        )

    def test_manifest_rejects_post(self) -> None:
        result = self.client_post("/manifest.webmanifest")
        self.assertEqual(result.status_code, 405)
