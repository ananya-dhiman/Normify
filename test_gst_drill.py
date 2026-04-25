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
    
    html = driver.page_source
    soup = BeautifulSoup(html, 'html.parser')
    
    # We saw "Advisory on Re-Computation of Interest" in the text
    print("Searching for the specific advisory element...")
    
    # Find any tag containing that text
    target_text = "Advisory on Re-Computation of Interest"
    elements = soup.find_all(lambda tag: target_text in tag.text and tag.name not in ['body', 'html'])
    
    print(f"Found {len(elements)} matching tags.")
    
    for i, el in enumerate(elements[:3]):
        print(f"\n--- Element {i} ({el.name}) ---")
        print(f"Class: {el.get('class')}")
        # Look for links inside or around it
        links = el.find_all('a', href=True)
        for a in links:
            print(f"  Link: {a.get_text(strip=True)} -> {a['href']}")
            
        # If no internal links, check parent
        parent_links = el.parent.find_all('a', href=True)
        for a in parent_links:
            print(f"  Parent Link: {a.get_text(strip=True)} -> {a['href']}")
            
    # Also find all buttons
    buttons = soup.find_all('button')
    print(f"\nTotal buttons on page: {len(buttons)}")
    for b in buttons[:5]:
        print(f"  Button: {b.get_text(strip=True)}")

    driver.quit()
except Exception as e:
    print(f'FAILED: {e}')
