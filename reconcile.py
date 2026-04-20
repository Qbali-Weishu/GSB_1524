#!/usr/bin/env python3
import argparse
import sys
from decimal import Decimal

from bank_reconciliation.config import (
    DEFAULT_DATE_TOLERANCE_DAYS,
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD,
)
from bank_reconciliation.io_utils import CSVReader
from bank_reconciliation.reconciler import Reconciler
from bank_reconciliation.report_generator import ReportGenerator


def main():
    parser = argparse.ArgumentParser(
        description="银行对账工具 - 自动匹配银行流水与企业账务记录",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 基本对账
  python reconcile.py -b bank_statement.csv -c company_books.csv
  
  # 自定义匹配参数
  python reconcile.py -b bank.csv -c company.csv -d 3 -a 0.05 -s 0.7
  
  # 输出报告到文件
  python reconcile.py -b bank.csv -c company.csv -o report.txt -j report.json
        """,
    )
    
    parser.add_argument(
        "-b", "--bank-statement",
        required=True,
        help="银行流水CSV文件路径",
    )
    parser.add_argument(
        "-c", "--company-books",
        required=True,
        help="企业账务CSV文件路径",
    )
    parser.add_argument(
        "-d", "--date-tolerance",
        type=int,
        default=DEFAULT_DATE_TOLERANCE_DAYS,
        help=f"日期容忍天数 (默认: {DEFAULT_DATE_TOLERANCE_DAYS}天)",
    )
    parser.add_argument(
        "-a", "--amount-tolerance",
        type=float,
        default=DEFAULT_AMOUNT_TOLERANCE,
        help=f"金额容忍误差 (默认: {DEFAULT_AMOUNT_TOLERANCE})",
    )
    parser.add_argument(
        "-s", "--similarity-threshold",
        type=float,
        default=DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD,
        help=f"描述相似度阈值 0.0-1.0 (默认: {DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD})",
    )
    parser.add_argument(
        "-o", "--output",
        help="输出文本报告的文件路径",
    )
    parser.add_argument(
        "-j", "--json-output",
        help="输出JSON报告的文件路径",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="显示详细输出",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        print("=" * 60)
        print("银行对账工具")
        print("=" * 60)
        print(f"\n配置参数:")
        print(f"  银行流水文件: {args.bank_statement}")
        print(f"  企业账务文件: {args.company_books}")
        print(f"  日期容忍度: ±{args.date_tolerance} 天")
        print(f"  金额容忍度: ±{args.amount_tolerance}")
        print(f"  描述相似度阈值: {args.similarity_threshold:.0%}")
    
    try:
        if args.verbose:
            print("\n正在读取银行流水...")
        bank_trans = CSVReader.read_bank_statement(args.bank_statement)
        if args.verbose:
            print(f"  读取到 {len(bank_trans)} 条银行记录")
        
        if args.verbose:
            print("正在读取企业账务...")
        company_trans = CSVReader.read_company_books(args.company_books)
        if args.verbose:
            print(f"  读取到 {len(company_trans)} 条企业记录")
        
        if args.verbose:
            print("\n正在执行对账匹配...")
        
        reconciler = Reconciler(
            date_tolerance_days=args.date_tolerance,
            amount_tolerance=Decimal(str(args.amount_tolerance)),
            description_threshold=args.similarity_threshold,
        )
        
        result = reconciler.reconcile(bank_trans, company_trans)
        
        stats = result.statistics()
        if args.verbose:
            print(f"\n对账完成!")
            print(f"  已匹配: {stats['matched_count']} 条")
            print(f"    精确匹配: {stats['exact_matched_count']} 条")
            print(f"    模糊匹配: {stats['fuzzy_matched_count']} 条")
            print(f"  银行独有: {stats['bank_only_count']} 条")
            print(f"  企业独有: {stats['company_only_count']} 条")
            print(f"  匹配率 (银行): {stats['match_rate_bank']}%")
            print(f"  匹配率 (企业): {stats['match_rate_company']}%")
        
        text_report = ReportGenerator.generate_text_report(result, args.output)
        
        if args.json_output:
            ReportGenerator.generate_json_report(result, args.json_output)
        
        if not args.output and not args.verbose:
            print(text_report)
        elif args.verbose:
            print("\n" + "=" * 60)
            print("详细报告:")
            print("=" * 60)
            print(text_report)
        
        sys.exit(0)
        
    except FileNotFoundError as e:
        print(f"错误: 找不到文件 - {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
