from modules.one_drive import main_drive
from modules.quote import main_quote
from modules.task import main_task
from modules.organisation import main_organisation
from modules.opportunity import main_opportunity
import time
import os

share_links = [
    # "https://magshield.sharepoint.com/:f:/s/Magshield/ErHek_0UZRdCnLmpuWO2GLUB32rd_LdptML0IVuo4GWAwA?e=T9OyZ3",
    "https://magshield-my.sharepoint.com/:f:/p/hussainm/Emqg670lFK5OuYdv5YBNTawBBou1_WCXMnJo3ouz73KZ0g?e=f8GSqP"
]


def upload_if_file_exists(file_path, label):
    """
    Uploads a file to OneDrive if it exists.
    Ensures file_path is valid and the file actually exists before uploading.
    """
    if file_path and os.path.exists(file_path):
        try:
            print(f"📤 Uploading {label}...")
            main_drive(share_links, upload_file=file_path)
            print(f"✅ {label} uploaded successfully.")
            os.remove(file_path)
        except Exception as e:
            print(f"❌ Failed to upload {label}: {e}")
    else:
        print(f"⚠️ {label} file not found or not created. Skipping upload.")


def main():
    quote_file = main_quote()
    upload_if_file_exists(quote_file, "Quote")
    time.sleep(2)  
    organisation_file = main_organisation()
    upload_if_file_exists(organisation_file, "Organisation")
    time.sleep(2)  
    task_file = main_task()
    upload_if_file_exists(task_file, "Task")
    time.sleep(2)  
    opportunity_file = main_opportunity()
    upload_if_file_exists(opportunity_file, "Opportunity")

