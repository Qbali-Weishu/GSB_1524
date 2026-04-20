import csv
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Dict, Any


RANDOM_SEED = 42
random.seed(RANDOM_SEED)


COMPANIES = [
    "北京科技有限公司",
    "上海贸易有限公司",
    "广州电子科技有限公司",
    "深圳软件有限公司",
    "杭州网络科技有限公司",
    "南京信息技术有限公司",
    "武汉科技发展有限公司",
    "成都电子商务有限公司",
]

BANK_CREDIT_DESCRIPTIONS = [
    "支付宝(中国)网络技术有限公司 客户备付金",
    "财付通支付科技有限公司 客户备付金",
    "微信支付-收款",
    "支付宝收款",
    "网银转账-收入",
    "POS收入",
    "利息收入",
    "结息-活期存款",
]

BANK_DEBIT_DESCRIPTIONS = [
    "工资-代发",
    "手续费-网银转账",
    "税费-增值税",
    "ATM取款-XX支行",
    "银行年费-账户管理费",
    "租金-XX物业公司",
    "水电费-代扣",
    "通讯费-中国移动",
    "网银转账-支出",
    "POS消费-XX超市",
    "贷款还款",
    "信用卡自动还款",
]

COMPANY_INCOME_DESCRIPTIONS = [
    "支付宝收款-客户A",
    "微信收款-客户B",
    "银行利息收入",
    "销售货款",
    "服务收入",
]

COMPANY_EXPENSE_DESCRIPTIONS = [
    "员工工资发放",
    "转账手续费",
    "缴纳增值税",
    "提取备用金",
    "办公场地租金",
    "员工借款-张三",
    "押金支付-XX供应商",
    "差旅费报销-王五",
    "业务招待费-XX餐厅",
    "电话费支出",
    "办公用品采购-京东",
    "快递费-顺丰",
]

BANK_ONLY_DESCRIPTIONS = [
    "银行年费-账户管理费",
    "短信通知费-季度",
    "网银证书年费",
    "跨行转账手续费",
    "外汇结算手续费",
    "信用证手续费",
    "承兑汇票手续费",
    "保函手续费",
]

COMPANY_ONLY_DESCRIPTIONS = [
    "员工借款",
    "备用金领取",
    "押金支付",
    "预付款",
    "差旅费报销",
    "业务招待费",
    "办公用品采购",
    "快递费",
]


def generate_exact_match_pairs(count: int, start_date: date) -> List[Dict]:
    pairs = []
    for i in range(count):
        trans_date = start_date + timedelta(days=random.randint(0, 30))
        base_amount = Decimal(str(random.uniform(100, 50000))).quantize(Decimal("0.01"))
        
        is_income = random.choice([True, False])
        
        if is_income:
            bank_desc = random.choice(BANK_CREDIT_DESCRIPTIONS)
            company_desc = bank_desc
            bank_amount = base_amount
            company_amount = base_amount
            bank_type = "CREDIT"
            company_dir = "INCOME"
        else:
            bank_desc = random.choice(BANK_DEBIT_DESCRIPTIONS)
            company_desc = bank_desc
            bank_amount = -base_amount
            company_amount = -base_amount
            bank_type = "DEBIT"
            company_dir = "EXPENSE"
        
        company = random.choice(COMPANIES)
        bank_desc = f"{bank_desc} - {company}"
        company_desc = f"{company_desc} - {company}"
        
        pairs.append({
            "id": f"EXACT_{i:03d}",
            "date": trans_date,
            "bank_amount": bank_amount,
            "company_amount": company_amount,
            "bank_description": bank_desc,
            "company_description": company_desc,
            "bank_transaction_type": bank_type,
            "company_direction": company_dir,
            "match_type": "exact",
        })
    return pairs


