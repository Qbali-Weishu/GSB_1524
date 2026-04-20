from decimal import Decimal
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field
from .models import Transaction
from .fuzzy_matching import is_match, string_similarity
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


@dataclass
class ReconciliationResult:
    matched_transactions: List[MatchResult] = field(default_factory=list)
    bank_only_transactions: List[Transaction] = field(default_factory=list)
    company_only_transactions: List[Transaction] = field(default_factory=list)
    
    def statistics(self) -> Dict:
        matched_count = len(self.matched_transactions)
        bank_only_count = len(self.bank_only_transactions)
        company_only_count = len(self.company_only_transactions)
        total_bank = matched_count + bank_only_count
        total_company = matched_count + company_only_count
        
        matched_amount = sum(
            Decimal(r.bank_transaction.amount) for r in self.matched_transactions
        )
        bank_only_amount = sum(
            Decimal(t.amount) for t in self.bank_only_transactions
        )
        company_only_amount = sum(
            Decimal(t.amount) for t in self.company_only_transactions
        )
        
        exact_matches = sum(1 for r in self.matched_transactions if r.match_type == "exact")
        fuzzy_matches = matched_count - exact_matches
        
        return {
            "total_bank_transactions": total_bank,
            "total_company_transactions": total_company,
            "matched_count": matched_count,
            "exact_matched_count": exact_matches,
            "fuzzy_matched_count": fuzzy_matches,
            "bank_only_count": bank_only_count,
            "company_only_count": company_only_count,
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
    ):
        self.date_tolerance_days = date_tolerance_days
        self.amount_tolerance = amount_tolerance
        self.description_threshold = description_threshold
    
    def reconcile(
        self,
        bank_transactions: List[Transaction],
        company_transactions: List[Transaction],
    ) -> ReconciliationResult:
        bank_unmatched = {t.id: t for t in bank_transactions}
        company_unmatched = {t.id: t for t in company_transactions}
        matched_results: List[MatchResult] = []
        
        matched_results = self._exact_match(bank_unmatched, company_unmatched, matched_results)
        matched_results = self._fuzzy_match(bank_unmatched, company_unmatched, matched_results)
        
        result = ReconciliationResult(
            matched_transactions=matched_results,
            bank_only_transactions=list(bank_unmatched.values()),
            company_only_transactions=list(company_unmatched.values()),
        )
        
        return result
    
    def _exact_match(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
        matched_results: List[MatchResult],
    ) -> List[MatchResult]:
        bank_list = list(bank_unmatched.values())
        company_list = list(company_unmatched.values())
        
        for bank_trans in bank_list:
            if bank_trans.id not in bank_unmatched:
                continue
            
            for company_trans in company_list:
                if company_trans.id not in company_unmatched:
                    continue
                
                if (
                    bank_trans.date == company_trans.date
                    and bank_trans.amount == company_trans.amount
                    and string_similarity(bank_trans.description, company_trans.description) >= 0.95
                ):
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
                        
                        del bank_unmatched[bank_trans.id]
                        del company_unmatched[company_trans.id]
                        break
        
        return matched_results
    
    def _fuzzy_match(
        self,
        bank_unmatched: Dict[str, Transaction],
        company_unmatched: Dict[str, Transaction],
        matched_results: List[MatchResult],
    ) -> List[MatchResult]:
        bank_list = list(bank_unmatched.values())
        company_list = list(company_unmatched.values())
        
        for bank_trans in bank_list:
            if bank_trans.id not in bank_unmatched:
                continue
            
            best_match: Optional[Tuple[Transaction, Dict]] = None
            best_similarity = -1.0
            
            for company_trans in company_list:
                if company_trans.id not in company_unmatched:
                    continue
                
                is_match_flag, details = is_match(
                    bank_trans,
                    company_trans,
                    self.date_tolerance_days,
                    self.amount_tolerance,
                    self.description_threshold,
                )
                
                if is_match_flag:
                    similarity = details["description_similarity"]
                    if similarity > best_similarity:
                        best_similarity = similarity
                        best_match = (company_trans, details)
            
            if best_match:
                matched_results.append(MatchResult(
                    bank_transaction=bank_trans,
                    company_transaction=best_match[0],
                    match_details=best_match[1],
                    match_type="fuzzy",
                ))
                
                del bank_unmatched[bank_trans.id]
                del company_unmatched[best_match[0].id]
        
        return matched_results
