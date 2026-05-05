from apps.core.utils import get_client_ip, get_user_agent


class AuditMiddleware:
    """Middleware to attach IP and user agent to requests for audit logging."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = get_client_ip(request)
        request.client_user_agent = get_user_agent(request)
        response = self.get_response(request)
        return response
