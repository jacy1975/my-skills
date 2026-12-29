"""Original 1122 × 56.823 viewBox. Only the pixel envelope is rounded."""
from fractions import Fraction
from math import ceil


def footer_geometry(width):
    """Return (true vector height in px, reserved rows). No float rounding in ceil."""
    if type(width) is not int or width < 1:
        raise ValueError('Canvas width must be a positive integer')
    height = width * Fraction('56.823') / 1122
    return float(height), ceil(height)
