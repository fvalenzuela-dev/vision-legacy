import pytest

from radar_equipo.web import names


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
    assert names.short_person_name(full_name) == expected


@pytest.mark.parametrize(
    ("full_names", "expected"),
    [
        ([], []),
        (["Fernando Andrés Valenzuela Soto", "Ana Gómez"], ["Fernando Valenzuela", "Ana Gómez"]),
        (
            ["Ana María Gómez Soto", "Ana Luisa Gómez Rojas", "Bea Soto"],
            ["Ana María Gómez Soto", "Ana Luisa Gómez Rojas", "Bea Soto"],
        ),
        (["Ana Gómez", "Ana María Gómez Soto"], ["Ana Gómez", "Ana María Gómez Soto"]),
        (["Ana", "Ana Gómez"], ["Ana", "Ana Gómez"]),
        (["Ana", "Ana"], ["Ana", "Ana"]),
        (["  Ana   Gómez ", "Ana  Gómez"], ["Ana Gómez", "Ana Gómez"]),
        (["ANA GÓMEZ", "Ana María Gómez Soto"], ["ANA GÓMEZ", "Ana María Gómez Soto"]),
    ],
)
def test_short_person_labels_use_full_names_only_when_short_names_collide(full_names, expected):
    assert names.short_person_labels(full_names) == expected
