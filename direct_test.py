import os
import json
import glob
from fuzzywuzzy import fuzz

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

def test_single_invoice_direct(predicted_json_path, ground_truth_json_path, show_details=False):
    """Test accuracy for a single invoice using existing JSON files"""
    
    # Load predicted output
    try:
        with open(predicted_json_path, 'r', encoding='utf-8') as f:
            predicted = json.load(f)
    except Exception as e:
        print(f"Error loading predicted JSON {predicted_json_path}: {e}")
        return None
    
    # Load ground truth
    try:
        with open(ground_truth_json_path, 'r', encoding='utf-8') as f:
            gt_file = json.load(f)
    except Exception as e:
        print(f"Error loading ground truth JSON {ground_truth_json_path}: {e}")
        return None
    
    # Parse ground truth
    gt_data = parse_ground_truth(gt_file['ground_truth'])
    gt_header = gt_data.get('header', {})
    gt_items = gt_data.get('items', [])
    
    results = {
        'filename': os.path.splitext(os.path.basename(predicted_json_path))[0].replace('_output', ''),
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
    
    if show_details:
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
        
        if show_details:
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
    
    if show_details:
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
        
        if show_details:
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
            
            if show_details:
                status = "✅" if is_match else "❌"
                print(f"      {pred_field}: {status} ({similarity:.2%}) - {match_type}")
            
            if is_match:
                total_item_matches += 1
            else:
                item_result['item_perfect_match'] = False
                if show_details and pred_field in ['qty', 'price']:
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
    
    if show_details:
        # Print summary
        print(f"\n🎯 SUMMARY:")
        print(f"   Overall Accuracy: {results['summary']['overall_accuracy']:.2%}")
        print(f"   Header Accuracy: {results['summary']['header_accuracy']:.2%} ({header_matches}/{header_total})")
        print(f"   Item Field Accuracy: {results['summary']['item_field_accuracy']:.2%} ({total_item_matches}/{total_item_fields})")
        print(f"   Perfect Items: {perfect_items}/{len(results['line_items'])} ({item_perfect_rate:.2%})")
        print(f"   Average Similarity: {avg_similarity:.2%}")
    
    return results

def batch_test_existing_jsons(output_dir="output", ground_truth_dir="test_jsons", results_file="test_results_summary.json"):
    """Test multiple existing JSON outputs against ground truth"""
    
    # Get all output JSON files
    output_files = glob.glob(os.path.join(output_dir, "*_output.json"))
    output_files.sort()
    
    results_summary = []
    total_processed = 0
    total_accuracy = 0
    
    print(f"🧪 Starting batch testing of {len(output_files)} JSON files...")
    print("=" * 80)
    
    for output_path in output_files:
        # Get base filename (remove _output.json)
        base_filename = os.path.basename(output_path).replace('_output.json', '')
        
        print(f"\n📋 Testing: {base_filename}")
        print("-" * 50)
        
        # Define ground truth path
        gt_path = os.path.join(ground_truth_dir, f"{base_filename}.json")
        
        # Check if ground truth exists
        if not os.path.exists(gt_path):
            print(f"⚠️  Ground truth not found: {gt_path}")
            continue
        
        try:
            # Test accuracy
            test_results = test_single_invoice_direct(output_path, gt_path, show_details=False)
            
            if test_results:
                accuracy = test_results['summary']['overall_accuracy']
                total_accuracy += accuracy
                total_processed += 1
                
                # Store results
                results_summary.append({
                    'filename': base_filename,
                    'accuracy': accuracy,
                    'header_accuracy': test_results['summary']['header_accuracy'],
                    'item_accuracy': test_results['summary']['item_field_accuracy'],
                    'perfect_items': test_results['summary']['perfect_items'],
                    'total_items': test_results['summary']['total_items_compared'],
                    'average_similarity': test_results['summary']['average_similarity'],
                    'total_fields': test_results['summary']['total_fields_compared']
                })
                
                print(f"🎯 Accuracy: {accuracy:.1%}")
            else:
                print("❌ Testing failed")
                
        except Exception as e:
            print(f"❌ Error testing {base_filename}: {str(e)}")
            continue
    
    # Print final summary
    print("\n" + "=" * 80)
    print("📊 BATCH TESTING SUMMARY")
    print("=" * 80)
    
    if total_processed > 0:
        avg_accuracy = total_accuracy / total_processed
        print(f"📈 Overall Average Accuracy: {avg_accuracy:.1%}")
        print(f"📋 Total Files Tested: {total_processed}/{len(output_files)}")
        
        # Accuracy distribution
        accuracy_ranges = {
            'Excellent (90-100%)': 0,
            'Good (80-89%)': 0,
            'Fair (70-79%)': 0,
            'Poor (<70%)': 0
        }
        
        for result in results_summary:
            acc = result['accuracy']
            if acc >= 0.9:
                accuracy_ranges['Excellent (90-100%)'] += 1
            elif acc >= 0.8:
                accuracy_ranges['Good (80-89%)'] += 1
            elif acc >= 0.7:
                accuracy_ranges['Fair (70-79%)'] += 1
            else:
                accuracy_ranges['Poor (<70%)'] += 1
        
        print(f"\n📊 Accuracy Distribution:")
        for range_name, count in accuracy_ranges.items():
            percentage = (count / total_processed) * 100 if total_processed > 0 else 0
            print(f"   {range_name}: {count} files ({percentage:.1f}%)")
        
        # Sort by accuracy for top/bottom performers
        results_summary.sort(key=lambda x: x['accuracy'], reverse=True)
        
        print(f"\n🏆 Top 5 Performers:")
        for i, result in enumerate(results_summary[:5]):
            print(f"   {i+1}. {result['filename']}: {result['accuracy']:.1%}")
        
        if len(results_summary) > 5:
            print(f"\n⚠️  Bottom 5 Performers:")
            for i, result in enumerate(results_summary[-5:]):
                print(f"   {len(results_summary)-4+i}. {result['filename']}: {result['accuracy']:.1%}")
        
        # Save detailed results
        final_results = {
            'summary': {
                'total_processed': total_processed,
                'average_accuracy': avg_accuracy,
                'accuracy_distribution': accuracy_ranges
            },
            'detailed_results': results_summary
        }
        
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(final_results, f, indent=2)
        
        print(f"\n💾 Detailed results saved to: {results_file}")
        
    else:
        print("❌ No files were successfully tested")
    
    return results_summary

if __name__ == "__main__":
    # Test single file (example)
    print("🧪 TESTING SINGLE FILE:")
    print("=" * 50)
    
    # Example: test one specific file
    result = test_single_invoice_direct(
        "output/validation_0001_output.json", 
        "test_jsons/validation_0001.json", 
        show_details=True
    )
    
    if result:
        print(f"\n🎯 Final Score: {result['summary']['overall_accuracy']:.1%}")
    
    print("\n" + "=" * 80)
    
    # Batch test all files
    print("🚀 STARTING BATCH TESTING:")
    batch_test_existing_jsons()