def generate_fuzzy_match_pairs(count: int, start_date: date) -> List[Dict]:
    pairs = []
    for i in range(count):
        trans_date = start_date + timedelta(days=random.randint(0, 30))
        base_amount = Decimal(str(random.uniform(100, 50000))).quantize(Decimal("0.01"))
        
        date_offset = random.choice([-2, -1, 0, 1, 2])
        bank_date = trans_date
        company_date = trans_date + timedelta(days=date_offset)
        
        amount_offset = random.choice([Decimal("-0.01"), Decimal("0"), Decimal("0.01")])
        
        is_income = random.choice([True, False])
        
        if is_income:
            fuzzy_pairs = [
                ("支付宝(中国)网络技术有限公司 客户备付金", "支付宝收款-客户A"),
                ("财付通支付科技有限公司 客户备付金", "微信收款-客户B"),
                ("微信支付-收款", "微信收客户货款"),
                ("支付宝收款", "支付宝收客户A"),
                ("结息-活期存款", "银行利息收入"),
            ]
            bank_desc, company_desc = random.choice(fuzzy_pairs)
            bank_amount = base_amount + (amount_offset if amount_offset > 0 else Decimal("0"))
            company_amount = base_amount + (abs(amount_offset) if amount_offset < 0 else amount_offset)
            bank_type = "CREDIT"
            company_dir = "INCOME"
        else:
            fuzzy_pairs = [
                ("工资-代发", "员工工资发放"),
                ("手续费-网银转账", "转账手续费"),
                ("税费-增值税", "缴纳增值税"),
                ("ATM取款-XX支行", "提取备用金"),
                ("POS消费-XX超市", "超市采购-XX超市"),
                ("贷款还款", "工商银行贷款-每月还款"),
                ("信用卡自动还款", "招商银行信用卡-还款"),
                ("支付宝-转账-张三", "支付宝转账给张三"),
                ("微信支付-收款-李四", "微信收李四货款"),
                ("网银转账-支出", "网银转王五借款"),
            ]
            bank_desc, company_desc = random.choice(fuzzy_pairs)
            bank_amount = -(base_amount + (amount_offset if amount_offset > 0 else Decimal("0")))
            company_amount = -(base_amount + (abs(amount_offset) if amount_offset < 0 else amount_offset))
            bank_type = "DEBIT"
            company_dir = "EXPENSE"
        
        company = random.choice(COMPANIES)
        bank_desc = f"{bank_desc} - {company}"
        company_desc = f"{company_desc} - {company}"
        
        pairs.append({
            "id": f"FUZZY_{i:03d}",
            "bank_date": bank_date,
            "company_date": company_date,
            "bank_amount": bank_amount,
            "company_amount": company_amount,
            "bank_description": bank_desc,
            "company_description": company_desc,
            "bank_transaction_type": bank_type,
            "company_direction": company_dir,
            "match_type": "fuzzy",
            "date_offset_days": date_offset,
            "amount_offset": amount_offset,
        })
    return pairs


def generate_bank_only_transactions(count: int, start_date: date) -> List[Dict]:
    transactions = []
    for i in range(count):
        trans_date = start_date + timedelta(days=random.randint(0, 30))
        amount = Decimal(str(random.uniform(50, 20000))).quantize(Decimal("0.01"))
        
        desc = random.choice(BANK_ONLY_DESCRIPTIONS)
        company = random.choice(COMPANIES)
        desc = f"{desc} - {company}"
        
        transactions.append({
            "id": f"BANK_ONLY_{i:03d}",
            "date": trans_date,
            "amount": -amount,
            "description": desc,
            "transaction_type": "DEBIT",
            "source": "bank_only",
        })
    return transactions


