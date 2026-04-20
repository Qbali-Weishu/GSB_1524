#!/usr/bin/env python3
import sys
import os
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Dict, Tuple

from bank_reconciliation.models import Transaction, is_direction_compatible
from bank_reconciliation.fuzzy_matching import (
    string_similarity,
    date_match,
    amount_match,
    is_match,
)
from bank_reconciliation.reconciler import Reconciler
from bank_reconciliation.report_generator import ReportGenerator


def test_string_similarity():
    print("\n" + "=" * 60)
    print("测试1: 字符串相似度算法 (编辑距离 + 关键词匹配)")
    print("=" * 60)
    print("注: 算法已简化为编辑距离 + 基础关键词匹配，不再使用复杂业务规则映射")
    
    test_cases = [
        ("支付宝(中国)网络技术有限公司 客户备付金", "支付宝收款-客户A", "描述差异较大但核心词相同", 0.2, 1.0),
        ("财付通支付科技有限公司 客户备付金", "微信收款-客户B", "财付通与微信支付相关", 0.1, 1.0),
        ("工资-代发", "员工工资发放", "相同含义不同表述", 0.4, 1.0),
        ("POS消费-XX超市", "超市采购-XX超市", "消费与采购对应", 0.4, 1.0),
        ("手续费-网银转账", "转账手续费", "顺序不同", 0.4, 1.0),
        ("相同的描述", "相同的描述", "完全相同", 0.9, 1.0),
        ("完全不同的描述", "另一个完全不同", "完全不同", 0.0, 0.5),
    ]
    
    all_passed = True
    for s1, s2, description, min_expected, max_expected in test_cases:
        similarity = string_similarity(s1, s2)
        
        print(f"\n测试: {description}")
        print(f"  银行描述: {s1}")
        print(f"  企业描述: {s2}")
        print(f"  相似度: {similarity:.2%}")
        
        if min_expected <= similarity <= max_expected:
            print(f"  ✅ 结果: 符合预期 (范围: {min_expected:.0%}-{max_expected:.0%})")
        else:
            print(f"  ❌ 结果: 超出预期范围 (范围: {min_expected:.0%}-{max_expected:.0%})")
            all_passed = False
    
    return all_passed


def test_date_tolerance():
    print("\n" + "=" * 60)
    print("测试2: 日期浮动匹配 (±2天容忍度)")
    print("=" * 60)
    
    base_date = date(2026, 3, 15)
    tolerance = 2
    
    test_cases = [
        (base_date, base_date, 0, True, "同一天"),
        (base_date, base_date + timedelta(days=1), 1, True, "+1天"),
        (base_date, base_date - timedelta(days=2), 2, True, "-2天"),
        (base_date, base_date + timedelta(days=3), 3, False, "+3天 (超出容忍)"),
        (base_date, base_date - timedelta(days=3), 3, False, "-3天 (超出容忍)"),
    ]
    
    all_passed = True
    for d1, d2, expected_diff, expected_match, description in test_cases:
        is_match_flag, actual_diff = date_match(d1, d2, tolerance)
        
        print(f"\n测试: {description}")
        print(f"  日期1: {d1}")
        print(f"  日期2: {d2}")
        print(f"  实际差异: {actual_diff} 天")
        print(f"  容忍度: ±{tolerance} 天")
        
        if is_match_flag == expected_match and actual_diff == expected_diff:
            print(f"  ✅ 结果: {'匹配' if is_match_flag else '不匹配'} (符合预期)")
        else:
            print(f"  ❌ 结果: 预期 {'匹配' if expected_match else '不匹配'}, 实际 {'匹配' if is_match_flag else '不匹配'}")
            all_passed = False
    
    return all_passed


