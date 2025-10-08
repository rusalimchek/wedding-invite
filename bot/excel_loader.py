"""Excel data loader for supplier records."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List

from openpyxl import load_workbook

from .config import _normalize_phone

logger = logging.getLogger(__name__)


@dataclass
class SupplierRecord:
    """Represents a single supplier row."""

    phone: str
    object_name: str
    address: str | None
    contact: str | None
    comment: str | None


class SupplierDirectory:
    """Loads and queries supplier records from an Excel workbook."""

    def __init__(self, workbook_path: str | Path):
        self._workbook_path = Path(workbook_path)
        self._records: Dict[str, List[SupplierRecord]] = {}

    def load(self) -> None:
        """Load supplier records from the Excel file."""
        if not self._workbook_path.exists():
            raise FileNotFoundError(f"Excel file not found: {self._workbook_path}")

        workbook = load_workbook(self._workbook_path, data_only=True)
        try:
            sheet = workbook.active

            headers = [str(cell.value).strip() if cell.value else "" for cell in sheet[1]]
            header_map = {name.lower(): idx for idx, name in enumerate(headers)}

            if "телефон" not in header_map:
                raise ValueError("Excel file must contain a 'Телефон' column")

            phone_idx = header_map["телефон"]
            object_idx = header_map.get("объект")
            address_idx = header_map.get("адрес доставки")
            contact_idx = header_map.get("контакт на объекте")
            comment_idx = header_map.get("комментарий")

            self._records.clear()

            for row in sheet.iter_rows(min_row=2, values_only=True):
                phone_raw = row[phone_idx]
                if not phone_raw:
                    continue

                phone = _normalize_phone(str(phone_raw))
                object_name = (
                    str(row[object_idx]).strip()
                    if object_idx is not None and row[object_idx]
                    else ""
                )
                address = _clean_value(row[address_idx]) if address_idx is not None else None
                contact = _clean_value(row[contact_idx]) if contact_idx is not None else None
                comment = _clean_value(row[comment_idx]) if comment_idx is not None else None

                record = SupplierRecord(
                    phone=phone,
                    object_name=object_name,
                    address=address,
                    contact=contact,
                    comment=comment,
                )
                self._records.setdefault(phone, []).append(record)

            logger.info("Loaded %s supplier phone entries", len(self._records))
        finally:
            workbook.close()

    def refresh(self) -> None:
        """Reload workbook data from disk."""
        logger.info("Refreshing supplier workbook from %s", self._workbook_path)
        self.load()

    def get_records(self, phone: str) -> List[SupplierRecord]:
        return list(self._records.get(_normalize_phone(phone), []))

    def all_records(self) -> Iterable[SupplierRecord]:
        for entries in self._records.values():
            yield from entries


def _clean_value(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


__all__ = ["SupplierRecord", "SupplierDirectory"]
