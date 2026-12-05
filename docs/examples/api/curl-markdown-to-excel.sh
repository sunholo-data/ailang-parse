# Markdown to XLSX via the hosted API. The workbook comes back
# base64-encoded inside the JSON (encoding: "base64").
curl -s -X POST https://docparse.ailang.sunholo.com/api/v1/convert \
  -F "filepath=@suppliers.md" \
  -F "target=xlsx" \
  -F "apiKey=$DOCPARSE_API_KEY" > response.json

python3 - <<'PY'
import base64, json
r = json.load(open("response.json"))
if isinstance(r.get("result"), str):  # unwrap the serve-api envelope
    r = json.loads(r["result"])
open(r["filename"], "wb").write(base64.b64decode(r["content"]))
print(r["filename"], r["size_bytes"], "bytes")
PY
