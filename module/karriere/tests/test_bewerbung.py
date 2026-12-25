"""Bewerbungen mit erfundenem Lebenslauf (Lea-Marie Muster); Chrome wird nicht gestartet."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import copy, datetime, json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bewerbung as B  # noqa: E402

CV = {"fileName": "CV_Muster", "person": {"name": "Lea-Marie Muster", "tagline": {"en": "Data", "de": "Daten"}},
      "contact": [{"text": "lea@example.org"}, {"text": {"en": "Main St 1,<br>Bern", "de": "Hauptstr. 1,<br>Bern"}}], "personal": [], "education": [],
      "profile": {"en": ["Engineer with 8 years in <b>Kubernetes</b> &amp; Python"], "de": ["Ingenieurin"]},
      "jobs": [{"title": "Engineer", "company": "Beispiel AG", "place": "Bern 2020 – 2024", "text": {"en": "Built it", "de": "Gebaut"}, "bullets": {"en": [], "de": []}}],
      "labels": {}, "styles": {"signature": {}, "ats": {}}}
EINGABE = {"kurzzeile": "Platform Engineer", "profil": ["I run **Kubernetes** & more"], "stationen": [{"nr": 0, "fokus": "Platform", "punkte": ["Used Python"]}]}
BRIEF = {"empfaenger": ["Firma X"], "betreff": "Application", "anrede": "Dear team,", "absaetze": ["I know Kubernetes."], "gruss": "Kind regards"}
STELLE = "We need Kubernetes and Terraform. " * 10


class Bewerbung(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(B, "ablage", lambda: self.tmp.name), mock.patch.object(B, "cv_daten", lambda: copy.deepcopy(CV))):
            p.start()
            self.addCleanup(p.stop)

    def test_anpassen_maskiert_und_sperrt(self):
        d = B.anpassen(CV, {**EINGABE, "profil": ["<script>x</script> **fett**"]})
        self.assertEqual(d["profile"]["en"], ["&lt;script&gt;x&lt;/script&gt; <b>fett</b>"])
        self.assertEqual((d["jobs"][0]["company"], d["jobs"][0]["place"]), ("Beispiel AG", "Bern 2020 – 2024"))
        self.assertEqual(d["jobs"][0]["text"], '<span class="fokus">Platform</span>Built it')
        self.assertEqual(CV["jobs"][0]["text"]["en"], "Built it")                  # Stamm bleibt
        job = {"title": "Student", "place": "Bern 2015 – 2016", "logos": []}
        d = B.anpassen({**CV, "studentJobs": [{**job, "company": "A"}, {**job, "company": "B", "place": "Bern 2014"}]}, EINGABE)
        self.assertEqual([(j["title"], j["company"], j["place"]) for j in d["studentJobs"]], [("A · B", "Student", "2014 – 2016")])
        for falsch in ({"nr": 0, "firma": "Andere"}, {"nr": 7}):
            with self.assertRaises(B.Datenfehler):
                B.anpassen(CV, {**EINGABE, "stationen": [falsch]})

    def test_unbelegt(self):
        belege = json.dumps(B.lebenslauf("en", CV), ensure_ascii=False)
        self.assertEqual(B.unbelegt("8 years of Kubernetes and Python.", belege, "en"), [])
        self.assertEqual(B.unbelegt("12 years with Terraform and AWS.", belege, "en"), ["12", "AWS", "Terraform"])

    def test_nummern_und_ablauf(self):
        os.mkdir(os.path.join(self.tmp.name, "BW-007_Alt"))
        r = B.beginnen(STELLE, "Müller & Co", "Engineer")
        self.assertEqual((r["kennung"], os.path.basename(r["ordner"])), ("BW-008", "BW-008_Mueller-Co"))
        with self.assertRaises(B.Datenfehler):
            B.beginnen("nur ein Link", "X", "Y")
        with self.assertRaises(B.Datenfehler):                                     # fremde Ordner bleiben unberührt
            B.erstellen("BW-007", EINGABE, BRIEF, [])

        def pdf(_, ziel, *rest):
            with open(ziel, "w") as f:
                f.write("x")
        text = "Lea-Marie Muster lea@example.org Beispiel AG Kubernetes Python"
        anf = [{"anforderung": "Kubernetes", "muss": True, "beleg": "Profil", "begriffe": ["Kubernetes"]},
               {"anforderung": "Terraform", "muss": True, "beleg": "", "begriffe": ["Terraform"]}]
        with mock.patch.object(B, "cv_pdf", pdf), mock.patch.object(B, "_pdf", pdf), mock.patch.object(B, "pdf_text", lambda p: (text, 1)):
            e = B.erstellen("BW-008", EINGABE, BRIEF, anf)["pruefung"]
            self.assertEqual((e["bereit"], e["fehler"], e["muss_belegt"], e["luecken_muss"]), (True, [], "1 von 2", ["Terraform"]))
            e = B.erstellen("BW-008", {**EINGABE, "profil": ["Expert in Terraform"]}, BRIEF, anf)["pruefung"]
            self.assertFalse(e["bereit"])
            self.assertIn("Terraform", e["fehler"][0])
        self.assertEqual(len(os.listdir(os.path.join(r["ordner"], "fruehere"))), 1)
        self.assertEqual([x["kennung"] for x in B.liste()], ["BW-008", "BW-007"])

    def test_fakten_belegen(self):
        with self.assertRaises(B.Datenfehler):
            B.fakt_eintragen("Beispiel AG", "Terraform eingeführt", "")
        B.fakt_eintragen("Beispiel AG", "Terraform eingeführt", "Zeugnis.pdf")
        self.assertTrue(B.fakt_eintragen("Beispiel AG", "Terraform eingeführt", "Zeugnis.pdf")["schon_vorhanden"])
        self.assertEqual(len(B.fakten()["fakten"]), 1)

    def test_datum(self):
        self.assertEqual((B.datum("de", datetime.date(2030, 3, 5)), B.datum("en", datetime.date(2030, 3, 5))), ("5. März 2030", "5 March 2030"))


if __name__ == "__main__":
    unittest.main()
