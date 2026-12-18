from app.connectors import enable_banking as eb


def test_current_accounts_share_currency_key_with_csv_importer():
    a = {"uid": "u1", "iban": "LT52...", "currency": "EUR", "cash_account_type": "CACC"}
    assert eb.account_key(a) == "revolut:current:EUR"


def test_pockets_get_own_account_and_name():
    p = {"uid": "u2", "iban": None, "currency": "CHF", "cash_account_type": "SVGS",
         "pocket": "Taxes 2025", "name": "Holder"}
    assert eb.account_key(p) == "revolut:pocket:u2"
    assert eb.account_label(p) == "Taxes 2025"


def test_pocket_detected_without_type_info_by_missing_iban():
    assert eb.is_pocket({"uid": "u3", "currency": "CHF"})
    assert not eb.is_pocket({"uid": "u4", "iban": "CH31...", "currency": "CHF"})


def test_same_reference_in_main_and_pocket_is_not_deduplicated():
    tx = {"status": "BOOK", "transaction_amount": {"amount": "50", "currency": "CHF"},
          "credit_debit_indicator": "CRDT", "entry_reference": "ref-1", "booking_date": "2026-01-01"}
    main = eb.statement_from_json({"uid": "m", "iban": "CH31", "currency": "CHF"}, {}, [{"transactions": [tx]}])
    pocket = eb.statement_from_json({"uid": "p", "currency": "CHF"}, {}, [{"transactions": [tx]}])
    assert main.transactions[0].id != pocket.transactions[0].id


def test_pocket_key_survives_a_new_consent():
    api = {"uid": "session-1-uid", "currency": "CHF", "cash_account_type": "SVGS", "details": "Savings",
           "account_id": {"iban": None, "other": {"identification": "rev-pocket-42", "scheme_name": "OTHI"}}}
    renewed = dict(api, uid="session-2-uid")
    a, b = eb.account_from_api(api), eb.account_from_api(renewed)
    assert eb.account_key(a) == eb.account_key(b) == "revolut:pocket:rev-pocket-42"


def test_booked_balance_adds_back_pending_card_payments():
    bal = {"balances": [{"balance_type": "ITAV", "reference_date": "2026-11-22",
                         "balance_amount": {"amount": "139.07", "currency": "CHF"}}]}
    pending = {"status": "PDNG", "transaction_amount": {"amount": "171.23", "currency": "CHF"},
               "credit_debit_indicator": "DBIT"}
    st = eb.statement_from_json({"uid": "m", "iban": "CH31", "currency": "CHF"}, bal, [{"transactions": [pending]}])
    assert {b.type: b.amount for b in st.balances} == {"ITAV": 139.07, "XBKD": 310.30}
    assert st.transactions == []  # pending payments are not stored as bookings
