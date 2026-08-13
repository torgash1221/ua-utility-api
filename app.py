from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import unicodedata

import os

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", 8000))

UA_LAT = {
    "а":"a","б":"b","в":"v","г":"h","ґ":"g","д":"d","е":"e","є":"ie","ж":"zh",
    "з":"z","и":"y","і":"i","ї":"i","й":"i","к":"k","л":"l","м":"m","н":"n",
    "о":"o","п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f","х":"kh","ц":"ts",
    "ч":"ch","ш":"sh","щ":"shch","ь":"","ю":"iu","я":"ia","'":"","’":"","`":""
}
UA_LAT_START = UA_LAT | {"є":"ye","ї":"yi","й":"y","ю":"yu","я":"ya"}

def transliterate_word(word):
    out = []
    at_word_start = True
    for ch in word:
        low = ch.lower()
        mapping = UA_LAT_START if at_word_start else UA_LAT
        if low in mapping:
            tr = mapping[low]
            if ch.isupper() and tr:
                tr = tr[0].upper() + tr[1:]
            out.append(tr)
            at_word_start = False
        else:
            out.append(ch)
            at_word_start = not ch.isalpha()
    return "".join(out)

def normalize_phone(phone):
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("380") and len(digits) == 12:
        normalized = "+" + digits
    elif digits.startswith("0") and len(digits) == 10:
        normalized = "+38" + digits
    elif len(digits) == 9:
        normalized = "+380" + digits
    else:
        raise ValueError("Not a recognizable Ukrainian phone number")
    return {
        "input": phone,
        "e164": normalized,
        "national": "0" + normalized[-9:],
        "country_code": "380",
        "valid_format": True,
    }

def validate_iban(raw):
    iban = re.sub(r"\s+", "", raw).upper()
    if not re.fullmatch(r"UA\d{27}", iban):
        return {"iban": iban, "valid": False, "reason": "UA IBAN must be 29 characters: UA + 27 digits"}
    rearranged = iban[4:] + iban[:4]
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    remainder = 0
    for i in range(0, len(numeric), 7):
        remainder = int(str(remainder) + numeric[i:i+7]) % 97
    return {"iban": iban, "valid": remainder == 1, "country": "UA", "checksum_ok": remainder == 1}

def slugify(text):
    txt = transliterate_word(text).lower()
    txt = unicodedata.normalize("NFKD", txt)
    txt = re.sub(r"[^a-z0-9]+", "-", txt)
    return re.sub(r"-+", "-", txt).strip("-")

def clean_text(text):
    txt = text.replace("\u00a0", " ").replace("’", "'").replace("`", "'")
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r" *\n *", "\n", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()

DOCS = """<!doctype html>
<html><head><meta charset="utf-8"><title>Ukraine Utility API</title>
<style>body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:900px;margin:40px auto;padding:0 20px}code,pre{background:#f3f3f3;padding:4px 7px;border-radius:6px}pre{padding:15px;overflow:auto}.ok{color:#16803c}</style></head>
<body><h1>Ukraine Utility API</h1><p class="ok">● API is running</p>
<h2>Endpoints</h2>
<ul>
<li>POST <code>/phone/normalize</code> — {"phone":"067 123 45 67"}</li>
<li>POST <code>/iban/validate</code> — {"iban":"UA..."}</li>
<li>POST <code>/text/transliterate</code> — {"text":"Київ"}</li>
<li>POST <code>/text/slugify</code> — {"text":"Привіт Україно"}</li>
<li>POST <code>/text/clean</code> — {"text":"some text"}</li>
<li>GET <code>/health</code></li>
</ul>
<h2>Test</h2><pre>curl -X POST http://127.0.0.1:8000/phone/normalize \
-H "Content-Type: application/json" \
-d '{"phone":"067 123 45 67"}'</pre>
</body></html>"""

class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/docs"):
            body = DOCS.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/health":
            self.send_json({"ok": True})
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")

            if self.path == "/phone/normalize":
                result = normalize_phone(payload.get("phone", ""))
            elif self.path == "/iban/validate":
                result = validate_iban(payload.get("iban", ""))
            elif self.path == "/text/transliterate":
                text = payload.get("text", "")
                result = {"input": text, "result": transliterate_word(text)}
            elif self.path == "/text/slugify":
                text = payload.get("text", "")
                result = {"input": text, "slug": slugify(text)}
            elif self.path == "/text/clean":
                text = payload.get("text", "")
                result = {"input": text, "result": clean_text(text)}
            else:
                return self.send_json({"error": "Not found"}, 404)

            self.send_json(result)
        except ValueError as e:
            self.send_json({"error": str(e)}, 400)
        except Exception as e:
            self.send_json({"error": str(e)}, 500)

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))

if __name__ == "__main__":
    print(f"Ukraine Utility API running at http://{HOST}:{PORT}")
    print(f"Docs: http://{HOST}:{PORT}/docs")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
