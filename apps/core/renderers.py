from rest_framework.renderers import JSONRenderer


class StandardJSONRenderer(JSONRenderer):
    """
    Custom renderer that wraps all successful responses in standard format:
    {
        "success": true,
        "message": "",
        "data": {},
        "errors": null
    }
    """

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = renderer_context.get("response") if renderer_context else None

        if response and response.status_code >= 400:
            # Error responses are already formatted by the exception handler
            return super().render(data, accepted_media_type, renderer_context)

        # Wrap successful responses
        if isinstance(data, dict) and "success" in data:
            # Already formatted
            return super().render(data, accepted_media_type, renderer_context)

        wrapped_data = {
            "success": True,
            "message": "",
            "data": data,
            "errors": None,
        }

        return super().render(wrapped_data, accepted_media_type, renderer_context)
