"""Codex-Läufe über fremden Text: kein weiterer MCP-Server aus der Codex-Konfiguration bleibt eingeschaltet."""
import os, sys, tempfile, unittest

import umgebung  # noqa: F401
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wissen"))
import llm


class FremdeServer(unittest.TestCase):
    def lesen(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "config.toml")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            return llm.fremde_server(p)

    def test_alle_ausser_wissen(self):
        self.assertEqual(self.lesen('[mcp_servers.wissen]\ncommand="a"\n[mcp_servers.hub]\ncommand="b"\n'), ["hub", "node_repl"])

    def test_ohne_datei(self):
        self.assertEqual(llm.fremde_server("/gibt/es/nicht.toml"), ["node_repl"])

    def test_unklares_bricht_ab(self):
        for text in ('[mcp_servers."a.b"]\ncommand="a"\n', "kein toml ["):
            with self.assertRaises(ValueError):
                self.lesen(text)


if __name__ == "__main__":
    unittest.main()
