"""WebKiosk + SSO CAS self-service.

Tests légers sans base : config Webkiosk (validation PEM), présence des routes
CAS self-service.

Usage : docker exec quadrisigb-api python -m unittest test_webkiosk_cas_c4
"""
import inspect
import unittest


class TestWebkioskConfig(unittest.TestCase):
    def test_route_config(self):
        from routers.webkiosk_router import router, WebkioskConfigIn
        paths = {r.path for r in router.routes}
        self.assertIn("/api/webkiosk/config", paths)
        # clé optionnelle (vide = conserver)
        self.assertIsNone(WebkioskConfigIn(webkiosk_url="https://x").webkiosk_public_key)

    def test_validation_pem(self):
        from routers.webkiosk_router import webkiosk_config
        src = inspect.getsource(webkiosk_config)
        self.assertIn("load_pem_public_key", src)
        self.assertIn("http", src)  # validation du schéma d'URL


class TestCasSelfService(unittest.TestCase):
    def test_crud_services(self):
        from routers.cas_router import router
        paths = {(tuple(sorted(r.methods)), r.path) for r in router.routes if hasattr(r, "methods")}
        flat = {p for _, p in paths}
        self.assertIn("/api/cas/services", flat)
        self.assertIn("/api/cas/services/{sid}", flat)


if __name__ == "__main__":
    unittest.main()
