import os
import json
import requests
import shutil

def download_images(input_file, folder="downloaded_bills"):
    if not os.path.exists(folder):
        os.makedirs(folder)

    try:
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return

    print(f">> [DOWNLOADER] Saving images to '{folder}'...")
    count = 0
    for i, item in enumerate(data):
        url = item.get('high_res_image')
        pin_id = item.get('pin_id', f'img_{i}')
        # Use detected_bank from OCR (corrected key)
        bank = item.get('detected_bank', 'unknown').replace(" ", "_")
        
        # Create bank-specific folder
        bank_folder = os.path.join(folder, bank)
        if not os.path.exists(bank_folder):
            os.makedirs(bank_folder, exist_ok=True)
        
        filename = f"{pin_id}.jpg"
        path = os.path.join(bank_folder, filename)

        try:
            response = requests.get(url, stream=True, timeout=15)
            if response.status_code == 200:
                with open(path, 'wb') as f:
                    shutil.copyfileobj(response.raw, f)
                count += 1
        except:
            continue

    print(f">> [DOWNLOADER] Successfully downloaded {count} images.")
    return count