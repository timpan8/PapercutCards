import base64
import tempfile
from pathlib import Path

import pandas as pd

from papercut_core import Analyzer


def write_csv(path: Path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)


def test_required_scenarios():
    logs = []
    a = Analyzer(logs.append)
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        users = tdp / "users.csv"
        cards = tdp / "cards.csv"

        b64_123 = base64.b64encode(b"123").decode("ascii")

        write_csv(
            users,
            [
                {"Email [REQUIRED]": "a@x", "Username": "a", "Full name": "Anna Test", "Card number 1": "", "Card number 2": "", "Card number 3": "", "Card number 4": "", "Card number 5": ""},
                {"Email [REQUIRED]": "b@x", "Username": "b", "Full name": "Bertil Test", "Card number 1": b64_123, "Card number 2": "", "Card number 3": "", "Card number 4": "", "Card number 5": ""},
                {"Email [REQUIRED]": "c@x", "Username": "c", "Full name": "Cecilia Test", "Card number 1": "123", "Card number 2": "", "Card number 3": "", "Card number 4": "", "Card number 5": ""},
                {"Email [REQUIRED]": "d@x", "Username": "d", "Full name": "David Test", "Card number 1": "x1", "Card number 2": "x2", "Card number 3": "x3", "Card number 4": "x4", "Card number 5": ""},
                {"Email [REQUIRED]": "e@x", "Username": "e", "Full name": "Åke Öst", "Card number 1": "", "Card number 2": "", "Card number 3": "", "Card number 4": "", "Card number 5": ""},
            ],
        )

        write_csv(
            cards,
            [
                {"Förnamn": "Anna", "Efternamn": "Test", "MSB Dec [Mifare]": "111"},
                {"Förnamn": "Bertil", "Efternamn": "Test", "MSB Dec [Mifare]": "123"},
                {"Förnamn": "Cecilia", "Efternamn": "Test", "MSB Dec [Mifare]": "123"},
                {"Förnamn": "David", "Efternamn": "Test", "MSB Dec [Mifare]": "999"},
                {"Förnamn": "Ake", "Efternamn": "Ost", "MSB Dec [Mifare]": "555"},
            ],
        )

        a.analyze(str(users), str(cards), loose=True, diacritic=True, mode="Första", strict=False)

    by_email = {d.email: d for d in a.decisions}

    assert by_email["a@x"].decimal_slot == 1 and by_email["a@x"].b64_slot == 2
    assert by_email["b@x"].decimal_slot == 2 and by_email["b@x"].b64_slot is None
    assert by_email["c@x"].decimal_slot is None and by_email["c@x"].b64_slot == 2
    assert by_email["d@x"].decimal_slot == 5 and by_email["d@x"].b64_slot is None
    assert by_email["e@x"].found is True
