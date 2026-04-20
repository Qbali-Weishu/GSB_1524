from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, List
import json

from .reconciler import ReconciliationResult, MatchResult
from .models import Transaction


class ReportGenerator:
    @staticmethod
    def generate_text_report(result: ReconciliationResult, output_file: str = None) -> str:
        stats = result.statistics()
        
        report_lines = []
        report_lines.append("=" * 80)
        report_lines.append("银行对账结果报告")
        report_lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append("=" * 80)
        
        report_lines.append("\n" + "-" * 80)
        report_lines.append("一、对账统计概览")
        report_lines.append("-" * 80)
        report_lines.append(f"  银行流水记录总数: {stats['total_bank_transactions']}")
        report_lines.append(f"  企业账务记录总数: {stats['total_company_transactions']}")
        report_lines.append(f"")
        report_lines.append(f"  已匹配记录数: {stats['matched_count']}")
        report_lines.append(f"    - 精确匹配: {stats['exact_matched_count']}")
        report_lines.append(f"    - 模糊匹配: {stats['fuzzy_matched_count']}")
        report_lines.append(f"  已匹配金额合计: {stats['matched_amount']}")
        report_lines.append(f"")
        report_lines.append(f"  未达项 - 银行独有: {stats['bank_only_count']} 条, 金额: {stats['bank_only_amount']}")
        report_lines.append(f"  未达项 - 企业独有: {stats['company_only_count']} 条, 金额: {stats['company_only_amount']}")
        report_lines.append(f"")
        report_lines.append(f"  银行方匹配率: {stats['match_rate_bank']}%")
        report_lines.append(f"  企业方匹配率: {stats['match_rate_company']}%")
        
        report_lines.append("\n" + "-" * 80)
        report_lines.append("二、已匹配交易详情")
        report_lines.append("-" * 80)
        
        if result.matched_transactions:
            for idx, match in enumerate(result.matched_transactions, 1):
                bank = match.bank_transaction
                company = match.company_transaction
                details = match.match_details
                
                report_lines.append(f"\n  【匹配项 #{idx}】- {match.match_type.upper()}匹配")
                report_lines.append("  " + "-" * 60)
                report_lines.append(f"  银行方记录:")
                report_lines.append(f"    日期: {bank.date}")
                report_lines.append(f"    金额: {bank.amount}")
                report_lines.append(f"    描述: {bank.description}")
                report_lines.append(f"    ID: {bank.id}")
                report_lines.append(f"")
                report_lines.append(f"  企业方记录:")
                report_lines.append(f"    日期: {company.date}")
                report_lines.append(f"    金额: {company.amount}")
                report_lines.append(f"    描述: {company.description}")
                report_lines.append(f"    ID: {company.id}")
                report_lines.append(f"")
                report_lines.append(f"  匹配详情:")
                report_lines.append(f"    日期差异: {details['date_diff_days']} 天 (容忍度: ±{details.get('date_tolerance', 2)} 天)")
                report_lines.append(f"    金额差异: {details['amount_diff']} (容忍度: ±{details.get('amount_tolerance', '0.01')})")
                report_lines.append(f"    描述相似度: {details['description_similarity']:.2%} (阈值: {details.get('description_threshold', 0.6):.0%})")
        else:
            report_lines.append("\n  无匹配交易记录。")
        
        report_lines.append("\n" + "-" * 80)
        report_lines.append("三、未达项 - 仅存在于银行方")
        report_lines.append("-" * 80)
        
        if result.bank_only_transactions:
            for idx, trans in enumerate(result.bank_only_transactions, 1):
                report_lines.append(f"\n  【银行独有项 #{idx}】")
                report_lines.append(f"    日期: {trans.date}")
                report_lines.append(f"    金额: {trans.amount}")
                report_lines.append(f"    描述: {trans.description}")
                report_lines.append(f"    ID: {trans.id}")
        else:
            report_lines.append("\n  无银行独有未达项。")
        
        report_lines.append("\n" + "-" * 80)
        report_lines.append("四、未达项 - 仅存在于企业方")
        report_lines.append("-" * 80)
        
        if result.company_only_transactions:
            for idx, trans in enumerate(result.company_only_transactions, 1):
                report_lines.append(f"\n  【企业独有项 #{idx}】")
                report_lines.append(f"    日期: {trans.date}")
                report_lines.append(f"    金额: {trans.amount}")
                report_lines.append(f"    描述: {trans.description}")
                report_lines.append(f"    ID: {trans.id}")
        else:
            report_lines.append("\n  无企业独有未达项。")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("报告结束")
        report_lines.append("=" * 80)
        
        full_report = "\n".join(report_lines)
        
        if output_file:
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(full_report)
            print(f"报告已保存到: {output_file}")
        
        return full_report
    
    @staticmethod
    def generate_json_report(result: ReconciliationResult, output_file: str = None) -> str:
        def transaction_to_dict(trans: Transaction) -> Dict[str, Any]:
            return {
                "id": trans.id,
                "date": trans.date.isoformat(),
                "amount": str(trans.amount),
                "description": trans.description,
                "transaction_type": trans.transaction_type,
            }
        
        def match_to_dict(match: MatchResult) -> Dict[str, Any]:
            details = match.match_details
            return {
                "match_type": match.match_type,
                "bank_transaction": transaction_to_dict(match.bank_transaction),
                "company_transaction": transaction_to_dict(match.company_transaction),
                "match_details": {
                    "date_match": details["date_match"],
                    "date_diff_days": details["date_diff_days"],
                    "amount_match": details["amount_match"],
                    "amount_diff": str(details["amount_diff"]),
                    "description_similarity": details["description_similarity"],
                    "description_match": details["description_match"],
                    "overall_match": details["overall_match"],
                },
            }
        
        report_data = {
            "report_generated_at": datetime.now().isoformat(),
            "statistics": result.statistics(),
            "matched_transactions": [match_to_dict(m) for m in result.matched_transactions],
            "bank_only_transactions": [transaction_to_dict(t) for t in result.bank_only_transactions],
            "company_only_transactions": [transaction_to_dict(t) for t in result.company_only_transactions],
        }
        
        json_output = json.dumps(report_data, ensure_ascii=False, indent=2)
        
        if output_file:
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(json_output)
            print(f"JSON报告已保存到: {output_file}")
        
        return json_output
