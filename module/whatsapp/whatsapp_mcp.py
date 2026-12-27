"""MCP-Server «whatsapp»: übergibt an den Server von whatsapp-mcp (eigene Python-Umgebung, siehe bruecke.py), mit Port und Datenbank dieser Brücke."""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bruecke as B  # noqa: E402

if __name__ == "__main__":
    if not B.installiert():
        sys.exit("WhatsApp-Brücke nicht installiert: module/whatsapp/installieren.sh")
    os.environ.update(WHATSAPP_API_URL=B.API, WHATSAPP_DB_PATH=os.path.join(B.SPEICHER, "messages.db"),
                      WHATSMEOW_DB_PATH=os.path.join(B.SPEICHER, "whatsapp.db"))
    os.execv(B.MCP_PYTHON, [B.MCP_PYTHON, os.path.join(B.MCP_ORDNER, "main.py")])
