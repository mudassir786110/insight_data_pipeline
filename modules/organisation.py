# ==============================
#  Organisations Extraction Script with Linked Contacts Count + Parallel Follow
# ==============================
import time
import requests
from requests.auth import HTTPBasicAuth
from requests.exceptions import ChunkedEncodingError, ConnectionError, Timeout
import pandas as pd
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed

import yaml

# ==========================
# 🔐 Load ENV from env.yaml
# ==========================
def load_env_config(file_path="env.yaml"):
    with open(file_path, "r") as f:
        config = yaml.safe_load(f)
    return config

env = load_env_config()
API_KEY = env.get("INSIGHTLY_API_KEY")

BASE_URL = "https://api.na1.insightly.com/v3.1"
auth = HTTPBasicAuth(API_KEY, "")

# ==============================
#  Helper: Safe GET with exponential backoff
# ==============================
def safe_get(url, params=None, max_retries=5, timeout=60):
    backoff = 2
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, auth=auth, params=params, timeout=timeout)
            resp.raise_for_status()
            return resp
        except (ChunkedEncodingError, ConnectionError, Timeout) as e:
            wait_time = backoff ** attempt
            print(f"⚠️  Network error on attempt {attempt+1}/{max_retries}: {e}")
            if attempt < max_retries - 1:
                print(f"⏳ Retrying in {wait_time} seconds...")
                time.sleep(wait_time)
            else:
                print(f"❌ Max retries reached. Skipping URL: {url}")
                return None
        except requests.HTTPError as e:
            print(f"❌ HTTP error: {e}")
            return None
    return None

# ==============================
#  Fetch all Organisations
# ==============================
def fetch_organisations():
    orgs = []
    skip = 0
    top = 500
    while True:
        params = {"skip": skip, "top": top}
        resp = safe_get(f"{BASE_URL}/Organisations", params=params)
        if not resp:
            break
        data = resp.json()
        if not data:
            break
        orgs.extend(data)
        skip += top
        print(f"✅ Organisations fetched so far: {len(orgs)}")
    return orgs

# ==============================
#  Get Focus Organization Status for one org
# ==============================
def get_follow_status(org_id):
    resp = safe_get(f"{BASE_URL}/Organisations/{org_id}/Follow")
    if resp:
        return resp.json().get("FOLLOWING", False)
    return False

# ==============================
#  Fetch follow status in parallel
# ==============================
def fetch_all_follows(orgs, max_workers=20):
    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_id = {executor.submit(get_follow_status, org["ORGANISATION_ID"]): org["ORGANISATION_ID"] for org in orgs}
        for future in as_completed(future_to_id):
            org_id = future_to_id[future]
            try:
                results[org_id] = future.result()
            except Exception as e:
                print(f"❌ Error fetching follow status for {org_id}: {e}")
                results[org_id] = False
    return results

# ==============================
#  Utility: Clean text
# ==============================
def clean_text(value):
    if isinstance(value, str):
        return value.replace("\r", " ").replace("\n", " ").strip()
    return value

# ==============================
#  Transform API data to CSV rows
# ==============================
def transform_organisations(orgs, follow_statuses):
    rows = []
    for org in orgs:
        cf = {c["FIELD_NAME"]: c.get("FIELD_VALUE") for c in org.get("CUSTOMFIELDS", [])}
        linked_contacts_count = sum(1 for l in org.get("LINKS", []) if l.get("LINK_OBJECT_NAME") == "Contact")
        org_id = org.get("ORGANISATION_ID")
        focus_org = follow_statuses.get(org_id, False)

        rows.append({
            "Organization ID": org_id,
            "Organization Name": clean_text(org.get("ORGANISATION_NAME", "")),
            "Date Created": org.get("DATE_CREATED_UTC"),
            "Linked Contacts Count": linked_contacts_count,
            "Focus Organization": focus_org,
            "Call Frequency": cf.get("Call_Frequency__c", ""),
            "Industry": cf.get("Industry__c", ""),
            "Region": cf.get("Region__c", ""),
            "Customer Type": cf.get("Sales_Methodology_Type__c", ""),
            "Organization Type": cf.get("Organization_Type__c", ""),
            "Billing Country": org.get("ADDRESS_BILLING_COUNTRY", ""),
            "Organization Name Clean": clean_text(org.get("ORGANISATION_NAME", "")).lower(),
            "DateOnlyCheck": org.get("DATE_CREATED_UTC", "").split(" ")[0] if org.get("DATE_CREATED_UTC") else "",
            "Cumulative Active Focus Org": ""
        })
    return rows

 

# ==============================
#  Main Execution Function
# ==============================
def main_organisation():
    print("🚀 Starting Organisation export process...")
    organisations = fetch_organisations()

    # ✅ Check if there are any organisations
    if not organisations:
        print("⚠️ No organisations found. Skipping export.")
        return None

    print("🚀 Fetching Focus Organization status in parallel...")
    follow_statuses = fetch_all_follows(organisations, max_workers=20)

    rows = transform_organisations(organisations, follow_statuses)

    # ✅ Double-check after transformation
    if not rows:
        print("⚠️ No transformed data for organisations. Skipping export.")
        return None

    output_file = "organisations.xlsx"
    df = pd.DataFrame(rows)
    df.to_excel(
        output_file,
        index=False,
        engine="openpyxl"
    )
    print(f"💾 Exported {len(rows)} organisations to {output_file} ✅")
    return output_file


 