def generate_company_only_transactions(count: int, start_date: date) -> List[Dict]:
    transactions = []
    for i in range(count):
        trans_date = start_date + timedelta(days=random.randint(0, 30))
        amount = Decimal(str(random.uniform(100, 30000))).quantize(Decimal("0.01"))
        
        desc = random.choice(COMPANY_ONLY_DESCRIPTIONS)
        company = random.choice(COMPANIES)
        desc = f"{desc} - {company}"
        
        is_expense = random.choice([True, False])
        
        transactions.append({
            "id": f"COMPANY_ONLY_{i:03d}",
            "date": trans_date,
            "amount": -amount if is_expense else amount,
            "description": desc,
            "direction": "EXPENSE" if is_expense else "INCOME",
            "source": "company_only",
        })
    return transactions


def save_to_csv(transactions: List[Dict], filename: str, source: str):
    if not transactions:
        print(f"警告: 没有记录需要保存到 {filename}")
        return
    
    sample = transactions[0]
    if source == "bank":
        fieldnames = ["交易日期", "交易金额", "交易描述", "交易类型"]
    else:
        fieldnames = ["交易日期", "交易金额", "交易描述", "方向", "凭证号"]
    
    rows = []
    for t in transactions:
        row = {
            "交易日期": t["date"].strftime("%Y-%m-%d"),
            "交易金额": str(t["amount"]),
            "交易描述": t["description"],
        }
        if source == "bank":
            row["交易类型"] = t.get("transaction_type", "UNKNOWN")
        else:
            row["方向"] = t.get("direction", "UNKNOWN")
            row["凭证号"] = t.get("voucher_no", t["id"])
        rows.append(row)
    
    with open(filename, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    
    print(f"已生成 {len(rows)} 条记录到 {filename}")


def save_transaction_mapping(mapping: Dict, filename: str):
    def json_default(obj):
        if isinstance(obj, date):
            return obj.isoformat()
        elif isinstance(obj, Decimal):
            return str(obj)
        elif isinstance(obj, dict):
            return {k: json_default(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [json_default(item) for item in obj]
        return obj
    
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2, default=json_default)
    print(f"已生成交易映射文件到 {filename}")


def main():
    base_date = date(2026, 3, 1)
    
    exact_count = 5
    fuzzy_count = 8
    bank_only_count = 3
    company_only_count = 4
    
    print("=" * 60)
    print("银行对账Demo数据生成器")
    print("=" * 60)
    print(f"\n生成参数:")
    print(f"  随机种子: {RANDOM_SEED} (固定，可重复生成)")
    print(f"  精确匹配项: {exact_count} 条")
    print(f"  模糊匹配项: {fuzzy_count} 条")
    print(f"  银行独有项: {bank_only_count} 条")
    print(f"  企业独有项: {company_only_count} 条")
    print(f"  基准日期: {base_date}")
    print(f"\n金额符号规则:")
    print(f"  银行: DEBIT(支出)=负数, CREDIT(收入)=正数")
    print(f"  企业: EXPENSE(支出)=负数, INCOME(收入)=正数")
    
    exact_pairs = generate_exact_match_pairs(exact_count, base_date)
    fuzzy_pairs = generate_fuzzy_match_pairs(fuzzy_count, base_date)
    bank_only = generate_bank_only_transactions(bank_only_count, base_date)
    company_only = generate_company_only_transactions(company_only_count, base_date)
    
    bank_transactions = []
    company_transactions = []
    
    transaction_mapping = {
        "random_seed": RANDOM_SEED,
        "exact_matches": [],
        "fuzzy_matches": [],
        "bank_only": [],
        "company_only": [],
    }
    
    for pair in exact_pairs:
        bank_trans = {
            "id": f"BANK_{pair['id']}",
            "date": pair["date"],
            "amount": pair["bank_amount"],
            "description": pair["bank_description"],
            "transaction_type": pair["bank_transaction_type"],
        }
        company_trans = {
            "id": f"COMPANY_{pair['id']}",
            "date": pair["date"],
            "amount": pair["company_amount"],
            "description": pair["company_description"],
            "direction": pair["company_direction"],
            "voucher_no": f"VOUCHER_{pair['id']}",
        }
        bank_transactions.append(bank_trans)
        company_transactions.append(company_trans)
        
        transaction_mapping["exact_matches"].append({
            "bank_id": bank_trans["id"],
            "company_id": company_trans["id"],
            "date": pair["date"],
            "bank_amount": pair["bank_amount"],
            "company_amount": pair["company_amount"],
            "bank_desc": pair["bank_description"],
            "company_desc": pair["company_description"],
            "bank_transaction_type": pair["bank_transaction_type"],
            "company_direction": pair["company_direction"],
        })
    
    for pair in fuzzy_pairs:
        bank_trans = {
            "id": f"BANK_{pair['id']}",
            "date": pair["bank_date"],
            "amount": pair["bank_amount"],
            "description": pair["bank_description"],
            "transaction_type": pair["bank_transaction_type"],
        }
        company_trans = {
            "id": f"COMPANY_{pair['id']}",
            "date": pair["company_date"],
            "amount": pair["company_amount"],
            "description": pair["company_description"],
            "direction": pair["company_direction"],
            "voucher_no": f"VOUCHER_{pair['id']}",
        }
        bank_transactions.append(bank_trans)
        company_transactions.append(company_trans)
        
        transaction_mapping["fuzzy_matches"].append({
            "bank_id": bank_trans["id"],
            "company_id": company_trans["id"],
            "bank_date": pair["bank_date"],
            "company_date": pair["company_date"],
            "bank_amount": pair["bank_amount"],
            "company_amount": pair["company_amount"],
            "bank_desc": pair["bank_description"],
            "company_desc": pair["company_description"],
            "bank_transaction_type": pair["bank_transaction_type"],
            "company_direction": pair["company_direction"],
            "date_offset_days": pair["date_offset_days"],
            "amount_offset": pair["amount_offset"],
        })
    
    for t in bank_only:
        bank_trans = {
            "id": f"BANK_{t['id']}",
            "date": t["date"],
            "amount": t["amount"],
            "description": t["description"],
            "transaction_type": t["transaction_type"],
        }
        bank_transactions.append(bank_trans)
        transaction_mapping["bank_only"].append({
            "bank_id": bank_trans["id"],
            "date": t["date"],
            "amount": t["amount"],
            "description": t["description"],
            "transaction_type": t["transaction_type"],
        })
    
    for t in company_only:
        company_trans = {
            "id": f"COMPANY_{t['id']}",
            "date": t["date"],
            "amount": t["amount"],
            "description": t["description"],
            "direction": t["direction"],
            "voucher_no": f"VOUCHER_{t['id']}",
        }
        company_transactions.append(company_trans)
        transaction_mapping["company_only"].append({
            "company_id": company_trans["id"],
            "date": t["date"],
            "amount": t["amount"],
            "description": t["description"],
            "direction": t["direction"],
        })
    
    random.shuffle(bank_transactions)
    random.shuffle(company_transactions)
    
    save_to_csv(bank_transactions, "bank_statement.csv", "bank")
    save_to_csv(company_transactions, "company_books.csv", "company")
    save_transaction_mapping(transaction_mapping, "transaction_mapping.json")
    
    print("\n" + "=" * 60)
    print("生成完成！")
    print("=" * 60)
    print(f"\n总计:")
    print(f"  银行流水记录: {len(bank_transactions)} 条")
    print(f"  企业账务记录: {len(company_transactions)} 条")
    print(f"  精确匹配对: {exact_count} 对")
    print(f"  模糊匹配对: {fuzzy_count} 对")
    print(f"  银行独有: {bank_only_count} 条")
    print(f"  企业独有: {company_only_count} 条")
    print("\n生成的文件:")
    print("  - bank_statement.csv (银行流水)")
    print("  - company_books.csv (企业账务)")
    print("  - transaction_mapping.json (预期匹配映射，用于测试验证)")


if __name__ == "__main__":
    main()
