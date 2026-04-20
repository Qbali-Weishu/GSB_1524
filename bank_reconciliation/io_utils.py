import csv
import json
from datetime import date
from decimal import Decimal
from typing import List, Optional, Dict, Any
from .models import Transaction
from .config import (
    DEFAULT_BANK_COLUMNS,
    DEFAULT_COMPANY_COLUMNS,
    DEBIT_KEYWORDS,
    CREDIT_KEYWORDS,
    EXPENSE_KEYWORDS,
    INCOME_KEYWORDS,
)


class ColumnMapping:
    def __init__(self, mapping: Dict[str, str] = None):
        self.mapping = mapping or {}
    
    @classmethod
    def from_json(cls, json_str: str) -> 'ColumnMapping':
        try:
            mapping = json.loads(json_str)
            return cls(mapping)
        except json.JSONDecodeError:
            raise ValueError(f"无效的JSON格式: {json_str}")
    
    @classmethod
    def from_file(cls, filepath: str) -> 'ColumnMapping':
        with open(filepath, 'r', encoding='utf-8') as f:
            mapping = json.load(f)
        return cls(mapping)
    
    def get_column(self, key: str, default: str = None) -> Optional[str]:
        return self.mapping.get(key, default)
    
    def to_dict(self) -> Dict[str, str]:
        return self.mapping.copy()


def find_column(row: Dict[str, str], possible_names: List[str], column_mapping: ColumnMapping = None) -> Optional[str]:
    if column_mapping:
        for key in possible_names:
            mapped_name = column_mapping.get_column(key)
            if mapped_name and mapped_name in row:
                return row[mapped_name]
    
    row_keys_lower = {k.lower(): k for k in row.keys()}
    
    for name in possible_names:
        name_lower = name.lower()
        if name in row:
            return row[name]
        if name_lower in row_keys_lower:
            return row[row_keys_lower[name_lower]]
    
    return None


def infer_transaction_type(value: str, amount_str: str = None) -> str:
    if not value:
        if amount_str:
            try:
                amount = Decimal(str(amount_str).replace(',', ''))
                if amount < 0:
                    return "DEBIT"
                elif amount > 0:
                    return "CREDIT"
            except:
                pass
        return "UNKNOWN"
    
    value_lower = str(value).strip().lower()
    
    for kw in DEBIT_KEYWORDS:
        if kw.lower() in value_lower:
            return "DEBIT"
    
    for kw in CREDIT_KEYWORDS:
        if kw.lower() in value_lower:
            return "CREDIT"
    
    if value_lower in ['支出', '付出', '付款', '借', '借方', '-', 'debit']:
        return "DEBIT"
    if value_lower in ['收入', '进账', '收款', '贷', '贷方', '+', 'credit']:
        return "CREDIT"
    
    return "UNKNOWN"


def infer_direction(value: str, amount_str: str = None) -> str:
    if not value:
        if amount_str:
            try:
                amount = Decimal(str(amount_str).replace(',', ''))
                if amount < 0:
                    return "EXPENSE"
                elif amount > 0:
                    return "INCOME"
            except:
                pass
        return "UNKNOWN"
    
    value_lower = str(value).strip().lower()
    
    for kw in EXPENSE_KEYWORDS:
        if kw.lower() in value_lower:
            return "EXPENSE"
    
    for kw in INCOME_KEYWORDS:
        if kw.lower() in value_lower:
            return "INCOME"
    
    return "UNKNOWN"


def parse_amount(amount_str: str, transaction_type: str = None, direction: str = None) -> Decimal:
    if amount_str is None:
        return Decimal("0")
    
    amount_str = str(amount_str).strip()
    
    amount_str = amount_str.replace(',', '')
    amount_str = amount_str.replace('，', '')
    amount_str = amount_str.replace(' ', '')
    amount_str = amount_str.replace('¥', '')
    amount_str = amount_str.replace('￥', '')
    amount_str = amount_str.replace('$', '')
    amount_str = amount_str.replace('元', '')
    
    is_negative = False
    if amount_str.startswith('-'):
        is_negative = True
        amount_str = amount_str[1:]
    elif amount_str.startswith('+'):
        amount_str = amount_str[1:]
    
    if amount_str.startswith('(') and amount_str.endswith(')'):
        is_negative = True
        amount_str = amount_str[1:-1]
    
    try:
        amount = Decimal(amount_str)
    except:
        amount = Decimal("0")
    
    if is_negative:
        amount = -amount
    
    return amount


def count_csv_columns(file_path: str, encoding: str = "utf-8") -> int:
    max_columns = 0
    with open(file_path, "r", encoding=encoding) as f:
        reader = csv.reader(f)
        for row in reader:
            col_count = len(row)
            if col_count > max_columns:
                max_columns = col_count
    return max_columns if max_columns > 0 else 10