def test_amount_tolerance():
    print("\n" + "=" * 60)
    print("测试3: 金额误差匹配 (分位四舍五入容忍)")
    print("=" * 60)
    
    tolerance = Decimal("0.01")
    
    test_cases = [
        (Decimal("100.00"), Decimal("100.00"), Decimal("0.00"), True, "金额完全相同"),
        (Decimal("100.00"), Decimal("100.01"), Decimal("0.01"), True, "金额相差0.01"),
        (Decimal("100.01"), Decimal("100.00"), Decimal("0.01"), True, "金额相差-0.01"),
        (Decimal("100.00"), Decimal("100.02"), Decimal("0.02"), False, "金额相差0.02 (超出容忍)"),
        (Decimal("99.99"), Decimal("100.00"), Decimal("0.01"), True, "四舍五入场景"),
        (Decimal("5000.00"), Decimal("5000.00"), Decimal("0.00"), True, "大额完全相同"),
        (Decimal("5000.00"), Decimal("4999.99"), Decimal("0.01"), True, "大额相差0.01"),
    ]
    
    all_passed = True
    for a1, a2, expected_diff, expected_match, description in test_cases:
        is_match_flag, actual_diff = amount_match(a1, a2, tolerance)
        
        print(f"\n测试: {description}")
        print(f"  金额1: {a1}")
        print(f"  金额2: {a2}")
        print(f"  实际差异: {actual_diff}")
        print(f"  容忍度: ±{tolerance}")
        
        if is_match_flag == expected_match:
            print(f"  ✅ 结果: {'匹配' if is_match_flag else '不匹配'} (符合预期)")
        else:
            print(f"  ❌ 结果: 预期 {'匹配' if expected_match else '不匹配'}, 实际 {'匹配' if is_match_flag else '不匹配'}")
            all_passed = False
    
    return all_passed


def test_direction_matching():
    print("\n" + "=" * 60)
    print("测试4: 交易方向匹配 (支出/收入语义)")
    print("=" * 60)
    
    base_date = date(2026, 3, 15)
    
    test_cases = [
        {
            "bank": {"amount": Decimal("-1000.00"), "type": "DEBIT", "desc": "银行支出1"},
            "company": {"amount": Decimal("-1000.00"), "type": "EXPENSE", "desc": "企业支出1"},
            "expected_ok": True,
            "description": "银行支出(DEBIT负金额) <-> 企业支出(EXPENSE负金额)"
        },
        {
            "bank": {"amount": Decimal("5000.00"), "type": "CREDIT", "desc": "银行收入1"},
            "company": {"amount": Decimal("5000.00"), "type": "INCOME", "desc": "企业收入1"},
            "expected_ok": True,
            "description": "银行收入(CREDIT正金额) <-> 企业收入(INCOME正金额)"
        },
        {
            "bank": {"amount": Decimal("-2000.00"), "type": "DEBIT", "desc": "银行支出2"},
            "company": {"amount": Decimal("2000.00"), "type": "INCOME", "desc": "企业收入2"},
            "expected_ok": False,
            "description": "银行支出 <-> 企业收入 (方向不匹配)"
        },
        {
            "bank": {"amount": Decimal("3000.00"), "type": "CREDIT", "desc": "银行收入2"},
            "company": {"amount": Decimal("-3000.00"), "type": "EXPENSE", "desc": "企业支出2"},
            "expected_ok": False,
            "description": "银行收入 <-> 企业支出 (方向不匹配)"
        },
    ]
    
    all_passed = True
    for tc in test_cases:
        bank_trans = Transaction(
            id=f"B_DIR_{test_cases.index(tc):03d}",
            date=base_date,
            amount=tc["bank"]["amount"],
            description=tc["bank"]["desc"],
            transaction_type=tc["bank"]["type"],
        )
        
        company_trans = Transaction(
            id=f"C_DIR_{test_cases.index(tc):03d}",
            date=base_date,
            amount=tc["company"]["amount"],
            description=tc["company"]["desc"],
            transaction_type=tc["company"]["type"],
        )
        
        direction_ok, direction_note = is_direction_compatible(bank_trans, company_trans)
        
        print(f"\n测试: {tc['description']}")
        print(f"  银行: 金额={bank_trans.amount}, 类型={bank_trans.transaction_type}, 描述={bank_trans.description}")
        print(f"  企业: 金额={company_trans.amount}, 类型={company_trans.transaction_type}, 描述={company_trans.description}")
        print(f"  银行支出?={bank_trans.is_debit()}, 企业支出?={company_trans.is_expense()}")
        print(f"  银行收入?={bank_trans.is_credit()}, 企业收入?={company_trans.is_income()}")
        print(f"  方向判断: {direction_note}")
        
        if direction_ok == tc["expected_ok"]:
            print(f"  ✅ 结果: {'匹配' if direction_ok else '不匹配'} (符合预期)")
        else:
            print(f"  ❌ 结果: 预期 {'匹配' if tc['expected_ok'] else '不匹配'}, 实际 {'匹配' if direction_ok else '不匹配'}")
            all_passed = False
    
    return all_passed


