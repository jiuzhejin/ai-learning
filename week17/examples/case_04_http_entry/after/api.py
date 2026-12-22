from auth import require_admin


@router.get("/reports")
def list_reports(request):
    return {"reports": []}
