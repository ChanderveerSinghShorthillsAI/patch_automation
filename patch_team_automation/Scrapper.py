from selenium import webdriver
from bs4 import BeautifulSoup
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import time
import os
import re
import requests
import pandas as pd
import openpyxl
from concurrent.futures import ThreadPoolExecutor, as_completed


class Scrapper:
    def __init__(self, excel_file, progress_callback=None):
        """
        Initialize the scraper.
        
        Args:
            excel_file: Path to Excel file with listing IDs
            progress_callback: Optional callback for real-time progress updates
                              Signature: callback(listing_id, status, categories, images, ad_status)
        """
        self.progress_callback = progress_callback
        
        options = Options()
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/123.0.0.0 Safari/537.36")
        options.add_argument("--start-maximized")
        options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-software-rasterizer")
        options.add_argument("--disable-extensions")
        
        self.driver = webdriver.Chrome(options=options)

        # Create root folder
        os.makedirs("downloaded_images", exist_ok=True)

        # ✅ Load Excel
        self.df = pd.read_excel(excel_file)
        
        # ✅ Ensure category columns exist
        for col in ["Primary Category", "Add'l Category 1", "Add'l Category 2"]:
            if col not in self.df.columns:
                self.df[col] = ""

        # ✅ Ensure Status column exists
        if "Status" not in self.df.columns:
            self.df["Status"] = ""

        # ✅ Process each listing
        for idx, row in self.df.iterrows():
            listing_id = str(row["Listing_id"]).strip()
            if not listing_id:
                continue

            # Start timing for this row
            row_start_time = time.time()
            print(f"\n🔹 Processing listing: {listing_id}")
            
            # Time breadcrumb scraping
            breadcrumb_start = time.time()
            categories = self.scrape_breadcrumbs(listing_id)
            breadcrumb_time = time.time() - breadcrumb_start
            print(f"⏱️  Breadcrumb scraping for {listing_id} took {breadcrumb_time:.2f} seconds")

            # ✅ Save category values
            self.df.at[idx, "Primary Category"] = categories[0] if len(categories) > 0 else ""
            self.df.at[idx, "Add'l Category 1"] = categories[1] if len(categories) > 1 else ""
            self.df.at[idx, "Add'l Category 2"] = categories[2] if len(categories) > 2 else ""

            # ✅ Determine ad status
            ad_status = ""
            if len(categories) == 0:
                self.df.at[idx, "Status"] = "Inactive Ad"
                ad_status = "Inactive Ad"

            # ✅ Scrape and save images in dedicated folder
            image_start = time.time()
            downloaded_images = self.scrape_listing(listing_id)
            image_time = time.time() - image_start
            print(f"⏱️  Image scraping for {listing_id} took {image_time:.2f} seconds")
            
            # Log total time for this row
            row_time = time.time() - row_start_time
            print(f"✅ Total time for listing {listing_id}: {row_time:.2f} seconds")
            
            # ✅ Broadcast progress in real-time
            if self.progress_callback:
                self.progress_callback(
                    listing_id=listing_id,
                    status="completed",
                    categories=categories,
                    images=downloaded_images,
                    ad_status=ad_status
                )

        # ✅ Save Excel output
        output_file = "output_with_categories.xlsx"
        self.df.to_excel(output_file, index=False)
        print(f"\n✅ Categories saved successfully to {output_file}")

        self.driver.quit()

    def scroll_to_element(self, element):
        self.driver.execute_script("arguments[0].scrollIntoView(true);", element)
        ActionChains(self.driver).move_to_element(element).perform()
        time.sleep(0.3)  # Reduced from 1.25s - minimal delay for smooth scrolling

    def scrape_breadcrumbs(self, listing_id):
        url = f"https://www.commercialtrucktrader.com/listing/{listing_id}"
        print(f"Opening {url}")

        self.driver.get(url)
        
        # Strategy 1: Use explicit wait instead of fixed sleep
        # Wait for any of the breadcrumb selectors to be present (max 5 seconds)
        try:
            WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "nav.breadcrumbs, ul.breadcrumb, ol.breadcrumb, div.breadcrumb"))
            )
        except:
            pass  # If breadcrumb not found within timeout, continue (may be inactive ad)
        
        page = self.driver.page_source
        soup = BeautifulSoup(page, "html.parser")

        BREADCRUMB_SELECTORS = [
            "nav.breadcrumbs",
            "ul.breadcrumb",
            "ol.breadcrumb",
            "div.breadcrumb",
        ]

        for sel in BREADCRUMB_SELECTORS:
            node = soup.select_one(sel)
            if not node:
                continue

            items = [a.get_text(strip=True).rstrip(",") for a in node.select("a, li, span") if a.get_text(strip=True)]
            if not items:
                continue

            seen = set()
            ordered = []
            for t in items:
                if t not in seen:
                    seen.add(t)
                    ordered.append(t)

            exclude = {"home", "browse trucks", "trucks for sale"}
            ordered = [t for t in ordered if t.lower() not in exclude]

            known_makes = [
                "chevrolet", "ford", "ram", "gmc", "isuzu",
                "hino", "kenworth", "peterbilt", "freightliner",
                "international", "mitsubishi", "sterling", "volvo",
                "mack", "nissan", "toyota"
            ]

            make_index = next(
                (i for i, val in enumerate(ordered) if any(make in val.lower() for make in known_makes)),
                None
            )

            categories = ordered[:make_index] if make_index is not None else ordered[:4]
            categories = [t.strip(", ") for t in categories if t.strip(", ")]
            print("✅ Categories found:", categories)
            return categories

        print("Inactive Ad")
        return []

    def scrape_listing(self, listing_id):
        # ✅ Create folder for each listing
        listing_folder = os.path.join("downloaded_images", listing_id)
        os.makedirs(listing_folder, exist_ok=True)

        # Strategy 2: Extract all image URLs directly from page source (no clicking!)
        image_urls = []
        seen_urls = set()
        
        # Wait briefly for gallery/slider to initialize (thumbnails contain all image URLs)
        try:
            WebDriverWait(self.driver, 3).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".rsThumbs, .rsNav, .gallery-thumbs, .rsSlide"))
            )
        except:
            pass  # Continue even if gallery not found
        
        page_source = self.driver.page_source
        soup = BeautifulSoup(page_source, "html.parser")
        
        # Method 1: Look for RoyalSlider thumbnail images (data-rsbigimg attribute)
        thumbnails = soup.select(".rsTmb, .rsThumb, [data-rsbigimg], .rsNavItem, .rsThumbs img")
        for thumb in thumbnails:
            # Check for data-rsbigimg (full-size image URL)
            big_img = thumb.get("data-rsbigimg") or thumb.get("data-rslazyimg") or thumb.get("data-src") or thumb.get("src")
            if big_img and big_img.startswith("http") and big_img not in seen_urls:
                seen_urls.add(big_img)
                image_urls.append(big_img)
        
        # Method 2: Look for slide images with data-src or src (expanded selectors)
        slides = soup.select(".rsSlide img, .rsContent img, .gallery-image img, .rsImg, [data-rslazyimg]")
        for img in slides:
            src = img.get("data-rslazyimg") or img.get("data-src") or img.get("src")
            if src and src.startswith("http") and src not in seen_urls:
                seen_urls.add(src)
                image_urls.append(src)
        
        # Method 3: Look for image URLs in script tags (common pattern for galleries)
        # Removed strict filtering to capture more images
        scripts = soup.find_all("script")
        for script in scripts:
            if script.string:
                # Find image URLs in JavaScript - look for full-size image patterns
                urls = re.findall(r'https?://[^"\'\s<>]+\.(?:jpg|jpeg|png|webp)', script.string, re.IGNORECASE)
                for url in urls:
                    # Skip tiny icons/thumbnails (usually have dimensions in URL like 50x50)
                    if re.search(r'/\d{1,2}x\d{1,2}/', url) or 'icon' in url.lower() or 'logo' in url.lower():
                        continue
                    if url not in seen_urls:
                        seen_urls.add(url)
                        image_urls.append(url)
        
        # Method 4: Look for any img tags with large image URLs (broader search)
        all_imgs = soup.select("img[src*='images'], img[data-src*='images'], img[src*='photo'], img[data-src*='photo']")
        for img in all_imgs:
            src = img.get("data-src") or img.get("src")
            if src and src.startswith("http") and src not in seen_urls:
                # Skip small thumbnails
                if 'thumb' not in src.lower() or 'large' in src.lower():
                    seen_urls.add(src)
                    image_urls.append(src)
        
        # Method 5: Fallback - get currently visible main image if nothing found above
        if not image_urls:
            main_img = soup.select_one(".rsMainSlideImage, .main-image img, .hero-image img")
            if main_img:
                src = main_img.get("src") or main_img.get("data-src")
                if src and src.startswith("http"):
                    image_urls.append(src)
        
        # Limit to first 3 images
        image_urls = image_urls[:3]
        
        # Verify result
        if not image_urls:
            print(f"⚠️ No images collected for {listing_id}")
            return []
        else:
            print(f"✅ Extracted {len(image_urls)} image URLs directly from page source")
        
        # Track downloaded image paths for progress callback
        downloaded_paths = []
        
        # Download all images in parallel (fast)
        if image_urls:
            print(f"📥 Downloading {len(image_urls)} images in parallel...")
            
            def download_image(url, index):
                try:
                    img_data = requests.get(url, timeout=10).content
                    file_name = f"{listing_id}_{index + 1}.jpg"
                    file_path = os.path.join(listing_folder, file_name)
                    with open(file_path, "wb") as f:
                        f.write(img_data)
                    # Return relative path for API serving
                    return f"/images/{listing_id}/{file_name}"
                except Exception as e:
                    print(f"Error downloading image {index + 1}: {e}")
                    return None
            
            # Use ThreadPoolExecutor for parallel downloads
            with ThreadPoolExecutor(max_workers=3) as executor:
                futures = {executor.submit(download_image, url, i): i for i, url in enumerate(image_urls)}
                for future in as_completed(futures):
                    result = future.result()
                    if result:
                        downloaded_paths.append(result)
                        print(f"Downloaded: {result}")
        
        return downloaded_paths