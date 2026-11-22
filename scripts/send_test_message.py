"""Fake an incoming WhatsApp message (no Meta needed).
Usage: python scripts/send_test_message.py "Hi" --slug test-consultancy --phone-id TEST123 [--from 9779800000000] [--name "Test Student"]
Extra flags: --msg-id ID (re-send the same id to test dedupe), --type reaction|image|... (non-text event),
--bad-sig (send a wrong signature; expect 403).
Env: TEST_APP_SECRET (the business's Meta app secret), MSG_ID (same as --msg-id), BASE_URL."""
import argparse, hashlib, hmac, json, os, time
import requests
from dotenv import load_dotenv

load_dotenv()
p = argparse.ArgumentParser()
p.add_argument("text", nargs="*")
p.add_argument("--slug", required=True, help="the business slug, as printed by create_business")
p.add_argument("--phone-id", default=os.getenv("PHONE_NUMBER_ID", "TEST123"))
p.add_argument("--from", dest="sender", default="9779800000000")
p.add_argument("--name", default="Test Student")
p.add_argument("--msg-id", default=os.getenv("MSG_ID"))
p.add_argument("--type", dest="mtype", default="text")
p.add_argument("--bad-sig", action="store_true")
a = p.parse_args()
if not os.getenv("TEST_APP_SECRET"):
    raise SystemExit("Set TEST_APP_SECRET to the business's Meta app secret (the one you gave create_business --app-secret).")

text = " ".join(a.text) or "Hi, I want to study in Australia"
payload = {"entry": [{"changes": [{"field": "messages", "value": {
    "metadata": {"phone_number_id": a.phone_id},
    "contacts": [{"wa_id": a.sender, "profile": {"name": a.name}}],
    "messages": [{"from": a.sender, "id": a.msg_id or f"wamid.{time.time_ns()}", "type": a.mtype,
                  **({"text": {"body": text}} if a.mtype == "text" else {})}],
}}]}]}
body = json.dumps(payload).encode()
secret = "wrong-secret" if a.bad_sig else os.environ["TEST_APP_SECRET"]
sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
r = requests.post(os.getenv("BASE_URL", "http://127.0.0.1:8000") + f"/webhook/{a.slug}/", data=body,
                  headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})
print(f"phone_id={a.phone_id} msg_id={payload['entry'][0]['changes'][0]['value']['messages'][0]['id']} ->",
      r.status_code, r.text)