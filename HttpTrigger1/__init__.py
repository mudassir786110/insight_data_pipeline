import azure.functions as func
from modules.callable import final  # agar aap modules use kar rahe ho

def main(req: func.HttpRequest) -> func.HttpResponse:
    final()
    return func.HttpResponse("✅ Function executed successfully", status_code=200)
