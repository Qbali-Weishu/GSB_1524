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
    "income": ["收入", "收款", "进账", "income", "收款"],
    "expense": ["支出", "付款", "付出", "expense"],
    "reserve": ["备付金", "准备金", "reserve"],
}

SYNONYM_MAPPING = {
    "客户备付金": "收款",
    "备付金": "收款",
    "代发": "发放",
    "网银转账": "转账",
    "pos消费": "消费",
    "微信支付": "微信",
    "财付通": "微信",
    "利息收入": "利息",
    "结息": "利息",
    "员工工资": "工资",
    "职工薪酬": "工资",
    "增值税": "税费",
    "备用金": "取款",
    "差旅费": "费用",
    "业务招待费": "费用",
    "办公用品": "采购",
    "快递费": "费用",
    "押金": "付款",
    "预付款": "付款",
    "借款": "付款",
    "报销": "费用",
    "支付宝(中国)网络技术有限公司": "支付宝",
    "财付通支付科技有限公司": "微信",
}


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


def apply_synonyms(text: str) -> str:
    result = text
    for old, new in SYNONYM_MAPPING.items():
        result = result.replace(old.lower(), new.lower())
    return result


def extract_business_keywords(text: str) -> Set[str]:
    keywords = set()
    text_lower = text.lower()
    
    for category, keyword_list in BUSINESS_KEYWORDS.items():
        for kw in keyword_list:
            if kw.lower() in text_lower:
                keywords.add(category)
                break
    
    return keywords


def extract_company_name(text: str) -> str:
    if not text:
        return ""
    
    parts = re.split(r'\s*[-—|]\s*', text)
    if len(parts) > 1:
        for part in reversed(parts):
            part = part.strip()
            if re.search(r'[\u4e00-\u9fa5]{2,}(?:科技|贸易|电子|软件|网络|信息|发展|商务|有限|公司)', part):
                match = re.search(r'([\u4e00-\u9fa5]{2,}(?:科技|贸易|电子|软件|网络|信息|发展|商务|有限|公司){1,2})', part)
                if match:
                    return match.group(1)
    
    patterns = [
        r'([\u4e00-\u9fa5]{2,}(?:科技|贸易|电子|软件|网络|信息|发展|商务|有限|公司){1,2})',
        r'([\u4e00-\u9fa5]+公司)',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, text)
        if matches:
            return matches[-1]
    
    return ""


def company_name_similarity(text1: str, text2: str) -> float:
    company1 = extract_company_name(text1)
    company2 = extract_company_name(text2)
    
    if not company1 or not company2:
        return 0.0
    
    if company1 == company2:
        return 1.0
    
    s = difflib.SequenceMatcher(None, company1, company2)
    return s.ratio()


def keyword_match_score(text1: str, text2: str) -> float:
    keywords1 = extract_business_keywords(text1)
    keywords2 = extract_business_keywords(text2)
    
    if not keywords1 or not keywords2:
        return 0.0
    
    intersection = keywords1 & keywords2
    union = keywords1 | keywords2
    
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
    
    company1 = extract_company_name(s1)
    company2 = extract_company_name(s2)
    company_match = company1 and company2 and company1 == company2
    
    def remove_company_suffix(text: str, company_name: str) -> str:
        if not company_name:
            return text
        result = text.replace(company_name, "").strip()
        result = re.sub(r'^[\s\-]*', '', result)
        result = re.sub(r'[\s\-]*$', '', result)
        return result
    
    s1_core = remove_company_suffix(s1_norm, company1)
    s2_core = remove_company_suffix(s2_norm, company2)
    
    if not s1_core:
        s1_core = s1_norm
    if not s2_core:
        s2_core = s2_norm
    
    s1_syn = apply_synonyms(s1_core)
    s2_syn = apply_synonyms(s2_core)
    
    keywords1 = extract_business_keywords(s1_norm)
    keywords2 = extract_business_keywords(s2_norm)
    
    has_common_keywords = len(keywords1 & keywords2) > 0
    keyword_overlap = len(keywords1 & keywords2) / max(len(keywords1 | keywords2), 1)
    
    if s1_syn == s2_syn:
        base_sim = 1.0
    else:
        difflib_ratio = difflib.SequenceMatcher(None, s1_syn, s2_syn).ratio()
        
        max_len = max(len(s1_syn), len(s2_syn))
        if max_len == 0:
            levenshtein_sim = 1.0
        else:
            distance = levenshtein_distance(s1_syn, s2_syn)
            levenshtein_sim = 1.0 - (distance / max_len)
        
        base_sim = difflib_ratio * 0.6 + levenshtein_sim * 0.4
    
    final_sim = base_sim
    
    if company_match:
        final_sim = final_sim * 0.5 + 0.5 * 0.9
        
        if has_common_keywords:
            if base_sim < 0.4:
                final_sim = max(final_sim, 0.70)
            elif base_sim < 0.5:
                final_sim = max(final_sim, 0.75)
            elif base_sim < 0.6:
                final_sim = max(final_sim, 0.80)
    elif has_common_keywords:
        if base_sim < 0.4:
            final_sim = max(final_sim, 0.55)
    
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
    direction_ok, direction_note = is_direction_compatible(bank_trans, company_trans)
    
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
