 
import os
import base64
import msal
import requests

import yaml

# ==========================
# 🔐 Load ENV from env.yaml
# ==========================
def load_env_config(file_path="env.yaml"):
    with open(file_path, "r") as f:
        config = yaml.safe_load(f)
    return config

env = load_env_config()

CLIENT_ID = env.get("CLIENT_ID")
TENANT_ID = env.get("TENANT_ID")
REFRESH_TOKEN = env.get("REFRESH_TOKEN")
ACCESS_TOKEN = env.get("ACCESS_TOKEN")
USERNAME = env.get("USERNAME")

 
 
AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"
SCOPES = ["Files.ReadWrite.All", "Sites.Read.All", "User.Read"]
 
 

def get_access_token():
    app = msal.PublicClientApplication(
        CLIENT_ID,
        authority=f"https://login.microsoftonline.com/{TENANT_ID}"
    )

    # Aap ke env.yaml me jo REFRESH_TOKEN hai usi se naya access token banega
    result = app.acquire_token_by_refresh_token(
        REFRESH_TOKEN,
        scopes=["Files.ReadWrite.All", "Sites.Read.All", "User.Read"]
    )

    if "access_token" in result:
        print("✅ New access token acquired")
        return result["access_token"]
    else:
        print("❌ Failed to acquire access token:", result.get("error_description"))
        return None


# ==========================
# 🌐 Resolve Shared Link
# ==========================
def get_driveitem_from_share_url(headers, share_url):
    b = base64.b64encode(share_url.encode("utf-8")).decode("utf-8")
    b = b.rstrip("=").replace("/", "_").replace("+", "-")
    share_token = "u!" + b
    endpoint = f"https://graph.microsoft.com/v1.0/shares/{share_token}/driveItem"
    resp = requests.get(endpoint, headers=headers)
    if resp.status_code != 200:
        print("❌ Error fetching share:", resp.status_code, resp.text)
        return None
    return resp.json()

# ==========================
# 💾 Replace File Function
# ==========================
def replace_file_on_onedrive(headers, drive_id, folder_path, local_file_path):
    """
    Replaces or uploads a file to OneDrive/SharePoint.
    If the file already exists, it is overwritten.
    """
    file_name = os.path.basename(local_file_path)
    upload_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/root:/{folder_path}/{file_name}:/content"

    try:
        with open(local_file_path, "rb") as f:
            resp = requests.put(upload_url, headers=headers, data=f)

        if resp.status_code in [200, 201]:
            print(f"✅ Successfully replaced or uploaded: {file_name}")
        else:
            print(f"❌ Failed to replace {file_name}: {resp.status_code} | {resp.text}")

    except FileNotFoundError:
        print(f"⚠️ File not found locally: {local_file_path}")
    except Exception as e:
        print(f"❌ Unexpected error replacing file {file_name}: {e}")

# ==========================
# 🚀 Main Drive Function
# ==========================
def main_drive(share_links, upload_file=None, folder_path=""):
    token = get_access_token()
    headers = {"Authorization": f"Bearer {token}"}

    for link in share_links:
        print(f"\n🔗 Resolving: {link}")
        info = get_driveitem_from_share_url(headers, link)
        if info:
            drive_id = info.get("parentReference", {}).get("driveId")
            name = info.get("name")
            target_folder = folder_path or name
            print(f"✅ Shared folder resolved: {name} | Drive ID: {drive_id}\n")

            if upload_file:
                replace_file_on_onedrive(headers, drive_id, target_folder, upload_file)
        else:
            print("❌ Could not resolve shared folder from link.")
