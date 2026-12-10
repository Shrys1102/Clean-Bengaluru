import urllib.request
import urllib.error
import json
import uuid

BASE_URL = 'http://127.0.0.1:8000'

def make_request(path, method='GET', data=None, headers=None):
    headers = headers or {}
    req = urllib.request.Request(f'{BASE_URL}{path}', data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode())
        except Exception:
            body = None
        return exc.code, body

print('=== 4. SECURITY VERIFICATION ===')

# 1. Unauthenticated checks (must return 401)
code, _ = make_request('/api/v1/me')
assert code == 401, f'Expected 401 for /api/v1/me, got {code}'
print('  [PASS] GET /api/v1/me unauthenticated -> 401')

code, _ = make_request('/api/v1/reports/mine')
assert code == 401, f'Expected 401 for /api/v1/reports/mine, got {code}'
print('  [PASS] GET /api/v1/reports/mine unauthenticated -> 401')

code, _ = make_request('/api/v1/reports')
assert code == 401, f'Expected 401 for /api/v1/reports unauthenticated, got {code}'
print('  [PASS] GET /api/v1/reports unauthenticated -> 401')

code, _ = make_request('/api/v1/reports/CB-2026-01482/status', method='PATCH', data=b'{"status":"resolved"}', headers={'Content-Type': 'application/json'})
assert code == 401, f'Expected 401 for status patch unauthenticated, got {code}'
print('  [PASS] PATCH /api/v1/reports/status unauthenticated -> 401')

code, _ = make_request('/api/v1/reports/CB-2026-01482/reanalyze', method='POST')
assert code == 401, f'Expected 401 for reanalyze unauthenticated, got {code}'
print('  [PASS] POST /api/v1/reports/reanalyze unauthenticated -> 401')

# 2. Log in ordinary citizen
login_data = json.dumps({'email': 'saksham@example.com', 'password': 'StrongPassword123!'}).encode()
code, res = make_request('/api/v1/auth/login', method='POST', data=login_data, headers={'Content-Type': 'application/json'})
assert code == 200
citizen_token = res['access_token']
cit_headers = {'Authorization': f'Bearer {citizen_token}'}
print('  [PASS] Citizen logged in successfully')

# 3. Ordinary citizen blocked from admin operations (must return 403)
code, _ = make_request('/api/v1/reports', headers=cit_headers)
assert code == 403, f'Expected 403 for citizen accessing admin reports list, got {code}'
print('  [PASS] GET /api/v1/reports with citizen token -> 403 Forbidden')

code, _ = make_request('/api/v1/reports/CB-2026-01482/status', method='PATCH', data=b'{"status":"resolved"}', headers={**cit_headers, 'Content-Type': 'application/json'})
assert code == 403, f'Expected 403 for citizen updating status, got {code}'
print('  [PASS] PATCH /api/v1/reports/status with citizen token -> 403 Forbidden')

code, _ = make_request('/api/v1/reports/CB-2026-01482/reanalyze', method='POST', headers=cit_headers)
assert code == 403, f'Expected 403 for citizen reanalyzing report, got {code}'
print('  [PASS] POST /api/v1/reports/reanalyze with citizen token -> 403 Forbidden')

# 4. Log in admin
admin_login_data = json.dumps({'email': 'admin@cleanbengaluru.in', 'password': 'Admin@CleanBlr2026'}).encode()
code, res = make_request('/api/v1/auth/admin-login', method='POST', data=admin_login_data, headers={'Content-Type': 'application/json'})
assert code == 200
admin_token = res['access_token']
admin_headers = {'Authorization': f'Bearer {admin_token}'}
print('  [PASS] Administrator logged in successfully')

# Admin allowed on protected admin endpoints
code, rep_list = make_request('/api/v1/reports', headers=admin_headers)
assert code == 200, f'Expected 200 for admin accessing /api/v1/reports, got {code}'
rep_count = len(rep_list['items'])
print(f'  [PASS] GET /api/v1/reports with admin token -> 200 OK ({rep_count} reports)')

