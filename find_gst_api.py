import requests, re

def find_api():
    url = 'https://services.gst.gov.in/services/advisory/advisoryandreleases'
    headers = {'User-Agent': 'Mozilla/5.0'}
    import urllib3
    urllib3.disable_warnings()
    resp = requests.get(url, headers=headers, verify=False)
    
    js_files = []
    # Finding scripts using a safe parsing
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(resp.text, 'html.parser')
    for script in soup.find_all('script'):
        if script.get('src'):
            js_files.append(script['src'])
            
    print("JS files found:", js_files)
    
    for js in js_files:
        if js.startswith('http'):
            js_url = js
        elif js.startswith('//'):
            js_url = 'https:' + js
        elif js.startswith('/'):
            js_url = 'https://services.gst.gov.in' + js
        else:
            js_url = 'https://services.gst.gov.in/' + js
            
        print(f"Fetching {js_url}...")
        try:
            r = requests.get(js_url, headers=headers, verify=False, timeout=10)
            apis = re.findall(r'[\"\'](/[a-zA-Z0-9_-]*/api/[a-zA-Z0-9_-]+)[\"\']', r.text)
            apis2 = re.findall(r'[\"\'](/api/[a-zA-Z0-9_-]+)[\"\']', r.text)
            apis3 = re.findall(r'[\"\'](/[a-zA-Z0-9_-]+/api[a-zA-Z0-9_-]+)[\"\']', r.text)
            # GST endpoints often look like /services/api/getAdvisories or /services/api/advisory/
            apis4 = re.findall(r'[\"\']([^\"\']*advis[^\"\']*)[\"\']', r.text, re.IGNORECASE)
            
            matched_apis = set(apis + apis2 + apis3)
            # Filter non-URLs or obvious false positives
            matched_apis = {a for a in matched_apis if len(a) > 5 and 'api' in a}
            
            advis_urls = {a for a in apis4 if 'api' in a.lower() or '/' in a}
            
            if matched_apis:
                print(f"-> Found general APIs in {js_url}: {matched_apis}")
            if advis_urls:
                print(f"-> Found advisory related strings: {advis_urls}")
        except Exception as e:
            print("Error", js_url)

if __name__ == "__main__":
    find_api()
