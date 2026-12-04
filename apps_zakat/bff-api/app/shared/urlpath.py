"""Helper aman untuk menyisipkan nilai dari client ke path URL internal (api-python/report-api)."""
from urllib.parse import quote


def seg(value: object) -> str:
    """Encode satu segmen path: `/`, `?`, `#`, spasi, dan unicode di-percent-encode.

    Mencegah path param bertipe str memotong query (`%3F`/`%23`) atau menggeser path (`..`, `/`).
    """
    encoded = quote(str(value), safe="")
    # quote() tidak meng-encode "."; segmen yang seluruhnya titik ('.'/'..') dinetralkan
    # agar tidak ditafsirkan sebagai navigasi path oleh server/proxy.
    if encoded and set(encoded) == {"."}:
        return encoded.replace(".", "%2E")
    return encoded
