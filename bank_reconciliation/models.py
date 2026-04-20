import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Tuple

try:
    from dateutil import parser as dateutil_parser
    HAS_DATEUTIL = True
except ImportError:
    HAS_DATEUTIL = False


DATE_FORMATS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y%m%d",
    "%y%m%d",
    "%Y.%m.%d",
    "%d.%m.%Y",
    "%Y年%m月%d日",
    "%Y年%m月%d号",
    "%m月%d日",
    "%m/%d",
    "%m-%d",
]


CHINESE_NUM_MAPPING = {
    "零": "0", "〇": "0", "一": "1", "二": "2", "三": "3", "四": "4",
    "五": "5", "六": "6", "七": "7", "八": "8", "九": "9",
    "十": "10", "十一": "11", "十二": "12", "十三": "13", "十四": "14",
    "十五": "15", "十六": "16", "十七": "17", "十八": "18", "十九": "19",
    "二十": "20", "二十一": "21", "二十二": "22", "二十三": "23",
    "二十四": "24", "二十五": "25", "二十六": "26", "二十七": "27",
    "二十八": "28", "二十九": "29", "三十": "30", "三十一": "31",
    "壹": "1", "贰": "2", "叁": "3", "肆": "4", "伍": "5",
    "陆": "6", "柒": "7", "捌": "8", "玖": "9",
    "拾": "10", "佰": "100", "仟": "1000",
}


def chinese_to_number(chinese_text: str) -> str:
    if not chinese_text:
        return ""
    
    text = chinese_text
    
    for chinese, arabic in CHINESE_NUM_MAPPING.items():
        text = text.replace(chinese, arabic)
    
    return text


@dataclass
class Transaction:
    id: str
    date: date
    amount: Decimal
    description: str
    transaction_type: str = "UNKNOWN"
    direction: str = "UNKNOWN"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if isinstance(self.amount, (int, float)):
            self.amount = Decimal(str(self.amount))
        elif isinstance(self.amount, str):
            self.amount = Decimal(self.amount)
        
        if isinstance(self.date, str):
            self.date = self._parse_date(self.date)
        
        if self.transaction_type == "UNKNOWN":
            if self.amount < 0:
                self.transaction_type = "DEBIT"
            elif self.amount > 0:
                self.transaction_type = "CREDIT"
        
        if self.direction == "UNKNOWN":
            if self.amount < 0:
                self.direction = "EXPENSE"
            elif self.amount > 0:
                self.direction = "INCOME"
        
        if self.amount < 0 and self.transaction_type == "CREDIT":
            self.amount = abs(self.amount)
            self.transaction_type = "DEBIT"
        if self.amount > 0 and self.transaction_type == "DEBIT":
            self.amount = -self.amount
    
    @staticmethod
    def _chinese_to_arabic(text: str) -> str:
        return chinese_to_number(text)
    
    @staticmethod
    def _parse_date(date_str: str) -> date:
        if not date_str:
            raise ValueError("日期字符串为空")
        
        date_str = str(date_str).strip()
        
        date_str = Transaction._chinese_to_arabic(date_str)
        
        today = date.today()
        current_year = today.year
        
        if HAS_DATEUTIL:
            try:
                dt = dateutil_parser.parse(date_str, fuzzy=True, default=datetime(current_year, 1, 1))
                result = dt.date()
                if result > today:
                    result = date(current_year - 1, result.month, result.day)
                return result
            except (ValueError, TypeError):
                pass
        
        date_str = re.sub(r'\s+', '', date_str)
        date_str = re.sub(r'[年月日号/.\-]+', '-', date_str)
        date_str = date_str.strip('-')
        
        match = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})$', date_str)
        if match:
            try:
                return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            except ValueError:
                pass
        
        match = re.match(r'^(\d{1,2})-(\d{1,2})$', date_str)
        if match:
            try:
                month = int(match.group(1))
                day = int(match.group(2))
                if month > 12:
                    month, day = day, month
                result = date(current_year, month, day)
                if result > today:
                    result = date(current_year - 1, month, day)
                return result
            except ValueError:
                pass
        
        match = re.match(r'^(\d{6})$', date_str)
        if match:
            try:
                yymm = int(date_str[:2])
                mm = int(date_str[2:4])
                dd = int(date_str[4:6])
                if yymm < 50:
                    year = 2000 + yymm
                else:
                    year = 1900 + yymm
                return date(year, mm, dd)
            except ValueError:
                pass
        
        match = re.match(r'^(\d{8})$', date_str)
        if match:
            try:
                year = int(date_str[:4])
                month = int(date_str[4:6])
                day = int(date_str[6:8])
                return date(year, month, day)
            except ValueError:
                pass
        
        date_str = str(date_str).strip()
        
        for fmt in DATE_FORMATS:
            try:
                dt = datetime.strptime(date_str, fmt)
                if fmt == "%m月%d日" or fmt == "%m/%d" or fmt == "%m-%d":
                    result = date(current_year, dt.month, dt.day)
                    if result > today:
                        result = date(current_year - 1, dt.month, dt.day)
                    return result
                return dt.date()
            except ValueError:
                continue
        
        raise ValueError(f"无法解析日期格式: {date_str}")
    
    def is_debit(self) -> bool:
        return self.transaction_type == "DEBIT" or self.amount < 0
    
    def is_credit(self) -> bool:
        return self.transaction_type == "CREDIT" or self.amount > 0
    
    def is_expense(self) -> bool:
        return self.direction == "EXPENSE" or self.amount < 0
    
    def is_income(self) -> bool:
        return self.direction == "INCOME" or self.amount > 0
    
    def get_abs_amount(self) -> Decimal:
        return abs(self.amount)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "amount": str(self.amount),
            "abs_amount": str(self.get_abs_amount()),
            "description": self.description,
            "transaction_type": self.transaction_type,
            "direction": self.direction,
            "is_debit": self.is_debit(),
            "is_credit": self.is_credit(),
            "is_expense": self.is_expense(),
            "is_income": self.is_income(),
            "metadata": self.metadata,
        }


def is_direction_compatible(bank_trans: Transaction, company_trans: Transaction) -> Tuple[bool, str]:
    bank_debit = bank_trans.is_debit()
    bank_credit = bank_trans.is_credit()
    company_expense = company_trans.is_expense()
    company_income = company_trans.is_income()
    
    if bank_debit and company_expense:
        return True, "银行支出 == 企业支出"
    elif bank_credit and company_income:
        return True, "银行收入 == 企业收入"
    elif bank_debit and company_income:
        return False, "方向不匹配: 银行支出 vs 企业收入"
    elif bank_credit and company_expense:
        return False, "方向不匹配: 银行收入 vs 企业支出"
    
    return True, "方向未知，假设兼容"
