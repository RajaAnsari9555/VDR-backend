def get_client_ip(request):
    """Get client IP address, proxy-aware."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0].strip()
    else:
        ip = request.META.get("REMOTE_ADDR", "unknown")
    return ip


def get_user_agent(request):
    """Get the user agent string from the request."""
    return request.META.get("HTTP_USER_AGENT", "unknown")
