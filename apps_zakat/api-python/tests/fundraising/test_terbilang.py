import pytest

from app.shared.terbilang import terbilang


@pytest.mark.parametrize("n,expected", [
    (0, "nol rupiah"),
    (11, "sebelas rupiah"),
    (100, "seratus rupiah"),
    (1000, "seribu rupiah"),
    (2000, "dua ribu rupiah"),
    (15500, "lima belas ribu lima ratus rupiah"),
    (1_250_000, "satu juta dua ratus lima puluh ribu rupiah"),
    (1_000_000_000, "satu miliar rupiah"),
])
def test_terbilang(n, expected):
    assert terbilang(n) == expected


def test_negative_rejected():
    with pytest.raises(ValueError):
        terbilang(-1)
