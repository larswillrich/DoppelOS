// German texts of the finance pages: English key (as in the code, values as {}) → German. Used by sprache.js.
// Swiss spelling (ss), informal "du", the same terms as in the Leitstand. {1} {0} reorder the values.
// No personal texts here: plan items, notes and positions are translated in the local database (app/texts.py).
const DE = {
  // account roles: {} is the name of the salary or everyday account (from the plan settings)
  "Salary account": "Lohnkonto", "Everyday account": "Alltagskonto", "{} card": "Karte {}",
  "On {} now": "Jetzt auf {}", "Can move to {} now": "Kann jetzt auf {}", "{} is short by {} – move it back from {}": "Auf {} fehlen {} – hol das Geld von {} zurück",
  "Still going out from {}": "Geht noch von {} ab", "{} balance": "Saldo {}", "{} balance: {}": "Saldo {}: {}",
  "{} is short by {} – move this from {} to {}.": "Auf {} fehlen {} – übertrag das von {2} auf {3}.", "Arrives on {} around the {}.": "Kommt um den {1}. auf {0} an.",
  "Bills from {}": "Rechnungen von {}", "{} of {} bills from {} paid · statement up to {}": "{} von {} Rechnungen von {} bezahlt · Auszug bis {}",
  "{} due in 12 months · should be on {} now:": "{} fällig in 12 Monaten · sollte jetzt auf {} liegen:", "On {} at the start:": "Auf {} am Anfang:",
  "On {} at start": "Auf {} am Anfang", "Type in your {} balance first.": "Trag zuerst den Saldo von {} ein.",
  "Exact balance → what goes to the everyday account": "Genauer Saldo → was aufs Alltagskonto geht",
  "After the salary has arrived, type in the exact balance of your salary account from your banking app. Tick what has already been debited.":
    "Sobald das Gehalt da ist, trag den genauen Saldo des Lohnkontos aus deiner Bank-App ein. Hake ab, was schon abgebucht ist.",
  "Balance of the salary account": "Saldo Lohnkonto", "Still to be debited from the salary account this salary cycle": "Wird bis zum nächsten Gehalt noch vom Lohnkonto abgebucht",
  // paying with the QR code of a filed bill
  "Pay with QR code": "Mit QR-Code bezahlen", "Undo": "Rückgängig", "slip missing": "Schein fehlt",
  "No unused payment slip is filed for this bill. It appears here as soon as the new bill has been filed.": "Für diese Rechnung ist kein unbenutzter Einzahlungsschein abgelegt. Er erscheint hier, sobald die neue Rechnung abgelegt ist.",
  "paid {}, debit to follow": "bezahlt am {}, Abbuchung folgt", "{} paid, not debited yet": "{} bezahlt, noch nicht abgebucht", "Paid, not debited yet": "Bezahlt, noch nicht abgebucht",
  "{} already paid by you but not debited yet is taken off.": "{} hast du schon bezahlt, abgebucht ist es noch nicht; das ist abgezogen.",
  "Scan the code with your banking app.": "Scanne den Code mit deiner Bank-App.", "Amount": "Betrag", "Amount open – type in the one on the bill": "Betrag offen – trag den von der Rechnung ein",
  "Payable to": "Zahlbar an", "Payable by": "Zahlbar bis", "Message": "Mitteilung", "Slip": "Schein", "page {}": "Seite {}", "The plan says {}.": "Im Plan stehen {}.",
  "⚠ This account differs from earlier slips of this creditor. Check it before you pay.": "⚠ Dieses Konto weicht von früheren Scheinen dieses Empfängers ab. Prüfe es, bevor du bezahlst.",
  "Slip of an earlier month: account and reference stay the same, the text of the old month is left out.": "Schein eines früheren Monats: Konto und Referenz bleiben gleich, der Text des alten Monats fällt weg.",
  "Have you paid?": "Hast du bezahlt?", "Not yet": "Noch nicht", "Yes, paid": "Ja, bezahlt", "{}: marked as paid.": "{}: als bezahlt vermerkt.", "Marked as not paid.": "Wieder als offen vermerkt.",
  "The payment slip has changed. Please reload the page.": "Der Einzahlungsschein hat gewechselt. Bitte lade die Seite neu.",
  "Transfer to {} now": "Jetzt auf {} übertragen", "Needed on {} for fixed costs": "Davon für Fixkosten auf {}", "after all fixed costs": "nach allen Fixkosten", "{} of it to {} ({})": "davon {} an {} ({})",
  "taxes, loans, subscriptions … of this salary cycle": "Steuern, Kredite, Abos … bis zum nächsten Gehalt", "{} already moved is included": "schon übertragene {} sind eingerechnet",
  "expected salary is included": "erwartetes Gehalt ist eingerechnet", "the credit card bill still comes off": "die Kreditkartenrechnung geht noch ab",
  "Transfer to the everyday account now": "Jetzt aufs Alltagskonto übertragen", "Salary account forecast": "Prognose Lohnkonto", "Salary account, day by day": "Lohnkonto, Tag für Tag",
  "Projected from your plan: salary in, bills out. Everything above the dashed line can go to the everyday account.":
    "Aus deinem Plan berechnet: Gehalt herein, Rechnungen hinaus. Was über der gestrichelten Linie liegt, kann aufs Alltagskonto.",
  "Salary account (projected)": "Lohnkonto (Prognose)", "Must stay on the salary account (reserve + buffer)": "Muss auf dem Lohnkonto bleiben (Rücklage + Puffer)",
  "Salary account → everyday account → other accounts. Band width = amount. Hover a block or band to see what it is made of.":
    "Lohnkonto → Alltagskonto → weitere Konten. Breite des Bandes = Betrag. Maus über einen Block oder ein Band zeigt, woraus er besteht.",
  "Next 12 budget months (salary to salary), paid from the reserve on the salary account.": "Die nächsten 12 Budgetmonate (von Gehalt zu Gehalt), bezahlt aus der Rücklage auf dem Lohnkonto.",
  "reserve that must be on the salary account – builds up, drops when bills are paid": "Rücklage, die auf dem Lohnkonto liegen muss – wächst an und sinkt, wenn Rechnungen bezahlt werden",
  "The salary arrives here, bills and the reserve leave from here": "Hier kommt das Gehalt an, Rechnungen und Rücklage gehen von hier ab",
  "Name of the salary account": "Name des Lohnkontos", "Gets a monthly transfer for everyday spending": "Bekommt monatlich einen Übertrag für den Alltag",
  "Name of the everyday account": "Name des Alltagskontos",

  // ---- navigation, page header, tiles
  "Plan": "Plan", "Accounts": "Konten", "Spending": "Ausgaben", "Wealth": "Vermögen", "Salary": "Gehalt", "Finances": "Finanzen",
  "Finances – home": "Finanzen – Start", "Sections": "Bereiche",
  "Appearance: automatic": "Darstellung: automatisch", "Appearance: light": "Darstellung: hell", "Appearance: dark": "Darstellung: dunkel",
  "Loading…": "Wird geladen …", "More": "Mehr", "More actions": "Weitere Aktionen",
  "Reset layout": "Anordnung zurücksetzen", "Original order and sizes of the tiles": "Ursprüngliche Reihenfolge und Grösse der Kacheln",
  "Drag to move (or focus and use the arrow keys)": "Ziehen zum Verschieben (oder auswählen und Pfeiltasten nutzen)",
  "Move {}": "{} verschieben", "Half / full width": "Halbe / ganze Breite", "Toggle width": "Breite umschalten",
  "Fold / unfold": "Ein- / ausklappen", "Fold": "Einklappen",
  "Saving failed:": "Speichern fehlgeschlagen:", "Loading failed:": "Laden fehlgeschlagen:", "Could not save:": "Konnte nicht speichern:",
  "Could not save": "Konnte nicht speichern", "Could not add:": "Konnte nicht hinzufügen:", "Could not load:": "Konnte nicht laden:", "Could not load: {}": "Konnte nicht laden: {}",
  "Total": "Total", "Currency": "Währung", "Category": "Kategorie", "Status": "Status", "Source": "Quelle", "Value": "Wert", "Name": "Name", "Note": "Notiz",
  "Save": "Speichern", "Delete": "Löschen", "Add": "Hinzufügen", "Cancel": "Abbrechen", "Copy": "Kopieren", "Connect": "Verbinden",
  "All": "Alle", "None": "Keine", "optional": "optional", "Saved.": "Gespeichert.", "Rest": "Rest", "Other": "Anderes",
  "3M": "3 M", "6M": "6 M", "12M": "12 M", "5Y": "5 J", "YTD": "Dieses Jahr", "Last year": "Letztes Jahr",
  "2 years": "2 Jahre", "5 years": "5 Jahre", "10 years": "10 Jahre",

  // ---- accounts
  "Not synced yet": "Noch nicht abgeglichen", "Last sync {}": "Letzter Abgleich {}", "Sync all": "Alles abgleichen", "Syncing…": "Abgleich läuft …",
  "Sync failed:": "Abgleich fehlgeschlagen:", "Import failed:": "Import fehlgeschlagen:",
  "Import files": "Dateien importieren", "camt.053, CSV, PDF": "camt.053, CSV, PDF",
  "Connect bank": "Bank verbinden", "Connect {}": "{} verbinden", "Bank login via Enable Banking": "Bank-Anmeldung über Enable Banking",
  "Configure ENABLE_BANKING_APP_ID / _KEY_PATH in .env first": "Zuerst ENABLE_BANKING_APP_ID / _KEY_PATH in .env eintragen",
  "Not configured (.env)": "Nicht eingerichtet (.env)", "Connected until {} · click to renew": "Verbunden bis {} · Klick erneuert",
  "Click to renew consent": "Klick erneuert die Freigabe",
  "Finish the bank connection": "Bank-Verbindung abschliessen",
  "Log in at your bank in the new tab. If you end up on an error page afterwards (“can't connect”, https://localhost…), copy the whole address from that tab and paste it here.":
    "Melde dich im neuen Tab bei deiner Bank an. Landest du danach auf einer Fehlerseite («keine Verbindung», https://localhost…), kopiere die ganze Adresse aus diesem Tab und füge sie hier ein.",
  "Bank connected. Loading your full transaction history in the background, this takes a minute or two…":
    "Die Bank ist verbunden. Alle bisherigen Buchungen werden im Hintergrund geladen, das dauert ein bis zwei Minuten …",
  "Bank connection failed:": "Bank-Verbindung fehlgeschlagen:",
  "All on": "Alle ein", "All off": "Alle aus", "{} of {} accounts shown": "{} von {} Konten sichtbar",
  "{} · click to show/hide": "{} · Klick blendet ein/aus", "{} · {} transactions": "{} · {} Buchungen", "as of": "Stand", "no balance yet": "noch kein Saldo",
  "Currency for the monthly chart": "Währung für das Monatsdiagramm", "Search counterparty, text, reference…": "Gegenpartei, Text, Referenz suchen …",
  "Money in vs. out per month": "Einnahmen und Ausgaben pro Monat", "In": "Ein", "Out": "Aus", "Saved": "Gespart", "incl. own transfers": "inkl. eigene Überträge",
  "Moves between your own accounts/pockets, currency exchanges and family transfers": "Überträge zwischen eigenen Konten/Pockets, Währungswechsel und Überweisungen in der Familie",
  "Balance history": "Saldoverlauf", "· total of the accounts switched on": "· Total der eingeschalteten Konten",
  "Transactions": "Buchungen", "Date": "Datum", "Account": "Konto", "Counterparty": "Gegenpartei", "Description": "Beschreibung", "Amount": "Betrag",
  "Load more": "Mehr laden", "0 transactions": "0 Buchungen", "{} transactions": "{} Buchungen", "{} new transactions": "{} neue Buchungen",
  "No account switched on. Click a tile above or “All on”.": "Kein Konto eingeschaltet. Klick oben auf eine Kachel oder auf «Alle ein».",
  "own transfer": "eigener Übertrag", "family": "Familie", "saved": "gespart",
  "No data yet": "Noch keine Daten", "Drop bank statements as": "Lege Kontoauszüge als", "(.xml / .zip), Revolut": "(.xml / .zip), Revolut-", "or UBS PDF into": "oder UBS-PDF in",
  "s into": "in den Ordner", "and click": "und klick auf", "— or use": "– oder nutze",
  ". Connect your bank once to fetch it automatically from then on.": ". Verbinde deine Bank einmal, danach kommen die Daten von selbst.",
  // answers of the sync
  "imported": "importiert", "already imported": "schon importiert", "ok": "ok", "not configured": "nicht eingerichtet",
  "skipped (not a recognised statement)": "übersprungen (kein erkannter Kontoauszug)",
  "no active consent — click 'Connect bank'": "keine gültige Freigabe – klick auf «Bank verbinden»",
  "No code found. Paste the full address from the page you landed on after the bank login.":
    "Kein Code gefunden. Füge die ganze Adresse der Seite ein, auf der du nach der Anmeldung bei der Bank gelandet bist.",

  // ---- spending
  "All accounts": "Alle Konten", "No account": "Kein Konto", "{} of {} accounts": "{} von {} Konten",
  "Accounts in this analysis": "Konten in dieser Auswertung", "Same choice as on the Accounts page.": "Gleiche Auswahl wie auf der Seite Konten.",
  "No transactions in this currency.": "Keine Buchungen in dieser Währung.", "{} – {} · {} months · {}": "{} – {} · {} Monate · {}",
  "Income per month": "Einnahmen pro Monat", "Spending per month": "Ausgaben pro Monat", "{} in total": "{} insgesamt",
  "Savings rate": "Sparquote", "(income − spending) ÷ income": "(Einnahmen − Ausgaben) ÷ Einnahmen",
  "Fixed costs": "Fixkosten", "of spending · {} per month": "der Ausgaben · {} pro Monat",
  "Recurring payments": "Wiederkehrende Zahlungen", "per year · {} active": "pro Jahr · {} aktiv",
  "Small purchases": "Kleine Einkäufe", "per year under {}": "pro Jahr, je unter {}",
  "Where the money goes": "Wohin das Geld geht", "net per category, click a bar for details": "netto je Kategorie, Klick auf einen Balken zeigt Details",
  "{} · {}/month · {} %": "{} · {}/Monat · {} %",
  "Biggest merchants": "Grösste Empfänger", "Merchant": "Empfänger", "Per month": "Pro Monat", "show all": "alle zeigen",
  "Top 30 merchants by net spending in this period. Change the category if it is wrong.": "Die 30 grössten Empfänger nach Nettoausgaben in diesem Zeitraum. Stimmt eine Kategorie nicht, ändere sie hier.",
  "{} payments, {} per month{}. Top 5 merchants:": "{} Zahlungen, {} pro Monat{}. Die 5 grössten Empfänger:", ", refunds {} already deducted": ", Rückzahlungen von {} schon abgezogen",
  "The credit card bill is one lump sum per month; the single purchases are only on the card statement.": "Die Kreditkartenrechnung ist ein Betrag pro Monat; die einzelnen Käufe stehen nur auf der Kartenabrechnung.",
  "Fixed vs. variable": "Fix und variabel", "Fixed": "Fix", "Variable": "Variabel", "Pension & investments": "Vorsorge & Anlagen", "/month · {} %": "/Monat · {} %",
  "Fixed = housing, insurance, taxes, utilities, subscriptions, bank fees (hard to change quickly). Variable = everyday choices. Pension & investments stay your money and are not counted as spending.":
    "Fix = Wohnen, Versicherungen, Steuern, Nebenkosten, Abos, Bankgebühren (kurzfristig schwer zu ändern). Variabel = tägliche Entscheidungen. Vorsorge und Anlagen bleiben dein Geld und zählen nicht als Ausgaben.",
  "Spending per month by category": "Ausgaben pro Monat nach Kategorie",
  "Found automatically: the same merchant at a regular interval with a similar amount, across your whole history. Check each active one: do you still need it, and could it be cheaper?":
    "Automatisch gefunden: derselbe Empfänger in regelmässigem Abstand mit ähnlichem Betrag, über alle Buchungen hinweg. Prüfe jede aktive Zahlung: Brauchst du sie noch, und geht es günstiger?",
  "Payment": "Zahlung", "Interval": "Rhythmus", "Per year": "Pro Jahr", "Last": "Zuletzt", "active": "aktiv", "stopped": "beendet", "Nothing found.": "Nichts gefunden.",
  "{} active · {} per year": "{} aktiv · {} pro Jahr", "monthly": "monatlich", "quarterly": "vierteljährlich", "half-yearly": "halbjährlich", "yearly": "jährlich",
  "Not assigned yet": "Noch nicht zugeordnet", "{} · {} % of spending": "{} · {} % der Ausgaben", "All assigned.": "Alles zugeordnet.",
  "Choose a category once per merchant. It is saved locally and applies to all past and future transactions of that merchant.":
    "Wähle je Empfänger einmal eine Kategorie. Sie wird lokal gespeichert und gilt für alle bisherigen und künftigen Buchungen dieses Empfängers.",
  "{} payments under {} in everyday categories add up to {}": "{} Zahlungen unter {} in den Alltagskategorien ergeben zusammen {}",
  "in this period, about {} per year.": "in diesem Zeitraum, rund {} pro Jahr.",
  // categories (app/spending.py)
  "Housing": "Wohnen", "Utilities & telecom": "Nebenkosten & Telefon", "Insurance": "Versicherungen", "Taxes & authorities": "Steuern & Behörden",
  "Subscriptions & digital": "Abos & Digitales", "Bank fees": "Bankgebühren", "Groceries": "Lebensmittel", "Restaurants, cafés & bars": "Restaurants, Cafés & Bars",
  "Transport": "Verkehr", "Travel": "Reisen", "Shopping": "Einkaufen", "Health & body care": "Gesundheit & Körperpflege", "Sport & leisure": "Sport & Freizeit",
  "Credit card bill (not itemised)": "Kreditkartenrechnung (ohne Einzelposten)", "Cash": "Bargeld", "Payments to people": "Zahlungen an Personen",
  "Other / not assigned": "Anderes / nicht zugeordnet", "Family": "Familie", "Pension & 3a": "Vorsorge & 3a", "Rental deposit": "Mietkaution", "Investments": "Anlagen", "Income": "Einkommen",

  // ---- plan: header and key figures
  "The server is still running an older version. Close its Terminal window, start it again (Start.command) and reload this page.":
    "Der Dienst läuft noch in einer älteren Version. Starte ihn neu und lade diese Seite nochmals.",
  "{} · plan checked against bank data and documents": "{} · Plan mit Bankdaten und Dokumenten abgeglichen",
  "Key figures": "Kennzahlen", "as of {} · {}": "Stand {} · {}", "entered by you": "von dir eingetragen", "bank data": "Bankdaten",
  
  "after the salary (~{}.):": "nach dem Gehalt (~{}.):", "salary for this month is in": "das Gehalt für diesen Monat ist da",
  "Coming in": "Kommt herein", "salary ✓ received {}": "Gehalt ✓ erhalten am {}", "salary expected around the": "Gehalt erwartet um den",
  "{} payments open · {} done ({})": "offen: {} · erledigt: {} ({})",
  // exact balance
  "Exact balance & transfer": "Genauer Saldo & Übertrag", 
  
  "salary already on it": "Gehalt schon drauf", 
  "– tick if already gone": "– abhaken, wenn schon weg", "Save balance": "Saldo speichern", "Use bank data again": "Wieder Bankdaten nutzen",
  "Copy amount": "Betrag kopieren",
  "using your entry: {} on {}": "dein Eintrag: {} am {}", "bank data: {} on {}": "Bankdaten: {} am {}", "✓ seen in bank data": "✓ in den Bankdaten gesehen",
  "Nothing left this month.": "Diesen Monat kommt nichts mehr.", "Reserve (annual)": "Rücklage (jährlich)", "Safety buffer": "Sicherheitspuffer",
  "− {} → {} left": "− {} → {} übrig",
  
  "{} − {} still to be debited − {} reserve − {} buffer": "{} − {} noch abzubuchen − {} Rücklage − {} Puffer", "· salary ({}) not yet included": "· Gehalt ({}) noch nicht eingerechnet",
  "Balance saved – all views now use it.": "Saldo gespeichert – alle Ansichten rechnen jetzt damit.",
  "Back to bank data.": "Wieder mit Bankdaten.", "Amount copied": "Betrag kopiert", "Copy not allowed by the browser": "Der Browser erlaubt das Kopieren nicht",
  // forecast
  
  
  "Can be moved": "Übertragbar",
  "Money in": "Eingang", "Money out": "Ausgang", "today": "heute", "Must stay: {}": "Muss bleiben: {}", "Could be moved: {}": "Übertragbar: {}", "Must stay": "Muss bleiben",
  // money flow
  "Where the salary flows": "Wohin das Gehalt fliesst", "Where the salary flows every month": "Wohin das Gehalt jeden Monat fliesst",
  
  "Transfer": "Übertrag", "{} in {}": "{} im {}", "(your share back)": "(dein Anteil zurück)", "{} (variable)": "{} (variabel)",
  "Monthly share of the reserve: paid when due, saved up in between.": "Monatlicher Anteil der Rücklage: bezahlt, wenn fällig, dazwischen angespart.",
  "Free to spend or save": "Frei zum Ausgeben oder Sparen", 
  "to {}": "an {}", "Not planned: day-to-day spending, travel, saving or investing.": "Nicht verplant: Alltag, Reisen, Sparen oder Anlegen.",
  "per month{} · {}% of the salary": "pro Monat{} · {}% des Gehalts", "per month · {}% of the salary": "pro Monat · {}% des Gehalts", "Monthly money flow": "Monatlicher Geldfluss",
  // fixed costs, this month
  "Fixed costs per month": "Fixkosten pro Monat", "Click a segment to see its items below.": "Klick auf ein Segment zeigt seine Posten unten.",
  "free every month": "jeden Monat frei", "{} of {}": "{} von {}", "Free": "Frei", "{} of the salary": "{} des Gehalts",
  "This month": "Dieser Monat", "What has happened, what is still due.": "Was erledigt ist und was noch kommt.", "{} (salary cycle from {})": "{} (Gehaltsmonat ab {})",
  "received {}": "erhalten am {}", "expected ~{}.": "erwartet ~{}.", "Your transfers": "Deine Überträge", "moved so far": "bisher übertragen", "move {} now": "jetzt {} übertragen",
  "done": "erledigt", "send {}": "{} senden", "done {}": "erledigt am {}", "automatic ~{}.": "automatisch ~{}.", "paid {}": "bezahlt am {}", "due ~{}.": "fällig ~{}.",
  
  // plan table
  "The plan": "Der Plan", "Amounts are editable and saved immediately. “Actual” is the latest real booking, “Sheet” the old Excel value.":
    "Beträge lassen sich ändern und werden sofort gespeichert. «Ist» ist die letzte echte Buchung, «Tabelle» der alte Excel-Wert.",
  "matches": "stimmt", "differs": "weicht ab", "not found": "nicht gefunden", "no bank data": "keine Bankdaten", "tracked": "verfolgt", "off": "aus",
  "Item": "Posten", "When": "Wann", "Actual": "Ist", "Sheet": "Tabelle", "monthly{}": "monatlich{}", "Count this item": "Diesen Posten mitzählen",
  // annual payments
  "Annual & quarterly payments": "Jährliche & vierteljährliche Zahlungen", 
  "bills due in the month": "im Monat fällige Rechnungen", 
  "· put aside ~{}/month": "· zurücklegen ~{}/Monat",
  "Bills: −{} ({})": "Rechnungen: −{} ({})", "No annual bills": "Keine Jahresrechnungen", "Left after paying: {}": "Bleibt nach dem Bezahlen: {}",
  "Put aside during the month:": "Im Lauf des Monats zurückgelegt:", "→ {} at the start of {}": "→ {} Anfang {}", "the next month": "des nächsten Monats",
  "Bills": "Rechnungen", "Put aside": "Zurücklegen",
  // checks
  "Checks & settings": "Prüfungen & Einstellungen", "What was checked against your bank data and documents": "Was mit deinen Bankdaten und Dokumenten abgeglichen wurde",
  "Recurring payments that are not in the plan": "Wiederkehrende Zahlungen, die nicht im Plan stehen", "{} · {} {} ({}/year)": "{} · {} {} ({}/Jahr)", "Add to plan": "In den Plan aufnehmen",
  "not in the sheet": "nicht in der Tabelle", "Added from the recurring payments found in your bank data. Check the account.": "Aus den wiederkehrenden Zahlungen in deinen Bankdaten übernommen. Prüfe das Konto.",
  "“{}” added": "«{}» hinzugefügt",
  // plan groups, sections and accounts (app/planner.py)
  "Tax reserve": "Steuerrücklage", "Loans": "Kredite", "Health & fitness": "Gesundheit & Fitness", "Family support": "Unterstützung Familie",
  "Annual & quarterly": "Jährlich & vierteljährlich", "Car & mobility": "Auto & Mobilität", "Bank & account fees": "Bank- & Kontogebühren", "Internet": "Internet", "Pension savings": "Vorsorge",
  "Annual": "Jährlich", "Credit card": "Kreditkarte", "Decisions": "Entscheide", "Digital services": "Digitale Dienste", "Health": "Gesundheit", "Loans": "Kredite",
  "Mobility": "Mobilität", "Taxes": "Steuern", "Transfers": "Überträge", "Added": "Hinzugefügt",

  // ---- wealth
  "Everything you own and owe · {}": "Alles, was du besitzt und schuldest · {}",
  "Net worth": "Nettovermögen", "free – without {} tax reserve": "frei – ohne {} Steuerrücklage", "own minus owe": "Besitz minus Schulden", "{} since {}": "{} seit {}",
  "Show the bank accounts": "Bankkonten zeigen", "Liquid": "Flüssig", "bank accounts &amp; cash{}": "Bankkonten &amp; Bargeld{}", "+ {} earmarked for taxes": "+ {} für Steuern reserviert",
  "Show the securities": "Wertschriften zeigen", "Invested": "Angelegt", "securities &amp; crypto{}": "Wertschriften &amp; Krypto{}", "where the cost is known": "soweit der Kaufpreis bekannt ist",
  "Show the pension savings": "Vorsorge zeigen", "Pension": "Vorsorge", "pension fund &amp; pillar 3a, locked until retirement": "Pensionskasse &amp; Säule 3a, gesperrt bis zur Pensionierung",
  "Show the debts": "Schulden zeigen", "Debts (your share)": "Schulden (dein Anteil)", "1 loan": "1 Kredit", "{} loans": "{} Kredite", "· shared ones counted partly": "· gemeinsame zählen anteilig",
  "Where your wealth is": "Wo dein Vermögen liegt", "Hover a part for its positions, click it to focus the page on it.": "Maus über einen Teil zeigt seine Positionen, Klick richtet die Seite darauf aus.",
  "Focus: {}": "Fokus: {}", "everything you own": "alles, was du besitzt", "net {}": "netto {}", "your share of debts": "dein Anteil der Schulden", "% of all": "% von allem",
  "Everything you own": "Alles, was du besitzt", "of which tax reserve (owed)": "davon Steuerrücklage (geschuldet)", "Free net worth": "Freies Vermögen",
  "Net worth over time": "Nettovermögen im Verlauf", "Month ends · ≈ = month contains estimates (purchases at cost). Click a legend entry to hide it.":
    "Monatsenden · ≈ = Monat enthält Schätzungen (Käufe zum Kaufpreis). Klick auf einen Eintrag der Legende blendet ihn aus.",
  "since {}{}": "seit {}{}", "· until {} only documented balances (incomplete)": "· bis {} nur belegte Salden (unvollständig)", "≈ estimated: {}": "≈ geschätzt: {}",
  "incomplete: no bank sync yet, only documented balances": "unvollständig: noch kein Bankabgleich, nur belegte Salden",
  "How available is your money": "Wie verfügbar dein Geld ist", "From “spend today” to “not yours”. Hover a part for what is in it.": "Von «heute ausgeben» bis «gehört dir nicht». Maus über einen Teil zeigt, was darin ist.",
  "Spend today": "Heute ausgeben", "bank accounts & cash": "Bankkonten & Bargeld", "Sell within days": "In Tagen verkaufen", "securities & crypto – prices move": "Wertschriften & Krypto – Kurse schwanken",
  "Locked": "Gebunden", "pension fund and pillar 3a until retirement, rent deposit until you move out": "Pensionskasse und Säule 3a bis zur Pensionierung, Mietkaution bis zum Auszug",
  "Not yours": "Gehört dir nicht", "tax reserve, owed to the tax office": "Steuerrücklage, dem Steueramt geschuldet",
  "Against this:": "Dagegen stehen:", "debts (your share) → net": "Schulden (dein Anteil) → netto", ", of which free": ", davon frei",
  "Positions": "Positionen", "Click a row for details and to enter a new value. Click a group to fold it.": "Klick auf eine Zeile zeigt Details und lässt dich einen neuen Wert eintragen. Klick auf eine Gruppe klappt sie ein.",
  "Put aside for taxes: owed to the tax office, not free money": "Für Steuern zurückgelegt: dem Steueramt geschuldet, kein freies Geld", "earmarked for taxes": "für Steuern reserviert",
  "synced": "abgeglichen", "no value yet": "noch kein Wert", "last value 0 – closed or paid off": "letzter Wert 0 – aufgelöst oder abbezahlt", "closed {}": "aufgelöst {}",
  "{} days old": "{} Tage alt", "· {} old": "· {} alt", "months": "Monate", "days": "Tage", "{}% of everything you own": "{}% von allem, was du besitzt", "worth {} vs. {} put in": "Wert {}, eingezahlt {}",
  "counts to net worth, but is owed to the tax office – not free money": "zählt zum Nettovermögen, ist aber dem Steueramt geschuldet – kein freies Geld", "· counted {}%": "· zählt zu {}%", "in {}": "in {}",
  "Position": "Position", "Counted ({})": "Gezählt ({})", "Value as of": "Wert vom", "{} need a fresh value": "{} brauchen einen neuen Wert", "{} without value": "{} ohne Wert", "all values are recent": "alle Werte sind aktuell",
  "left out of net worth – tick the box to count it": "zählt nicht zum Nettovermögen – zum Mitzählen anhaken", "not counted": "nicht gezählt", "Count {} in net worth": "{} zum Nettovermögen zählen",
  "Counts to net worth – untick to leave it out": "Zählt zum Nettovermögen – Haken entfernen, um es wegzulassen", "Left out of net worth – tick to count it": "Zählt nicht zum Nettovermögen – zum Mitzählen anhaken",
  "Counted in net worth again.": "Zählt wieder zum Nettovermögen.", "Left out of net worth.": "Zählt nicht mehr zum Nettovermögen.",
  "Positions as of {}": "Positionen vom {}", "ISIN / symbol": "ISIN / Symbol", "Qty": "Anzahl", "Share": "Anteil", "Earlier: {}": "Früher: {}",
  "estimated: purchases at cost, no market price": "geschätzt: Käufe zum Kaufpreis, kein Marktwert", "(≈ = estimate at cost)": "(≈ = Schätzung zum Kaufpreis)",
  "Put in": "Eingezahlt", "Worth now": "Heutiger Wert", "Gain / loss": "Gewinn / Verlust", "e.g. statement 30 Nov 2026": "z.B. Auszug 30.11.2026", "Save value": "Wert speichern",
  "What you paid in so far (cost basis) – shows gain / loss": "Was du bisher eingezahlt hast (Kaufpreis) – zeigt Gewinn / Verlust", "Put in so far ({})": "Bisher eingezahlt ({})", "Value saved.": "Wert gespeichert.",
  "Add a position": "Position hinzufügen", "another depot, a crypto wallet, a loan …": "ein weiteres Depot, ein Krypto-Wallet, ein Kredit …", "Kind": "Art", "Institution": "Institut",
  "e.g. Ledger wallet": "z.B. Ledger-Wallet", "Your share %": "Dein Anteil %", "Part that is economically yours, e.g. 50 if someone else repays half": "Teil, der wirtschaftlich dir gehört, z.B. 50, wenn jemand anderes die Hälfte zurückzahlt",
  "What you paid in, to show gain / loss (optional)": "Was du eingezahlt hast, um Gewinn / Verlust zu zeigen (optional)", "Added – enter its first value below.": "Hinzugefügt – trag unten den ersten Wert ein.",
  // wealth groups (app/wealth.py)
  "Bank accounts": "Bankkonten", "Tax reserve (earmarked)": "Steuerrücklage (reserviert)", "Pillar 3a": "Säule 3a", "Pension fund (BVG)": "Pensionskasse (BVG)", "Securities": "Wertschriften", "Crypto": "Krypto",
  "Other cash": "Weiteres Geld", "Deposits": "Kautionen", "Deposit": "Kaution", "Debts": "Schulden", "Debt": "Schuld",

  // ---- salary
  "Display currency (converted with yearly average rates)": "Anzeigewährung (umgerechnet mit Jahresmittelkursen)", "Add payslips": "Lohnabrechnungen hinzufügen",
  "Payslip PDFs: each replaces what its employer had stored for that month": "Lohnabrechnungen als PDF: Jede ersetzt, was für diesen Arbeitgeber und Monat gespeichert war",
  "No salary data yet": "Noch keine Gehaltsdaten", "No salary history yet": "Noch kein Gehaltsverlauf", "Add payslips (button above) or enter months by hand under “Payments & sources”.": "Füge oben Lohnabrechnungen hinzu oder trag Monate unter «Zahlungen & Quellen» von Hand ein.",
  "Since {} · last payslip {}": "Seit {} · letzte Lohnabrechnung {}", "· {} months forecast until {}": "· {} Monate Prognose bis {}", "· {} months reconstructed (≈)": "· {} Monate rekonstruiert (≈)", "{} · shown in {}": "{} · Anzeige in {}",
  "· incl. {} mo. forecast": "· inkl. {} Mon. Prognose", "click a job under “Career steps”": "klick unter «Karriereschritte» auf eine Stelle", "{} a year": "{} pro Jahr", "since {}, {}": "seit {}, {}", "{} → {} a month": "{} → {} im Monat",
  "Monthly gross today": "Heutiger Monatslohn brutto", "net · {}": "netto · {}", "typical month up to {}": "typischer Monat bis {}", "Growth": "Wachstum",
  "Typical monthly gross now vs. at the start of the chosen job": "Typischer Monatslohn brutto: heute gegenüber dem Anfang der gewählten Stelle",
  "Best full year": "Bestes volles Jahr", "net{}": "netto{}", "Earned so far": "Bisher verdient", "net · since {}": "netto · seit {}", "Kept of gross": "Netto vom Brutto", "Net as a share of gross in the last full year": "Anteil des Nettos am Brutto im letzten vollen Jahr",
  "(paid in CHF)": "(in CHF bezahlt)", "in {}{}{}": "{}{}{}",
  "What you earned per year": "Was du pro Jahr verdient hast", "Bars = gross, line = net. Hatched = planned, not paid yet. Hover a year for details.": "Balken = brutto, Linie = netto. Schraffiert = geplant, noch nicht bezahlt. Maus über ein Jahr zeigt Details.",
  "Gross": "Brutto", "Net only": "Nur netto", "Net": "Netto", "Gross and net income per year": "Brutto- und Nettoeinkommen pro Jahr", "Net, planned": "Netto, geplant", "Student grant (BAföG)": "BAföG",
  "Extras (bonus, side jobs, refunds)": "Extras (Bonus, Nebenjobs, Rückerstattungen)", "Planned": "Geplant",
  "· {} of {} months planned": "· {} von {} Monaten geplant", "· {} months": "· {} Monate", "· ≈ {} reconstructed": "· ≈ {} rekonstruiert", "Gross {} · net {} ({}% kept)": "Brutto {} · netto {} ({}%)", "{} gross vs. {}": "{} brutto gegenüber {}",
  "Monthly pay": "Monatslohn", "Monthly pay over time": "Monatslohn im Verlauf", "Everything paid per month, bonus months included. Lines mark a new employer, dashed = planned.": "Alles, was pro Monat bezahlt wurde, auch Bonusmonate. Linien markieren einen neuen Arbeitgeber, gestrichelt = geplant.",
  "Monthly gross and net pay": "Monatslohn brutto und netto", "· planned": "· geplant", "· reconstructed": "· rekonstruiert", "Grant": "Förderung", "Paid by": "Bezahlt von", "Paid in {}: {} gross": "Bezahlt in {}: {} brutto", "gross": "brutto", "net": "netto", "Source: {}": "Quelle: {}",
  "Career": "Karriere", "Career steps": "Karriereschritte", "Typical monthly gross (median, so a bonus does not count) at the start and end of each job. Click a job to measure the growth since then.":
    "Typischer Monatslohn brutto (Median, ein Bonus zählt also nicht) am Anfang und Ende jeder Stelle. Klick auf eine Stelle misst das Wachstum seither.",
  "1 year": "1 Jahr", "{} years": "{} Jahre", "{} months": "{} Monate", "Measure growth from here": "Wachstum ab hier messen", "Student grant – not a salary": "BAföG – kein Gehalt", "(planned)": "(geplant)", "· grant": "· Förderung", "· side job": "· Nebenjob",
  "{} vs. the job before ·": "{} gegenüber der Stelle davor ·", "a month, gross": "im Monat, brutto",
  "Year table": "Jahrestabelle", "Year by year": "Jahr für Jahr", "Year": "Jahr", "Kept": "Netto-Anteil", "vs. year before": "gegenüber Vorjahr", "planned": "geplant", "{} mo. planned": "{} Mon. geplant", "{} mo.": "{} Mon.", "≈ {} mo.": "≈ {} Mon.",
  "Months without payslip, reconstructed from the salary certificate": "Monate ohne Lohnabrechnung, aus dem Lohnausweis rekonstruiert",
  "Shown in {}. Gross includes allowances paid with the salary (e.g. representation fees).": "Anzeige in {}. Brutto enthält Zulagen, die mit dem Lohn bezahlt werden (z.B. Repräsentationsspesen).",
  "Converted with yearly average rates (CHF per EUR): {}.": "Umgerechnet mit Jahresmittelkursen (CHF pro EUR): {}.",
  "Payments & sources": "Zahlungen & Quellen", "Every stored payment with the document it comes from. ≈ = reconstructed, not from a payslip. Click a row to correct it.":
    "Jede gespeicherte Zahlung mit dem Dokument, aus dem sie stammt. ≈ = rekonstruiert, nicht aus einer Lohnabrechnung. Klick auf eine Zeile korrigiert sie.",
  "≈ estimated": "≈ geschätzt", "Month": "Monat", "What": "Was", "Add or correct a payment": "Zahlung hinzufügen oder korrigieren", "a month without payslip, a bonus, a side job …": "ein Monat ohne Lohnabrechnung, ein Bonus, ein Nebenjob …",
  "Type": "Art", "On top (bonus, side job …)": "Zusätzlich (Bonus, Nebenjob …)", "e.g. Example Ltd": "z.B. Muster AG", "Salary / Performance bonus …": "Gehalt / Leistungsbonus …", "Net paid out": "Netto ausbezahlt",
  "from a document": "aus einem Dokument", "estimated": "geschätzt", "Correct {} · {} · {}": "Korrigieren: {} · {} · {}", "Saved {}": "{} gespeichert", "Really delete?": "Wirklich löschen?", "Deleted {} · {}": "{} · {} gelöscht",
  "Stored {}": "Gespeichert: {}", "Not read: {}": "Nicht gelesen: {}", "Nothing read": "Nichts gelesen",
  "Side job": "Nebenjob", "Extra": "Extra", "Performance bonus": "Leistungsbonus", "Referral bonus": "Empfehlungsbonus", "Unknown": "Unbekannt", "Entered by hand": "Von Hand eingetragen",
  "month must be YYYY-MM": "Monat bitte als JJJJ-MM", "payer is required": "«Bezahlt von» fehlt", "gross or net is required": "Brutto oder netto fehlt",
  "unknown payslip layout – add the month by hand": "unbekannter Aufbau der Lohnabrechnung – trag den Monat von Hand ein",
  "payslip without BRUTTOLOHN / NETTOLOHN": "Lohnabrechnung ohne BRUTTOLOHN / NETTOLOHN",
};
// Texts with changing parts that come ready-made from the server
const MUSTER = {
  "Payslip {}": "Lohnabrechnung {}", "Forecast (as payslip {})": "Prognose (wie Lohnabrechnung {})", "Workbook {} (History_Salary)": "Arbeitsmappe {} (History_Salary)", "{} · {} account": "{} · {}-Konto", "error: {}": "Fehler: {}",
  "The bank reported: {}": "Die Bank meldet: {}", "Code not accepted ({}). Codes expire after a few minutes: connect again and paste right away.": "Code nicht angenommen ({}). Codes laufen nach wenigen Minuten ab: nochmals verbinden und sofort einfügen.",
  "invalid balance: {}": "ungültiger Saldo: {}", "invalid value: {}": "ungültiger Wert: {}", "missing {}": "es fehlt: {}",
};