# 5. Upload Validation Tests
boundary = '----WebKitFormBoundary' + uuid.uuid4().hex

# A: Uploading a text file disguised with .jpg filename (invalid signature)
fake_body = (
    f'--{boundary}\r\nContent-Disposition: form-data; name="location"\r\n\r\nTest Loc\r\n'
    f'--{boundary}\r\nContent-Disposition: form-data; name="category"\r\n\r\nroadside_garbage\r\n'
    f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="fake.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'
    f'THIS IS NOT A REAL JPEG IMAGE CONTENT\r\n'
    f'--{boundary}--\r\n'
).encode()
code, res = make_request('/api/v1/reports', method='POST', data=fake_body, headers={'Content-Type': f'multipart/form-data; boundary={boundary}', **cit_headers})
assert code == 415, f'Expected 415 for fake image signature, got {code}'
print('  [PASS] Fake image file signature rejected -> 415 Unsupported Media Type')

# B: Uploading unsupported mime type (e.g. application/pdf)
pdf_boundary = '----WebKitFormBoundary' + uuid.uuid4().hex
pdf_body = (
    f'--{pdf_boundary}\r\nContent-Disposition: form-data; name="location"\r\n\r\nTest Loc\r\n'
    f'--{pdf_boundary}\r\nContent-Disposition: form-data; name="category"\r\n\r\nroadside_garbage\r\n'
    f'--{pdf_boundary}\r\nContent-Disposition: form-data; name="photo"; filename="doc.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
    f'%PDF-1.4 dummy\r\n'
    f'--{pdf_boundary}--\r\n'
).encode()
code, res = make_request('/api/v1/reports', method='POST', data=pdf_body, headers={'Content-Type': f'multipart/form-data; boundary={pdf_boundary}', **cit_headers})
assert code == 415, f'Expected 415 for PDF mime type, got {code}'
print('  [PASS] Non-image mime type (application/pdf) rejected -> 415')

# C: Upload exceeding 10MB limit
big_boundary = '----WebKitFormBoundary' + uuid.uuid4().hex
big_body_start = (
    f'--{big_boundary}\r\nContent-Disposition: form-data; name="location"\r\n\r\nTest Loc\r\n'
    f'--{big_boundary}\r\nContent-Disposition: form-data; name="category"\r\n\r\nroadside_garbage\r\n'
    f'--{big_boundary}\r\nContent-Disposition: form-data; name="photo"; filename="huge.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'
).encode()
# Valid JPEG header followed by >10MB
big_content = b'\xff\xd8\xff' + b'0' * (10 * 1024 * 1024 + 100)
big_body_end = f'\r\n--{big_boundary}--\r\n'.encode()
code, res = make_request('/api/v1/reports', method='POST', data=big_body_start + big_content + big_body_end, headers={'Content-Type': f'multipart/form-data; boundary={big_boundary}', **cit_headers})
assert code == 413, f'Expected 413 for >10MB file, got {code}'
print('  [PASS] File exceeding 10MB limit rejected -> 413 Payload Too Large')

# 6. Camera Ingestion Credential Check
camera_payload = json.dumps({
    'route_id': '500D',
    'location': 'Marathahalli Bridge',
    'category': 'roadside_garbage',
    'density_score': 75,
    'severity': 'high'
}).encode()

# Missing camera key
code, _ = make_request('/api/v1/ingest/camera', method='POST', data=camera_payload, headers={'Content-Type': 'application/json'})
assert code in (401, 503), f'Expected 401 or 503 for missing camera key, got {code}'
print(f'  [PASS] Camera ingest missing key -> {code}')

# Invalid camera key
code, _ = make_request('/api/v1/ingest/camera', method='POST', data=camera_payload, headers={'Content-Type': 'application/json', 'X-Camera-Key': 'invalid_secret_key'})
assert code in (401, 503), f'Expected 401 or 503 for wrong camera key, got {code}'
print(f'  [PASS] Camera ingest invalid key -> {code}')

print('ALL SECURITY AND RBAC CHECKS PASSED!')
