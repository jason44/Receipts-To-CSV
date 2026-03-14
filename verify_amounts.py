#!/usr/bin/env python3
import json
from pathlib import Path
from collections import defaultdict
from utils import client, encode_image_to_base64, normalize_amount, load_receipts, save_receipts, parse_json_from_response, PROCESSED_DIR, R2CSV_MODEL

THRESHOLD = 100.00  # Check anything with amounts_paid greater than THRESHOLD
INPUT_FILE = "receipts_data.json"
OUTPUT_FILE = "receipts_data_verified.json"

def verify_receipt(image_path):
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
                    "text": '''Extract transaction information and respond with ONLY valid JSON.

For single receipts, return:
{
  "vendor": "store name",
  "amount_paid": "numeric only (e.g., 45.00)",
  "transaction_date": "MM/DD/YY",
  "category": "one of: Supply, Office, Meal & Entertainment, Maintenance, Professional Service, Travel, Other"
}

For bank statements or transaction lists, return an array:
[
  {"vendor": "STORE1", "amount_paid": "10.00", "transaction_date": "03/14/26", "category": "..."},
  {"vendor": "STORE2", "amount_paid": "20.00", "transaction_date": "03/15/26", "category": "..."}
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
        timeout=30
    )
    
    return response.choices[0].message

def match_transaction(extracted_list, amount, date):
    """Find matching transaction by amount and date"""
    for trans in extracted_list:
        if isinstance(trans, dict):
            trans_amount = normalize_amount(trans.get('amount_paid'))
            trans_date = trans.get('transaction_date', '')
            # Match by amount (within 1 cent tolerance) and exact date
            if abs(trans_amount - normalize_amount(amount)) < 0.01 and trans_date == date:
                return trans
    return None

def compare_values(existing_data, verified_data):
    changes = {}
    
    existing_amount = normalize_amount(existing_data.get("amount_paid"))
    verified_amount = normalize_amount(verified_data.get("amount_paid"))
    
    if verified_amount > 0:
        if abs(existing_amount - verified_amount) > 0.01:
            changes["amount_paid"] = {
                "old": existing_data.get("amount_paid"),
                "new": verified_data.get("amount_paid")
            }
    
    existing_date = existing_data.get("transaction_date", "")
    verified_date = verified_data.get("transaction_date", "")
    
    if verified_date and verified_date != existing_date:
        changes["transaction_date"] = {
            "old": existing_date,
            "new": verified_date
        }
    
    return changes

def main():
    if not Path(INPUT_FILE).exists():
        print(f"\n✗ Error: {INPUT_FILE} not found\n")
        return
    
    all_receipts = load_receipts(INPUT_FILE)
    
    # Group receipts by filename to detect transaction lists
    receipt_groups = defaultdict(list)
    for idx, receipt in enumerate(all_receipts):
        filename = receipt["file"]
        receipt_groups[filename].append((idx, receipt))
    
    # Identify high-value groups (any entry > THRESHOLD and unverified)
    high_value_groups = []
    already_verified_count = 0
    
    for filename, entries in receipt_groups.items():
        # Check if any entry is high-value
        has_high_value = False
        all_verified = True
        
        for idx, entry in entries:
            amount = normalize_amount(entry.get("data", {}).get("amount_paid"))
            if amount > THRESHOLD:
                has_high_value = True
                if not entry.get("verified"):
                    all_verified = False
        
        if has_high_value:
            if all_verified:
                already_verified_count += len([e for _, e in entries if e.get("verified")])
            else:
                high_value_groups.append((filename, entries))
    
    print("\n" + "=" * 80)
    print(f"HIGH-VALUE RECEIPT VERIFICATION (Amount > ${THRESHOLD:.2f})")
    print("=" * 80)
    print(f"\nTotal receipts in file: {len(all_receipts)}")
    print(f"Unique image files: {len(receipt_groups)}")
    print(f"Files already verified: {already_verified_count}")
    print(f"Files to verify: {len(high_value_groups)}")
    print("=" * 80)
    
    if not high_value_groups:
        print("\n✓ All high-value receipts have been verified.\n")
        return
    
    verified_receipts = json.loads(json.dumps(all_receipts))
    stats = {
        "groups_processed": 0,
        "single_entries": 0,
        "transaction_lists": 0,
        "total_transactions": 0,
        "verified": 0,
        "passed": 0,
        "updated": 0,
        "skipped": 0,
        "errors": 0
    }
    
    changes_log = []
    batch_processed = 0
    BATCH_SIZE = 2
    
    for count, (filename, entries) in enumerate(high_value_groups, 1):
        print(f"\n[{count}/{len(high_value_groups)}] Processing: {filename}")
        
        # Determine if this is a single entry or transaction list
        is_transaction_list = len(entries) > 1
        
        if is_transaction_list:
            print(f"  Transaction list with {len(entries)} entries")
            stats["transaction_lists"] += 1
        else:
            stats["single_entries"] += 1
        
        stats["groups_processed"] += 1
        
        image_path = PROCESSED_DIR / filename
        
        if not image_path.exists():
            print(f"  ⚠ WARNING: Image file not found: {image_path}")
            print(f"  → Skipping verification")
            stats["skipped"] += 1
            continue
        
        try:
            result = verify_receipt(image_path)
            result_text = result.content
            
            parsed_data = parse_json_from_response(result_text)
            
            if parsed_data is None:
                print(f"  ✗ PARSE ERROR: Could not extract JSON from response")
                stats["errors"] += 1
                continue
            
            # Handle both single object and array
            if isinstance(parsed_data, dict):
                extracted_transactions = [parsed_data]
            elif isinstance(parsed_data, list):
                extracted_transactions = parsed_data
            else:
                print(f"  ✗ FAILED: Unexpected data type")
                stats["errors"] += 1
                continue
            
            print(f"  Extracted {len(extracted_transactions)} transaction(s) from image")
            
            # Process each entry in the group
            for idx, entry in entries:
                existing_data = entry.get("data", {})
                
                # Skip if already verified
                if entry.get("verified"):
                    continue
                
                # For transaction lists, verify ALL entries (compute already spent)
                # For single entries, only verify high-value ones
                amount = normalize_amount(existing_data.get("amount_paid"))
                if not is_transaction_list and amount <= THRESHOLD:
                    continue
                
                stats["total_transactions"] += 1
                vendor = existing_data.get("vendor", "N/A")
                amt = existing_data.get("amount_paid", "N/A")
                date = existing_data.get("transaction_date", "N/A")
                
                print(f"  Verifying: {vendor} - ${amt} on {date}")
                
                # Find matching transaction by (amount, date)
                match = match_transaction(extracted_transactions, amt, date)
                
                if match is None:
                    print(f"    ⚠ No match found in extracted transactions")
                    stats["errors"] += 1
                    continue
                
                stats["verified"] += 1
                
                # Compare and check for mismatches
                changes = compare_values(existing_data, match)
                
                if changes:
                    print(f"    ✗ MISMATCH DETECTED:")
                    for field, change in changes.items():
                        print(f"      {field}: '{change['old']}' → '{change['new']}'")
                    
                    for field in changes.keys():
                        if field in match and match[field] is not None:
                            verified_receipts[idx]["data"][field] = match[field]
                    
                    changes_log.append({
                        "file": filename,
                        "vendor": vendor,
                        "changes": changes
                    })
                    stats["updated"] += 1
                else:
                    print(f"    ✓ PASSED: Values verified correctly")
                    stats["passed"] += 1
                
                verified_receipts[idx]["verified"] = True
                batch_processed += 1
                
                if batch_processed >= BATCH_SIZE:
                    save_receipts(verified_receipts, OUTPUT_FILE)
                    print(f"\n  --- Progress saved ({count}/{len(high_value_groups)} files processed) ---")
                    batch_processed = 0
                
        except Exception as e:
            print(f"  ✗ ERROR: {str(e)}")
            stats["errors"] += 1
            continue
    
    if batch_processed > 0:
        save_receipts(verified_receipts, OUTPUT_FILE)
    
    print("\n" + "=" * 80)
    print("VERIFICATION SUMMARY")
    print("=" * 80)
    print(f"\nFiles processed: {stats['groups_processed']}")
    print(f"  Single entries: {stats['single_entries']}")
    print(f"  Transaction lists: {stats['transaction_lists']}")
    print(f"\nTotal transactions verified: {stats['total_transactions']}")
    print(f"  Already verified: {already_verified_count}")
    print(f"  Newly verified: {stats['verified']}")
    print(f"    ↳ Passed (no change): {stats['passed']}")
    print(f"    ↳ Updated (mismatch): {stats['updated']}")
    print(f"  Skipped (image missing): {stats['skipped']}")
    print(f"  Errors: {stats['errors']}")
    
    if changes_log:
        print("\n" + "=" * 80)
        print("CHANGES MADE")
        print("=" * 80)
        for entry in changes_log:
            print(f"\n{entry['file']} ({entry['vendor']})")
            for field, change in entry['changes'].items():
                print(f"  {field}: '{change['old']}' → '{change['new']}'")
    
    print("\n" + "=" * 80)
    print(f"✓ Output saved to: {OUTPUT_FILE}")
    print("=" * 80)
    print()

if __name__ == "__main__":
    main()