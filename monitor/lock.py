"""Encrypt or decrypt files with the password in MONITOR_PASSWORD (PBKDF2-SHA256, AES-256-GCM).
python3 lock.py enc out.json file1 [file2 ...]   |   python3 lock.py dec in.json folder"""
import base64, json, os, sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
N = 600000; b, u = lambda x: base64.b64encode(x).decode(), base64.b64decode
key = lambda salt: PBKDF2HMAC(SHA256(), 32, salt, N).derive(os.environ['MONITOR_PASSWORD'].encode())
if sys.argv[1] == 'enc':
    s, i = os.urandom(16), os.urandom(12); files = {os.path.basename(p): open(p).read() for p in sys.argv[3:]}
    json.dump(dict(n=N, salt=b(s), iv=b(i), box=b(AESGCM(key(s)).encrypt(i, json.dumps(files).encode(), None))), open(sys.argv[2], 'w'))
else:
    e = json.load(open(sys.argv[2])); files = json.loads(AESGCM(key(u(e['salt']))).decrypt(u(e['iv']), u(e['box']), None))
    for k, x in files.items(): open(os.path.join(sys.argv[3], os.path.basename(k)), 'w').write(x)
