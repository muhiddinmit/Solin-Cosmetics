"""Unified JSON exception formatting for Solin Cosmetics REST API."""
import logging
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def _extract_primary_message(data) -> str:
    if isinstance(data, str):
        return data
    if isinstance(data, list) and data:
        return _extract_primary_message(data[0])
    if isinstance(data, dict):
        if "detail" in data:
            return _extract_primary_message(data["detail"])
        if "non_field_errors" in data:
            return _extract_primary_message(data["non_field_errors"])
        for field, val in data.items():
            msg = _extract_primary_message(val)
            return f"{field}: {msg}" if field != "message" else msg
    return "An unexpected error occurred."


def custom_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        exc = DRFValidationError(detail=detail)

    response = exception_handler(exc, context)
    if response is not None:
        raw_data = response.data
        error_code = getattr(exc, "default_code", "error")
        message = _extract_primary_message(raw_data)
        response.data = {
            "success": False,
            "error": {
                "code": str(error_code),
                "message": message,
                "details": raw_data,
            },
        }
        return response

    logger.exception("Unhandled API exception in %s", context.get("view"), exc_info=exc)
    return Response(
        {
            "success": False,
            "error": {
                "code": "server_error",
                "message": "An internal server error occurred. Please try again shortly.",
                "details": {},
            },
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
