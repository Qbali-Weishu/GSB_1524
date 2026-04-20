from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, List, Optional
import json
import os
import sys
import subprocess

from .reconciler import ReconciliationResult, MatchResult, ConflictInfo, ConflictCandidate
from .models import Transaction


def check_and_install_openpyxl():
    try:
        import openpyxl
        return True
    except ImportError:
        print("=" * 60)
        print("缺少 openpyxl 依赖，正在安装...")
        print("=" * 60)
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "openpyxl", "-q"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            print("openpyxl 安装成功！")
            return True
        except subprocess.CalledProcessError:
            print("自动安装失败，请手动运行: pip install openpyxl")
            return False
    except Exception as e:
        print(f"安装时发生错误: {e}")
        return False


HAS_OPENPYXL = check_and_install_openpyxl()
if HAS_OPENPYXL:
    import openpyxl
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill, Color
    from openpyxl.utils import get_column_letter
    from openpyxl.formatting.rule import FormulaRule, CellIsRule, ColorScaleRule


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
        
        if stats.get('conflict_count', 0) > 0:
            report_lines.append(f"")
            report_lines.append(f"  冲突待确认: {stats['conflict_count']} 条")
        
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
                report_lines.append(f"    金额: {bank.amount} (绝对值: {bank.get_abs_amount()})")
                report_lines.append(f"    类型: {bank.transaction_type} ({'支出' if bank.is_debit() else '收入' if bank.is_credit() else '未知'})")
                report_lines.append(f"    描述: {bank.description}")
                report_lines.append(f"    ID: {bank.id}")
                report_lines.append(f"")
                report_lines.append(f"  企业方记录:")
                report_lines.append(f"    日期: {company.date}")
                report_lines.append(f"    金额: {company.amount} (绝对值: {company.get_abs_amount()})")
                report_lines.append(f"    类型: {company.direction} ({'支出' if company.is_expense() else '收入' if company.is_income() else '未知'})")
                report_lines.append(f"    描述: {company.description}")
                report_lines.append(f"    ID: {company.id}")
                report_lines.append(f"")
                report_lines.append(f"  匹配详情:")
                report_lines.append(f"    日期差异: {details['date_diff_days']} 天 (容忍度: ±{details.get('date_tolerance', 2)} 天)")
                report_lines.append(f"    金额差异: {details['amount_diff']} (容忍度: ±{details.get('amount_tolerance', '0.01')})")
                report_lines.append(f"    描述相似度: {details['description_similarity']:.2%} (阈值: {details.get('description_threshold', 0.6):.0%})")
                if 'direction_note' in details:
                    report_lines.append(f"    方向: {details['direction_note']}")
        else:
            report_lines.append("\n  无匹配交易记录。")
        
        report_lines.append("\n" + "-" * 80)
        report_lines.append("三、未达项 - 仅存在于银行方")
        report_lines.append("-" * 80)
        
        if result.bank_only_transactions:
            for idx, trans in enumerate(result.bank_only_transactions, 1):
                report_lines.append(f"\n  【银行独有项 #{idx}】")
                report_lines.append(f"    日期: {trans.date}")
                report_lines.append(f"    金额: {trans.amount} (绝对值: {trans.get_abs_amount()})")
                report_lines.append(f"    类型: {trans.transaction_type} ({'支出' if trans.is_debit() else '收入' if trans.is_credit() else '未知'})")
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
                report_lines.append(f"    金额: {trans.amount} (绝对值: {trans.get_abs_amount()})")
                report_lines.append(f"    类型: {trans.direction} ({'支出' if trans.is_expense() else '收入' if trans.is_income() else '未知'})")
                report_lines.append(f"    描述: {trans.description}")
                report_lines.append(f"    ID: {trans.id}")
        else:
            report_lines.append("\n  无企业独有未达项。")
        
        if result.conflicts:
            report_lines.append("\n" + "-" * 80)
            report_lines.append("五、冲突待确认（多对一匹配）")
            report_lines.append("-" * 80)
            
            for idx, conflict in enumerate(result.conflicts, 1):
                report_lines.append(f"\n  【冲突 #{idx}】")
                report_lines.append(f"    企业交易ID: {conflict.company_id}")
                if conflict.company_transaction:
                    report_lines.append(f"    企业交易描述: {conflict.company_transaction.description}")
                    report_lines.append(f"    企业交易金额: {conflict.company_transaction.get_abs_amount()}")
                report_lines.append(f"    原因: {conflict.reason}")
                report_lines.append(f"    潜在银行匹配 ({len(conflict.bank_candidates)} 个):")
                for j, candidate in enumerate(conflict.bank_candidates, 1):
                    status = "【已匹配】" if candidate.is_already_matched else ""
                    report_lines.append(f"      [{j}] 银行 {candidate.bank_id} {status}")
                    report_lines.append(f"          日期: {candidate.bank_date}, 金额: {candidate.bank_amount}")
                    report_lines.append(f"          描述: {candidate.bank_description}")
                    report_lines.append(f"          相似度: {candidate.similarity:.1%}, 日期差: {candidate.date_diff}天")
        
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
                "abs_amount": str(trans.get_abs_amount()),
                "description": trans.description,
                "transaction_type": trans.transaction_type,
                "direction": trans.direction,
                "is_debit": trans.is_debit(),
                "is_credit": trans.is_credit(),
                "is_expense": trans.is_expense(),
                "is_income": trans.is_income(),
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
                    "direction_match": details.get("direction_match", True),
                    "direction_note": details.get("direction_note", ""),
                    "overall_match": details["overall_match"],
                },
            }
        
        def candidate_to_dict(candidate: ConflictCandidate) -> Dict[str, Any]:
            return {
                "bank_id": candidate.bank_id,
                "bank_description": candidate.bank_description,
                "bank_date": str(candidate.bank_date),
                "bank_amount": str(candidate.bank_amount),
                "company_id": candidate.company_id,
                "company_description": candidate.company_description,
                "company_date": str(candidate.company_date),
                "company_amount": str(candidate.company_amount),
                "similarity": candidate.similarity,
                "date_diff": candidate.date_diff,
                "amount_diff": str(candidate.amount_diff),
                "is_already_matched": candidate.is_already_matched,
                "reason": candidate.reason,
            }
        
        def conflict_to_dict(conflict: ConflictInfo) -> Dict[str, Any]:
            return {
                "company_id": conflict.company_id,
                "company_transaction": transaction_to_dict(conflict.company_transaction) if conflict.company_transaction else None,
                "bank_candidates": [candidate_to_dict(c) for c in conflict.bank_candidates],
                "reason": conflict.reason,
            }
        
        report_data = {
            "report_generated_at": datetime.now().isoformat(),
            "statistics": result.statistics(),
            "matched_transactions": [match_to_dict(m) for m in result.matched_transactions],
            "bank_only_transactions": [transaction_to_dict(t) for t in result.bank_only_transactions],
            "company_only_transactions": [transaction_to_dict(t) for t in result.company_only_transactions],
            "conflicts": [conflict_to_dict(c) for c in result.conflicts],
        }
        
        json_output = json.dumps(report_data, ensure_ascii=False, indent=2)
        
        if output_file:
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(json_output)
            print(f"JSON报告已保存到: {output_file}")
        
        return json_output
    
    @staticmethod
    def generate_excel_report(result: ReconciliationResult, output_file: str) -> bool:
        if not HAS_OPENPYXL:
            print("警告: openpyxl未安装，无法生成Excel报告")
            print("请运行: pip install openpyxl")
            return False
        
        wb = openpyxl.Workbook()
        
        header_font = Font(bold=True, size=12, color="FFFFFF")
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        
        title_font = Font(bold=True, size=14)
        subheader_font = Font(bold=True, size=11)
        
        default_alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)
        wrap_alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        red_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
        red_font = Font(color="9C0006")
        yellow_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
        yellow_font = Font(color="9C5700")
        green_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        green_font = Font(color="006100")
        
        ws_summary = wb.active
        ws_summary.title = "对账概览"
        
        ws_summary['A1'] = "银行对账结果报告"
        ws_summary['A1'].font = title_font
        ws_summary.merge_cells('A1:F1')
        
        ws_summary['A2'] = f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        ws_summary.merge_cells('A2:F2')
        
        stats = result.statistics()
        
        summary_headers = ["指标", "数值"]
        summary_data = [
            ["银行流水记录总数", stats['total_bank_transactions']],
            ["企业账务记录总数", stats['total_company_transactions']],
            ["已匹配记录数", stats['matched_count']],
            ["  - 精确匹配", stats['exact_matched_count']],
            ["  - 模糊匹配", stats['fuzzy_matched_count']],
            ["已匹配金额合计", stats['matched_amount']],
            ["未达项 - 银行独有", f"{stats['bank_only_count']} 条"],
            ["未达项 - 银行独有金额", stats['bank_only_amount']],
            ["未达项 - 企业独有", f"{stats['company_only_count']} 条"],
            ["未达项 - 企业独有金额", stats['company_only_amount']],
            ["冲突待确认", stats.get('conflict_count', 0)],
            ["银行方匹配率", f"{stats['match_rate_bank']}%"],
            ["企业方匹配率", f"{stats['match_rate_company']}%"],
        ]
        
        row = 4
        for header in summary_headers:
            cell = ws_summary.cell(row=row, column=summary_headers.index(header) + 1, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border
        
        row += 1
        for data_row in summary_data:
            for col_idx, value in enumerate(data_row):
                cell = ws_summary.cell(row=row, column=col_idx + 1, value=value)
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center")
            row += 1
        
        ws_summary.column_dimensions['A'].width = 25
        ws_summary.column_dimensions['B'].width = 20
        
        ws_matched = wb.create_sheet("已匹配交易")
        
        matched_headers = [
            "序号", "匹配类型",
            "银行日期", "银行金额", "银行类型", "银行描述", "银行ID",
            "企业日期", "企业金额", "企业类型", "企业描述", "企业ID",
            "日期差(天)", "金额差", "描述相似度(%)", "方向"
        ]
        
        for col_idx, header in enumerate(matched_headers):
            cell = ws_matched.cell(row=1, column=col_idx + 1, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border
        
        for row_idx, match in enumerate(result.matched_transactions, 2):
            bank = match.bank_transaction
            company = match.company_transaction
            details = match.match_details
            
            row_data = [
                row_idx - 1,
                match.match_type.upper(),
                str(bank.date),
                float(bank.get_abs_amount()),
                "支出" if bank.is_debit() else "收入",
                bank.description,
                bank.id,
                str(company.date),
                float(company.get_abs_amount()),
                "支出" if company.is_expense() else "收入",
                company.description,
                company.id,
                details['date_diff_days'],
                float(details['amount_diff']),
                round(details['description_similarity'] * 100, 2),
                details.get('direction_note', '方向匹配'),
            ]
            
            for col_idx, value in enumerate(row_data):
                cell = ws_matched.cell(row=row_idx, column=col_idx + 1, value=value)
                cell.border = thin_border
                
                if col_idx == 5 or col_idx == 10:
                    cell.alignment = wrap_alignment
                else:
                    cell.alignment = default_alignment
                
                col_letter = get_column_letter(col_idx + 1)
                
                if col_idx == 12:
                    if details['date_diff_days'] != 0:
                        cell.fill = yellow_fill
                        cell.font = yellow_font
                elif col_idx == 13:
                    if details['amount_diff'] != 0:
                        cell.fill = red_fill
                        cell.font = red_font
                elif col_idx == 14:
                    if details['description_similarity'] >= 0.9:
                        cell.fill = green_fill
                        cell.font = green_font
                    elif details['description_similarity'] < 0.7:
                        cell.fill = yellow_fill
                        cell.font = yellow_font
        
        ws_matched.column_dimensions['A'].width = 6
        ws_matched.column_dimensions['B'].width = 10
        ws_matched.column_dimensions['C'].width = 12
        ws_matched.column_dimensions['D'].width = 12
        ws_matched.column_dimensions['E'].width = 8
        ws_matched.column_dimensions['F'].width = 50
        ws_matched.column_dimensions['G'].width = 12
        ws_matched.column_dimensions['H'].width = 12
        ws_matched.column_dimensions['I'].width = 12
        ws_matched.column_dimensions['J'].width = 8
        ws_matched.column_dimensions['K'].width = 50
        ws_matched.column_dimensions['L'].width = 12
        ws_matched.column_dimensions['M'].width = 10
        ws_matched.column_dimensions['N'].width = 10
        ws_matched.column_dimensions['O'].width = 14
        ws_matched.column_dimensions['P'].width = 18
        
        ws_bank_only = wb.create_sheet("银行独有项")
        
        bank_only_headers = ["序号", "日期", "金额", "类型", "描述", "ID", "方向说明"]
        
        for col_idx, header in enumerate(bank_only_headers):
            cell = ws_bank_only.cell(row=1, column=col_idx + 1, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border
        
        for row_idx, trans in enumerate(result.bank_only_transactions, 2):
            row_data = [
                row_idx - 1,
                str(trans.date),
                float(trans.get_abs_amount()),
                "支出" if trans.is_debit() else "收入",
                trans.description,
                trans.id,
                "DEBIT(支出)" if trans.is_debit() else "CREDIT(收入)",
            ]
            
            for col_idx, value in enumerate(row_data):
                cell = ws_bank_only.cell(row=row_idx, column=col_idx + 1, value=value)
                cell.border = thin_border
                cell.fill = red_fill
                cell.font = red_font
                
                if col_idx == 4:
                    cell.alignment = wrap_alignment
                else:
                    cell.alignment = default_alignment
        
        ws_bank_only.column_dimensions['A'].width = 6
        ws_bank_only.column_dimensions['B'].width = 12
        ws_bank_only.column_dimensions['C'].width = 12
        ws_bank_only.column_dimensions['D'].width = 8
        ws_bank_only.column_dimensions['E'].width = 50
        ws_bank_only.column_dimensions['F'].width = 12
        ws_bank_only.column_dimensions['G'].width = 15
        
        ws_company_only = wb.create_sheet("企业独有项")
        
        company_only_headers = ["序号", "日期", "金额", "类型", "描述", "ID", "方向说明"]
        
        for col_idx, header in enumerate(company_only_headers):
            cell = ws_company_only.cell(row=1, column=col_idx + 1, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border
        
        for row_idx, trans in enumerate(result.company_only_transactions, 2):
            row_data = [
                row_idx - 1,
                str(trans.date),
                float(trans.get_abs_amount()),
                "支出" if trans.is_expense() else "收入",
                trans.description,
                trans.id,
                "EXPENSE(支出)" if trans.is_expense() else "INCOME(收入)",
            ]
            
            for col_idx, value in enumerate(row_data):
                cell = ws_company_only.cell(row=row_idx, column=col_idx + 1, value=value)
                cell.border = thin_border
                cell.fill = yellow_fill
                cell.font = yellow_font
                
                if col_idx == 4:
                    cell.alignment = wrap_alignment
                else:
                    cell.alignment = default_alignment
        
        ws_company_only.column_dimensions['A'].width = 6
        ws_company_only.column_dimensions['B'].width = 12
        ws_company_only.column_dimensions['C'].width = 12
        ws_company_only.column_dimensions['D'].width = 8
        ws_company_only.column_dimensions['E'].width = 50
        ws_company_only.column_dimensions['F'].width = 12
        ws_company_only.column_dimensions['G'].width = 18
        
        if result.conflicts:
            ws_conflicts = wb.create_sheet("冲突待确认")
            
            conflict_headers = [
                "序号", "企业交易ID", "企业描述", "企业金额",
                "候选银行ID", "银行描述", "银行日期", "银行金额",
                "相似度(%)", "日期差(天)", "金额差", "是否已匹配", "备注"
            ]
            
            for col_idx, header in enumerate(conflict_headers):
                cell = ws_conflicts.cell(row=1, column=col_idx + 1, value=header)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment
                cell.border = thin_border
            
            row_idx = 2
            for conflict in result.conflicts:
                for candidate in conflict.bank_candidates:
                    row_data = [
                        row_idx - 1,
                        conflict.company_id,
                        candidate.company_description,
                        float(candidate.company_amount),
                        candidate.bank_id,
                        candidate.bank_description,
                        str(candidate.bank_date),
                        float(candidate.bank_amount),
                        round(candidate.similarity * 100, 2),
                        candidate.date_diff,
                        float(candidate.amount_diff),
                        "是" if candidate.is_already_matched else "否",
                        conflict.reason,
                    ]
                    
                    for col_idx, value in enumerate(row_data):
                        cell = ws_conflicts.cell(row=row_idx, column=col_idx + 1, value=value)
                        cell.border = thin_border
                        cell.fill = red_fill
                        cell.font = red_font
                        
                        if col_idx == 2 or col_idx == 5 or col_idx == 12:
                            cell.alignment = wrap_alignment
                        else:
                            cell.alignment = default_alignment
                    
                    row_idx += 1
            
            ws_conflicts.column_dimensions['A'].width = 6
            ws_conflicts.column_dimensions['B'].width = 15
            ws_conflicts.column_dimensions['C'].width = 50
            ws_conflicts.column_dimensions['D'].width = 12
            ws_conflicts.column_dimensions['E'].width = 15
            ws_conflicts.column_dimensions['F'].width = 50
            ws_conflicts.column_dimensions['G'].width = 12
            ws_conflicts.column_dimensions['H'].width = 12
            ws_conflicts.column_dimensions['I'].width = 12
            ws_conflicts.column_dimensions['J'].width = 10
            ws_conflicts.column_dimensions['K'].width = 10
            ws_conflicts.column_dimensions['L'].width = 10
            ws_conflicts.column_dimensions['M'].width = 50
        
        try:
            wb.save(output_file)
            print(f"Excel报告已保存到: {output_file}")
            return True
        except Exception as e:
            print(f"保存Excel报告失败: {e}")
            return False
