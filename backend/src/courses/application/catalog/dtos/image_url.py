from urllib.parse import parse_qsl, urlsplit


def reject_temporary_signed_image_url(value: str | None) -> str | None:
    if value is None:
        return None
    query_keys = {
        key.lower() for key, _ in parse_qsl(urlsplit(value).query, keep_blank_values=True)
    }
    signed_markers = {
        "x-amz-signature",
        "x-goog-signature",
        "signature",
        "sig",
    }
    if query_keys & signed_markers:
        raise ValueError("Temporary signed image URLs cannot be stored")
    return value
