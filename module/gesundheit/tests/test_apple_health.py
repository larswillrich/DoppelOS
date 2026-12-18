"""Apple-Health-Auswertung mit einem kleinen erfundenen Export."""
import umgebung  # noqa: F401  (zuerst: erfundene Einstellungen)
import os, sys, tempfile, unittest, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # Modulordner; Kern und anschluesse/ hängt umgebung.py ein
import apple_health as A  # noqa: E402

Q = "HKQuantityTypeIdentifier"


def r(typ, quelle, von, wert, bis=None):
    return f'<Record type="{typ}" sourceName="{quelle}" startDate="{von} +0100" endDate="{bis or von} +0100" value="{wert}"/>'


S = "HKCategoryTypeIdentifierSleepAnalysis"
XML = "<HealthData><ExportDate value='2026-01-10 10:00:00 +0100'/>" + "".join([
    r(Q + "BloodPressureSystolic", "Withings", "2026-01-02 08:00:01", 130), r(Q + "BloodPressureSystolic", "Withings", "2026-01-02 08:00:01", 130),
    r(Q + "BloodPressureSystolic", "Yazio", "2026-01-02 08:00:05", 130),
    r(Q + "HeartRate", "Withings", "2026-01-02 08:00:01", 60),
    r(Q + "BodyMass", "Connect", "2026-01-01 08:00:00", 75), r(Q + "BodyMass", "Renpho", "2026-01-02 08:00:00", 80),
    r(Q + "BodyMass", "Yazio", "2026-01-02 09:00:00", 80), r(Q + "BodyMass", "Yazio", "2026-01-03 09:00:00", 81),
    r(Q + "StepCount", "Mein iPhone", "2026-07-02 23:30:00", 100), r(Q + "StepCount", "Mein iPhone", "2026-07-03 10:00:00", 500), r(Q + "StepCount", "Oura", "2026-07-03 10:00:00", 700),
    r(Q + "EnvironmentalAudioExposure", "Uhr", "2026-01-07 10:00:00", 60, "2026-01-07 10:30:00"), r(Q + "EnvironmentalAudioExposure", "Uhr", "2026-01-07 11:00:00", 90, "2026-01-07 11:30:00"),
    r(Q + "AppleExerciseTime", "Uhr", "2026-01-07 10:00:00", 1), r(Q + "AppleExerciseTime", "Uhr", "2026-01-07 10:01:00", 1), r(Q + "AppleSleepingWristTemperature", "Uhr", "2026-01-07 03:00:00", 35.2),
    r("HKCategoryTypeIdentifierSleepApneaEvent", "Uhr", "2026-01-08 08:00:00", "HKCategoryValueNotApplicable"),
    r(S, "Oura", "2026-01-02 23:00:00", "HKCategoryValueSleepAnalysisAsleepCore", "2026-01-03 02:00:00"),
    r(S, "Oura", "2026-01-03 01:00:00", "HKCategoryValueSleepAnalysisAsleepDeep", "2026-01-03 05:00:00"),
    r(S, "Mein iPhone", "2026-01-02 21:00:00", "HKCategoryValueSleepAnalysisInBed", "2026-01-03 09:00:00"),
    r(S, "Oura", "2026-01-04 23:00:00", "HKCategoryValueSleepAnalysisAsleepCore", "2026-01-05 00:30:00"),
    *(r(Q + "HeartRate", "Oura", f"2026-01-03 00:{m:02d}:00", 50) for m in range(12)),
    "<Audiogram startDate='2026-01-05 10:00:00 +0100'><SensitivityPoint frequencyValue='1000' leftEarValue='5' rightEarValue='6'/>"
    "<SensitivityPoint frequencyValue='4000' leftEarValue='10' rightEarValue='40.2'/></Audiogram>"]) + "</HealthData>"
EKG = 'Name,X\nRecorded Date,2026-01-06 09:00:00 +0100\nClassification,Sinus Rhythm\nSample Rate,512 hertz\n\n\nLead,Lead I\nUnit,µV\n\n-1,5\n-2,5\n-1\n-3\n8\n'


class Auswertung(unittest.TestCase):
    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            with zipfile.ZipFile(d + "/e.zip", "w") as z:
                z.writestr("apple_health_export/export.xml", XML)
                z.writestr("apple_health_export/electrocardiograms/ecg_1.csv", EKG)
            a = A.auswerten(d + "/e.zip")
            with zipfile.ZipFile(d + "/leer.zip", "w") as z:
                z.writestr("x.txt", "")
            with self.assertRaises(ValueError):
                A.auswerten(d + "/leer.zip")
        w = {(k, z): (v, g) for k, z, v, g in a["werte"]}
        self.assertEqual([k for k in w if k[0] == "rr_sys"], [("rr_sys", "2026-01-02T08:00")])          # Kopien zählen einmal
        self.assertEqual(w["puls", "2026-01-02T08:00"], (60, "Withings"))
        self.assertEqual({z: v for (k, z), v in w.items() if k == "gewicht"}, {"2026-01-02T08:00": (80, "Renpho"), "2026-01-03T09:00": (81, "Yazio")})
        self.assertEqual(w["schritte", "2026-07-03"], (700, "Oura"))        # bestes Gerät statt Summe; 23:30 Winterzeit ist im Sommer schon der 3.
        self.assertEqual((w["schlaf", "2026-01-03"], w["schlaf_tief", "2026-01-03"], w["schlafpuls", "2026-01-03"]), ((6, "Oura"), (4, "Oura"), (50, "Oura")))
        self.assertNotIn(("schlaf", "2026-01-05"), w)        # 1,5 Stunden: unvollständig
        self.assertEqual([(e["titel"][:3], e["status"]) for e in a["eintraege"]], [("EKG", "Sinusrhythmus"), ("Hör", "über 25 dB bei einzelnen Tonhöhen"), ("Hin", "bitte abklären")])
        self.assertEqual((w["laerm", "2026-01-07"][0], w["sport", "2026-01-07"], w["temp", "2026-01-07"][0]), (87.0, (2, "Uhr"), 35.2))      # halb 60, halb 90 dB
        self.assertEqual(a["eintraege"][0]["daten"], {"art": "ekg", "hz": 128, "uv": [-2, 8]})
        self.assertEqual(a["eintraege"][1]["daten"]["punkte"][1], [4000, 10, 40])


if __name__ == "__main__":
    unittest.main()
