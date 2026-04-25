import requests
import json
import urllib3

urllib3.disable_warnings()

def test_api():
    url = 'https://services.gst.gov.in/services/advisoryapi/getAdvisories'
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Content-Type': 'application/json;charset=UTF-8',
        'Origin': 'https://services.gst.gov.in',
        'Referer': 'https://services.gst.gov.in/services/advisory/advisoryandreleases'
    }

    payloads = [
        {}, 
        {"page": 1}, 
        {"type": "ALL"},
        {"month": "4", "year": "2026"}
    ]

    for p in payloads:
        print(f"Testing payload: {p}")
        try:
            resp = requests.post(url, headers=headers, json=p, verify=False, timeout=10)
            print(f"Status: {resp.status_code}")
            if resp.status_code == 200:
                print(f"Response (first 500 chars): {resp.text[:500]}")
                if "{" in resp.text:
                    print("SUCCESS! This is a valid JSON API.")
                    return
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    test_api()
