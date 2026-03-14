#!/usr/bin/env python3
import json
import argparse
from pathlib import Path
from collections import defaultdict
from utils import normalize_amount, load_receipts

def find_duplicates(receipts):
    groups = defaultdict(list)
    
    for receipt in receipts:
        data = receipt.get("data", {})
        amount_str = str(data.get("amount_paid", "")).strip().replace("$", "").replace("-", "").strip()
        date = data.get("transaction_date", "")
        
        key = (amount_str, date)
        groups[key].append(receipt)
    
    duplicates = {k: v for k, v in groups.items() if len(v) > 1}
    return duplicates

def print_duplicates(duplicates):
    if not duplicates:
        print("\n✓ No duplicates found!\n")
        return
    
    print("\n" + "=" * 80)
    print("DUPLICATE RECEIPTS FOUND")
    print("=" * 80)
    
    sorted_items = sorted(duplicates.items(), key=lambda x: (x[0][1], x[0][0]))
    
    for idx, (key, items) in enumerate(sorted_items, 1):
        amount, date = key
        print(f"\n[{idx}] Amount: ${amount} | Date: {date}")
        print(f"    {len(items)} occurrences:")
        for i, item in enumerate(items, 1):
            vendor = item["data"].get("vendor", "N/A")
            filename = item["file"]
            print(f"      {i}. {vendor:<35} | {filename}")
    
    print("\n" + "=" * 80)
    print(f"SUMMARY: {len(duplicates)} duplicate groups found")
    print("=" * 80)
    print()

def remove_duplicates(receipts, duplicates, output_file="receipts_data_clean.json"):
    keep_keys = set()
    for key in duplicates.keys():
        keep_keys.add((key, 0))
    
    seen = defaultdict(int)
    cleaned = []
    removed_count = 0
    
    for receipt in receipts:
        data = receipt.get("data", {})
        amount_str = str(data.get("amount_paid", "")).strip().replace("$", "").replace("-", "").strip()
        date = data.get("transaction_date", "")
        key = (amount_str, date)
        
        if key in duplicates:
            seen[key] += 1
            if seen[key] == 1:
                cleaned.append(receipt)
            else:
                removed_count += 1
        else:
            cleaned.append(receipt)
    
    with open(output_file, "w") as f:
        json.dump(cleaned, f, indent=2)
    
    print("\n" + "=" * 80)
    print("DUPLICATES REMOVED")
    print("=" * 80)
    print(f"\nOriginal receipts: {len(receipts)}")
    print(f"Duplicates removed: {removed_count}")
    print(f"Cleaned receipts: {len(cleaned)}")
    print(f"\n✓ Saved cleaned data to: {output_file}")
    print("=" * 80)
    print()

def main():
    parser = argparse.ArgumentParser(
        description="Find and optionally remove duplicate receipts based on amount and date"
    )
    parser.add_argument(
        "--remove", 
        action="store_true",
        help="Remove duplicates and save cleaned version to receipts_data_clean.json"
    )
    parser.add_argument(
        "--input",
        default="receipts_data.json",
        help="Input JSON file (default: receipts_data.json)"
    )
    parser.add_argument(
        "--output",
        default="receipts_data_clean.json",
        help="Output JSON file for cleaned data (default: receipts_data_clean.json)"
    )
    
    args = parser.parse_args()
    
    if not Path(args.input).exists():
        print(f"\n✗ Error: {args.input} not found\n")
        return
    
    receipts = load_receipts(args.input)
    print(f"\nScanning {len(receipts)} receipts from {args.input}...")
    
    duplicates = find_duplicates(receipts)
    print_duplicates(duplicates)
    
    if args.remove and duplicates:
        remove_duplicates(receipts, duplicates, args.output)
    elif args.remove and not duplicates:
        print("\n✓ No duplicates to remove.\n")

if __name__ == "__main__":
    main()