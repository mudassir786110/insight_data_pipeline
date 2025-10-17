import time
import requests
from requests.auth import HTTPBasicAuth
from requests.exceptions import ConnectionError, Timeout, ChunkedEncodingError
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
#  Helper: Safe GET with retries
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
            print(f"⚠️ Network error on attempt {attempt+1}/{max_retries}: {e}")
            if attempt < max_retries - 1:
                time.sleep(wait_time)
            else:
                print("❌ Max retries reached. Skipping.")
                return None
        except requests.HTTPError:
            return None
    return None

# ==============================
#  Fetch all Quotations
# ==============================
def fetch_all_quotations():
    quotations = []
    skip = 0
    top = 500
    while True:
        params = {
            "brief": "false",
            "skip": skip,
            "top": top,
            "count_total": "true"
        }
        resp = safe_get(f"{BASE_URL}/Quotation", params=params)
        if not resp:
            break
        data = resp.json()
        if not data:
            break
        quotations.extend(data)
        print(f"✅ Fetched {len(data)} records (total {len(quotations)})")

        total_count = int(resp.headers.get("X-Total-Count", len(quotations)))
        if len(quotations) >= total_count:
            break
        skip += top
    return quotations

# ==============================
#  Parallel Fetch Helpers
# ==============================
def fetch_opportunity(opportunity_id):
    if not opportunity_id:
        return opportunity_id, ""
    url = f"{BASE_URL}/Opportunities/{opportunity_id}"
    resp = safe_get(url)
    if resp and resp.status_code == 200:
        return opportunity_id, resp.json().get("OPPORTUNITY_NAME", "")
    return opportunity_id, ""

def fetch_organisation(organisation_id):
    if not organisation_id:
        return organisation_id, ""
    url = f"{BASE_URL}/Organisations/{organisation_id}"
    resp = safe_get(url)
    if resp and resp.status_code == 200:
        return organisation_id, resp.json().get("ORGANISATION_NAME", "")
    return organisation_id, ""

def fetch_contact(contact_id):
    if not contact_id:
        return contact_id, ""
    url = f"{BASE_URL}/Contacts/{contact_id}"
    resp = safe_get(url)
    if resp and resp.status_code == 200:
        data = resp.json()
        full_name = f'{data.get("FIRST_NAME", "")} {data.get("LAST_NAME", "")}'.strip()
        return contact_id, full_name
    return contact_id, ""

# ==============================
#  Bulk Prefetch (Parallel)
# ==============================
def prefetch_related_data(quotations):
    opp_ids = set()
    org_ids = set()
    contact_ids = set()

    for q in quotations:
        if q.get("OPPORTUNITY_ID"):
            opp_ids.add(q["OPPORTUNITY_ID"])
        if q.get("ORGANISATION_ID"):
            org_ids.add(q["ORGANISATION_ID"])
        for c in q.get("CUSTOMFIELDS", []):
            if c["FIELD_NAME"] == "Sales_Person__c" and c.get("FIELD_VALUE"):
                contact_ids.add(c["FIELD_VALUE"])

    opportunity_cache = {}
    organisation_cache = {}
    contact_cache = {}

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_opportunity, oid): ("opp", oid) for oid in opp_ids}
        futures.update({executor.submit(fetch_organisation, oid): ("org", oid) for oid in org_ids})
        futures.update({executor.submit(fetch_contact, cid): ("contact", cid) for cid in contact_ids})

        for future in as_completed(futures):
            typ, id_ = futures[future]
            try:
                id_val, name_val = future.result()
                if typ == "opp":
                    opportunity_cache[id_val] = name_val
                elif typ == "org":
                    organisation_cache[id_val] = name_val
                elif typ == "contact":
                    contact_cache[id_val] = name_val
            except Exception as e:
                print(f"⚠️ Failed fetching {typ} {id_}: {e}")

    return opportunity_cache, organisation_cache, contact_cache

 
 
def main_quote():
    quotations = fetch_all_quotations()

    if not quotations:   # ✅ handle no records
        print("⚠️ No quotations found. Skipping file generation.")
        return None

    print("⏳ Prefetching related Opportunity, Organisation, and Contact data...")
    opportunity_cache, organisation_cache, contact_cache = prefetch_related_data(quotations)
    print(f"✅ Prefetched {len(opportunity_cache)} opportunities, {len(organisation_cache)} orgs, {len(contact_cache)} contacts")

    rows = []
    for q in quotations:
        cf = {c["FIELD_NAME"]: c.get("FIELD_VALUE") for c in q.get("CUSTOMFIELDS", [])}

        row = {
            "Record ID": q.get("QUOTE_ID"),
            "Quote Number": q.get("QUOTATION_NUMBER"),
            "Status": q.get("QUOTE_STATUS"),
            "Quote Name": q.get("QUOTATION_NAME"),
            "Subtotal": q.get("SUBTOTAL"),
            "Total Price": q.get("TOTAL_PRICE"),
            "Expiration Date": q.get("QUOTATION_EXPIRATION_DATE"),
            "GST %": cf.get("GST_Percentage__c", ""),
            "Tax": cf.get("Tax__c", ""),
            "Grand Total": cf.get("Grand_Total__c", q.get("GRAND_TOTAL", "")),
            "Trade Tariff": cf.get("Trade_Tariff__c", ""),
            "Grand Total w/ Tariff": cf.get("Grand_Total_Tariff__c", ""),
            "MagShield Selling Entity": cf.get("MagShield_Selling_Entity__c", ""),
            "Sales Person": contact_cache.get(cf.get("Sales_Person__c"), ""),
            "Billing Country": q.get("ADDRESS_BILLING_COUNTRY"),
            "Currency": q.get("QUOTATION_CURRENCY_CODE"),
            "Discount": q.get("DISCOUNT"),
            "Organization Name": q.get("ORGANISATION_NAME") or organisation_cache.get(q.get("ORGANISATION_ID"), ""),
            "Organization ID": q.get("ORGANISATION_ID"),
            "Date Created": q.get("DATE_CREATED_UTC"),
            "Date Updated": q.get("DATE_UPDATED_UTC"),
            "Opportunity Name": q.get("OPPORTUNITY_NAME") or opportunity_cache.get(q.get("OPPORTUNITY_ID"), ""),
            "Opportunity ID": q.get("OPPORTUNITY_ID"),
        }
        rows.append(row)

    output_file = "quotes_export.xlsx"
    if rows:  # ✅ only write file if rows exist
        df = pd.DataFrame(rows)
        df.to_excel(output_file, index=False, engine="openpyxl")
        print(f"💾 Exported {len(rows)} quotations to {output_file} ✅")
        return output_file
    else:
        print("⚠️ No rows to export. File will not be created.")
        return None 