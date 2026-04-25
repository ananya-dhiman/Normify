import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup

driver_path = r'C:\Users\Admin\.wdm\drivers\chromedriver\win64\147.0.7727.117\chromedriver-win32\chromedriver.exe'
opts = Options()
opts.add_argument('--headless')
opts.add_argument('--window-size=1920,1080')
opts.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

try:
    service = Service(driver_path)
    driver = webdriver.Chrome(service=service, options=opts)
    print("Navigating to GST portal...")
    driver.get('https://services.gst.gov.in/services/advisory/advisoryandreleases')
    
    print("Waiting 15s for JavaScript to finish rendering...")
    time.sleep(15) 
    
    body = driver.find_element('tag name', 'body')
    print('\n--- VISIBLE TEXT ---')
    text = body.text
    if not text.strip():
        print("[EMPTY PAGE] No text visible.")
    else:
        print(text[:1500])
    
    html = driver.page_source
    soup = BeautifulSoup(html, 'html.parser')
    
    print('\n--- PDF LINKS ---')
    links = soup.find_all('a', href=True)
    pdf_count = 0
    for a in links:
        href = a['href']
        if '.pdf' in href.lower():
            link_text = a.get_text(strip=True)
            print(f"  Found: {link_text[:50]} -> {href}")
            pdf_count += 1
    
    print(f"\nTotal PDF links found: {pdf_count}")
    
    # Check for table or specific advisory wrappers
    advisories = soup.find_all('div', class_='advisory')
    print(f"Divs with class 'advisory': {len(advisories)}")
    
    driver.quit()
except Exception as e:
    print(f'FAILED: {e}')
