import os
import json
import base64
from pathlib import Path
from openai import OpenAI

R2CSV_API_KEY = os.getenv("R2CSV_API_KEY")
R2CSV_BASE_URL = os.getenv("R2CSV_BASE_URL")
R2CSV_MODEL = os.getenv('R2CSV_MODEL')
client = OpenAI(api_key=R2CSV_API_KEY, base_url=R2CSV_BASE_URL)

PROCESSED_DIR = Path("receipts_processed")
RECEIPTS_DIR = Path("receipts")
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp'}

def encode_image_to_base64(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

def normalize_amount(amount):
    if amount is None:
        return 0.0
    cleaned = str(amount).replace("$", "").replace("-", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return 0.0

def load_receipts(json_file="receipts_data.json"):
    with open(json_file, "r") as f:
        return json.load(f)

def save_receipts(data, json_file="receipts_data.json"):
    with open(json_file, "w") as f:
        json.dump(data, f, indent=2)

def parse_json_from_response(response_text):
    """
    Robust JSON extractor that handles both objects {} and arrays [].
    Tracks nesting levels to find complete JSON structures.
    
    Returns:
        dict, list, or None: Parsed JSON object/array, or None if not found
    """
    json_str = extract_json_string(response_text)
    if json_str is None:
        return None
    
    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        return None

def extract_json_string(text):
    """
    Extract the first complete JSON structure from text.
    Handles nested objects {}, arrays [], and strings.
    
    Returns:
        str or None: JSON string if found, None otherwise
    """
    if not text:
        return None
    
    # Find the start of JSON
    start_idx = None
    for i, char in enumerate(text):
        if char in ('{', '['):
            start_idx = i
            break
    
    if start_idx is None:
        return None
    
    # Track nesting to find the end
    nesting_level = 0
    in_string = False
    escape_next = False
    opening_char = text[start_idx]
    closing_char = '}' if opening_char == '{' else ']'
    
    for i in range(start_idx, len(text)):
        char = text[i]
        
        if escape_next:
            escape_next = False
            continue
        
        if char == '\\' and in_string:
            escape_next = True
            continue
        
        if char == '"':
            in_string = not in_string
            continue
        
        if in_string:
            continue
        
        if char == opening_char:
            nesting_level += 1
        elif char == closing_char:
            nesting_level -= 1
            if nesting_level == 0:
                return text[start_idx:i + 1]
    
    return None