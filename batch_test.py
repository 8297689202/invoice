import os
import json
import glob
from main import extract_invoice_data 
from test_accuracy import test_single_invoice 

def batch_process_invoices(test_images_dir="test_images", test_json_dir="test_jsons", output_dir="output"):
    """Process multiple invoice images and test accuracy"""
    
    # Create output directory if it doesn't exist
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # Get all image files
    image_files = glob.glob(os.path.join(test_images_dir, "*.png"))
    image_files.extend(glob.glob(os.path.join(test_images_dir, "*.jpg")))
    image_files.sort()
    
    results_summary = []
    total_processed = 0
    total_accuracy = 0
    
    print(f"🚀 Starting batch processing of {len(image_files)} images...")
    print("=" * 80)
    
    for image_path in image_files:
        # Get filename without extension
        filename = os.path.splitext(os.path.basename(image_path))[0]
        
        print(f"\n📸 Processing: {filename}")
        print("-" * 50)
        
        # Define paths
        output_json_path = os.path.join(output_dir, f"{filename}_output.json")
        ground_truth_path = os.path.join(test_json_dir, f"{filename}.json")
        
        # Check if ground truth exists
        if not os.path.exists(ground_truth_path):
            print(f"⚠️  Ground truth not found: {ground_truth_path}")
            continue
        
        try:
            # Step 1: Extract data from image
            print("🔍 Extracting invoice data...")
            result = extract_invoice_data(image_path)
            
            if isinstance(result, dict) and result.get('cleaned_json'):
                # Step 2: Save extracted JSON
                with open(output_json_path, 'w', encoding='utf-8') as f:
                    json.dump(result['cleaned_json'], f, indent=2, ensure_ascii=False)
                print(f"✅ JSON saved: {output_json_path}")
                
                # Step 3: Test accuracy
                print("🧪 Testing accuracy...")
                test_results = test_single_invoice(output_json_path, ground_truth_path)
                
                if test_results:
                    accuracy = test_results['summary']['overall_accuracy']
                    total_accuracy += accuracy
                    total_processed += 1
                    
                    # Store results
                    results_summary.append({
                        'filename': filename,
                        'accuracy': accuracy,
                        'header_accuracy': test_results['summary']['header_accuracy'],
                        'item_accuracy': test_results['summary']['item_field_accuracy'],
                        'perfect_items': test_results['summary']['perfect_items'],
                        'total_items': test_results['summary']['total_items_compared']
                    })
                    
                    print(f"🎯 Accuracy: {accuracy:.1%}")
                else:
                    print("❌ Testing failed")
                    
            else:
                print("❌ JSON extraction failed")
                
        except Exception as e:
            print(f"❌ Error processing {filename}: {str(e)}")
            continue
    
    # Print final summary
    print("\n" + "=" * 80)
    print("📊 BATCH PROCESSING SUMMARY")
    print("=" * 80)
    
    if total_processed > 0:
        avg_accuracy = total_accuracy / total_processed
        print(f"📈 Overall Average Accuracy: {avg_accuracy:.1%}")
        print(f"📋 Total Images Processed: {total_processed}/{len(image_files)}")
        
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
            print(f"   {range_name}: {count} images ({percentage:.1f}%)")
        
        # Top performers and worst performers
        results_summary.sort(key=lambda x: x['accuracy'], reverse=True)
        
        print(f"\n🏆 Top 5 Performers:")
        for i, result in enumerate(results_summary[:5]):
            print(f"   {i+1}. {result['filename']}: {result['accuracy']:.1%}")
        
        if len(results_summary) > 5:
            print(f"\n⚠️  Bottom 5 Performers:")
            for i, result in enumerate(results_summary[-5:]):
                print(f"   {len(results_summary)-4+i}. {result['filename']}: {result['accuracy']:.1%}")
        
        # Save detailed results
        results_file = os.path.join(output_dir, "batch_results_summary.json")
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump({
                'summary': {
                    'total_processed': total_processed,
                    'average_accuracy': avg_accuracy,
                    'accuracy_distribution': accuracy_ranges
                },
                'detailed_results': results_summary
            }, f, indent=2)
        
        print(f"\n💾 Detailed results saved to: {results_file}")
        
    else:
        print("❌ No images were successfully processed")

if __name__ == "__main__":
    batch_process_invoices()