import os
import pytesseract
from pdf2image import convert_from_path
from openpyxl import load_workbook
from datetime import datetime
import re

# ===== CONFIGURATION =====
# Set the path to Tesseract (pointing to the installed executable, not the installer)
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Set the path to poppler (from the Release folder you downloaded)
POPPLER_PATH = r'C:\Users\PromittoIntern\OneDrive - Promitto Limited\Desktop\NICK IT WORKSPACE\prereqs\Release-25.07.0-0\poppler-25.07.0\Library\bin'

# Folder paths
BASE_DIR = r"C:\Users\PromittoIntern\OneDrive - Promitto Limited\Desktop\NICK IT WORKSPACE"
INPUT_FOLDER = os.path.join(BASE_DIR, "input")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "output")
TEMPLATE_PATH = os.path.join(BASE_DIR, "template", "receipt_template.xlsx")

# Cell locations in the receipt template
CELL_MAPPING = {
    'customer_name': 'B8',
    'address': 'B10',
    'kra_pin': 'B11',
    'phone': 'B12',
    'email': 'B13',
    'receipt_number': 'E8',
    'customer_id': 'E11',
    'receipt_date': 'F8',
    'share_quantity': 'D16',
    'unit_price': 'E16'
}

# ===== HELPER FUNCTIONS =====

def extract_text_from_pdf(pdf_path):
    """Convert PDF to images and extract text using OCR"""
    print(f"\n[INFO] Processing: {os.path.basename(pdf_path)}")
    try:
        # Convert PDF to images (one image per page)
        images = convert_from_path(pdf_path, dpi=300)
        
        all_text = ""
        for i, image in enumerate(images):
            print(f"  [INFO] Extracting text from page {i+1}...")
            # Perform OCR on the image
            text = pytesseract.image_to_string(image)
            all_text += text + "\n"
        
        print(f"  [DEBUG] Raw OCR Text:\n{'-'*60}\n{all_text}\n{'-'*60}")
        return all_text
    except Exception as e:
        print(f"  [ERROR] Failed to extract text: {e}")
        return None


