import requests
import base64
import json
import easyocr
import cv2
import re
import os

def load_config():
    """Load the config JSON"""
    with open('config.json', 'r') as f:
        return json.load(f)
def save_json_output(json_data, filename, output_dir="output"):
    """Save the extracted JSON data to a file"""
    # Create output directory if it doesn't exist
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # Create full file path
    output_path = os.path.join(output_dir, filename)
    
    # Save JSON to file
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ JSON saved to: {output_path}")
    return output_path


def clean_json_string(text):
    """Clean and extract JSON from text that may contain markdown code blocks or other formatting"""
    if text is None:
        return {}
    
    # Remove markdown code block markers
    text = re.sub(r'^```json\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\s*```$', '', text, flags=re.MULTILINE)
    text = text.strip()
    
    # Pattern to find JSON objects
    json_pattern = r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}'
    
    json_candidates = re.findall(json_pattern, text, re.DOTALL)
    json_candidates = [candidate.replace('\n', '').strip() for candidate in json_candidates]
    
    # Try to parse each candidate and return the first valid JSON
    for i, candidate in enumerate(json_candidates):
        try:
            # Attempt to parse the candidate
            json_object = json.loads(candidate)
            # If successful, return the parsed JSON object
            return json_object
        except json.JSONDecodeError:
            continue
    
    # If no valid JSON is found, return empty dict
    return {}

def preprocess_image_for_ocr(image_path):
    """Preprocess image to improve OCR accuracy"""
    # Read image
    img = cv2.imread(image_path)
    
    # Convert to grayscale
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Apply denoising
    denoised = cv2.fastNlMeansDenoising(gray)
    return denoised

def extract_text_with_easyocr(image_path):
    """Extract text using EasyOCR with bounding boxes"""
    # Preprocess image
    processed_img = preprocess_image_for_ocr(image_path)
    
    # Initialize EasyOCR reader
    reader = easyocr.Reader(['en'])
    
    # Extract text with bounding boxes
    results = reader.readtext(processed_img, detail=1)
    
    # Organize text by approximate line/region
    ocr_data = []
    for (bbox, text, confidence) in results:
        if confidence > 0.5:  # Filter low confidence detections
            # Get center y-coordinate for line grouping
            center_y = (bbox[0][1] + bbox[2][1]) / 2
            ocr_data.append({
                'text': text.strip(),
                'bbox': bbox,
                'confidence': confidence,
                'center_y': center_y
            })
    
    return ocr_data

def organize_ocr_by_table_structure(ocr_data):
    """Organize OCR results into table-like structure"""
    # Sort by Y coordinate first (rows), then X coordinate (columns)
    sorted_data = sorted(ocr_data, key=lambda x: (x.get('center_y', x.get('top', 0)), x.get('left', x['bbox'][0][0] if 'bbox' in x else 0)))
    
    # Group into approximate rows (items with similar Y coordinates)
    rows = []
    current_row = []
    tolerance = 20  # Pixel tolerance for same row
    
    for item in sorted_data:
        y_pos = item.get('center_y', item.get('top', 0))
        
        if not current_row:
            current_row = [item]
        else:
            last_y = current_row[-1].get('center_y', current_row[-1].get('top', 0))
            if abs(y_pos - last_y) <= tolerance:
                current_row.append(item)
            else:
                if current_row:
                    rows.append(current_row)
                current_row = [item]
    
    if current_row:
        rows.append(current_row)
    
    return rows

def create_structured_ocr_text(ocr_data):
    """Convert OCR data into structured text for better context"""
    rows = organize_ocr_by_table_structure(ocr_data)
    
    structured_text = "OCR EXTRACTED TEXT:\n"
    structured_text += "=" * 50 + "\n\n"
    
    for i, row in enumerate(rows):
        row_text = " | ".join([item['text'] for item in row])
        structured_text += f"Row {i+1}: {row_text}\n"
    
    structured_text += "\n" + "=" * 50 + "\n"
    structured_text += "RAW OCR TEXT (for reference):\n"
    all_text = " ".join([item['text'] for item in ocr_data])
    structured_text += all_text
    
    return structured_text

def encode_image(image_path):
    """Convert image to base64"""
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

def extract_invoice_data(image_path):
    """Extract invoice data using vision model with OCR preprocessing"""
    
    # Load config
    config = load_config()
    
    # Extract OCR text
    print("🔍 Extracting text with OCR...")
    ocr_data = extract_text_with_easyocr(image_path)
    
    # Create structured OCR context
    ocr_context = create_structured_ocr_text(ocr_data)
    
    # Enhanced prompt with OCR context
    prompt = f"""<context>
        You are an expert in analyzing invoices and extracting data from them. 
        You have been provided with both the invoice image AND the OCR-extracted text below.
        Use the OCR text as a reference to ensure accuracy, but also verify against the image.
        Return the data in the specified JSON format.

        {ocr_context}
        </context>

        <considerations>
        {json.dumps(config, indent=2)}

        CRITICAL INSTRUCTIONS:
           - For PRICES: Extract primarily from the IMAGE itself, use OCR only for verification
           - For quantities: Extract ONLY the number, do NOT include units like "each", "pcs", etc.
           - Use the OCR text above as your PRIMARY reference for exact text transcription
           - Cross-reference with the image to ensure completeness and accuracy
           - Read each word EXACTLY as written in the OCR text - do not substitute similar words
           - Pay special attention to product codes and item descriptions from the OCR output
           - If there's a discrepancy between OCR and image, prioritize the most clear/readable source
           - Do not add words that aren't in either the OCR text or visible in the image
           - Double-check each character in item descriptions against the OCR reference
           - Return only valid JSON with exact text from the sources
        </considerations>

        Please extract the invoice data step by step:
           1. First, identify the invoice header information using the OCR text
           2. Then, locate the line items table structure from the OCR data
           3. Extract each item's details carefully, using the OCR text as reference
           4. Format the response as valid JSON
"""
    
    # Encode the image
    base64_image = encode_image(image_path)
    
    # Ollama API payload
    payload = {
        "model": "qwen2.5vl:7b",
        "prompt": prompt,
        "images": [base64_image],
        "stream": False,
        "options": {
            "num_predict": 4000,   
            "num_ctx": 12288,  # Increased context for OCR data
            "temperature": 0.05  # Lower temperature for more accuracy       
        }
    }
    
    # Send to Ollama
    response = requests.post(
        "http://localhost:11434/api/generate",
        headers={"Content-Type": "application/json"},
        json=payload
    )
    
    if response.status_code == 200:
        result = response.json()
        cleaned_json = clean_json_string(result['response'])
        return {
            'cleaned_json': cleaned_json,
            'raw_response': result['response'],
            'ocr_context': ocr_context  # Include OCR data for debugging if needed
        }
    else:
        return f"Error: {response.status_code} - {response.text}"

# Test the function
if __name__ == "__main__":
    # Test with single image
    image_path = "test_images/validation_0030.png"
    
    result = extract_invoice_data(image_path)
    
    if isinstance(result, dict) and result['cleaned_json']:
        print("\n🤖 Model Response:")
        print(json.dumps(result['cleaned_json'], indent=2))
        
        # Save the JSON output
        output_filename = "test_0030_output.json"
        saved_path = save_json_output(result['cleaned_json'], output_filename)
        
    else:
        print("❌ Error or no JSON extracted:")
        print(result)