import os
import json
import csv
import shutil
import re
from pathlib import Path
from utils import client, encode_image_to_base64, normalize_amount, parse_json_from_response, RECEIPTS_DIR, PROCESSED_DIR, IMAGE_EXTENSIONS, R2CSV_MODEL
from json_to_csv_util import json_to_csv

def load_filters(filter_file="filter.txt"):
    filters = []
    filter_path = Path(filter_file)
    if filter_path.exists():
        with open(filter_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    filters.append(line)
    return filters

def should_filter_vendor(vendor, filters):
    vendor_lower = vendor.strip().lower()
    for pattern in filters:
        try:
            regex = re.compile(r'\b' + re.escape(pattern.lower()) + r'\b')
            if regex.search(vendor_lower):
                return True
        except re.error:
            continue
    return False

FILTER_PATTERNS = load_filters()

image_files = [f for f in RECEIPTS_DIR.iterdir() if f.suffix.lower() in IMAGE_EXTENSIONS]

PROCESSED_DIR.mkdir(exist_ok=True)

def process_receipt(image_path):
    base64_image = encode_image_to_base64(image_path)
    
    response = client.chat.completions.create(
        model=R2CSV_MODEL,
        messages=[{
            "content": [{
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{base64_image}"
                    }
                },
                {
                    "type": "text",
                    "text": '''Extract transaction information and respond with ONLY valid JSON (no markdown, no code blocks, no explanation).

For single receipts, return:
{
  "vendor": "store name",
  "amount_paid": "numeric only (e.g., 45.00)",
  "transaction_date": "MM/DD/YY",
  "category": "one of: Groceries, Office, Meal & Entertainment, Maintenance, Professional Service, Travel, Other"
}

For bank statements or a lists of transaction, return an array:
[
  {"vendor": "store1", "amount_paid": "10.00", "transaction_date": "03/14/26", "category": "..."},
  {"vendor": "store2", "amount_paid": "20.00", "transaction_date": "03/15/26", "category": "..."}
]

Rules:
- vendor: USE the common/everyday name for well-known stores, chains, and brands. For example, instead of 'Chipotle Mexican Grill', just 'Chipotle', or instead of 'In-N-Out Santa Monica', just 'In-N-Out'
- amount_paid: numeric only, no currency symbols or commas
- transaction_date: convert to MM/DD/YY format
- category: choose based on vendor type from: Groceries, Office, Meal & Entertainment, Maintenance, Professional Service, Travel, Other
- Use null for any missing/unreadable fields
- If the receipt represents a single transaction, search for the TOTAL amount paid.
- Receipt may be in English or Spanish'''
                }
            ],
            "role": "user"
        }],
        extra_body={
            "thinking": {
                "type": "disabled"
            },
        },
        timeout=25
    )
    
    return response.choices[0].message

def save_to_json(all_results, json_file="receipts_data.json"):
    with open(json_file, "w") as f:
        json.dump(all_results, f, indent=2)

print("=" * 80)
print("RECEIPT INFORMATION EXTRACTION")
print("=" * 80)

all_results = []
json_file = "receipts_data.json"
pending_batch = []

if os.path.exists(json_file):
    with open(json_file, "r") as f:
        all_results = json.load(f)

for idx, image_file in enumerate(sorted(image_files), 1):
    print(f"\n[{idx}/{len(image_files)}] Processing: {image_file.name}")
    print("-" * 80)
    
    try:
        result = process_receipt(image_file)
        result_text = result.content
        
        try:
            parsed_data = parse_json_from_response(result_text)
            
            if parsed_data is None:
                print(f"Could not parse JSON from response for {image_file.name}")
                print(f"Raw response: {result_text}")
                continue
            
            # Handle both single object and array
            if isinstance(parsed_data, dict):
                transactions = [parsed_data]
            elif isinstance(parsed_data, list):
                transactions = parsed_data
            else:
                print(f"Unexpected data type for {image_file.name}")
                continue
            
            print(f"File: {image_file.name}")
            
            # Process all transactions from this image
            for i, data in enumerate(transactions, 1):
                if data.get('amount_paid'):
                    data['amount_paid'] = str(normalize_amount(data['amount_paid']))

                # Filter out any unwanted payments
                vendor = data.get('vendor', 'N/A').strip()
                if FILTER_PATTERNS and should_filter_vendor(vendor, FILTER_PATTERNS):
                    print(f" [DISCARD] {data.get('vendor', 'N/A')} - ${data.get('amount_paid', 'N/A')} on {data.get('transaction_date', 'N/A')} ({data.get('category', 'N/A')})")
                    continue

                # Display format based on whether single or multiple transactions
                if len(transactions) == 1:
                    # Single transaction - show full details
                    print(f"Vendor: {data.get('vendor', 'N/A')}")
                    print(f"Amount Paid: {data.get('amount_paid', 'N/A')}")
                    print(f"Transaction Date: {data.get('transaction_date', 'N/A')}")
                    print(f"Category: {data.get('category', 'N/A')}")
                else:
                    # Multiple transactions - show numbered list
                    if i == 1: 
                        print(f"Found {len(transactions)} transactions:")
                    print(f" [{i}] {data.get('vendor', 'N/A')} - ${data.get('amount_paid', 'N/A')} on {data.get('transaction_date', 'N/A')} ({data.get('category', 'N/A')})")
                
                all_results.append({"file": image_file.name, "data": data})
                pending_batch.append({"file": image_file.name, "data": data, "path": image_file})
            
            if len(pending_batch) >= 5:
                save_to_json(all_results)
                print(f"\n--- Progress saved (processed {len(all_results)} total entries) ---")
                
                # Move files - only once per unique image file
                moved_files = set()
                for item in pending_batch:
                    if item['file'] not in moved_files:
                        processed_path = PROCESSED_DIR / item["file"]
                        if item["path"].exists():
                            shutil.move(str(item["path"]), str(processed_path))
                            print(f"Moved {item['file']} to receipts_processed/")
                            moved_files.add(item['file'])
                pending_batch = []
        except json.JSONDecodeError:
            print(f"JSON decode error for {image_file.name}")
            print(f"Raw response: {result_text}")
    except Exception as e:
        print(f"Error processing {image_file.name}: {str(e)}")

if pending_batch:
    save_to_json(all_results)
    print(f"\n--- Final batch saved (processed {len(all_results)} total images) ---")
    
    # Move files - only once per unique image file
    moved_files = set()
    for item in pending_batch:
        if item['file'] not in moved_files:
            processed_path = PROCESSED_DIR / item["file"]
            if item["path"].exists():
                shutil.move(str(item["path"]), str(processed_path))
                print(f"Moved {item['file']} to receipts_processed/")
                moved_files.add(item['file'])

print("\n" + "=" * 80)
print("FINAL SUMMARY")
print("=" * 80)
print(f"Total entries processed: {len(all_results)}")
unique_images = len(set(entry["file"] for entry in all_results))
print(f"Unique images processed: {unique_images}")
print(f"\nFinal results saved to {json_file}")

# Convert JSON to CSV at the end
json_to_csv(json_file)