def parse_share_application(text):
    """Extract relevant fields from the OCR text"""
    print("  [INFO] Parsing extracted text...")
    
    data = {
        'customer_name': '',
        'address': '',
        'kra_pin': '',
        'phone': '',
        'email': '',
        'customer_id': '',
        'share_quantity': '',
        'unit_price': '20000',
        'share_amount': ''
    }
    
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    
    # Extract fields - values are typically on the NEXT line after the label
    for i, line in enumerate(lines):
        line_upper = line.upper()
        
        # First Name + Middle Name (usually together on next line)
        if 'FIRST NAME' in line_upper and 'MIDDLE NAME' in line_upper:
            if i + 1 < len(lines):
                # Next line should have the names
                names = lines[i + 1].strip()
                # Check if this line actually contains name data (not another label)
                if not any(keyword in names.upper() for keyword in ['LAST NAME', 'EMAIL', 'PHONE', 'ADDRESS']):
                    data['customer_name'] = names
        
        # Last Name (add to customer name)
        if 'LAST NAME' in line_upper and 'EMAIL' in line_upper:
            if i + 1 < len(lines):
                last_and_email = lines[i + 1].strip()
                # Split by whitespace - last name usually comes first
                parts = last_and_email.split()
                if parts:
                    # Add last name to customer name
                    if data['customer_name']:
                        data['customer_name'] += ' ' + parts[0]
                    # Extract email from the same line
                    email_match = re.search(r'[\w\.\-]+@[\w\.\-]+\.\w+', last_and_email)
                    if email_match:
                        data['email'] = email_match.group(0)
        
        # Phone Number and ID Number (both on next line) - FIXED
        if 'PHONE NUMBER' in line_upper and 'ID NUMBER' in line_upper:
            if i + 1 < len(lines):
                phone_and_id = lines[i + 1].strip()
                print(f"  [DEBUG] Phone & ID line: '{phone_and_id}'")
                
                # Strategy: Extract phone first with LIMITED length, then extract ID from remainder
                
                # PHONE: Match +254 followed by 9-10 digits (Kenyan phone format)
                # Pattern: +254 followed by exactly 9 digits, or just 10 digits starting with 0
                phone_match = re.search(r'(\+254\s*\d{9}|\+254\d{9}|0\d{9})', phone_and_id)
                if phone_match:
                    data['phone'] = phone_match.group(0).replace(' ', '')
                    print(f"  [DEBUG] Extracted phone: '{data['phone']}'")
                    
                    # Get remaining text after the phone number
                    remaining_text = phone_and_id[phone_match.end():].strip()
                    print(f"  [DEBUG] Remaining text after phone: '{remaining_text}'")
                else:
                    remaining_text = phone_and_id
                    print(f"  [DEBUG] No phone found, using full line for ID search")
                
                # ID NUMBER: Now look in the remaining text
                # Try different patterns in order of preference
                
                # 1. KRA PIN format (A + 8-11 digits + optional letter) - sometimes used as ID
                kra_format_match = re.search(r'A\d{8,11}[A-Z]?', remaining_text)
                if kra_format_match:
                    data['customer_id'] = kra_format_match.group(0)
                    print(f"  [DEBUG] Extracted ID (KRA format): '{data['customer_id']}'")
                else:
                    # 2. Pure digit ID (7-9 digits) - standard Kenyan ID
                    pure_id_match = re.search(r'\b(\d{7,9})\b', remaining_text)
                    if pure_id_match:
                        data['customer_id'] = pure_id_match.group(1)
                        print(f"  [DEBUG] Extracted ID (digits): '{data['customer_id']}'")
                    else:
                        # 3. Alphanumeric passport format (6-12 characters)
                        alphanum_match = re.search(r'\b([A-Z0-9]{6,12})\b', remaining_text)
                        if alphanum_match:
                            data['customer_id'] = alphanum_match.group(1)
                            print(f"  [DEBUG] Extracted ID (alphanum): '{data['customer_id']}'")
        
        # Postal Address and Postal Code
        if 'POSTAL ADDRESS' in line_upper and 'POSTAL CODE' in line_upper:
            if i + 1 < len(lines):
                address_line = lines[i + 1].strip()
                # Make sure this is actual address data, not a label
                if not any(keyword in address_line.upper() for keyword in ['KRA PIN', 'NOMINEE', 'NEXT OF KIN']):
                    # Clean up the address - remove duplicate postal codes if present
                    parts = address_line.split()
                    if len(parts) >= 2:
                        # Check if last two elements are the same (repeated postal code)
                        if parts[-1] == parts[-2] and parts[-1].isdigit():
                            data['address'] = ' '.join(parts[:-1])
                        else:
                            data['address'] = address_line
                    else:
                        data['address'] = address_line
        
        # KRA PIN Number - FIXED to handle variable lengths
        if 'KRA PIN NUMBER' in line_upper and i + 1 < len(lines):
            # Check if this line is JUST the label
            if line_upper.strip() == 'KRA PIN NUMBER:' or line_upper.strip().startswith('KRA PIN NUMBER'):
                kra_line = lines[i + 1].strip()
                print(f"  [DEBUG] KRA PIN line: '{kra_line}'")
                # Make sure the next line isn't another label
                if not any(keyword in kra_line.upper() for keyword in ['NOMINEE', 'NEXT OF KIN', 'HEAD OFFICE', 'CONTACTS']):
                    # KRA PIN format: A + 8-11 digits + optional letter (flexible to handle OCR variations)
                    kra_match = re.search(r'A\d{8,11}[A-Z]?', kra_line)
                    if kra_match:
                        data['kra_pin'] = kra_match.group(0)
                        print(f"  [DEBUG] Extracted KRA PIN: '{data['kra_pin']}'")
        
        # Share Quantity and Amount
        if 'HEREBY APPLY FOR' in line_upper or ('SHARES' in line_upper and 'VALUED' in line_upper):
            # Look for pattern like "15 Shares, Valued at Ksh 20,000 per share, Amounting to Ksh 300,000"
            quantity_match = re.search(r'(\d+)\s+[Ss]hares', line)
            if quantity_match:
                data['share_quantity'] = quantity_match.group(1)
            
            # Extract total amount
            amount_match = re.search(r'[Kk]sh\s*([\d,]+)', line)
            if amount_match:
                # Get the last occurrence (which should be the total)
                amounts = re.findall(r'[Kk]sh\s*([\d,]+)', line)
                if amounts:
                    data['share_amount'] = amounts[-1].replace(',', '')
    
    return data


