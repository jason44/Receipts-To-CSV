import json
import csv
import os
from utils import normalize_amount

def json_to_csv(json_file="receipts_data.json", csv_file="receipts_data.csv"):
    if not os.path.exists(json_file):
        print(f"Error: {json_file} not found")
        return
    
    with open(json_file, "r") as f:
        all_results = json.load(f)
    
    with open(csv_file, "w", newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['Vendor', 'Amount', 'Date', 'Category'])
        
        for item in all_results:
            data = item.get('data', {})
            vendor = data.get('vendor') if data.get('vendor') else 'N/A'
            amount_val = normalize_amount(data.get('amount_paid'))
            amount = f"{amount_val:.2f}" if amount_val > 0 else 'N/A'
            date = data.get('transaction_date') if data.get('transaction_date') else 'N/A'
            category = data.get('category') if data.get('category') else 'N/A'
            writer.writerow([vendor, amount, date, category])
    
    print(f"Converted {len(all_results)} records from {json_file} to {csv_file}")

def get_csv_line_count(csv_file="receipts_data.csv"):
    if not os.path.exists(csv_file):
        return 0
    with open(csv_file, 'r', encoding='utf-8') as f:
        return sum(1 for line in f) - 1

def sync_csv_with_json(json_file="receipts_data.json", csv_file="receipts_data.csv"):
    if not os.path.exists(json_file):
        return
    
    with open(json_file, "r") as f:
        all_results = json.load(f)
    
    csv_count = get_csv_line_count(csv_file)
    json_count = len(all_results)
    
    if csv_count != json_count:
        print(f"CSV count ({csv_count}) differs from JSON count ({json_count}). Regenerating CSV...")
        json_to_csv(json_file, csv_file)

if __name__ == "__main__":
    json_to_csv()
