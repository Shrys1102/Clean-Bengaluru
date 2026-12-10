import urllib.request
import json
from pathlib import Path

# Load test case ID
root_dir = Path(__file__).resolve().parents[2]
persisted_path = root_dir / 'storage' / 'test_persisted_case.json'
if not persisted_path.exists():
    persisted_path = Path('storage/test_persisted_case.json')
test_case = json.loads(persisted_path.read_text())
case_id = test_case['case_id']
print(f'Checking persisted report after restart: {case_id}')

# 1. Login as Admin
admin_login_data = json.dumps({'email': 'admin@cleanbengaluru.in', 'password': 'Admin@CleanBlr2026'}).encode()
req_admin = urllib.request.Request('http://127.0.0.1:8000/api/v1/auth/admin-login', data=admin_login_data, headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(req_admin) as resp:
    admin_token = json.loads(resp.read().decode())['access_token']
    print('Admin logged in successfully after restart.')

# 2. Retrieve report by case_id using Admin token
req_detail = urllib.request.Request(f'http://127.0.0.1:8000/api/v1/reports/{case_id}', headers={'Authorization': f'Bearer {admin_token}'})
with urllib.request.urlopen(req_detail) as resp:
    rep_data = json.loads(resp.read().decode())['report']
    print('Retrieved persisted report successfully:')
    print('  Case ID:', rep_data.get('case_id'))
    print('  Location:', rep_data.get('location_label'))
    print('  Density Score:', rep_data.get('density_score'))
    print('  Severity:', rep_data.get('severity'))
    print('  AI Status:', rep_data.get('ai_status'))
    print('  AI Detection Count:', rep_data.get('ai_detection_count'))
    print('  AI Model ID:', rep_data.get('ai_model_id'))
    print('  Status:', rep_data.get('status'))
    print('  Sender Name:', rep_data.get('sender_name'))
    assert rep_data['case_id'] == case_id
    assert rep_data['density_score'] == 21
    assert rep_data['ai_status'] == 'completed'
    assert rep_data['ai_detection_count'] == 2

# 3. Retrieve evidence image
req_evidence = urllib.request.Request(f'http://127.0.0.1:8000/api/v1/reports/{case_id}/evidence', headers={'Authorization': f'Bearer {admin_token}'})
with urllib.request.urlopen(req_evidence) as resp:
    content_type = resp.headers.get('Content-Type')
    img_len = len(resp.read())
    print(f'Retrieved evidence photo: {img_len} bytes, content_type={content_type}')
    assert img_len > 1000

# 4. Check citizen login still works (user data not reset)
cit_login_data = json.dumps({'email': 'saksham@example.com', 'password': 'StrongPassword123!'}).encode()
req_cit = urllib.request.Request('http://127.0.0.1:8000/api/v1/auth/login', data=cit_login_data, headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(req_cit) as resp:
    cit_user = json.loads(resp.read().decode())['user']
    print('Citizen login verified after restart:', cit_user['email'], cit_user['full_name'])

print('ALL PERSISTENCE AFTER RESTART CHECKS PASSED!')
