from auth import require_admin


@router.get("/reports")
def list_reports(request):
    require_admin(request)
    return {"reports": []}
