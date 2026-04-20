from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, Tuple, Set, List, Dict
from .models import Transaction


BUSINESS_CATEGORIES = {
    "支付宝": [
        "支付宝", "支付宝(中国)", "支付宝(中国)网络技术有限公司", 
        "支付宝网络技术有限公司", "支付宝收款", "支付宝转账", "支付宝支付",
        "alipay",
    ],
    "微信": [
        "财付通", "财付通支付科技有限公司", "微信支付", "微信收款", 
        "微信转账", "微信", "wechat",
    ],
    "工资": [
        "工资-代发", "工资代发", "代发工资", "员工工资", 
        "工资发放", "发工资", "薪资",
    ],
    "手续费": [
        "手续费-网银转账", "转账手续费", "网银手续费", 
        "手续费", "服务费", "年费", "工本费",
    ],
    "还款": [
        "贷款还款", "信用卡自动还款", "自动还款", 
        "工商银行贷款", "招商银行信用卡", "信用卡还款", "还款",
    ],
    "消费": [
        "pos消费", "消费", "购物", "超市采购", "采购", "购买",
    ],
    "收款": [
        "客户备付金", "收款", "进账", "回款", "客户a", "客户b", "收入",
    ],
    "转账": [
        "网银转账", "跨行转账", "网银转", "转账给", "转账", "汇款",
    ],
    "利息": [
        "结息-活期存款", "结息", "银行利息收入", "利息收入", "利息",
    ],
    "税费": [
        "税费-增值税", "缴纳增值税", "缴税", "税金", "税费", "增值税",
    ],
    "备用金": [
        "atm取款", "提取备用金", "备用金", "取现", "取款", "提现",
    ],
    "借款": [
        "员工借款", "借款",
    ],
    "账户管理费": [
        "银行年费-账户管理费", "账户管理费",
    ],
}

DIRECT_PHRASE_MAP = {
    "支付宝(中国)网络技术有限公司 客户备付金": ["支付宝", "收款"],
    "财付通支付科技有限公司 客户备付金": ["微信", "收款"],
    "工资-代发": ["工资"],
    "员工工资发放": ["工资"],
    "手续费-网银转账": ["手续费", "转账"],
    "转账手续费": ["手续费", "转账"],
    "pos消费-xx超市": ["消费"],
    "超市采购-xx超市": ["消费", "采购"],
    "客户备付金": ["收款"],
}

COMPANY_SUFFIXES = [
    "有限公司", "有限责任公司", "股份有限公司", "集团有限公司",
    "科技有限公司", "贸易有限公司", "电子科技有限公司",
    "软件有限公司", "网络科技有限公司", "信息技术有限公司",
    "科技发展有限公司", "电子商务有限公司",
    "公司", "集团", "厂", "店", "超市", "商城",
]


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
        "：": ":",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    
    return text


def extract_company_name(text: str) -> str:
    text_norm = normalize_text(text)
    
    parts = text_norm.split("-")
    if len(parts) > 1:
        candidate = parts[-1].strip()
        for suffix in COMPANY_SUFFIXES:
            if suffix in candidate:
                return candidate
    
    for suffix in COMPANY_SUFFIXES:
        if suffix in text_norm:
            idx = text_norm.rfind(suffix)
            start = idx - 1
            while start >= 0 and (text_norm[start].isalnum() or text_norm[start] in ' _-'):
                start -= 1
            company_name = text_norm[start + 1:idx + len(suffix)]
            return company_name.strip()
    
    return ""


def extract_business_categories(text: str) -> Set[str]:
    text_norm = normalize_text(text)
    categories = set()
    
    for phrase, cats in DIRECT_PHRASE_MAP.items():
        phrase_norm = normalize_text(phrase)
        if phrase_norm in text_norm:
            for cat in cats:
                categories.add(cat)
    
    for category, keywords in BUSINESS_CATEGORIES.items():
        for keyword in keywords:
            kw_norm = normalize_text(keyword)
            if kw_norm in text_norm:
                categories.add(category)
                break
    
    return categories


def calculate_category_similarity(cats1: Set[str], cats2: Set[str]) -> float:
    if not cats1 or not cats2:
        return 0.0
    
    intersection = cats1 & cats2
    union = cats1 | cats2
    
    if not union:
        return 0.0
    
    return len(intersection) / len(union)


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


def string_similarity(s1: str, s2: str) -> float:
    if not s1 or not s2:
        return 0.0
    
    s1_norm = normalize_text(s1)
    s2_norm = normalize_text(s2)
    
    if s1_norm == s2_norm:
        return 1.0
    
    cats1 = extract_business_categories(s1)
    cats2 = extract_business_categories(s2)
    category_sim = calculate_category_similarity(cats1, cats2)
    
    company1 = extract_company_name(s1)
    company2 = extract_company_name(s2)
    
    has_company_match = False
    if company1 and company2:
        if company1 == company2:
            has_company_match = True
        elif company1 in company2 or company2 in company1:
            has_company_match = True
    
    max_len = max(len(s1_norm), len(s2_norm))
    if max_len == 0:
        levenshtein_sim = 1.0
    else:
        distance = levenshtein_distance(s1_norm, s2_norm)
        levenshtein_sim = 1.0 - (distance / max_len)
    
    if has_company_match:
        if category_sim > 0:
            final_sim = category_sim * 0.5 + 0.4 + levenshtein_sim * 0.1
        else:
            final_sim = 0.3 + levenshtein_sim * 0.2
    else:
        if category_sim > 0:
            final_sim = category_sim * 0.6 + levenshtein_sim * 0.4
        else:
            final_sim = levenshtein_sim * 0.5
    
    return max(0.0, min(1.0, final_sim))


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
    date_ok, date_diff = date_match(bank_trans.date, company_trans.date, date_tolerance_days)
    amount_ok, amount_diff = amount_match(bank_trans.amount, company_trans.amount, amount_tolerance)
    desc_similarity = string_similarity(bank_trans.description, company_trans.description)
    desc_ok = desc_similarity >= description_threshold
    
    is_match_result = date_ok and amount_ok and desc_ok
    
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
        "overall_match": is_match_result,
    }
    
    return is_match_result, match_details
