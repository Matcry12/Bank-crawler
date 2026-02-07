import asyncio
import json
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode, BrowserConfig
from crawl4ai import CrawlerMonitor
from crawl4ai.async_configs import VirtualScrollConfig
from crawl4ai.extraction_strategy import JsonCssExtractionStrategy
from crawl4ai.async_dispatcher import MemoryAdaptiveDispatcher

async def run_crawler_task(target_urls, output_filename):

    browser_config = BrowserConfig(
        headless=True, # Set to True for batch processing to save resources
        verbose=True,
        viewport_width=1920,
        viewport_height=1080,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        },
    ) 

    virtual_config = VirtualScrollConfig(
        container_selector="html",
        scroll_count=50, 
        scroll_by=1000,
        wait_after_scroll=2,
    )

    # Split URLs based on type
    grid_urls = [u for u in target_urls if "/pin/" not in u or "search" in u]
    pin_urls = [u for u in target_urls if "/pin/" in u and "search" not in u]

    print(f"   >> Found {len(grid_urls)} Grid/Search URLs and {len(pin_urls)} Single Pin URLs.")

    # --- Config for Grid/Search Pages ---
    grid_schema = {
        "name": "Pinterest Pins Grid",
        "baseSelector": "div[data-grid-item='true']", 
        "fields": [
            {"name": "raw_srcset", "selector": "img", "type": "attribute", "attribute": "srcset"},
            {"name": "alt_text", "selector": "img", "type": "attribute", "attribute": "alt"},
            {"name": "pin_id", "selector": "div[data-test-id='pin']", "type": "attribute", "attribute": "data-test-pin-id"}
        ]
    }
    grid_run_config = CrawlerRunConfig(
        virtual_scroll_config=virtual_config,
        extraction_strategy=JsonCssExtractionStrategy(grid_schema),
        cache_mode=CacheMode.BYPASS,
        verbose=True
    )

    # --- Config for Single Pin Pages ---
    # Single pins don't have grid items. We target the main visual content.
    pin_schema = {
        "name": "Pinterest Single Pin",
        "baseSelector": "div[data-test-id='visual-content']",
        "fields": [
            {"name": "raw_srcset", "selector": "img", "type": "attribute", "attribute": "srcset"},
            {"name": "image_src", "selector": "img", "type": "attribute", "attribute": "src"},
            {"name": "alt_text", "selector": "img", "type": "attribute", "attribute": "alt"}
        ]
    }
    pin_run_config = CrawlerRunConfig(
        # minimal scrolling for single pin
        virtual_scroll_config=virtual_config,
        extraction_strategy=JsonCssExtractionStrategy(pin_schema),
        cache_mode=CacheMode.BYPASS,
        verbose=True
    )

    dispatcher = MemoryAdaptiveDispatcher(
        memory_threshold_percent=70.0,
        check_interval=1.0,
        max_session_permit=10,
        monitor=CrawlerMonitor(),
    )
    
    all_aggregated_items = []   
    async with AsyncWebCrawler(config=browser_config) as crawler:
        print(f"   >> Dispatching tasks...")
        
        results = []
        
        # Process Grid URLs
        if grid_urls:
            print(f"   >> Processing {len(grid_urls)} Grid URLs...")
            grid_results = await crawler.arun_many(
                urls=grid_urls,
                config=grid_run_config,
                dispatcher=dispatcher
            )
            results.extend(grid_results)
            
        # Process Pin URLs
        if pin_urls:
            print(f"   >> Processing {len(pin_urls)} Pin URLs...")
            pin_results = await crawler.arun_many(
                urls=pin_urls,
                config=pin_run_config,
                dispatcher=dispatcher
            )
            results.extend(pin_results)

        for i, result in enumerate(results):
            if result.success and result.extracted_content:
                data = json.loads(result.extracted_content)
                print(f"   [+] URL {i} Success: Found {len(data)} raw items.")
                
                # Clean and Aggregate Data
                for item in data:
                    srcset = item.get('raw_srcset', '')
                    img_src = item.get('image_src', '')
                    
                    high_res = None
                    if srcset:
                        # Extract High Res Image from srcset
                        # format: url 1x, url 2x, ...
                        try:
                            high_res = srcset.split(',')[-1].strip().split(' ')[0]
                        except:
                            pass
                    
                    if not high_res and img_src:
                        high_res = img_src
                        
                    if high_res:
                        item['high_res_image'] = high_res
                        
                        # Ensure pin_id exists (for single pins it might be missing from schema)
                        if 'pin_id' not in item or not item['pin_id']:
                            # Try to extract from result.url or just random
                            # The item itself is from the page content.
                            # For single pin, the URL of the page is the Source URL, but result.url might correspond to the batch input.
                            # We can also generate a hash or ID.
                            # Actually, lets leave it valid if present. 
                            # Downloader falls back to `img_{i}`.
                            pass
                            
                        all_aggregated_items.append(item)
            else:
                print(f"   [-] URL {i} Failed: {result.error_message}")

    with open(output_filename, "w", encoding="utf-8") as f:
        json.dump(all_aggregated_items, f, indent=4, ensure_ascii=False)
    
    print(f"✅ [CRAWLER] Batch Complete. Saved {len(all_aggregated_items)} total items to '{output_filename}'")
    return len(all_aggregated_items)

if __name__ == "__main__":
    asyncio.run(run_crawler_task())