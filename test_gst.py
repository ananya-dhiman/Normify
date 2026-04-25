import requests, re
url = 'https://services.gst.gov.in/services/advisory/advisoryandreleases'
headers = {'User-Agent': 'Mozilla/5.0'}
resp = requests.get(url, headers=headers, verify=False)
js_files = re.findall(r'src=[\"\'](.*?\.js)[\"\']', resp.text)
print('JS files:', js_files)
for js in js_files:
    js_url = js if js.startswith('http') else 'https://services.gst.gov.in/services' + (js if js.startswith('/') else '/' + js)
    js_resp = requests.get(js_url, headers=headers, verify=False)
    apis = re.findall(r'[\"\']([A-Za-z0-9/_-]*api[A-Za-z0-9/_-]*)[\"\']', js_resp.text)
    if apis:
        print(js, 'found APIs:', set(a for a in apis if 'api/' in a or '/api' in a))
