import difflib
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, Tuple, Set, List, Dict

from .models import Transaction, is_direction_compatible


BUSINESS_KEYWORDS = {
    "alipay": ["支付宝", "alipay", "ali-pay", "阿里"],
    "wechat": ["微信", "财付通", "wechat", "weixin", "微信支付"],
    "salary": ["工资", "薪资", "代发", "发放", "薪酬", "工资发放"],
    "fee": ["手续费", "服务费", "费用", "fee", "年费", "账户管理费"],
    "tax": ["税费", "税务", "增值税", "tax", "国税", "地税"],
    "rent": ["租金", "房租", "rent"],
    "utility": ["水电费", "通讯费", "电话费", "宽带费", "网费", "电费"],
    "interest": ["利息", "结息", "interest"],
    "transfer": ["转账", "汇款", "transfer", "网银转账", "手机转账"],
    "withdraw": ["取款", "提现", "withdraw", "atm"],
    "consume": ["消费", "采购", "购买", "consume", "pos", "刷卡"],
    "repayment": ["还款", "还贷", "repayment", "还贷款"],
    "income": ["收入", "收款", "进账", "income", "回款"],
    "expense": ["支出", "付款", "付出", "expense", "支付"],
    "reserve": ["备付金", "准备金", "reserve", "客户备付金"],
    "loan": ["借款", "贷款", "loan", "借入"],
    "salary_issue": ["发放工资", "代发工资", "发工资"],
}


SYNONYM_MAPPING = {
    "客户备付金": "收款",
    "备付金": "收款",
    "代发": "发放",
    "代发工资": "工资",
    "工资发放": "工资",
    "发放工资": "工资",
    "网银转账": "转账",
    "手机转账": "转账",
    "pos消费": "消费",
    "刷卡消费": "消费",
    "提现": "取款",
    "atm取款": "取款",
    "结息": "利息",
    "利息收入": "利息",
    "账户管理费": "手续费",
    "年费": "手续费",
    "服务费": "手续费",
    "回款": "收款",
    "进账": "收入",
    "付出": "支出",
    "支付": "支出",
    "还贷款": "还款",
    "还贷": "还款",
    "借入": "借款",
    "贷款": "借款",
    "财付通": "微信支付",
    "微信支付": "微信",
    "阿里": "支付宝",
}


def apply_synonyms(text: str) -> str:
    if not text:
        return text
    
    result = text.lower()
    for old_word, new_word in SYNONYM_MAPPING.items():
        result = result.replace(old_word.lower(), new_word.lower())
    
    return result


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


def extract_company_name(text: str) -> Optional[str]:
    if not text:
        return None
    
    text = text.lower()
    
    match = re.search(r'[-_——]\s*([^-_——]+?(?:有限公司|股份公司|集团公司|公司|有限责任|科技|贸易|实业))', text, re.IGNORECASE)
    if match:
        return match.group(1).strip().lower()
    
    pattern = r'\b([\u4e00-\u9fa5]{2,20}(?:有限公司|股份公司|集团公司|公司|有限责任|科技|贸易|实业))\b'
    matches = re.findall(pattern, text, re.IGNORECASE)
    if matches:
        return matches[-1].strip().lower()
    
    return None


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
    
    company1 = extract_company_name(s1)
    company2 = extract_company_name(s2)
    company_match = company1 and company2 and company1 == company2
    
    s1_syn = apply_synonyms(s1_norm)
    s2_syn = apply_synonyms(s2_norm)
    
    difflib_ratio = difflib.SequenceMatcher(None, s1_syn, s2_syn).ratio()
    
    max_len = max(len(s1_syn), len(s2_syn))
    if max_len == 0:
        levenshtein_sim = 1.0
    else:
        distance = levenshtein_distance(s1_syn, s2_syn)
        levenshtein_sim = 1.0 - (distance / max_len)
    
    base_sim = difflib_ratio * 0.6 + levenshtein_sim * 0.4
    
    kw_score = keyword_match_score(s1_syn, s2_syn)
    
    if company_match:
        if base_sim < 0.4:
            base_sim = 0.6
        elif base_sim < 0.5:
            base_sim = 0.7
        elif base_sim < 0.6:
            base_sim = 0.75
    
    if kw_score > 0:
        final_sim = base_sim * 0.8 + kw_score * 0.2
    else:
        final_sim = base_sim
    
    if company_match and kw_score > 0:
        final_sim = final_sim * 0.9 + 0.1
    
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
