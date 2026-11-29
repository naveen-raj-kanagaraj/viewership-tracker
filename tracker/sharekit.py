"""The share studio's script (tracker/sharekit.js), served as /sk.js. Pages include TAG, whose ?v= changes with the
file, so browsers and Cloudflare keep it for a year and still get a new copy the moment it changes."""
import hashlib
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sharekit.js")
with open(PATH, "rb") as _f:
    JS = _f.read()
VERSION = hashlib.md5(JS).hexdigest()[:10]
TAG = f'<script src="/sk.js?v={VERSION}" defer></script>'
