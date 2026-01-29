"""Phone number normalization utilities."""

import re
from typing import Optional


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    """
    Normalize phone number to standard format.
    
    Removes all non-digit characters and returns last 10 digits.
    This handles various formats like:
    - +919876543210
    - 9876543210
    - (987) 654-3210
    - 987-654-3210
    
    Args:
        phone: Raw phone number string
    
    Returns:
        Normalized phone number (last 10 digits) or None if input is None/invalid
    Examples:
        >>> normalize_phone("+919876543210")
        "9876543210"
        >>> normalize_phone("(987) 654-3210")
        "9876543210"
        >>> normalize_phone("987-654-3210")
        "9876543210"
    """
    if not phone or not isinstance(phone, str):
        return None
    
    # Remove all non-digit characters
    digits_only = re.sub(r'[^\d]', '', phone)
    
    # Return last 10 digits (handles country codes)
    if len(digits_only) >= 10:
        return digits_only[-10:]
    
    # If less than 10 digits, return as-is (might be invalid but let validation handle it)
    return digits_only if digits_only else None
