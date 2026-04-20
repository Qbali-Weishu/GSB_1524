import csv
from datetime import date
from decimal import Decimal
from typing import List, Optional
from .models import Transaction


class CSVReader:
    @staticmethod
    def read_bank_statement(file_path: str) -> List[Transaction]:
        transactions = []
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader):
                try:
                    trans_date = Transaction._parse_date(row["交易日期"])
                    amount = Decimal(row["交易金额"])
                    description = row.get("交易描述", row.get("摘要", ""))
                    transaction_type = row.get("交易类型", "UNKNOWN")
                    
                    trans = Transaction(
                        id=f"BANK_{idx:06d}",
                        date=trans_date,
                        amount=amount,
                        description=description,
                        transaction_type=transaction_type,
                        metadata={"row": idx, "original": row},
                    )
                    transactions.append(trans)
                except Exception as e:
                    print(f"警告: 跳过无效的银行交易记录 (行 {idx+1}): {e}")
        
        return transactions
    
    @staticmethod
    def read_company_books(file_path: str) -> List[Transaction]:
        transactions = []
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader):
                try:
                    trans_date = Transaction._parse_date(row["交易日期"])
                    amount = Decimal(row["交易金额"])
                    description = row.get("交易描述", row.get("摘要", ""))
                    voucher_no = row.get("凭证号", f"VOUCHER_{idx:06d}")
                    
                    trans = Transaction(
                        id=f"COMPANY_{idx:06d}",
                        date=trans_date,
                        amount=amount,
                        description=description,
                        transaction_type="COMPANY",
                        metadata={"voucher_no": voucher_no, "row": idx, "original": row},
                    )
                    transactions.append(trans)
                except Exception as e:
                    print(f"警告: 跳过无效的企业交易记录 (行 {idx+1}): {e}")
        
        return transactions