class CSVReader:
    def __init__(self, bank_column_mapping: ColumnMapping = None, company_column_mapping: ColumnMapping = None):
        self.bank_column_mapping = bank_column_mapping or ColumnMapping()
        self.company_column_mapping = company_column_mapping or ColumnMapping()
    
    @staticmethod
    def read_bank_statement(
        file_path: str, 
        column_mapping: ColumnMapping = None,
        has_header: bool = True,
        encoding: str = "utf-8",
    ) -> List[Transaction]:
        transactions = []
        
        column_count = count_csv_columns(file_path, encoding)
        fieldnames = [f"col_{i}" for i in range(column_count)]
        
        with open(file_path, "r", encoding=encoding) as f:
            if has_header:
                reader = csv.DictReader(f)
            else:
                reader = csv.DictReader(f, fieldnames=fieldnames)
            
            for idx, row in enumerate(reader):
                try:
                    date_str = find_column(row, DEFAULT_BANK_COLUMNS["date"], column_mapping)
                    if not date_str:
                        date_str = find_column(row, ["日期", "交易日期", "date", "Date"], column_mapping)
                    
                    amount_str = find_column(row, DEFAULT_BANK_COLUMNS["amount"], column_mapping)
                    if not amount_str:
                        amount_str = find_column(row, ["金额", "交易金额", "amount", "Amount"], column_mapping)
                    
                    description = find_column(row, DEFAULT_BANK_COLUMNS["description"], column_mapping)
                    if not description:
                        description = find_column(row, ["摘要", "描述", "备注", "description", "Description"], column_mapping) or ""
                    
                    type_str = find_column(row, DEFAULT_BANK_COLUMNS["transaction_type"], column_mapping)
                    if not type_str:
                        type_str = find_column(row, ["类型", "交易类型", "借贷", "type", "Type"], column_mapping)
                    
                    debit_str = find_column(row, DEFAULT_BANK_COLUMNS["debit"], column_mapping)
                    credit_str = find_column(row, DEFAULT_BANK_COLUMNS["credit"], column_mapping)
                    
                    transaction_type = "UNKNOWN"
                    amount = Decimal("0")
                    
                    if debit_str and Decimal(str(debit_str).replace(',', '')) != 0:
                        amount = -parse_amount(debit_str)
                        transaction_type = "DEBIT"
                    elif credit_str and Decimal(str(credit_str).replace(',', '')) != 0:
                        amount = parse_amount(credit_str)
                        transaction_type = "CREDIT"
                    elif amount_str:
                        transaction_type = infer_transaction_type(type_str, amount_str)
                        amount = parse_amount(amount_str)
                    
                    if date_str is None:
                        raise ValueError(f"缺少日期列，行数据: {row}")
                    if amount_str is None and debit_str is None and credit_str is None:
                        raise ValueError(f"缺少金额列，行数据: {row}")
                    
                    trans = Transaction(
                        id=f"BANK_{idx:06d}",
                        date=date_str,
                        amount=amount,
                        description=description,
                        transaction_type=transaction_type,
                        metadata={"row": idx, "original": dict(row)},
                    )
                    transactions.append(trans)
                except Exception as e:
                    print(f"警告: 跳过无效的银行交易记录 (行 {idx+1}): {e}")
        
        return transactions
    
    @staticmethod
    def read_company_books(
        file_path: str, 
        column_mapping: ColumnMapping = None,
        has_header: bool = True,
        encoding: str = "utf-8",
    ) -> List[Transaction]:
        transactions = []
        
        column_count = count_csv_columns(file_path, encoding)
        fieldnames = [f"col_{i}" for i in range(column_count)]
        
        with open(file_path, "r", encoding=encoding) as f:
            if has_header:
                reader = csv.DictReader(f)
            else:
                reader = csv.DictReader(f, fieldnames=fieldnames)
            
            for idx, row in enumerate(reader):
                try:
                    date_str = find_column(row, DEFAULT_COMPANY_COLUMNS["date"], column_mapping)
                    if not date_str:
                        date_str = find_column(row, ["日期", "记账日期", "date", "Date"], column_mapping)
                    
                    amount_str = find_column(row, DEFAULT_COMPANY_COLUMNS["amount"], column_mapping)
                    if not amount_str:
                        amount_str = find_column(row, ["金额", "交易金额", "amount", "Amount"], column_mapping)
                    
                    description = find_column(row, DEFAULT_COMPANY_COLUMNS["description"], column_mapping)
                    if not description:
                        description = find_column(row, ["摘要", "描述", "备注", "description", "Description"], column_mapping) or ""
                    
                    direction_str = find_column(row, DEFAULT_COMPANY_COLUMNS["direction"], column_mapping)
                    if not direction_str:
                        direction_str = find_column(row, ["借贷", "方向", "收支", "type"], column_mapping)
                    
                    expense_str = find_column(row, DEFAULT_COMPANY_COLUMNS["expense"], column_mapping)
                    income_str = find_column(row, DEFAULT_COMPANY_COLUMNS["income"], column_mapping)
                    
                    voucher_no = find_column(row, DEFAULT_COMPANY_COLUMNS["voucher_no"], column_mapping)
                    if not voucher_no:
                        voucher_no = find_column(row, ["凭证号", "凭证", "voucher"], column_mapping) or f"VOUCHER_{idx:06d}"
                    
                    direction = "UNKNOWN"
                    amount = Decimal("0")
                    
                    if expense_str and Decimal(str(expense_str).replace(',', '')) != 0:
                        amount = -parse_amount(expense_str)
                        direction = "EXPENSE"
                    elif income_str and Decimal(str(income_str).replace(',', '')) != 0:
                        amount = parse_amount(income_str)
                        direction = "INCOME"
                    elif amount_str:
                        direction = infer_direction(direction_str, amount_str)
                        amount = parse_amount(amount_str)
                    
                    transaction_type = "DEBIT" if amount < 0 else "CREDIT" if amount > 0 else "UNKNOWN"
                    
                    if date_str is None:
                        raise ValueError(f"缺少日期列，行数据: {row}")
                    if amount_str is None and expense_str is None and income_str is None:
                        raise ValueError(f"缺少金额列，行数据: {row}")
                    
                    trans = Transaction(
                        id=f"COMPANY_{idx:06d}",
                        date=date_str,
                        amount=amount,
                        description=description,
                        transaction_type=transaction_type,
                        direction=direction,
                        metadata={"voucher_no": voucher_no, "row": idx, "original": dict(row)},
                    )
                    transactions.append(trans)
                except Exception as e:
                    print(f"警告: 跳过无效的企业交易记录 (行 {idx+1}): {e}")
        
        return transactions
