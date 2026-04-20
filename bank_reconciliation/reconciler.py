from datetime import date, timedelta
from decimal import Decimal
from typing import List, Dict, Tuple, Optional, Set
from dataclasses import dataclass, field
from collections import defaultdict
import logging

from .models import Transaction, is_direction_compatible
from .fuzzy_matching import is_match, string_similarity, date_match, amount_match
from .config import (
    DEFAULT_DATE_TOLERANCE_DAYS,
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD,
)

logger = logging.getLogger(__name__)


@dataclass
class MatchResult:
    bank_transaction: Transaction
    company_transaction: Transaction
    match_details: Dict
    match_type: str = "fuzzy"
    
    def __post_init__(self):
        if self.match_type not in ["exact", "fuzzy"]:
            self.match_type = "fuzzy"


@dataclass
class ConflictCandidate:
    bank_id: str
    bank_description: str
    bank_date: date
    bank_amount: Decimal
    company_id: str
    company_description: str
    company_date: date
    company_amount: Decimal
    similarity: float
    date_diff: int
    amount_diff: Decimal
    is_already_matched: bool
    reason: str


@dataclass
class ConflictInfo:
    company_id: str
    company_transaction: Optional[Transaction]
    bank_candidates: List[ConflictCandidate]
    reason: str


@dataclass
class ReconciliationResult:
    matched_transactions: List[MatchResult] = field(default_factory=list)
    bank_only_transactions: List[Transaction] = field(default_factory=list)
    company_only_transactions: List[Transaction] = field(default_factory=list)
    conflicts: List[ConflictInfo] = field(default_factory=list)
    
    def statistics(self) -> Dict:
        matched_count = len(self.matched_transactions)
        bank_only_count = len(self.bank_only_transactions)
        company_only_count = len(self.company_only_transactions)
        total_bank = matched_count + bank_only_count
        total_company = matched_count + company_only_count
        
        matched_amount = sum(
            r.bank_transaction.get_abs_amount() for r in self.matched_transactions
        )
        bank_only_amount = sum(
            t.get_abs_amount() for t in self.bank_only_transactions
        )
        company_only_amount = sum(
            t.get_abs_amount() for t in self.company_only_transactions
        )
        
        exact_matches = sum(1 for r in self.matched_transactions if r.match_type == "exact")
        fuzzy_matches = matched_count - exact_matches
        
        conflict_count = len(self.conflicts)
        
        return {
            "total_bank_transactions": total_bank,
            "total_company_transactions": total_company,
            "matched_count": matched_count,
            "exact_matched_count": exact_matches,
            "fuzzy_matched_count": fuzzy_matches,
            "bank_only_count": bank_only_count,
            "company_only_count": company_only_count,
            "conflict_count": conflict_count,
            "matched_amount": str(matched_amount),
            "bank_only_amount": str(bank_only_amount),
            "company_only_amount": str(company_only_amount),
            "match_rate_bank": round(matched_count / total_bank * 100, 2) if total_bank > 0 else 0,
            "match_rate_company": round(matched_count / total_company * 100, 2) if total_company > 0 else 0,
        }