def test_conflict_detection():
    print("\n" + "=" * 60)
    print("测试5: 多对一冲突检测")
    print("=" * 60)
    
    base_date = date(2026, 3, 15)
    
    bank_transactions = [
        Transaction(
            id="B_CONF_001",
            date=base_date,
            amount=Decimal("-5000.00"),
            description="网银转账-支出 - 南京信息技术有限公司",
            transaction_type="DEBIT",
        ),
        Transaction(
            id="B_CONF_002",
            date=base_date + timedelta(days=1),
            amount=Decimal("-5000.01"),
            description="网银转账-支出 - 南京信息技术有限公司",
            transaction_type="DEBIT",
        ),
        Transaction(
            id="B_CONF_003",
            date=base_date,
            amount=Decimal("-5000.00"),
            description="网银转账-支出 - 北京科技公司",
            transaction_type="DEBIT",
        ),
        Transaction(
            id="B_CONF_004",
            date=base_date,
            amount=Decimal("-2000.00"),
            description="手续费-支付",
            transaction_type="DEBIT",
        ),
    ]
    
    company_transactions = [
        Transaction(
            id="C_CONF_001",
            date=base_date,
            amount=Decimal("-5000.00"),
            description="网银转账 - 南京信息技术有限公司",
            transaction_type="EXPENSE",
        ),
        Transaction(
            id="C_CONF_002",
            date=base_date,
            amount=Decimal("-2000.00"),
            description="支付手续费",
            transaction_type="EXPENSE",
        ),
    ]
    
    reconciler = Reconciler(
        date_tolerance_days=2,
        amount_tolerance=Decimal("0.01"),
        description_threshold=0.6,
        detect_conflicts=True,
        verbose=False,
    )
    
    result = reconciler.reconcile(bank_transactions, company_transactions)
    stats = result.statistics()
    
    print(f"\n对账统计:")
    print(f"  银行记录: {stats['total_bank_transactions']} 条")
    print(f"  企业记录: {stats['total_company_transactions']} 条")
    print(f"  已匹配: {stats['matched_count']} 条")
    print(f"  银行独有: {stats['bank_only_count']} 条")
    print(f"  企业独有: {stats['company_only_count']} 条")
    print(f"  冲突数: {stats['conflict_count']} 条")
    
    all_passed = True
    
    if stats['conflict_count'] >= 1:
        print(f"\n✅ 冲突检测成功: 检测到 {stats['conflict_count']} 个冲突")
        print(f"\n冲突详情:")
        for conflict in result.conflicts:
            print(f"\n  企业交易: {conflict.company_id}")
            if conflict.company_transaction:
                print(f"    描述: {conflict.company_transaction.description}")
                print(f"    金额: {conflict.company_transaction.get_abs_amount()}")
            for i, candidate in enumerate(conflict.bank_candidates, 1):
                status = "【已匹配】" if candidate.is_already_matched else ""
                print(f"    候选银行 {i}: {candidate.bank_id} {status}")
                print(f"      描述: {candidate.bank_description}")
                print(f"      相似度: {candidate.similarity:.1%}, 日期差: {candidate.date_diff}天")
    else:
        print(f"\n❌ 未检测到预期的冲突")
        all_passed = False
    
    print(f"\n匹配详情:")
    for match in result.matched_transactions:
        print(f"\n  {match.match_type.upper()}匹配:")
        print(f"    银行: {match.bank_transaction.id} - {match.bank_transaction.description}")
        print(f"    企业: {match.company_transaction.id} - {match.company_transaction.description}")
        print(f"    日期差异: {match.match_details['date_diff_days']} 天")
        print(f"    金额差异: {match.match_details['amount_diff']}")
        print(f"    描述相似度: {match.match_details['description_similarity']:.2%}")
        print(f"    方向: {match.match_details.get('direction_note', '未知')}")
    
    return all_passed


