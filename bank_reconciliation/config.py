DEFAULT_DATE_TOLERANCE_DAYS = 2
DEFAULT_AMOUNT_TOLERANCE = 0.01
DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD = 0.6

DEFAULT_BANK_COLUMNS = {
    "date": ["交易日期", "日期", "date", "Date", "交易时间"],
    "amount": ["交易金额", "金额", "amount", "Amount"],
    "description": ["交易描述", "摘要", "描述", "description", "Description", "备注"],
    "transaction_type": ["交易类型", "类型", "type", "Type", "借贷标志", "借贷方向"],
    "debit": ["借方", "支出", "debit", "Debit", "付出"],
    "credit": ["贷方", "收入", "credit", "Credit", "收入"],
}

DEFAULT_COMPANY_COLUMNS = {
    "date": ["交易日期", "日期", "date", "Date", "记账日期"],
    "amount": ["交易金额", "金额", "amount", "Amount"],
    "description": ["交易描述", "摘要", "描述", "description", "Description", "备注"],
    "direction": ["方向", "借贷", "收支类型", "类型"],
    "expense": ["支出", "借方", "借", "expense"],
    "income": ["收入", "贷方", "贷", "income"],
    "voucher_no": ["凭证号", "凭证编号", "voucher", "Voucher"],
}

DEBIT_KEYWORDS = ["支出", "付出", "付款", "debit", "Debit", "DEBIT", "借", "借方", "-"]
CREDIT_KEYWORDS = ["收入", "收款", "进账", "credit", "Credit", "CREDIT", "贷", "贷方", "+"]

EXPENSE_KEYWORDS = ["支出", "借", "debit", "费用", "成本"]
INCOME_KEYWORDS = ["收入", "贷", "credit", "收益", "收款"]