class Reconciler:
    def __init__(
        self,
        date_tolerance_days: int = DEFAULT_DATE_TOLERANCE_DAYS,
        amount_tolerance: Decimal = Decimal(str(DEFAULT_AMOUNT_TOLERANCE)),
        description_threshold: float = DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD,
        detect_conflicts: bool = True,
        verbose: bool = False,
    ):
        self.date_tolerance_days = date_tolerance_days
        self.amount_tolerance = amount_tolerance
        self.description_threshold = description_threshold
        self.detect_conflicts = detect_conflicts
        self.verbose = verbose
        
        if verbose:
            logging.basicConfig(level=logging.DEBUG)
            logger.setLevel(logging.DEBUG)
    
    def _log(self, level: str, msg: str):
        if self.verbose:
            if level == "debug":
                logger.debug(msg)
            elif level == "info":
                logger.info(msg)
            print(msg)
    
    def _group_by_date(
        self, 
        transactions: List[Transaction]
    ) -> Dict[date, List[Transaction]]:
        groups = defaultdict(list)
        for trans in transactions:
            groups[trans.date].append(trans)
        return dict(groups)
    
    def _get_date_range(self, base_date: date) -> List[date]:
        dates = []
        for i in range(-self.date_tolerance_days, self.date_tolerance_days + 1):
            dates.append(base_date + timedelta(days=i))
        return dates
    
    def _is_direction_match(
        self, 
        bank_trans: Transaction, 
        company_trans: Transaction
    ) -> Tuple[bool, str]:
        bank_is_expense = bank_trans.is_debit() or bank_trans.amount < 0
        bank_is_income = bank_trans.is_credit() or bank_trans.amount > 0
        company_is_expense = company_trans.is_expense() or company_trans.amount < 0
        company_is_income = company_trans.is_income() or company_trans.amount > 0
        
        if bank_is_expense and company_is_expense:
            return True, "银行支出 == 企业支出"
        elif bank_is_income and company_is_income:
            return True, "银行收入 == 企业收入"
        elif bank_is_expense and company_is_income:
            return False, "方向不匹配: 银行支出 vs 企业收入"
        elif bank_is_income and company_is_expense:
            return False, "方向不匹配: 银行收入 vs 企业支出"
        
        return True, "方向未知，假设兼容"
    
    def reconcile(
        self,
        bank_transactions: List[Transaction],
        company_transactions: List[Transaction],
    ) -> ReconciliationResult:
        self._log("info", f"开始对账: 银行 {len(bank_transactions)} 条, 企业 {len(company_transactions)} 条")
        
        all_bank = {t.id: t for t in bank_transactions}
        all_company = {t.id: t for t in company_transactions}
        
        bank_unmatched = {t.id: t for t in bank_transactions}
        company_unmatched = {t.id: t for t in company_transactions}
        matched_results: List[MatchResult] = []
        conflicts: List[ConflictInfo] = []
        
        matched_results = self._exact_match(bank_unmatched, company_unmatched, matched_results)
        
        matched_results = self._fuzzy_match_grouped(
            bank_unmatched, 
            company_unmatched, 
            matched_results,
        )
        
        if self.detect_conflicts:
            conflicts = self._detect_all_conflicts(
                all_bank,
                all_company,
                matched_results,
            )
        
        result = ReconciliationResult(
            matched_transactions=matched_results,
            bank_only_transactions=list(bank_unmatched.values()),
            company_only_transactions=list(company_unmatched.values()),
            conflicts=conflicts,
        )
        
        self._log("info", f"对账完成: 已匹配 {len(matched_results)} 条, 银行独有 {len(bank_unmatched)} 条, 企业独有 {len(company_unmatched)} 条, 冲突 {len(conflicts)} 条")
        
        return result
    
    def _exact_match(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
        matched_results: List[MatchResult],
    ) -> List[MatchResult]:
        self._log("debug", "执行精确匹配...")
        
        bank_by_key: Dict[Tuple[Decimal, date, str], List[Transaction]] = defaultdict(list)
        for trans in bank_unmatched.values():
            direction_key = "EXPENSE" if (trans.is_debit() or trans.amount < 0) else "INCOME"
            key = (trans.get_abs_amount(), trans.date, direction_key)
            bank_by_key[key].append(trans)
        
        company_by_key: Dict[Tuple[Decimal, date, str], List[Transaction]] = defaultdict(list)
        for trans in company_unmatched.values():
            direction_key = "EXPENSE" if (trans.is_expense() or trans.amount < 0) else "INCOME"
            key = (trans.get_abs_amount(), trans.date, direction_key)
            company_by_key[key].append(trans)
        
        matched_bank_ids = set()
        matched_company_ids = set()
        
        for key in set(bank_by_key.keys()) & set(company_by_key.keys()):
            abs_amount, trans_date, direction = key
            bank_list = bank_by_key[key]
            company_list = company_by_key[key]
            
            for bank_trans in bank_list:
                if bank_trans.id in matched_bank_ids:
                    continue
                
                for company_trans in company_list:
                    if company_trans.id in matched_company_ids:
                        continue
                    
                    direction_ok, direction_note = self._is_direction_match(bank_trans, company_trans)
                    if not direction_ok:
                        self._log("debug", f"  跳过 [精确匹配候选] 银行 {bank_trans.id} <-> 企业 {company_trans.id}: {direction_note}")
                        continue
                    
                    desc_sim = string_similarity(bank_trans.description, company_trans.description)
                    
                    date_ok, date_diff = date_match(bank_trans.date, company_trans.date, self.date_tolerance_days)
                    amount_ok, amount_diff = amount_match(
                        bank_trans.get_abs_amount(), 
                        company_trans.get_abs_amount(), 
                        self.amount_tolerance
                    )
                    
                    if not date_ok or not amount_ok:
                        continue
                    
                    if desc_sim >= 0.95:
                        is_match_flag = True
                        match_type = "exact"
                    elif desc_sim >= self.description_threshold:
                        is_match_flag = True
                        match_type = "fuzzy"
                    else:
                        self._log("debug", f"  跳过 [精确匹配候选] 银行 {bank_trans.id} <-> 企业 {company_trans.id}: 描述相似度 {desc_sim:.2%} 低于阈值")
                        continue
                    
                    if is_match_flag:
                        match_details = {
                            "date_match": date_ok,
                            "date_diff_days": date_diff,
                            "date_tolerance": self.date_tolerance_days,
                            "amount_match": amount_ok,
                            "amount_diff": amount_diff,
                            "amount_tolerance": str(self.amount_tolerance),
                            "description_similarity": desc_sim,
                            "description_threshold": self.description_threshold,
                            "description_match": desc_sim >= self.description_threshold,
                            "direction_match": direction_ok,
                            "direction_note": direction_note,
                            "match_score": 0.3 + 0.3 + desc_sim * 0.4,
                            "overall_match": True,
                        }
                        
                        self._log("debug", f"  ✅ 精确匹配成功: 银行 {bank_trans.id} <-> 企业 {company_trans.id} (相似度 {desc_sim:.2%})")
                        
                        matched_results.append(MatchResult(
                            bank_transaction=bank_trans,
                            company_transaction=company_trans,
                            match_details=match_details,
                            match_type=match_type,
                        ))
                        
                        matched_bank_ids.add(bank_trans.id)
                        matched_company_ids.add(company_trans.id)
                        break
        
        for bank_id in matched_bank_ids:
            if bank_id in bank_unmatched:
                del bank_unmatched[bank_id]
        for company_id in matched_company_ids:
            if company_id in company_unmatched:
                del company_unmatched[company_id]
        
        self._log("debug", f"精确匹配完成: 新增 {len(matched_bank_ids)} 条匹配")
        return matched_results
    
    def _fuzzy_match_grouped(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
        matched_results: List[MatchResult],
    ) -> List[MatchResult]:
        if not bank_unmatched or not company_unmatched:
            return matched_results
        
        self._log("debug", f"执行模糊匹配: 剩余银行 {len(bank_unmatched)} 条, 企业 {len(company_unmatched)} 条")
        
        bank_groups = self._group_by_date(list(bank_unmatched.values()))
        company_groups = self._group_by_date(list(company_unmatched.values()))
        
        all_dates = set()
        for d in bank_groups.keys():
            all_dates.update(self._get_date_range(d))
        for d in company_groups.keys():
            all_dates.update(self._get_date_range(d))
        
        matched_bank_ids = set()
        matched_company_ids = set()
        
        for current_date in sorted(all_dates):
            bank_candidates = []
            for offset in range(-self.date_tolerance_days, self.date_tolerance_days + 1):
                d = current_date + timedelta(days=offset)
                if d in bank_groups:
                    for trans in bank_groups[d]:
                        if trans.id not in matched_bank_ids:
                            bank_candidates.append(trans)
            
            company_candidates = []
            for offset in range(-self.date_tolerance_days, self.date_tolerance_days + 1):
                d = current_date + timedelta(days=offset)
                if d in company_groups:
                    for trans in company_groups[d]:
                        if trans.id not in matched_company_ids:
                            company_candidates.append(trans)
            
            if not bank_candidates or not company_candidates:
                continue
            
            for bank_trans in bank_candidates:
                if bank_trans.id in matched_bank_ids:
                    continue
                
                best_match: Optional[Tuple[Transaction, Dict]] = None
                best_score = -1.0
                
                bank_abs = bank_trans.get_abs_amount()
                
                for company_trans in company_candidates:
                    if company_trans.id in matched_company_ids:
                        continue
                    
                    direction_ok, direction_note = self._is_direction_match(bank_trans, company_trans)
                    if not direction_ok:
                        self._log("debug", f"  跳过 [模糊候选] 银行 {bank_trans.id} <-> 企业 {company_trans.id}: {direction_note}")
                        continue
                    
                    date_ok, date_diff = date_match(bank_trans.date, company_trans.date, self.date_tolerance_days)
                    if not date_ok:
                        self._log("debug", f"  跳过 [模糊候选] 银行 {bank_trans.id} <-> 企业 {company_trans.id}: 日期差 {date_diff} 天超出容忍")
                        continue
                    
                    company_abs = company_trans.get_abs_amount()
                    amount_ok, amount_diff = amount_match(bank_abs, company_abs, self.amount_tolerance)
                    if not amount_ok:
                        self._log("debug", f"  跳过 [模糊候选] 银行 {bank_trans.id} <-> 企业 {company_trans.id}: 金额差 {amount_diff} 超出容忍")
                        continue
                    
                    desc_sim = string_similarity(bank_trans.description, company_trans.description)
                    desc_ok = desc_sim >= self.description_threshold
                    
                    if not desc_ok:
                        self._log("debug", f"  跳过 [模糊候选] 银行 {bank_trans.id} <-> 企业 {company_trans.id}: 描述相似度 {desc_sim:.2%} 低于阈值")
                        continue
                    
                    match_score = 0.0
                    if date_ok:
                        match_score += 0.3
                    if amount_ok:
                        match_score += 0.3
                    if desc_ok:
                        match_score += desc_sim * 0.4
                    
                    self._log("debug", f"  📊 模糊候选: 银行 {bank_trans.id} <-> 企业 {company_trans.id}: 相似度 {desc_sim:.2%}, 日期差 {date_diff}天, 金额差 {amount_diff}, 分数 {match_score:.2f}")
                    
                    if match_score > best_score:
                        best_score = match_score
                        details = {
                            "date_match": date_ok,
                            "date_diff_days": date_diff,
                            "date_tolerance": self.date_tolerance_days,
                            "amount_match": amount_ok,
                            "amount_diff": amount_diff,
                            "amount_tolerance": str(self.amount_tolerance),
                            "description_similarity": desc_sim,
                            "description_threshold": self.description_threshold,
                            "description_match": desc_ok,
                            "direction_match": direction_ok,
                            "direction_note": direction_note,
                            "match_score": match_score,
                            "overall_match": True,
                        }
                        best_match = (company_trans, details)
                
                if best_match:
                    company_trans = best_match[0]
                    details = best_match[1]
                    
                    self._log("debug", f"  ✅ 模糊匹配成功: 银行 {bank_trans.id} <-> 企业 {company_trans.id} (分数 {best_score:.2f})")
                    
                    matched_results.append(MatchResult(
                        bank_transaction=bank_trans,
                        company_transaction=company_trans,
                        match_details=details,
                        match_type="fuzzy",
                    ))
                    
                    matched_bank_ids.add(bank_trans.id)
                    matched_company_ids.add(company_trans.id)
        
        for bank_id in matched_bank_ids:
            if bank_id in bank_unmatched:
                del bank_unmatched[bank_id]
        for company_id in matched_company_ids:
            if company_id in company_unmatched:
                del company_unmatched[company_id]
        
        self._log("debug", f"模糊匹配完成: 新增 {len(matched_bank_ids)} 条匹配")
        return matched_results
    
    def _detect_all_conflicts(
        self,
        all_bank: Dict[str, Transaction],
        all_company: Dict[str, Transaction],
        matched_results: List[MatchResult],
    ) -> List[ConflictInfo]:
        self._log("debug", "检测所有潜在冲突...")
        
        conflicts: List[ConflictInfo] = []
        
        matched_bank_to_company: Dict[str, str] = {}
        matched_company_to_bank: Dict[str, str] = {}
        for match in matched_results:
            matched_bank_to_company[match.bank_transaction.id] = match.company_transaction.id
            matched_company_to_bank[match.company_transaction.id] = match.bank_transaction.id
        
        company_to_bank_candidates: Dict[str, List[ConflictCandidate]] = defaultdict(list)
        
        for bank_trans in all_bank.values():
            for company_trans in all_company.values():
                if bank_trans.id in matched_bank_to_company:
                    if matched_bank_to_company[bank_trans.id] == company_trans.id:
                        continue
                
                direction_ok, direction_note = self._is_direction_match(bank_trans, company_trans)
                if not direction_ok:
                    continue
                
                date_ok, date_diff = date_match(bank_trans.date, company_trans.date, self.date_tolerance_days)
                if not date_ok:
                    continue
                
                amount_ok, amount_diff = amount_match(
                    bank_trans.get_abs_amount(), 
                    company_trans.get_abs_amount(), 
                    self.amount_tolerance
                )
                if not amount_ok:
                    continue
                
                desc_sim = string_similarity(bank_trans.description, company_trans.description)
                
                is_already_matched = (
                    company_trans.id in matched_company_to_bank or 
                    bank_trans.id in matched_bank_to_company
                )
                
                if desc_sim >= self.description_threshold * 0.7:
                    candidate = ConflictCandidate(
                        bank_id=bank_trans.id,
                        bank_description=bank_trans.description,
                        bank_date=bank_trans.date,
                        bank_amount=bank_trans.get_abs_amount(),
                        company_id=company_trans.id,
                        company_description=company_trans.description,
                        company_date=company_trans.date,
                        company_amount=company_trans.get_abs_amount(),
                        similarity=desc_sim,
                        date_diff=date_diff,
                        amount_diff=amount_diff,
                        is_already_matched=is_already_matched,
                        reason=f"相似度 {desc_sim:.1%}, 日期差 {date_diff}天, 金额差 {amount_diff}",
                    )
                    company_to_bank_candidates[company_trans.id].append(candidate)
        
        for company_id, candidates in company_to_bank_candidates.items():
            if len(candidates) > 1:
                if len(candidates) == 2:
                    c1, c2 = candidates
                    if c1.is_already_matched and not c2.is_already_matched:
                        if matched_company_to_bank.get(company_id) == c1.bank_id:
                            continue
                    elif c2.is_already_matched and not c1.is_already_matched:
                        if matched_company_to_bank.get(company_id) == c2.bank_id:
                            continue
                
                company_trans = all_company.get(company_id)
                conflict_info = ConflictInfo(
                    company_id=company_id,
                    company_transaction=company_trans,
                    bank_candidates=sorted(candidates, key=lambda x: x.similarity, reverse=True),
                    reason=f"企业交易 {company_id} 有 {len(candidates)} 个潜在银行匹配，需人工确认",
                )
                conflicts.append(conflict_info)
                
                self._log("debug", f"  ⚠️  检测到冲突: 企业 {company_id} 有 {len(candidates)} 个潜在银行匹配:")
                for i, c in enumerate(candidates, 1):
                    self._log("debug", f"    [{i}] 银行 {c.bank_id}: 相似度 {c.similarity:.1%}, 已匹配={c.is_already_matched}")
        
        self._log("debug", f"冲突检测完成: 发现 {len(conflicts)} 个冲突")
        return conflicts
