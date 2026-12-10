import urllib.request
import json
import uuid
from pathlib import Path

# 1. Login as Saksham
login_data = json.dumps({'email': 'saksham@example.com', 'password': 'StrongPassword123!'}).encode()
req = urllib.request.Request('http://127.0.0.1:8000/api/v1/auth/login', data=login_data, headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(req) as resp:
    res = json.loads(resp.read().decode())
    token = res['access_token']
    print('Logged in citizen:', res['user']['email'])

# 2. Submit multipart report with real evidence photo
boundary = '----WebKitFormBoundary' + uuid.uuid4().hex
root_dir = Path(__file__).resolve().parents[2]
photo_path = root_dir / 'storage' / 'uploads' / 'cb_2026_01482_evidence.jpg'
if not photo_path.exists():
    photo_path = Path('storage/uploads/cb_2026_01482_evidence.jpg')
photo_bytes = photo_path.read_bytes()

body = []
def add_field(name, value):
    body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())

add_field('location', 'Koramangala 4th Block, 14th Main Road')
add_field('category', 'roadside_garbage')
add_field('description', 'Fresh accumulation of single-use plastics near pavement edge')
add_field('latitude', '12.9348')
add_field('longitude', '77.6251')

body.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="pavement_plastic.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + photo_bytes + b'\r\n')
body.append(f'--{boundary}--\r\n'.encode())

full_body = b''.join(body)
req_post = urllib.request.Request(
    'http://127.0.0.1:8000/api/v1/reports',
    data=full_body,
    headers={
        'Content-Type': f'multipart/form-data; boundary={boundary}',
        'Authorization': f'Bearer {token}'
    }
)
with urllib.request.urlopen(req_post) as resp:
    created = json.loads(resp.read().decode())
    print('Report Created Successfully:')
    print('  Case ID:', created.get('case_id'))
    print('  AI Status:', created.get('ai_status'))
    print('  Density Score:', created.get('density_score'))
    print('  Severity:', created.get('severity'))
    print('  Evidence URL:', created.get('evidence_url'))
    case_id = created.get('case_id')

out_file = root_dir / 'storage' / 'test_persisted_case.json'
out_file.parent.mkdir(parents=True, exist_ok=True)
out_file.write_text(json.dumps({'case_id': case_id, 'token': token, 'created': created}))
print('Saved test case to', out_file)