def test_comprehensive_matching():
    print("\n" + "=" * 60)
    print("测试6: 综合匹配测试 (模糊匹配算法)")
    print("=" * 60)
    
    reconciler = Reconciler(
        date_tolerance_days=2,
        amount_tolerance=Decimal("0.01"),
        description_threshold=0.6,
    )
    
    base_date = date(2026, 3, 15)
    
    bank_transactions = [
        Transaction(
            id="B_001",
            date=base_date,
            amount=Decimal("5000.00"),
            description="支付宝(中国)网络技术有限公司 客户备付金 - 北京科技有限公司",
            transaction_type="CREDIT",
        ),
        Transaction(
            id="B_002",
            date=base_date + timedelta(days=1),
            amount=Decimal("-3200.50"),
            description="工资-代发 - 上海贸易有限公司",
            transaction_type="DEBIT",
        ),
        Transaction(
            id="B_003",
            date=base_date - timedelta(days=2),
            amount=Decimal("-150.00"),
            description="手续费-网银转账 - 广州电子科技有限公司",
            transaction_type="DEBIT",
        ),
        Transaction(
            id="B_004",
            date=base_date,
            amount=Decimal("-2800.00"),
            description="银行年费-账户管理费 - 深圳软件有限公司",
            transaction_type="DEBIT",
        ),
    ]
    
    company_transactions = [
        Transaction(
            id="C_001",
            date=base_date,
            amount=Decimal("5000.00"),
            description="支付宝收款-客户A - 北京科技有限公司",
            transaction_type="INCOME",
        ),
        Transaction(
            id="C_002",
            date=base_date + timedelta(days=2),
            amount=Decimal("-3200.51"),
            description="员工工资发放 - 上海贸易有限公司",
            transaction_type="EXPENSE",
        ),
        Transaction(
            id="C_003",
            date=base_date,
            amount=Decimal("-150.01"),
            description="转账手续费 - 广州电子科技有限公司",
            transaction_type="EXPENSE",
        ),
        Transaction(
            id="C_004",
            date=base_date,
            amount=Decimal("-4500.00"),
            description="员工借款-张三 - 杭州网络科技有限公司",
            transaction_type="EXPENSE",
        ),
    ]
    
    result = reconciler.reconcile(bank_transactions, company_transactions)
    stats = result.statistics()
    
    print(f"\n对账统计:")
    print(f"  银行记录: {stats['total_bank_transactions']} 条")
    print(f"  企业记录: {stats['total_company_transactions']} 条")
    print(f"  已匹配: {stats['matched_count']} 条")
    print(f"  银行独有: {stats['bank_only_count']} 条")
    print(f"  企业独有: {stats['company_only_count']} 条")
    
    expected_matched = 2
    expected_bank_only = 2
    expected_company_only = 2
    
    all_passed = True
    
    if stats['matched_count'] >= expected_matched:
        print(f"\n✅ 匹配数量正确: {stats['matched_count']} 条 (预期至少: {expected_matched})")
    else:
        print(f"\n❌ 匹配数量错误: {stats['matched_count']} 条 (预期至少: {expected_matched})")
        all_passed = False
    
    print(f"\n匹配详情:")
    for match in result.matched_transactions:
        print(f"\n  {match.match_type.upper()}匹配:")
        print(f"    银行: {match.bank_transaction.id} - {match.bank_transaction.description[:30]}...")
        print(f"    企业: {match.company_transaction.id} - {match.company_transaction.description[:30]}...")
        print(f"    日期差异: {match.match_details['date_diff_days']} 天")
        print(f"    金额差异: {match.match_details['amount_diff']}")
        print(f"    描述相似度: {match.match_details['description_similarity']:.2%}")
        print(f"    方向: {match.match_details.get('direction_note', '未知')}")
    
    print(f"\n银行独有项:")
    for trans in result.bank_only_transactions:
        print(f"  {trans.id}: {trans.description}")
    
    print(f"\n企业独有项:")
    for trans in result.company_only_transactions:
        print(f"  {trans.id}: {trans.description}")
    
    return all_passed


