#!/usr/bin/env python3
"""
توقيع App Store على الـ CI بدون جهاز مسجل:
- ينشئ شهادة Apple Distribution جديدة (مفتاحها يتولد هنا وما يطلع برا الجهاز)
- ينشئ بروفايل App Store للتطبيق
- يركبهم في keychain مؤقت
يقرأ من المتغيرات: ASC_KEY_ID, ASC_ISSUER_ID, ASC_KEY_P8, BUNDLE_ID, RUNNER_TEMP
ويكتب للـ GITHUB_ENV: PROFILE_NAME, PROFILE_UUID
"""
import base64, json, os, plistlib, subprocess, sys, time, urllib.request, urllib.error, urllib.parse, uuid

import jwt  # PyJWT
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

KEY_ID = os.environ['ASC_KEY_ID']
ISSUER = os.environ['ASC_ISSUER_ID']
P8 = os.environ['ASC_KEY_P8']
BUNDLE = os.environ.get('BUNDLE_ID', 'com.ayedcard.app')
TMP = os.environ.get('RUNNER_TEMP', '/tmp')
PROFILE_NAME = 'Ayed CI AppStore'
API = 'https://api.appstoreconnect.apple.com/v1'


def token():
    now = int(time.time())
    return jwt.encode({'iss': ISSUER, 'iat': now, 'exp': now + 1100, 'aud': 'appstoreconnect-v1'},
                      P8, algorithm='ES256', headers={'kid': KEY_ID, 'typ': 'JWT'})


def call(method, path, body=None):
    url = path if path.startswith('http') else API + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token(), 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {'raw': raw.decode(errors='replace')}


def die(msg, res=None):
    print('ERROR:', msg)
    if res is not None:
        print(json.dumps(res, indent=1)[:3000])
    sys.exit(1)


# 1) مفتاح + CSR
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
csr = (x509.CertificateSigningRequestBuilder()
       .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Ayed CI'),
                                x509.NameAttribute(NameOID.COUNTRY_NAME, 'SA')]))
       .sign(key, hashes.SHA256()))
csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode()


# 2) شهادة توزيع (لو وصلنا الحد الأقصى نلغي أقدم شهادة توزيع ونعيد)
def create_cert():
    return call('POST', '/certificates', {'data': {'type': 'certificates', 'attributes': {
        'certificateType': 'DISTRIBUTION', 'csrContent': csr_pem}}})


st, res = create_cert()
if st == 409:
    print('Distribution certificate limit reached, revoking the oldest one…')
    s2, lst = call('GET', '/certificates?filter[certificateType]=DISTRIBUTION,IOS_DISTRIBUTION&limit=50')
    certs = sorted(lst.get('data', []), key=lambda c: c['attributes'].get('expirationDate', ''))
    if not certs:
        die('could not list certificates', lst)
    s3, r3 = call('DELETE', '/certificates/' + certs[0]['id'])
    print('revoked', certs[0]['id'], s3)
    st, res = create_cert()
if st not in (200, 201):
    die('certificate creation failed (%s)' % st, res)
cert_id = res['data']['id']
cert_der = base64.b64decode(res['data']['attributes']['certificateContent'])
cert = x509.load_der_x509_certificate(cert_der)
print('certificate created', cert_id)

# 3) البروفايل
st, res = call('GET', '/bundleIds?filter[identifier]=' + BUNDLE)
bid = next((b['id'] for b in res.get('data', []) if b['attributes']['identifier'] == BUNDLE), None)
if not bid:
    die('bundle id not found: ' + BUNDLE, res)
st, res = call('GET', '/profiles?filter[name]=' + urllib.parse.quote(PROFILE_NAME) + '&limit=50')
for p in res.get('data', []):
    call('DELETE', '/profiles/' + p['id'])
st, res = call('POST', '/profiles', {'data': {'type': 'profiles',
    'attributes': {'name': PROFILE_NAME, 'profileType': 'IOS_APP_STORE'},
    'relationships': {'bundleId': {'data': {'type': 'bundleIds', 'id': bid}},
                      'certificates': {'data': [{'type': 'certificates', 'id': cert_id}]}}}})
if st not in (200, 201):
    die('profile creation failed (%s)' % st, res)
prof = base64.b64decode(res['data']['attributes']['profileContent'])
puuid = res['data']['attributes']['uuid']
print('profile created', puuid)

# 4) تركيب البروفايل
for d in ['~/Library/MobileDevice/Provisioning Profiles', '~/Library/Developer/Xcode/UserData/Provisioning Profiles']:
    d = os.path.expanduser(d)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, puuid + '.mobileprovision'), 'wb') as f:
        f.write(prof)

# 5) keychain مؤقت فيه الشهادة والمفتاح
pw = uuid.uuid4().hex
kc = os.path.join(TMP, 'ayed-signing.keychain-db')
p12_path = os.path.join(TMP, 'dist.p12')
with open(p12_path, 'wb') as f:
    # macOS security يقرأ بس تشفير PKCS12 القديم (3DES + SHA1)
    enc = (serialization.PrivateFormat.PKCS12.encryption_builder()
           .kdf_rounds(50000)
           .key_cert_algorithm(pkcs12.PBES.PBESv1SHA1And3KeyTripleDESCBC)
           .hmac_hash(hashes.SHA1())
           .build(pw.encode()))
    f.write(pkcs12.serialize_key_and_certificates(b'ayed', key, cert, None, enc))
# شهادة أبل الوسيطة (WWDR G3) عشان سلسلة الثقة
wwdr = os.path.join(TMP, 'wwdr.cer')
try:
    urllib.request.urlretrieve('https://www.apple.com/certificateauthority/AppleWWDRCAG3.cer', wwdr)
except Exception as e:
    print('wwdr download failed (continuing):', e)
    wwdr = None


def sh(*a):
    print('$', ' '.join(a[:3]), '…')
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode != 0:
        print((r.stdout + r.stderr)[-2000:])
        die('command failed: ' + ' '.join(a[:2]))


sh('security', 'create-keychain', '-p', pw, kc)
sh('security', 'set-keychain-settings', '-lut', '21600', kc)
sh('security', 'unlock-keychain', '-p', pw, kc)
sh('security', 'import', p12_path, '-k', kc, '-P', pw, '-T', '/usr/bin/codesign', '-T', '/usr/bin/security', '-T', '/usr/bin/productbuild')
if wwdr:
    subprocess.run(['security', 'import', wwdr, '-k', kc, '-T', '/usr/bin/codesign'], check=False)
sh('security', 'set-key-partition-list', '-S', 'apple-tool:,apple:,codesign:', '-s', '-k', pw, kc)
existing = subprocess.run(['security', 'list-keychains', '-d', 'user'], capture_output=True, text=True).stdout.split()
existing = [e.strip('"') for e in existing]
sh('security', 'list-keychains', '-d', 'user', '-s', kc, *existing)
os.remove(p12_path)

with open(os.environ.get('GITHUB_ENV', os.path.join(TMP, 'env.txt')), 'a') as f:
    f.write('PROFILE_NAME=%s\nPROFILE_UUID=%s\nSIGN_KEYCHAIN=%s\n' % (PROFILE_NAME, puuid, kc))
print('signing ready')