def generate_receipt_number():
    """Generate receipt number in format: PHG-YYYY-MM-XXX"""
    now = datetime.now()
    # For prototype, simple counter. In production, check existing receipts
    counter = 6  # Incremented for this test
    return f"PHG-{now.year}-{now.month:02d}-{counter:03d}"


def fill_template(data):
    """Fill the Excel template with extracted data and save"""
    print("  [INFO] Filling Excel template...")
    
    try:
        # Load the template
        wb = load_workbook(TEMPLATE_PATH)
        ws = wb.active
        
        # Fill in the data
        ws[CELL_MAPPING['customer_name']] = data['customer_name']
        ws[CELL_MAPPING['address']] = data['address']
        ws[CELL_MAPPING['kra_pin']] = data['kra_pin']
        ws[CELL_MAPPING['phone']] = data['phone']
        ws[CELL_MAPPING['email']] = data['email']
        ws[CELL_MAPPING['customer_id']] = data['customer_id']
        ws[CELL_MAPPING['share_quantity']] = data['share_quantity']
        ws[CELL_MAPPING['unit_price']] = data['unit_price']
        
        # Generate receipt number and date
        receipt_number = generate_receipt_number()
        receipt_date = datetime.now().strftime('%d/%m/%Y')
        
        ws[CELL_MAPPING['receipt_number']] = receipt_number
        ws[CELL_MAPPING['receipt_date']] = receipt_date
        
        # Save the filled template
        output_excel = os.path.join(OUTPUT_FOLDER, f"Receipt_{receipt_number}_{data['customer_name'].replace(' ', '_')}.xlsx")
        wb.save(output_excel)
        print(f"  [SUCCESS] Receipt saved: {output_excel}")
        
        return output_excel, receipt_number
        
    except Exception as e:
        print(f"  [ERROR] Failed to fill template: {e}")
        return None, None


def main():
    """Main execution function"""
    print("="*60)
    print("RECEIPT AUTOMATION - PROTOTYPE v1.0 (Test 6)")
    print("="*60)
    
    # Check if template exists
    if not os.path.exists(TEMPLATE_PATH):
        print(f"[ERROR] Template not found at: {TEMPLATE_PATH}")
        return
    
    # Get all PDFs from input folder
    pdf_files = [f for f in os.listdir(INPUT_FOLDER) if f.endswith('.pdf')]
    
    if not pdf_files:
        print(f"[ERROR] No PDF files found in: {INPUT_FOLDER}")
        return
    
    print(f"\n[INFO] Found {len(pdf_files)} PDF(s) to process\n")
    
    # Process each PDF
    for pdf_file in pdf_files:
        pdf_path = os.path.join(INPUT_FOLDER, pdf_file)
        
        # Step 1: Extract text from PDF
        text = extract_text_from_pdf(pdf_path)
        if not text:
            continue
        
        # Step 2: Parse the extracted text
        data = parse_share_application(text)
        
        # Display extracted data for review
        print("\n  [EXTRACTED DATA]")
        print("  " + "-"*50)
        for key, value in data.items():
            print(f"  {key}: {value}")
        print("  " + "-"*50)
        
        # Step 3: Fill template
        output_excel, receipt_number = fill_template(data)
        
        if output_excel:
            print(f"\n[SUCCESS] Receipt generated: {receipt_number}")
            print(f"[INFO] File: {os.path.basename(output_excel)}")
    
    print("\n" + "="*60)
    print("PROCESSING COMPLETE")
    print("="*60)
    print(f"\nCheck your output folder: {OUTPUT_FOLDER}")


if __name__ == "__main__":
    main()