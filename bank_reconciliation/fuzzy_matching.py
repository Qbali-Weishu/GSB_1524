import difflib
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, Tuple, Set, List, Dict

from .models import Transaction, is_direction_compatible


BUSINESS_KEYWORDS = {
    "alipay": ["支付宝", "alipay", "ali-pay"],
    "wechat": ["微信", "财付通", "wechat", "weixin", "微信支付"],
    "salary": ["工资", "薪资", "代发", "发放", "薪酬"],
    "fee": ["手续费", "服务费", "费用", "fee"],
    "tax": ["税费", "税务", "增值税", "tax"],
    "rent": ["租金", "房租", "rent"],
    "utility": ["水电费", "通讯费", "电话费", "宽带费"],
    "interest": ["利息", "结息", "interest"],
    "transfer": ["转账", "汇款", "transfer"],
    "withdraw": ["取款", "提现", "withdraw", "atm"],
    "consume": ["消费", "采购", "购买", "consume", "pos"],
    "repayment": ["还款", "还贷", "repayment"],
    "income": ["收入", "收款", "进账", "income"],
    "expense": ["支出", "付款", "付出", "expense"],
    "reserve": ["备付金", "准备金", "reserve"],
}


def levenshtein_distance(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    
    if len(s2) == 0:
        return len(s1)
    
    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    
    return previous_row[-1]


def normalize_text(text: str) -> str:
    if not text:
        return ""
    
    text = text.strip().lower()
    
    replacements = {
        "（": "(", "）": ")",
        "【": "[", "】": "]",
        "，": ",", "。": ".",
        "、": ",", "：": ":",
        "；": ";", "！": "!",
        "？": "?", "“": "\"",
        "”": "\"", "‘": "'",
        "’": "'", "…": "...",
        "—": "-", "－": "-",
        "×": "*", "÷": "/",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    
    text = ''.join(c for c in text if c.isalnum() or c in ' _-().,')
    
    return text


def extract_business_keywords(text: str) -> Set[str]:
    keywords = set()
    text_lower = text.lower()
    
    for category, keyword_list in BUSINESS_KEYWORDS.items():
        for kw in keyword_list:
            if kw.lower() in text_lower:
                keywords.add(category)
                break
    
    return keywords


def keyword_match_score(text1: str, text2: str) -> float:
    keywords1 = extract_business_keywords(text1)
    keywords2 = extract_business_keywords(text2)
    
    if not keywords1 and not keywords2:
        return 0.0
    
    intersection = keywords1 & keywords2
    union = keywords1 | keywords2
    
    if not union:
        return 0.0
    
    return len(intersection) / len(union)


def string_similarity(s1: str, s2: str) -> float:
    if not s1 or not s2:
        return 0.0
    
    s1_norm = normalize_text(s1)
    s2_norm = normalize_text(s2)
    
    if s1_norm == s2_norm:
        return 1.0
    
    difflib_ratio = difflib.SequenceMatcher(None, s1_norm, s2_norm).ratio()
    
    max_len = max(len(s1_norm), len(s2_norm))
    if max_len == 0:
        levenshtein_sim = 1.0
    else:
        distance = levenshtein_distance(s1_norm, s2_norm)
        levenshtein_sim = 1.0 - (distance / max_len)
    
    base_sim = difflib_ratio * 0.6 + levenshtein_sim * 0.4
    
    kw_score = keyword_match_score(s1_norm, s2_norm)
    
    if kw_score > 0:
        final_sim = base_sim * 0.8 + kw_score * 0.2
    else:
        final_sim = base_sim
    
    return max(0.0, min(1.0, final_sim))


def quick_ratio(s1: str, s2: str) -> float:
    if not s1 or not s2:
        return 0.0
    s1_norm = normalize_text(s1)
    s2_norm = normalize_text(s2)
    return difflib.SequenceMatcher(None, s1_norm, s2_norm).quick_ratio()


def date_match(date1: date, date2: date, tolerance_days: int = 2) -> Tuple[bool, int]:
    delta = abs((date1 - date2).days)
    return delta <= tolerance_days, delta


def amount_match(
    amount1: Decimal, 
    amount2: Decimal, 
    tolerance: Decimal = Decimal("0.01")
) -> Tuple[bool, Decimal]:
    diff = abs(amount1 - amount2)
    return diff <= tolerance, diff


def is_match(
    bank_trans: Transaction,
    company_trans: Transaction,
    date_tolerance_days: int = 2,
    amount_tolerance: Decimal = Decimal("0.01"),
    description_threshold: float = 0.6,
) -> Tuple[bool, dict]:
    bank_is_expense = bank_trans.is_debit() or bank_trans.amount < 0
    bank_is_income = bank_trans.is_credit() or bank_trans.amount > 0
    company_is_expense = company_trans.is_expense() or company_trans.amount < 0
    company_is_income = company_trans.is_income() or company_trans.amount > 0
    
    direction_ok = False
    direction_note = ""
    
    if bank_is_expense and company_is_expense:
        direction_ok = True
        direction_note = "银行支出 == 企业支出"
    elif bank_is_income and company_is_income:
        direction_ok = True
        direction_note = "银行收入 == 企业收入"
    elif bank_is_expense and company_is_income:
        direction_ok = False
        direction_note = "方向不匹配: 银行支出 vs 企业收入"
    elif bank_is_income and company_is_expense:
        direction_ok = False
        direction_note = "方向不匹配: 银行收入 vs 企业支出"
    else:
        direction_ok = True
        direction_note = "方向未知，假设兼容"
    
    if not direction_ok:
        return False, {
            "date_match": False,
            "date_diff_days": 0,
            "date_tolerance": date_tolerance_days,
            "amount_match": False,
            "amount_diff": Decimal("0"),
            "amount_tolerance": str(amount_tolerance),
            "description_similarity": 0.0,
            "description_threshold": description_threshold,
            "description_match": False,
            "direction_match": False,
            "direction_note": direction_note,
            "overall_match": False,
        }
    
    date_ok, date_diff = date_match(bank_trans.date, company_trans.date, date_tolerance_days)
    
    bank_abs = bank_trans.get_abs_amount()
    company_abs = company_trans.get_abs_amount()
    amount_ok, amount_diff = amount_match(bank_abs, company_abs, amount_tolerance)
    
    desc_similarity = string_similarity(bank_trans.description, company_trans.description)
    desc_ok = desc_similarity >= description_threshold
    
    is_match_result = date_ok and amount_ok and desc_ok
    
    match_score = 0.0
    if date_ok:
        match_score += 0.3
    if amount_ok:
        match_score += 0.3
    if desc_ok:
        match_score += desc_similarity * 0.4
    
    match_details = {
        "date_match": date_ok,
        "date_diff_days": date_diff,
        "date_tolerance": date_tolerance_days,
        "amount_match": amount_ok,
        "amount_diff": amount_diff,
        "amount_tolerance": str(amount_tolerance),
        "description_similarity": desc_similarity,
        "description_threshold": description_threshold,
        "description_match": desc_ok,
        "direction_match": direction_ok,
        "direction_note": direction_note,
        "match_score": match_score,
        "overall_match": is_match_result,
    }
    
    return is_match_result, match_details
