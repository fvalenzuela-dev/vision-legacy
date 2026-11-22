import pytest

from radar_equipo.web import routes_incidents


@pytest.mark.parametrize(
    ("full_name", "expected"),
    [
        ("", ""),
        ("   ", ""),
        ("Ana", "Ana"),
        ("Ana Gómez", "Ana Gómez"),
        ("Fernando Valenzuela Soto", "Fernando Valenzuela"),
        ("Fernando Andrés Valenzuela Soto", "Fernando Valenzuela"),
        ("Ana María del Pilar Gómez Soto", "Ana Gómez"),
        ("  Fernando   Andrés  Valenzuela   Soto ", "Fernando Valenzuela"),
        ("  Ana   Gómez ", "Ana Gómez"),
    ],
)
def test_short_person_name_keeps_first_and_penultimate_words(full_name, expected):
    assert routes_incidents.short_person_name(full_name) == expected
