from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable, List, Dict, Optional


CSV_HEADERS = ["amount", "category", "date"]


@dataclass(frozen=True)
class Expense:
    amount: Decimal
    category: str
    date: date


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_amount(raw: str) -> Decimal:
    text = raw.strip()
    if not text:
        raise ValueError("Amount cannot be empty.")
    text = text.replace(",", "")
    for prefix in ("₹", "$", "€", "£"):
        if text.startswith(prefix):
            text = text[len(prefix) :].strip()
            break
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount: {raw!r}") from exc
    if value <= 0:
        raise ValueError("Amount must be greater than 0.")
    return _quantize_money(value)


def parse_date(raw: str) -> date:
    text = raw.strip()
    if not text or text.lower() in {"today", "t"}:
        return date.today()
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass

    # Common fallback: DD/MM/YYYY
    if "/" in text:
        parts = text.split("/")
        if len(parts) == 3:
            day_s, month_s, year_s = parts
            try:
                return date(int(year_s), int(month_s), int(day_s))
            except ValueError as exc:
                raise ValueError("Invalid date. Use YYYY-MM-DD or DD/MM/YYYY.") from exc

    raise ValueError("Invalid date. Use YYYY-MM-DD or DD/MM/YYYY.")


def normalize_category(raw: str) -> str:
    cat = raw.strip()
    if not cat:
        raise ValueError("Category cannot be empty.")
    return cat


def ensure_csv(csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if not csv_path.exists():
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            writer.writeheader()


def append_expense(csv_path: Path, expense: Expense) -> None:
    ensure_csv(csv_path)
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writerow(
            {
                "amount": f"{expense.amount:.2f}",
                "category": expense.category,
                "date": expense.date.isoformat(),
            }
        )


def load_expenses(csv_path: Path) -> List[Expense]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    expenses: List[Expense] = []
    for i, row in enumerate(rows, start=2):  # 1 is header
        if not row:
            continue
        try:
            amount = parse_amount(row.get("amount", ""))
            category = normalize_category(row.get("category", ""))
            d = parse_date(row.get("date", ""))
        except ValueError as exc:
            raise ValueError(f"Invalid row in CSV at line {i}: {row!r}. {exc}") from exc
        expenses.append(Expense(amount=amount, category=category, date=d))
    return expenses


def total_spending(expenses: Iterable[Expense]) -> Decimal:
    total = sum((e.amount for e in expenses), Decimal("0"))
    return _quantize_money(total)


def spending_by_category(expenses: Iterable[Expense]) -> Dict[str, Decimal]:
    totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for e in expenses:
        totals[e.category] += e.amount
    return {k: _quantize_money(v) for k, v in totals.items()}


def cmd_add(args: argparse.Namespace) -> int:
    amount = parse_amount(args.amount)
    category = normalize_category(args.category)
    d = parse_date(args.date)
    append_expense(args.file, Expense(amount=amount, category=category, date=d))
    print(f"Added: {amount:.2f} | {category} | {d.isoformat()}")
    return 0


def cmd_total(args: argparse.Namespace) -> int:
    expenses = load_expenses(args.file)
    print(f"Total spending: {total_spending(expenses):.2f}")
    return 0


def cmd_by_category(args: argparse.Namespace) -> int:
    expenses = load_expenses(args.file)
    totals = spending_by_category(expenses)
    if not totals:
        print("No expenses yet.")
        return 0

    rows = sorted(totals.items(), key=lambda kv: (kv[1], kv[0].lower()), reverse=True)
    print("Spending by category:")
    for category, amount in rows:
        print(f"- {category}: {amount:.2f}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    expenses = load_expenses(args.file)
    if not expenses:
        print("No expenses yet.")
        return 0

    expenses_sorted = sorted(expenses, key=lambda e: (e.date, e.category.lower()))
    print("Expenses:")
    for e in expenses_sorted:
        print(f"- {e.date.isoformat()} | {e.category} | {e.amount:.2f}")
    return 0


def interactive_menu(csv_path: Path) -> int:
    print("Expense Tracker")
    print(f"Data file: {csv_path}")
    while True:
        print("\nChoose an option:")
        print("1) Add expense")
        print("2) Show total spending")
        print("3) Show spending by category")
        print("4) List all expenses")
        print("5) Exit")
        choice = input("> ").strip()

        try:
            if choice == "1":
                raw_amount = input("Amount: ").strip()
                raw_category = input("Category: ").strip()
                raw_date = input("Date (YYYY-MM-DD or DD/MM/YYYY, blank=today): ").strip()

                expense = Expense(
                    amount=parse_amount(raw_amount),
                    category=normalize_category(raw_category),
                    date=parse_date(raw_date),
                )
                append_expense(csv_path, expense)
                print("Saved.")
            elif choice == "2":
                expenses = load_expenses(csv_path)
                print(f"Total spending: {total_spending(expenses):.2f}")
            elif choice == "3":
                expenses = load_expenses(csv_path)
                totals = spending_by_category(expenses)
                if not totals:
                    print("No expenses yet.")
                else:
                    rows = sorted(
                        totals.items(),
                        key=lambda kv: (kv[1], kv[0].lower()),
                        reverse=True,
                    )
                    for category, amount in rows:
                        print(f"- {category}: {amount:.2f}")
            elif choice == "4":
                cmd_list(argparse.Namespace(file=csv_path))
            elif choice == "5":
                return 0
            else:
                print("Invalid choice. Enter 1-5.")
        except ValueError as exc:
            print(f"Error: {exc}")


def build_parser(default_csv: Path) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="expense-tracker",
        description="Simple expense tracker that stores data in a CSV file.",
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=default_csv,
        help=f"CSV file path (default: {default_csv.name}).",
    )

    sub = parser.add_subparsers(dest="command")

    p_add = sub.add_parser("add", help="Add an expense")
    p_add.add_argument("amount", help="Amount, e.g. 120.50")
    p_add.add_argument("category", help="Category, e.g. groceries")
    p_add.add_argument(
        "--date",
        default="",
        help="Date in YYYY-MM-DD or DD/MM/YYYY (default: today).",
    )
    p_add.set_defaults(func=cmd_add)

    p_total = sub.add_parser("total", help="Show total spending")
    p_total.set_defaults(func=cmd_total)

    p_cat = sub.add_parser("by-category", help="Show spending by category")
    p_cat.set_defaults(func=cmd_by_category)

    p_list = sub.add_parser("list", help="List all expenses")
    p_list.set_defaults(func=cmd_list)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    default_csv = Path(__file__).with_name("expenses.csv")
    parser = build_parser(default_csv)
    args = parser.parse_args(argv)

    if not getattr(args, "command", None):
        return interactive_menu(args.file)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
