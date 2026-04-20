#!/usr/bin/env python3
import argparse
import json
import os
import sys
import logging
from decimal import Decimal

from bank_reconciliation.config import (
    DEFAULT_DATE_TOLERANCE_DAYS,
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_DESCRIPTION_SIMILARITY_THRESHOLD,
)
from bank_reconciliation.io_utils import CSVReader, ColumnMapping
from bank_reconciliation.reconciler import Reconciler
from bank_reconciliation.report_generator import ReportGenerator


logger = logging.getLogger(__name__)


def parse_column_mapping(arg_value: str) -> ColumnMapping:
    if arg_value is None:
        return None
    
    if os.path.exists(arg_value):
        return ColumnMapping.from_file(arg_value)
    
    try:
        return ColumnMapping.from_json(arg_value)
    except json.JSONDecodeError:
        raise ValueError(f"无效的列映射配置: {arg_value}")


def setup_logging(verbose_level: int):
    if verbose_level >= 2:
        log_level = logging.DEBUG
    elif verbose_level >= 1:
        log_level = logging.INFO
    else:
        log_level = logging.WARNING
    
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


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
  python reconcile.py -b bank.csv -c company.csv -o report.txt -j report.json -x report.xlsx
  
  # 自定义CSV列映射
  python reconcile.py -b bank.csv -c company.csv \
      --bank-column-map '{"date": "交易日期", "amount": "交易金额", "description": "摘要"}' \
      --company-column-map column_mapping.json

  # 无表头CSV（使用列索引）
  python reconcile.py -b bank.csv -c company.csv \
      --no-header \
      --bank-column-map '{"date": "col_0", "amount": "col_1", "description": "col_2"}' \
      --company-column-map '{"date": "col_0", "amount": "col_1", "description": "col_2"}'

  # 详细匹配日志 (-v 基本信息, -vv 匹配过程)
  python reconcile.py -b bank.csv -c company.csv -v -v

  # 使用GBK编码读取CSV
  python reconcile.py -b bank.csv -c company.csv --encoding gbk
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
        "--bank-column-map",
        type=str,
        help="银行CSV列名映射，可以是JSON字符串或配置文件路径。无表头时使用col_0, col_1...",
    )
    parser.add_argument(
        "--company-column-map",
        type=str,
        help="企业CSV列名映射，可以是JSON字符串或配置文件路径。无表头时使用col_0, col_1...",
    )
    parser.add_argument(
        "--column-map",
        type=str,
        help="统一的CSV列名映射配置文件路径",
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="CSV文件没有表头行，列名将自动命名为col_0, col_1, col_2...",
    )
    parser.add_argument(
        "--encoding",
        type=str,
        default="utf-8",
        help="CSV文件编码格式 (默认: utf-8, 可指定 gbk, gb2312 等)",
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
        "-x", "--excel-output",
        help="输出Excel报告的文件路径",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="count",
        default=0,
        help="显示详细输出 (-v 显示基本信息, -vv 显示详细匹配过程)",
    )
    parser.add_argument(
        "--no-conflict-detection",
        action="store_true",
        help="禁用多对一冲突检测",
    )
    
    args = parser.parse_args()
    
    setup_logging(args.verbose)
    
    has_header = not args.no_header
    encoding = args.encoding
    
    bank_column_mapping = None
    company_column_mapping = None
    
    if args.column_map:
        if os.path.exists(args.column_map):
            with open(args.column_map, 'r', encoding='utf-8') as f:
                config = json.load(f)
            if "bank" in config:
                bank_column_mapping = ColumnMapping(config["bank"])
            if "company" in config:
                company_column_mapping = ColumnMapping(config["company"])
    
    if args.bank_column_map:
        bank_column_mapping = parse_column_mapping(args.bank_column_map)
    
    if args.company_column_map:
        company_column_mapping = parse_column_mapping(args.company_column_map)
    
    if args.verbose >= 1:
        print("=" * 60)
        print("银行对账工具")
        print("=" * 60)
        print(f"\n配置参数:")
        print(f"  银行流水文件: {args.bank_statement}")
        print(f"  企业账务文件: {args.company_books}")
        print(f"  日期容忍度: ±{args.date_tolerance} 天")
        print(f"  金额容忍度: ±{args.amount_tolerance}")
        print(f"  描述相似度阈值: {args.similarity_threshold:.0%}")
        print(f"  冲突检测: {'禁用' if args.no_conflict_detection else '启用'}")
        print(f"  CSV有表头: {has_header}")
        print(f"  编码格式: {encoding}")
        print(f"  详细日志级别: {args.verbose}")
        if bank_column_mapping:
            print(f"  银行列映射: {bank_column_mapping.to_dict()}")
        if company_column_mapping:
            print(f"  企业列映射: {company_column_mapping.to_dict()}")
    
    try:
        if args.verbose >= 1:
            print("\n正在读取银行流水...")
        bank_trans = CSVReader.read_bank_statement(
            args.bank_statement, 
            column_mapping=bank_column_mapping,
            has_header=has_header,
            encoding=encoding,
        )
        
        if not bank_trans:
            print("错误: 银行记录为空，请检查文件")
            sys.exit(1)
        
        if args.verbose >= 1:
            print(f"  读取到 {len(bank_trans)} 条银行记录")
        
        if args.verbose >= 1:
            print("正在读取企业账务...")
        company_trans = CSVReader.read_company_books(
            args.company_books, 
            column_mapping=company_column_mapping,
            has_header=has_header,
            encoding=encoding,
        )
        
        if not company_trans:
            print("错误: 企业记录为空，请检查文件")
            sys.exit(1)
        
        if args.verbose >= 1:
            print(f"  读取到 {len(company_trans)} 条企业记录")
        
        if args.verbose >= 1:
            print("\n正在执行对账匹配...")
        
        reconciler = Reconciler(
            date_tolerance_days=args.date_tolerance,
            amount_tolerance=Decimal(str(args.amount_tolerance)),
            description_threshold=args.similarity_threshold,
            detect_conflicts=not args.no_conflict_detection,
            verbose=args.verbose,
        )
        
        result = reconciler.reconcile(bank_trans, company_trans)
        
        stats = result.statistics()
        if args.verbose >= 1:
            print(f"\n对账完成!")
            print(f"  已匹配: {stats['matched_count']} 条")
            print(f"    精确匹配: {stats['exact_matched_count']} 条")
            print(f"    模糊匹配: {stats['fuzzy_matched_count']} 条")
            print(f"  银行独有: {stats['bank_only_count']} 条")
            print(f"  企业独有: {stats['company_only_count']} 条")
            if stats.get('conflict_count', 0) > 0:
                print(f"  冲突待确认: {stats['conflict_count']} 条")
            print(f"  匹配率 (银行): {stats['match_rate_bank']}%")
            print(f"  匹配率 (企业): {stats['match_rate_company']}%")
        
        text_report = ReportGenerator.generate_text_report(result, args.output)
        
        if args.json_output:
            ReportGenerator.generate_json_report(result, args.json_output)
        
        if args.excel_output:
            ReportGenerator.generate_excel_report(result, args.excel_output)
        
        if not args.output and args.verbose < 1:
            print(text_report)
        elif args.verbose >= 1:
            print("\n" + "=" * 60)
            print("详细报告:")
            print("=" * 60)
            print(text_report)
        
        sys.exit(0)
        
    except FileNotFoundError as e:
        print(f"错误: 找不到文件 - {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        if args.verbose >= 1:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        if args.verbose >= 1:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
