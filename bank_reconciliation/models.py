from datetime import date, datetime
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Optional, Dict, Any


@dataclass
class Transaction:
    id: str
    date: date
    amount: Decimal
    description: str
    transaction_type: str = "DEBIT"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if isinstance(self.amount, (int, float)):
            self.amount = Decimal(str(self.amount))
        elif isinstance(self.amount, str):
            self.amount = Decimal(self.amount)
        
        if isinstance(self.date, str):
            self.date = self._parse_date(self.date)
    
    @staticmethod
    def _parse_date(date_str: str) -> date:
        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%Y%m%d",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"无法解析日期格式: {date_str}")
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "amount": str(self.amount),
            "description": self.description,
            "transaction_type": self.transaction_type,
            "metadata": self.metadata,
        }