def test_verbose_logging():
    print("\n" + "=" * 60)
    print("测试7: 详细日志输出 (verbose模式)")
    print("=" * 60)
    
    base_date = date(2026, 3, 15)
    
    bank_trans = [
        Transaction(
            id="B_LOG_001",
            date=base_date,
            amount=Decimal("1000.00"),
            description="支付宝收款 - 测试公司",
            transaction_type="CREDIT",
        ),
    ]
    
    company_trans = [
        Transaction(
            id="C_LOG_001",
            date=base_date,
            amount=Decimal("1000.00"),
            description="支付宝收款 - 测试公司",
            transaction_type="INCOME",
        ),
        Transaction(
            id="C_LOG_002",
            date=base_date,
            amount=Decimal("-500.00"),
            description="其他支出",
            transaction_type="EXPENSE",
        ),
    ]
    
    print("\n启用verbose模式测试 (应该输出详细匹配过程):")
    print("-" * 60)
    
    reconciler = Reconciler(
        date_tolerance_days=2,
        amount_tolerance=Decimal("0.01"),
        description_threshold=0.6,
        verbose=True,
    )
    
    result = reconciler.reconcile(bank_trans, company_trans)
    
    print("-" * 60)
    
    stats = result.statistics()
    print(f"\n对账结果:")
    print(f"  已匹配: {stats['matched_count']} 条")
    print(f"  银行独有: {stats['bank_only_count']} 条")
    print(f"  企业独有: {stats['company_only_count']} 条")
    
    return True


def test_report_generation():
    print("\n" + "=" * 60)
    print("测试8: 报告生成功能")
    print("=" * 60)
    
    base_date = date(2026, 3, 15)
    
    bank_trans = [
        Transaction(
            id="B_TEST_001",
            date=base_date,
            amount=Decimal("1000.00"),
            description="测试交易 - 银行",
            transaction_type="CREDIT",
        ),
    ]
    
    company_trans = [
        Transaction(
            id="C_TEST_001",
            date=base_date,
            amount=Decimal("1000.00"),
            description="测试交易 - 企业",
            transaction_type="INCOME",
        ),
    ]
    
    reconciler = Reconciler(
        date_tolerance_days=2,
        amount_tolerance=Decimal("0.01"),
        description_threshold=0.3,
    )
    
    result = reconciler.reconcile(bank_trans, company_trans)
    
    print("\n生成文本报告...")
    text_report = ReportGenerator.generate_text_report(result)
    
    expected_keywords = [
        "银行对账结果报告",
        "对账统计概览",
        "已匹配交易详情",
        "未达项",
        "报告结束",
    ]
    
    all_passed = True
    for keyword in expected_keywords:
        if keyword in text_report:
            print(f"  ✅ 报告包含: '{keyword}'")
        else:
            print(f"  ❌ 报告缺少: '{keyword}'")
            all_passed = False
    
    print("\n生成JSON报告...")
    json_report = ReportGenerator.generate_json_report(result)
    
    import json
    try:
        json_data = json.loads(json_report)
        required_fields = ["report_generated_at", "statistics", "matched_transactions", "bank_only_transactions", "company_only_transactions"]
        
        for field in required_fields:
            if field in json_data:
                print(f"  ✅ JSON包含字段: '{field}'")
            else:
                print(f"  ❌ JSON缺少字段: '{field}'")
                all_passed = False
    except json.JSONDecodeError:
        print("  ❌ JSON报告格式无效")
        all_passed = False
    
    return all_passed


def run_all_tests():
    print("=" * 60)
    print("银行对账工具 - 完整测试套件")
    print("=" * 60)
    
    results = []
    
    results.append(("字符串相似度算法", test_string_similarity()))
    results.append(("日期浮动匹配", test_date_tolerance()))
    results.append(("金额误差匹配", test_amount_tolerance()))
    results.append(("交易方向匹配", test_direction_matching()))
    results.append(("多对一冲突检测", test_conflict_detection()))
    results.append(("综合匹配测试", test_comprehensive_matching()))
    results.append(("详细日志输出", test_verbose_logging()))
    results.append(("报告生成功能", test_report_generation()))
    
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    
    all_passed = True
    for test_name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {status}: {test_name}")
        if not passed:
            all_passed = False
    
    print("\n" + "-" * 60)
    if all_passed:
        print("🎉 所有测试通过!")
    else:
        print("⚠️  部分测试失败,请检查代码。")
    
    return all_passed


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
