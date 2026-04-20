from datetime import date, timedelta
from decimal import Decimal
from typing import List, Dict, Tuple, Optional, Set
from dataclasses import dataclass, field
from collections import defaultdict

from .models import Transaction, is_direction_compatible
from .fuzzy_matching import is_match, string_similarity, quick_ratio
from .config import (
    DEFAULT_DATE_TOLERANCE_DAYS,
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD,
)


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
class ConflictInfo:
    bank_id: str
    company_ids: List[str]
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
    ):
        self.date_tolerance_days = date_tolerance_days
        self.amount_tolerance = amount_tolerance
        self.description_threshold = description_threshold
        self.detect_conflicts = detect_conflicts
    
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
    
    def reconcile(
        self,
        bank_transactions: List[Transaction],
        company_transactions: List[Transaction],
    ) -> ReconciliationResult:
        bank_unmatched = {t.id: t for t in bank_transactions}
        company_unmatched = {t.id: t for t in company_transactions}
        matched_results: List[MatchResult] = []
        conflicts: List[ConflictInfo] = []
        
        matched_results = self._exact_match(bank_unmatched, company_unmatched, matched_results)
        
        matched_results = self._fuzzy_match_grouped(
            bank_unmatched, 
            company_unmatched, 
            matched_results,
            conflicts,
        )
        
        if self.detect_conflicts:
            conflicts.extend(self._detect_remaining_conflicts(
                bank_unmatched, 
                company_unmatched
            ))
        
        result = ReconciliationResult(
            matched_transactions=matched_results,
            bank_only_transactions=list(bank_unmatched.values()),
            company_only_transactions=list(company_unmatched.values()),
            conflicts=conflicts,
        )
        
        return result
    
    def _exact_match(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
        matched_results: List[MatchResult],
    ) -> List[MatchResult]:
        bank_by_amount: Dict[Tuple[Decimal, date, str], List[Transaction]] = defaultdict(list)
        for trans in bank_unmatched.values():
            key = (trans.get_abs_amount(), trans.date, trans.transaction_type)
            bank_by_amount[key].append(trans)
        
        company_by_amount: Dict[Tuple[Decimal, date, str], List[Transaction]] = defaultdict(list)
        for trans in company_unmatched.values():
            key = (trans.get_abs_amount(), trans.date, trans.transaction_type)
            company_by_amount[key].append(trans)
        
        matched_bank_ids = set()
        matched_company_ids = set()
        
        for key in set(bank_by_amount.keys()) & set(company_by_amount.keys()):
            bank_list = bank_by_amount[key]
            company_list = company_by_amount[key]
            
            for bank_trans in bank_list:
                if bank_trans.id in matched_bank_ids:
                    continue
                
                for company_trans in company_list:
                    if company_trans.id in matched_company_ids:
                        continue
                    
                    direction_ok, _ = is_direction_compatible(bank_trans, company_trans)
                    if not direction_ok:
                        continue
                    
                    desc_sim = string_similarity(bank_trans.description, company_trans.description)
                    
                    if desc_sim >= 0.95:
                        is_match_flag, details = is_match(
                            bank_trans,
                            company_trans,
                            self.date_tolerance_days,
                            self.amount_tolerance,
                            self.description_threshold,
                        )
                        
                        if is_match_flag:
                            matched_results.append(MatchResult(
                                bank_transaction=bank_trans,
                                company_transaction=company_trans,
                                match_details=details,
                                match_type="exact",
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
        
        return matched_results
    
    def _fuzzy_match_grouped(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
        matched_results: List[MatchResult],
        conflicts: List[ConflictInfo],
    ) -> List[MatchResult]:
        if not bank_unmatched or not company_unmatched:
            return matched_results
        
        bank_groups = self._group_by_date(list(bank_unmatched.values()))
        company_groups = self._group_by_date(list(company_unmatched.values()))
        
        all_dates = set()
        for d in bank_groups.keys():
            all_dates.update(self._get_date_range(d))
        for d in company_groups.keys():
            all_dates.update(self._get_date_range(d))
        
        matched_bank_ids = set()
        matched_company_ids = set()
        
        bank_by_abs_amount: Dict[Decimal, List[Transaction]] = defaultdict(list)
        for trans in bank_unmatched.values():
            bank_by_abs_amount[trans.get_abs_amount()].append(trans)
        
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
                
                similar_amount_company = []
                for comp_trans in company_candidates:
                    if comp_trans.id in matched_company_ids:
                        continue
                    
                    comp_abs = comp_trans.get_abs_amount()
                    amount_diff = abs(bank_abs - comp_abs)
                    if amount_diff <= self.amount_tolerance:
                        similar_amount_company.append((comp_trans, amount_diff))
                
                for company_trans, amount_diff in similar_amount_company:
                    if company_trans.id in matched_company_ids:
                        continue
                    
                    is_match_flag, details = is_match(
                        bank_trans,
                        company_trans,
                        self.date_tolerance_days,
                        self.amount_tolerance,
                        self.description_threshold,
                    )
                    
                    if is_match_flag:
                        score = details.get("match_score", 0.0)
                        
                        if score > best_score:
                            best_score = score
                            best_match = (company_trans, details)
                
                if best_match:
                    company_trans = best_match[0]
                    details = best_match[1]
                    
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
        
        return matched_results
    
    def _detect_remaining_conflicts(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
    ) -> List[ConflictInfo]:
        conflicts = []
        
        bank_by_amount = defaultdict(list)
        for trans in bank_unmatched.values():
            bank_by_amount[trans.get_abs_amount()].append(trans)
        
        company_by_amount = defaultdict(list)
        for trans in company_unmatched.values():
            company_by_amount[trans.get_abs_amount()].append(trans)
        
        for amount in set(bank_by_amount.keys()) & set(company_by_amount.keys()):
            bank_list = bank_by_amount[amount]
            company_list = company_by_amount[amount]
            
            for bank_trans in bank_list:
                potential_matches = []
                
                for company_trans in company_list:
                    direction_ok, _ = is_direction_compatible(bank_trans, company_trans)
                    if not direction_ok:
                        continue
                    
                    date_ok, date_diff = is_match.__globals__['date_match'](
                        bank_trans.date, 
                        company_trans.date, 
                        self.date_tolerance_days
                    )
                    if not date_ok:
                        continue
                    
                    desc_sim = string_similarity(bank_trans.description, company_trans.description)
                    
                    if desc_sim >= self.description_threshold * 0.8:
                        potential_matches.append(company_trans.id)
                
                if len(potential_matches) > 1:
                    conflicts.append(ConflictInfo(
                        bank_id=bank_trans.id,
                        company_ids=potential_matches,
                        reason=f"金额 {amount} 有 {len(potential_matches)} 个潜在匹配，需人工确认",
                    ))
        
        return conflicts
