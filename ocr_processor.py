import json
import requests
import easyocr
import numpy as np
from io import BytesIO
from PIL import Image

# Bank keywords configuration
BANK_KEYWORDS = [
    # Full Names
    "Vietcombank", "Techcombank", "MB", "MBBank", "Agribank", "BIDV", 
    "VietinBank", "VPBank", "Sacombank", "ACB", "TPBank", "VIB", "HDBank",
    "MSB", "OCB", "Eximbank", "SeABank",
    # Tickers
    "VCB", "TCB", "MBB", "VPB", "STB", "TPB", "CTG", 
    "HDB", "SHB", "EIB", "MSB", "LPB", "SSB",
    # Transactional phrases
    "Chuyển tiền thành công", "Chuyen tien thanh cong",
    "Chuyển khoản thành công", "Chuyen khoan thanh cong",
    "Giao dịch thành công", "Giao dich thanh cong",
    "Kết quả giao dịch", "Ket qua giao dich",
    "Thông báo biến động số dư", "Thong bao bien dong so du",
    "Payment successful", "Transfer successful"
]

def init_reader():
    print("👁️ [OCR] Initializing EasyOCR...")
    return easyocr.Reader(['vi', 'en'], gpu=True)

import os

def process_crawled_file(input_file, output_file, dataset_dir=None):
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return
        
    # Pre-scan for existing files
    existing_pin_ids = set()
    if dataset_dir and os.path.exists(dataset_dir):
        print(f"👁️ [OCR] Checking existing files in '{dataset_dir}'...")
        for root, dirs, files in os.walk(dataset_dir):
            for file in files:
                if file.endswith(".jpg"):
                    # Filename format: "{pin_id}.jpg"
                    pin_id = os.path.splitext(file)[0]
                    existing_pin_ids.add(pin_id)
        print(f"ℹ️ Found {len(existing_pin_ids)} existing files. Skipping them.")

    # Filter data to exclude existing items
    # item['pin_id'] matches the filename (without extension) if logic holds
    # Note: image_downloader uses `pin_id` if available, or `img_{i}`. 
    # ocr_processor needs to be consistent. 
    # Let's check consistency:
    # Downloader: pin_id = item.get('pin_id', f'img_{i}') -> filename = f"{pin_id}.jpg"
    # Crawler: Provides 'pin_id'? Yes, typically.
    
    filtered_data = []
    for i, item in enumerate(data):
        pin_id = item.get('pin_id', f'img_{i}')
        if pin_id not in existing_pin_ids:
            filtered_data.append(item)
    
    data = filtered_data
    if not data:
        print("✅ [OCR] All items already processed. Skipping.")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump([], f) # Or preserve existing ocr_results?
            # Ideally we want ocr_process to generate ocr_results. 
            # If we skip everything, ocr_results might be empty which breaks downloader.
            # Downloader relies on ocr_results.json.
            # If we skip OCR, we assume downloader also skips?
            # Downloader iterates ocr_results. 
            # If we return empty list here, downloader does nothing.
            # BUT if files exist, we might want to re-download? No, logic is "skip existing".
            # So empty list is fine for the NEW processing.
        return

    reader = init_reader()
    final_results = []
    
    BATCH_SIZE = 8
    print(f"👁️ [OCR] Scanning {len(data)} images in batches of {BATCH_SIZE}...")

    import concurrent.futures

    def fetch_image(item):
        """Helper to download a single image."""
        img_url = item.get('high_res_image')
        if not img_url: 
            return None
        try:
            response = requests.get(img_url, timeout=10)
            if response.status_code == 200:
                img = Image.open(BytesIO(response.content))
                return (item, img)
        except Exception as e:
            pass
        return None


    # Process in chunks
    for i in range(0, len(data), BATCH_SIZE):
        batch_items = data[i : i + BATCH_SIZE]
        
        # 1. Parallel Download
        downloaded_images = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=BATCH_SIZE) as executor:
            future_to_item = {executor.submit(fetch_image, item): item for item in batch_items}
            for future in concurrent.futures.as_completed(future_to_item):
                result = future.result()
                if result:
                    downloaded_images.append(result)
        
        # 2. Sequential OCR Processing (EasyOCR Reader is not thread-safe for parallel inference)
        # However, we process the downloaded batch immediately.
        # If EasyOCR supported true batch inference with `readtext_batched(list_of_images)`, we would use it here.
        # For now, we iterate through the downloaded images.
        for item, img in downloaded_images:
            try:
                # Text detection
                text_list = reader.readtext(np.array(img), detail=0)
                text_blob = " ".join(text_list).lower()
                
                # Bank Filtering
                match = next((kw for kw in BANK_KEYWORDS if kw.lower() in text_blob), None)

                if match:
                    item['detected_bank'] = match
                    item['ocr_text'] = text_list[:10]
                    final_results.append(item)
                    print(f"   [+] Found Bill: {match}")
            except Exception as e:
                print(f"   [!] Error processing image: {e}")
                continue

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=4, ensure_ascii=False)
    
    print(f"✅ [OCR] Saved {len(final_results)} validated bills to {output_file}")