import urllib.request
import json

BASE_URL = 'http://127.0.0.1:8000'

# Admin login to inspect reports
admin_login_data = json.dumps({'email': 'admin@cleanbengaluru.in', 'password': 'Admin@CleanBlr2026'}).encode()
req_admin = urllib.request.Request(f'{BASE_URL}/api/v1/auth/admin-login', data=admin_login_data, headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(req_admin) as resp:
    admin_token = json.loads(resp.read().decode())['access_token']

req_all = urllib.request.Request(f'{BASE_URL}/api/v1/reports', headers={'Authorization': f'Bearer {admin_token}'})
with urllib.request.urlopen(req_all) as resp:
    all_reports = json.loads(resp.read().decode())['items']

# Hotspots query
req_hotspots = urllib.request.Request(f'{BASE_URL}/api/v1/hotspots')
with urllib.request.urlopen(req_hotspots) as resp:
    hotspots_data = json.loads(resp.read().decode())

print(f"Total reports in system: {len(all_reports)}")
print(f"Total hotspot clusters: {hotspots_data['total']}")

# Verification checks
for it in hotspots_data['items']:
    lat, lng = it['latitude'], it['longitude']
    assert lat is not None and lng is not None, f"Hotspot {it['name']} has None coordinates"
    assert -90.0 <= lat <= 90.0, f"Hotspot {it['name']} has invalid lat {lat}"
    assert -180.0 <= lng <= 180.0, f"Hotspot {it['name']} has invalid lng {lng}"
    # Verify report count matches actual reports in that location
    matching = [r for r in all_reports if str(r.get('location_label')).strip() == it['name']]
    assert it['report_count'] == len(matching), f"Count mismatch for {it['name']}: got {it['report_count']}, expected {len(matching)}"
    # Verify peak score
    scores = [int(r['density_score']) for r in matching if r.get('density_score') is not None]
    expected_peak = max(scores) if scores else 0
    assert it['score'] == expected_peak, f"Score mismatch for {it['name']}: got {it['score']}, expected {expected_peak}"
    print(f"  [PASS] Cluster '{it['name']}': count={it['report_count']}, peak_score={it['score']}, coords=({lat}, {lng})")

print("ALL GEOGRAPHIC HOTSPOTS CHECKS PASSED!")
