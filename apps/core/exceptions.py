from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    """Custom exception handler that wraps all responses in standard format."""
    response = exception_handler(exc, context)

    if response is not None:
        custom_response_data = {
            "success": False,
            "message": _get_error_message(exc, response),
            "data": None,
            "errors": _get_error_details(response),
        }
        response.data = custom_response_data

    return response


def _get_error_message(exc, response):
    """Extract a human-readable error message."""
    if hasattr(exc, "detail"):
        if isinstance(exc.detail, str):
            return exc.detail
        if isinstance(exc.detail, list):
            return exc.detail[0] if exc.detail else "An error occurred."
        if isinstance(exc.detail, dict):
            # Try to get 'detail' key or first error
            if "detail" in exc.detail:
                return str(exc.detail["detail"])
            for key, value in exc.detail.items():
                if isinstance(value, list) and value:
                    return f"{key}: {value[0]}"
                return f"{key}: {value}"
    return "An error occurred."


def _get_error_details(response):
    """Get structured error details."""
    if isinstance(response.data, dict):
        return response.data
    if isinstance(response.data, list):
        return {"errors": response.data}
    return {"detail": str(response.data)}


class ConflictError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Resource conflict."
    default_code = "conflict"


class StorageQuotaExceeded(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "Organization storage quota exceeded."
    default_code = "quota_exceeded"


class FileTooLarge(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "File size exceeds the maximum allowed size."
    default_code = "file_too_large"


class OTPExpired(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "OTP has expired."
    default_code = "otp_expired"


class OTPInvalid(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Invalid OTP."
    default_code = "otp_invalid"


class MaxOTPAttemptsExceeded(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "Maximum OTP attempts exceeded. Please request a new OTP."
    default_code = "max_otp_attempts"
