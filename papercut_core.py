import base64
import csv
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

PAPERCUT_HEADERS = [
    "Email [REQUIRED]",
    "Username",
    "Full name",
    "Card number 1",
    "Access code",
    "Department",
    "Office",
    "Balance",
    "Restricted",
    "Card number 2",
    "Card number 3",
    "Card number 4",
    "Card number 5",
    "[DeleteUser]",
]
CARD_COLS = [f"Card number {i}" for i in range(1, 6)]


def normalize_text(text: str, diacritic_tolerant: bool = True, loose: bool = True) -> str:
    value = " ".join(str(text or "").strip().split()).casefold()
    if diacritic_tolerant:
        value = "".join(
            c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)
        )
    if loose:
        value = re.sub(r"[-\s]+", " ", value)
    return value.strip()


def to_base64_text(msb_dec_str: str) -> str:
    raw = str(msb_dec_str).strip()
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


@dataclass
class Decision:
    email: str
    username: str
    full_name: str
    found: bool
    existing: List[str]
    decimal_card: str
    decimal_slot: Optional[int]
    b64_card: str
    b64_slot: Optional[int]
    status: str
    before_slots: List[str]
    after_slots: List[str]


class Analyzer:
    def __init__(self, logger):
        self.log = logger
        self.decisions: List[Decision] = []
        self.changes_rows: List[Dict[str, str]] = []
        self.unmatched_users: List[Dict[str, str]] = []
        self.unmatched_cards: List[Dict[str, str]] = []
        self.conflicts: List[Dict[str, str]] = []
        self.invalid_cards: List[Dict[str, str]] = []
        self.full_slots: List[Dict[str, str]] = []
        self.summary = {}

    def _read_cards(self, path: str) -> pd.DataFrame:
        suffix = Path(path).suffix.lower()
        if suffix == ".xlsx":
            df = pd.read_excel(path, dtype=str, engine="openpyxl")
        else:
            df = pd.read_csv(path, dtype=str, keep_default_na=False)
        return df.fillna("")

    def _read_users(self, path: str) -> pd.DataFrame:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        return df.fillna("")

    def _resolve_conflict(self, rows: pd.DataFrame, mode: str) -> Tuple[pd.Series, bool]:
        if len(rows) <= 1:
            return rows.iloc[0], False
        if mode == "Senaste OrderDate" and "OrderDate" in rows.columns:
            chosen = rows.sort_values("OrderDate", ascending=False).iloc[0]
        elif mode == "Högsta CardId" and "CardId" in rows.columns:
            tmp = rows.copy()
            tmp["_cid"] = pd.to_numeric(tmp["CardId"], errors="coerce").fillna(-1)
            chosen = tmp.sort_values("_cid", ascending=False).iloc[0]
        else:
            chosen = rows.iloc[0]
        return chosen, True

    def analyze(self, users_path: str, cards_path: str, loose: bool, diacritic: bool, mode: str, strict: bool):
        self.log("Läser PaperCut users export...")
        users = self._read_users(users_path)
        self.log(f"Users rows: {len(users)}")

        self.log("Läser kortlista...")
        cards = self._read_cards(cards_path)
        self.log(f"Card rows: {len(cards)}")

        required = ["Förnamn", "Efternamn", "MSB Dec [Mifare]"]
        for col in required:
            if col not in cards.columns:
                raise ValueError(f"Kortlista saknar kolumn: {col}")

        cards["match_name"] = (
            cards["Förnamn"].astype(str).str.strip() + " " + cards["Efternamn"].astype(str).str.strip()
        ).apply(lambda x: normalize_text(x, diacritic, loose))

        groups = {k: v for k, v in cards.groupby("match_name", dropna=False)}
        matched_keys = set()

        for _, user in users.iterrows():
            full_name = user.get("Full name", "")
            key = normalize_text(full_name, diacritic, loose)
            email = user.get("Email [REQUIRED]", "")
            username = user.get("Username", "")
            before_slots = [str(user.get(c, "")).strip() for c in CARD_COLS]
            existing = [c for c in before_slots if c]

            if key not in groups:
                self.unmatched_users.append({"email": email, "full_name": full_name})
                self.decisions.append(
                    Decision(email, username, full_name, False, existing, "", None, "", None, "Unmatched", before_slots, before_slots[:])
                )
                continue

            rows = groups[key]
            matched_keys.add(key)
            chosen, conflict = self._resolve_conflict(rows, mode)
            if conflict:
                self.conflicts.append(
                    {
                        "email": email,
                        "full_name": full_name,
                        "match_count": str(len(rows)),
                        "resolution": mode,
                    }
                )
                if strict:
                    raise ValueError(f"Conflict för användare {full_name}")

            decimal = str(chosen.get("MSB Dec [Mifare]", "")).strip()
            if not decimal or decimal.lower() == "nan":
                self.invalid_cards.append({"email": email, "full_name": full_name, "reason": "empty_msb_dec"})
                if strict:
                    raise ValueError(f"Ogiltigt kort för {full_name}")
                self.decisions.append(
                    Decision(email, username, full_name, True, existing, "", None, "", None, "Invalid card", before_slots, before_slots[:])
                )
                continue

            b64 = to_base64_text(decimal)
            has_decimal = decimal in existing
            has_b64 = b64 in existing
            after = before_slots[:]
            free_slots = [i for i, val in enumerate(after, start=1) if not val]
            decimal_slot = None
            b64_slot = None
            status = []

            if has_decimal:
                status.append("Already had decimal")
            if has_b64:
                status.append("Already had base64")

            if not has_decimal:
                if free_slots:
                    decimal_slot = free_slots.pop(0)
                    after[decimal_slot - 1] = decimal
                    status.append("Added decimal")
                else:
                    status.append("No free slots")

            if not has_b64:
                if free_slots:
                    b64_slot = free_slots.pop(0)
                    after[b64_slot - 1] = b64
                    status.append("Added base64")
                else:
                    if not has_decimal and decimal_slot is not None:
                        status.append("base64_skipped_no_free_slot")
                    elif has_decimal:
                        status.append("No free slots")

            if decimal_slot is not None or b64_slot is not None:
                out = {h: "" for h in PAPERCUT_HEADERS}
                out["Email [REQUIRED]"] = email
                for idx, slot_val in enumerate(after, start=1):
                    if slot_val != before_slots[idx - 1] and slot_val:
                        out[f"Card number {idx}"] = slot_val
                self.changes_rows.append(out)

            if (not has_decimal and decimal_slot is None) or (not has_b64 and b64_slot is None):
                self.full_slots.append(
                    {
                        "email": email,
                        "full_name": full_name,
                        "needed_decimal": str(not has_decimal),
                        "needed_base64": str(not has_b64),
                        "slot_decimal": str(decimal_slot or ""),
                        "slot_b64": str(b64_slot or ""),
                    }
                )

            status_text = ", ".join(status) if status else "OK"
            self.decisions.append(
                Decision(email, username, full_name, True, existing, decimal, decimal_slot, b64, b64_slot, status_text, before_slots, after)
            )

        matched_card_rows = cards[cards["match_name"].isin(matched_keys)]
        unmatched_cards_df = cards.drop(matched_card_rows.index)
        for _, row in unmatched_cards_df.iterrows():
            self.unmatched_cards.append(
                {
                    "förnamn": row.get("Förnamn", ""),
                    "efternamn": row.get("Efternamn", ""),
                    "msb_dec": row.get("MSB Dec [Mifare]", ""),
                }
            )

        self.summary = {
            "users": len(users),
            "cards": len(cards),
            "matched": len([d for d in self.decisions if d.found]),
            "unmatched": len(self.unmatched_users),
            "changes": len(self.changes_rows),
            "conflicts": len(self.conflicts),
            "invalid": len(self.invalid_cards),
        }
        self.log(f"Analys klar. Ändringar: {self.summary['changes']}")

    def export_import_csv(self, path: str):
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=PAPERCUT_HEADERS)
            writer.writeheader()
            for row in self.changes_rows:
                writer.writerow(row)

    def export_reports(self, folder: str):
        os.makedirs(folder, exist_ok=True)
        pd.DataFrame(self.changes_for_report()).to_csv(Path(folder) / "changes.csv", index=False)
        pd.DataFrame(self.unmatched_users).to_csv(Path(folder) / "unmatched_users.csv", index=False)
        pd.DataFrame(self.unmatched_cards).to_csv(Path(folder) / "unmatched_cards.csv", index=False)
        pd.DataFrame(self.conflicts).to_csv(Path(folder) / "conflicts.csv", index=False)
        pd.DataFrame(self.invalid_cards).to_csv(Path(folder) / "invalid_cards.csv", index=False)
        pd.DataFrame(self.full_slots).to_csv(Path(folder) / "full_slots.csv", index=False)

    def changes_for_report(self):
        rows = []
        for d in self.decisions:
            if d.decimal_slot is not None or d.b64_slot is not None:
                rows.append(
                    {
                        "email": d.email,
                        "full_name": d.full_name,
                        "added_decimal": d.decimal_card if d.decimal_slot else "",
                        "slot_decimal": d.decimal_slot or "",
                        "added_b64": d.b64_card if d.b64_slot else "",
                        "slot_b64": d.b64_slot or "",
                    }
                )
        return rows


