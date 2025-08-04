
import requests
import base64
import json

def load_config():
    """Load the config JSON"""
    with open('config.json', 'r') as f:
        return json.load(f)

def encode_image(image_path):
    """Convert image to base64"""
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

def test_ollama_vision(image_path):
    """Test Ollama vision model with config-based prompt"""
    
    # Load config
    config = load_config()
    
    # Create prompt using config JSON structure
    prompt = f"""<context> You are an expert in analyzing the invoices and extracting data from it.Return the data in the specified json format</context>
      <considerations>
                {json.dumps(config, indent=2)}
                CRITICAL INSTRUCTIONS:
                    - Read each word EXACTLY as written - do not substitute similar words
                    - Pay special attention to product codes
                    - Do not add words that aren't there
                    - Double-check each character in item descriptions
                    - If text is unclear, use the closest visible text, don't guess
                    - Return only valid JSON with exact text from the image
        </considerations>
        -Read in a step by step manner.Think logically before making any response  
        """
    
    # Encode the image
    base64_image = encode_image(image_path)
    
    # Ollama API payload
    payload = {
        "model": "qwen2.5vl:7b",
        "prompt": prompt,
        "images": [base64_image],
        "stream":False,
        "options": {
            "num_predict": 4000,   
            "num_ctx": 8192,
            "temperature": 0.1        
        }
    }
    
    # Send to Ollama
    response = requests.post(
        "http://localhost:11434/api/generate",  # Ollama default port
        headers={"Content-Type": "application/json"},
        json=payload
    )
    
    if response.status_code == 200:
        result = response.json()
        return result['response']
    else:
        return f"Error: {response.status_code} - {response.text}"

# Test it
if __name__ == "__main__":
    # Your image path
    image_path = "katanaml_extracted/images/test_0014.png"
    
    config = load_config()
    
    print(f"\n🖼️  Testing Ollama model with: {image_path}")
    response = test_ollama_vision(image_path)
    print("\nModel Response:")
    print(response)