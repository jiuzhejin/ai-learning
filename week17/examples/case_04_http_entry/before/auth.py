def require_admin(request):
    if not request.is_admin:
        raise PermissionError("admin required")
