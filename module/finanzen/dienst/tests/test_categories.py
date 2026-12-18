from app import categories as C


def _rules(monkeypatch, owner, family):
    monkeypatch.setattr(C, "INTERNAL", C._compile(C._GENERIC + [C._name_pattern(owner)]))
    monkeypatch.setattr(C, "FAMILY", C._compile([C._name_pattern(family)]))


def test_own_transfers_and_family_are_not_income(monkeypatch):
    _rules(monkeypatch, ["Max-Peter Muster"], ["Anna Muster"])
    internal = ["To CHF MB:ab12cd34", "Exchanged to EUR", "Top-Up by *1234", "Revolut**1234*", "Revolut Bank UAB",
                "MAX PETER MUSTER", "Muster Max-Peter oder Anna", "Muster, Max Peter"]
    for cp in internal:
        assert C.categorize(cp) == "internal", cp
    for cp in ["Anna Muster", "Muster, Anna", "From Anna M"]:
        assert C.categorize(cp) == "family", cp
    for cp in ["Coop-4120 Musterdorf", "EXAMPLE CONSULTING SA", "Annabelle Mustermann", "Muster Immobilien AG"]:
        assert C.categorize(cp) == "external", cp


def test_no_names_configured_still_catches_provider_patterns(monkeypatch):
    _rules(monkeypatch, [], [])
    assert C.categorize("Exchanged to EUR") == "internal"
    assert C.categorize("Anna Muster") == "external"


def test_savings_and_family_labels(monkeypatch):
    _rules(monkeypatch, ["Max Muster"], ["Anna Muster"])
    monkeypatch.setattr(C, "SAVINGS", C._compile(C._SAVINGS + [r"^UBS AG$"]))
    assert C.categorize("VIAC Vorsorge 3a") == "savings"
    assert C.categorize("Terzo Vorsorgestiftung der WIR Bank", "e-banking payment order") == "savings"
    assert C.categorize("UBS AG", "e-banking payment order") == "savings"
    assert C.categorize("UBS Switzerland AG", "direct debit") == "external"
    assert C.categorize("From Anna M") == "family"


def test_bank_reversal_of_own_transfer_is_internal():
    rows = [
        {"id": "out", "account_id": "A", "booking_date": "2026-01-27", "amount": -20000.0, "category": "internal",
         "counterparty": "Max Muster", "description": ""},
        {"id": "back", "account_id": "A", "booking_date": "2026-01-28", "amount": 20000.0, "category": "external",
         "counterparty": "UBS SWITZERLAND AG", "description": "payment"},
        {"id": "friend", "account_id": "A", "booking_date": "2026-01-28", "amount": 20000.0, "category": "external",
         "counterparty": "Peter Freund", "description": "credit"},
        {"id": "late", "account_id": "A", "booking_date": "2026-03-01", "amount": 20000.0, "category": "external",
         "counterparty": "UBS SWITZERLAND AG", "description": "payment"},
    ]
    assert C.reversals(rows) == {"back"}


def test_revolut_stocks_and_crypto_count_as_saved(monkeypatch):
    _rules(monkeypatch, [], [])
    for cp in ["To investment account", "Exchanged to BTC", "Exchanged to 1INCH", "Exchanged to AAVE"]:
        assert C.categorize(cp) == "savings", cp
    for cp in ["Exchanged to EUR", "Exchanged to CHF Holidays", "Exchanged to TRY"]:
        assert C.categorize(cp) == "internal", cp


def test_crypto_sales_and_outside_brokers_are_investments(monkeypatch):
    _rules(monkeypatch, [], [])
    for cp in ["Exchanged to CHF (from ETH)", "From investment account", "Binance", "CB Payments Ltd",
               "Swissquote Bank Ltd", "http //www.binance.com"]:
        assert C.categorize(cp) == "savings", cp
    assert C.categorize("Exchanged to CHF") == "internal"          # plain EUR→CHF exchange


def test_connector_marks_crypto_sale_with_source_currency():
    from app.connectors import enable_banking as eb
    tx = {"status": "BOOK", "entry_reference": "r1", "booking_date": "2025-05-07",
          "transaction_amount": {"amount": "23.56", "currency": "CHF"}, "credit_debit_indicator": "CRDT",
          "remittance_information": ["Exchanged to CHF"], "exchange_rate": {"unit_currency": "ORN"}}
    assert eb._tx_from_api(tx, "a").description == "Exchanged to CHF (from ORN)"
    tx["exchange_rate"] = {"unit_currency": "EUR"}
    assert eb._tx_from_api(tx, "a").description == "Exchanged to CHF"
