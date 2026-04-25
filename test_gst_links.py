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
    
    print("--- ALL LINKS AND NEARBY TEXT ---")
    links = soup.find_all('a', href=True)
    for i, a in enumerate(links):
        href = a['href']
        text = a.get_text(strip=True)
        # Get immediate parent text to see context
        context = a.parent.get_text(separator=' ', strip=True)[:100]
        if len(text) > 2 or i < 50: # filter out empty icons
            print(f"[{i}] Text: {text} | Context: {context} | HREF: {href}")
            
    # Maybe the links are not 'a' tags but have onclick?
    print("\n--- ELEMENTS WITH ONCLICK ---")
    onclicks = soup.find_all(lambda tag: tag.has_attr('onclick'))
    for o in onclicks:
        print(f"Tag: {o.name} | Text: {o.text[:50]} | Onclick: {o['onclick']}")

    driver.quit()
except Exception as e:
    print(f'FAILED: {e}')
