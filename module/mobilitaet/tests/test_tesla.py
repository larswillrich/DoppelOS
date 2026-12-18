"""MCP "tesla" ohne Netz: erfundene Antworten."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # Modulordner; Kern und anschluesse/ hängt umgebung.py ein
import tesla_api as T  # noqa: E402
import tesla_mcp as S  # noqa: E402

VIN = "X" * 17


class Tesla(unittest.TestCase):
    def test_status_in_kilometern(self):
        d = {"response": {"charge_state": {"battery_level": 80, "battery_range": 200, "timestamp": 1797000000000},
                          "vehicle_state": {"odometer": 1000, "tpms_pressure_fl": 2.9, "locked": False}, "climate_state": None}}
        with mock.patch.object(S.t, "holen", return_value=d):
            s = S.fahrzeugstatus(VIN)
        self.assertEqual((s["akku_prozent"], s["reichweite_km"], s["kilometerstand"], s["verriegelt"], s["reifendruck_bar"]),
                         (80, 321.9, 1609.3, False, {"fl": 2.9}))
        self.assertNotIn("innen_grad", s)

    def test_schlafendes_auto(self):
        with mock.patch.object(S.t, "holen", side_effect=T.TeslaFehler("x", 408)), self.assertRaisesRegex(ValueError, "schläft"):
            S.fahrzeugstatus(VIN, live=True)

    def test_refresh_token_wird_ersetzt(self):
        g = {"client": {"id": "c", "secret": "s"}, "token": {"refresh_token": "alt"}}
        with mock.patch.object(T, "_geheim_lesen", lambda n, d: g[n]), mock.patch.object(T, "_geheim_schreiben", lambda n, w, d: g.update({n: w})), \
                mock.patch.object(T, "_token", return_value={"access_token": "a", "refresh_token": "neu", "expires_in": 100000}) as tk:
            x = T.Tesla()
            self.assertEqual((x.token(), x.token()), ("a", "a"))
        self.assertEqual((tk.call_count, g["token"]["refresh_token"]), (1, "neu"))


if __name__ == "__main__":
    unittest.main()
