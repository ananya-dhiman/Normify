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
    driver.get('https://services.gst.gov.in/services/advisory/advisoryandreleases')
    time.sleep(15) 
    
    # Find the element containing our data
    body = driver.find_element('tag name', 'body')
    
    # We'll save the innerHTML of the entire body to an artifact to inspect carefully
    html = driver.execute_script("return document.body.innerHTML")
    
    # Also find a smaller chunk to print
    print("Found 'Advisory on Re-Computation' in body. Looking for parent...")
    
    soup = BeautifulSoup(html, 'html.parser')
    target = soup.find(string=lambda t: "Advisory on Re-Computation" in t)
    
    if target:
        # Go up 5 levels to see the container
        container = target.parent.parent.parent.parent.parent
        print("\n--- CONTAINER HTML (Blueprint) ---")
        print(container.prettify()[:2000])
    
    driver.quit()
    
    # Save full body to a temporary file for my own internal check
    with open('gst_dump.html', 'w', encoding='utf-8') as f:
        f.write(html)
        
except Exception as e:
    print(f'FAILED: {e}')
