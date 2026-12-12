# SPDX-License-Identifier: MIT
"""Sample a continuous pointer-speed model for the built-in display.

Independent model informed by Apple's public IOHIDFamily acceleration
documentation and this machine's observed report properties. See README.
"""
from base64 import b32decode, b32encode
from binascii import crc_hqx
from dataclasses import dataclass
import math
import re


def require(condition, why):
    if not condition:
        raise ValueError(why)


@dataclass(frozen=True)
class Response:
    low: float
    second: float
    third: float
    knee: float
    tail: float

    def __post_init__(self):
        require(0.4 <= self.low <= 1.8 and 0 <= self.second <= 1.4 and
                0 <= self.third <= 0.5 and 2 <= self.knee <= 12 and
                self.knee < self.tail <= 32, 'Unsupported pointer response')

    def encode(self):
        # A short owner-only tuning code. No binary data or identifier.
        body = bytes(round(v * s) for v, s in zip(
            (self.low, self.second, self.third, self.knee, self.tail), (100, 100, 100, 10, 1)))
        check = crc_hqx(body, 0xffff) % 256
        code = b32encode(body + bytes([check])).decode().strip('=')
        return code[:5] + '-' + code[5:]

    @classmethod
    def decode(cls, code):
        text = code.strip().upper().replace('-', '')
        require(re.fullmatch('[A-Z2-7]{10}', text), 'Check the response code')
        data = b32decode(text + '======')
        require(crc_hqx(data[:5], 0xffff) % 256 == data[5], 'Response code checksum failed')
        a, b, c, d, e, _ = data
        response = cls(a / 100, b / 100, c / 100, d / 10, e)
        require(response.encode().replace('-', '') == text, 'Noncanonical response code')
        return response

    def velocity(self, speed):
        """Ideal logical points/ms from finger mm/s at a steady 120 Hz.

        Smooth the subcount and between-report discontinuities when resampling.
        Device resolution cancels for steady speeds expressed in physical units.
        """
        require(math.isfinite(speed) and speed >= 0, 'Invalid speed')
        normalized = speed / 25.4 * (67 / 120)
        x = min(normalized, self.knee)
        y = x * (self.low + x * (self.second**2 + x * self.third**3))
        if normalized > self.knee:
            slope = self.low + x * (2 * self.second**2 + 3 * x * self.third**3)
            y += slope * (min(normalized, self.tail) - x)
            if normalized > self.tail:
                y = math.sqrt(y * (y + 2 * slope * (normalized - self.tail)))
        return y * (96 / 67) * (120 / 1000)

    def custom(self, counts_mm, width):
        """Return libinput motion and scroll points for Hyprland's Lua parser."""
        require(50 <= counts_mm <= 160 and 1200 <= width <= 2400, 'Unexpected device scale')
        # Fit the precision region first. libinput continues the last segment
        # linearly, so place both final samples past the first tangent.
        step_mm = max(5.25, math.ceil(4 * self.knee * 25.4 * 120 / (67 * 62)) / 4)
        step = step_mm * counts_mm / 1000
        points = [self.velocity(i * step_mm) * width / 1728 for i in range(64)]
        require(all(0 < (y - x) / step < 1.5 for x, y in zip(points, points[1:])),
                'Unbounded model slope')
        # Reject shapes for which the straight extension would badly miss
        # the square-root region. This tests the fit, not physical accuracy.
        for speed in range(8, 1009):
            slot = speed / step_mm
            k = min(62, int(slot))
            value = points[k] + (slot-k) * (points[k+1] - points[k])
            expected = self.velocity(speed) * width / 1728
            require(abs(value / expected - 1) < .05, 'Inadequate model fit')
        motion = 'custom ' + ' '.join(f'{v:.7f}' for v in [step, *points])
        # libinput custom profiles use identity by default. Approximate the
        # standard two-finger filter before Hyprland applies its own factor.
        scroll = 0.9 * 0.2968 * 1000 / (25.4 * counts_mm)
        return motion, f'1 0 {scroll:.7f}'
