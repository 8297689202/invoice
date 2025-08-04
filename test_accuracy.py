import json
import os
from fuzzywuzzy import fuzz

def load_json_file(filepath):
    """Load JSON data from file"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading {filepath}: {e}")
        return None

def normalize_number_string(value):
    """Normalize number strings by removing spaces and standardizing decimal format"""
    if value is None:
        return ""
    
    # Remove spaces first
    normalized = str(value).replace(' ', '').strip()
    
    # If it's a whole number, add ,00 to match ground truth format
    if normalized.isdigit():
        normalized = normalized + ",00"
    
    # Convert dots to commas for decimal separator
    elif '.' in normalized and normalized.replace('.', '').replace(',', '').isdigit():
        normalized = normalized.replace('.', ',')
    
    return normalized

def normalize_text_string(text):
    """Normalize text by handling escaped quotes and basic cleanup"""
    if text is None:
        return ""
    # Handle escaped quotes: \" -> " and \\\" -> "
    text = text.replace('\\"', '"').replace('\\\\"', '"')
    return text.strip()

def compare_numbers(pred_value, gt_value):
    """Compare numerical values (qty, price) with our defined logic"""
    pred_str = str(pred_value) if pred_value is not None else ""
    gt_str = str(gt_value) if gt_value is not None else ""
    
    # Step 1: Direct string match
    if pred_str == gt_str:
        return True, 1.0, "direct_match"
    
    # Step 2: Remove spaces and compare
    pred_normalized = normalize_number_string(pred_str)
    gt_normalized = normalize_number_string(gt_str)
    
    if pred_normalized == gt_normalized:
        return True, 1.0, "space_normalized_match"
    
    # Step 3: No match
    return False, 0.0, "no_match"

def compare_text(pred_text, gt_text, threshold=0.95):
    """Compare text fields using fuzzy matching with 95% threshold"""
    pred_normalized = normalize_text_string(pred_text)
    gt_normalized = normalize_text_string(gt_text)
    
    if not pred_normalized and not gt_normalized:
        return True, 1.0, "both_empty"
    
    if not pred_normalized or not gt_normalized:
        return False, 0.0, "one_empty"
    
    # Calculate fuzzy similarity
    similarity = fuzz.ratio(pred_normalized, gt_normalized) / 100.0
    
    is_match = similarity >= threshold
    match_type = "fuzzy_match" if is_match else "fuzzy_no_match"
    
    return is_match, similarity, match_type

def parse_ground_truth(ground_truth_str):
    """Parse the ground truth JSON string - handles both multi-item and single-item formats"""
    try:
        gt_data = json.loads(ground_truth_str)
        gt_parse = gt_data.get('gt_parse', {})
        
        # Check if it's the multi-item format (has 'header' and 'items')
        if 'header' in gt_parse and 'items' in gt_parse:
            return gt_parse
        
        # It's the single-item format - convert to multi-item format
        else:
            converted = {
                'header': {
                    'invoice_no': gt_parse.get('invoice_no', ''),
                    'invoice_date': gt_parse.get('invoice_date', '')
                },
                'items': [{
                    'item_desc': gt_parse.get('item_desc', ''),
                    'item_qty': gt_parse.get('item_qty', ''),
                    'item_net_price': gt_parse.get('item_net_price', '')
                }]
            }
            return converted
            
    except Exception as e:
        print(f"Error parsing ground truth: {e}")
        return {}

def test_single_invoice(predicted_json_path, ground_truth_json_path):
    """Test accuracy for a single invoice"""
    
    # Load predicted output
    predicted = load_json_file(predicted_json_path)
    if not predicted:
        return None
    
    # Load ground truth
    gt_file = load_json_file(ground_truth_json_path)
    if not gt_file:
        return None
    
    # Parse ground truth
    gt_data = parse_ground_truth(gt_file['ground_truth'])
    gt_header = gt_data.get('header', {})
    gt_items = gt_data.get('items', [])
    
    results = {
        'header_fields': {},
        'line_items': [],
        'summary': {}
    }
    
    # Compare header fields
    header_mappings = {
        'invoice_number': 'invoice_no',
        'invoice_date': 'invoice_date'
    }
    
    header_matches = 0
    header_total = len(header_mappings)
    
    print("📋 HEADER FIELDS:")
    for pred_field, gt_field in header_mappings.items():
        pred_value = predicted.get(pred_field, "")
        gt_value = gt_header.get(gt_field, "")
        
        # For header fields, use exact string comparison
        is_match, similarity, match_type = compare_text(pred_value, gt_value, threshold=1.0)
        
        results['header_fields'][pred_field] = {
            'predicted': pred_value,
            'ground_truth': gt_value,
            'is_match': is_match,
            'similarity': similarity,
            'match_type': match_type
        }
        
        status = "✅" if is_match else "❌"
        print(f"   {pred_field}: {status} ({similarity:.2%}) - {match_type}")
        if not is_match:
            print(f"      Predicted: '{pred_value}'")
            print(f"      Expected:  '{gt_value}'")
        
        if is_match:
            header_matches += 1
    
    # Compare line items
    pred_items = predicted.get('line_items', [])
    
    item_field_mappings = {
        'name': 'item_desc',
        'qty': 'item_qty',
        'price': 'item_net_price'
    }
    
    total_item_fields = 0
    total_item_matches = 0
    total_similarity_sum = 0
    
    print("\n📦 LINE ITEMS:")
    
    for i, pred_item in enumerate(pred_items):
        if i >= len(gt_items):
            break  # No more ground truth items to compare
        
        gt_item = gt_items[i]
        item_result = {
            'item_index': i,
            'fields': {},
            'item_perfect_match': True
        }
        
        print(f"\n   Item {i+1}:")
        
        for pred_field, gt_field in item_field_mappings.items():
            pred_value = pred_item.get(pred_field, "")
            gt_value = gt_item.get(gt_field, "")
            
            # Compare based on field type
            if pred_field in ['qty', 'price']:
                is_match, similarity, match_type = compare_numbers(pred_value, gt_value)
            else:  # name field
                is_match, similarity, match_type = compare_text(pred_value, gt_value, threshold=0.95)
            
            item_result['fields'][pred_field] = {
                'predicted': pred_value,
                'ground_truth': gt_value,
                'is_match': is_match,
                'similarity': similarity,
                'match_type': match_type
            }
            
            total_item_fields += 1
            total_similarity_sum += similarity
            
            status = "✅" if is_match else "❌"
            print(f"      {pred_field}: {status} ({similarity:.2%}) - {match_type}")
            
            if is_match:
                total_item_matches += 1
            else:
                item_result['item_perfect_match'] = False
                if pred_field in ['qty', 'price']:
                    print(f"         Predicted: '{pred_value}' → '{normalize_number_string(pred_value)}'")
                    print(f"         Expected:  '{gt_value}' → '{normalize_number_string(gt_value)}'")
        
        results['line_items'].append(item_result)
    
    # Calculate summary statistics
    header_accuracy = header_matches / header_total if header_total > 0 else 0
    item_field_accuracy = total_item_matches / total_item_fields if total_item_fields > 0 else 0
    avg_similarity = total_similarity_sum / (total_item_fields + header_total) if (total_item_fields + header_total) > 0 else 0
    
    perfect_items = sum(1 for item in results['line_items'] if item['item_perfect_match'])
    item_perfect_rate = perfect_items / len(results['line_items']) if results['line_items'] else 0
    
    results['summary'] = {
        'header_accuracy': header_accuracy,
        'item_field_accuracy': item_field_accuracy,
        'overall_accuracy': (header_accuracy + item_field_accuracy) / 2,
        'average_similarity': avg_similarity,
        'perfect_items': perfect_items,
        'total_items_compared': len(results['line_items']),
        'item_perfect_rate': item_perfect_rate,
        'total_fields_compared': total_item_fields + header_total
    }
    
    # Print summary
    print(f"\n🎯 SUMMARY:")
    print(f"   Overall Accuracy: {results['summary']['overall_accuracy']:.2%}")
    print(f"   Header Accuracy: {results['summary']['header_accuracy']:.2%} ({header_matches}/{header_total})")
    print(f"   Item Field Accuracy: {results['summary']['item_field_accuracy']:.2%} ({total_item_matches}/{total_item_fields})")
    print(f"   Perfect Items: {perfect_items}/{len(results['line_items'])} ({item_perfect_rate:.2%})")
    print(f"   Average Similarity: {avg_similarity:.2%}")
    
    return results

if __name__ == "__main__":
    # Test paths
    predicted_output = "output/test_0014_output.json"
    ground_truth_file = "katanaml_extracted/annotations/test_0014.json"
    
    print("🧪 TESTING INVOICE ACCURACY")
    print("=" * 50)
    print(f"Predicted: {predicted_output}")
    print(f"Ground Truth: {ground_truth_file}")
    print("=" * 50)
    
    # Run test
    results = test_single_invoice(predicted_output, ground_truth_file)
    
    if results:
        print(f"\n✅ Test completed successfully!")
        print(f"🎯 Final Score: {results['summary']['overall_accuracy']:.1%}")
    else:
        print("❌ Test failed - check file paths and data")