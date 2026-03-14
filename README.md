# Receipts To CSV

A Python tool that uses a VLM to automatically extract transaction information from receipt images and export them to CSV format.

## What the Project Does

Receipts-To-CSV automates the extraction of receipt data by:
1. Reading receipt images from a `receipts` folder
2. Using some vision capable model (eg: GPT5, Gemini 3, Qwen 3.5, Kimi K2.5 etc.) to analyze each receipt and extract:
   - **Vendor**: Store/merchant name
   - **Amount Paid**: Total amount (numeric only)
   - **Transaction Date**: Date in MM/DD/YY format
   - **Category**: One of: Groceries, Office, Meal & Entertainment, Maintenance, Professional Service, Travel, Other
3. Saving results to JSON (`receipts_data.json`) and CSV (`receipts_data.csv`)
4. Moving processed images to a `receipts_processed` folder

The tool also filters out unwanted transactions (interest charges, payments, bank/credit card charges, gas stations) which may appear when taking screenshots of bank transaction history.

## Utility Scripts

| Script | Description |
|--------|-------------|
| `python json_to_csv_util.py` | Regenerate CSV from JSON |
| `python find_duplicates.py` | Find duplicate receipts |
| `python find_duplicates.py --remove` | Remove duplicates |

## How to Use It

### 1. Setup Dependencies

```bash
pip install openai
```

### 2. Model Configuration

The project uses environment variables for API configuration. Set these variables before running:

```bash
export R2CSV_API_KEY="your_api_key"
export R2CSV_BASE_URL="base_url of your provider"
export R2CSV_MODEL="model_name"
```

Or create a `.env` file with these variables.

### 3. Add Receipt/Invoice/Statements Images

Place your receipt images (`.jpg`, `.jpeg`, `.png`, `.gif`, `.bmp`) in the `receipts/` folder.

### 4. Run the Processor

```bash
python run.py
```

The script will:
- Process each image in the `receipts/` folder
- Display extracted information to the console
- Save progress to `receipts_data.json` every 5 entries
- Convert to CSV at the end
- Move processed images to `receipts_processed/`

### 4. Find Duplicates (Optional)

Check for duplicate receipts based on amount and date:

```bash
python find_duplicates.py
```

Remove duplicates and save cleaned data:

```bash
python find_duplicates.py --remove
mv receipts_data_cleaned.json receipts_data.json
python json_to_csv_util.py
```

## Notes

- The tool supports both single receipts and bank statement images (multiple transactions)
- Well-known stores are normalized to their everyday names (e.g., "Chipotle" instead of "Chipotle Mexican Grill")
- Filtered transactions: interest, payments, Apple, banks, Chevron, Exxon, Mobil
