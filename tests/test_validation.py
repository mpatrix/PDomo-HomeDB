"""Test della validazione dei valori."""

from __future__ import annotations

import pytest

from custom_components.homedb.validation import ValoreNonValido, normalizza


def c(tipo: str, **kw):
    return {"id": "x", "nome": "X", "tipo": tipo, **kw}


@pytest.mark.parametrize(
    ("campo", "valore", "atteso"),
    [
        (c("testo"), "  ciao  ", "ciao"),
        (c("testo"), 12, "12"),
        (c("testo_lungo"), "riga1\nriga2", "riga1\nriga2"),
        (c("numero"), "1,5", 1.5),
        (c("numero"), "1.234,5", 1234.5),
        (c("numero"), "3", 3),
        (c("numero", min=0, max=4), 2.75, 2.75),
        (c("scelta", opzioni=["LED", "Alogena"]), "led", "LED"),
        (c("scelta_multipla", opzioni=["a", "b", "c"]), "a, c, a", ["a", "c"]),
        (c("si_no"), "sì", True),
        (c("si_no"), "No", False),
        (c("si_no"), True, True),
        (c("data"), "31/12/2024", "2024-12-31"),
        (c("data"), "2024-01-05T10:00:00", "2024-01-05"),
        (c("punto"), "4.98, 1.75", [4.98, 1.75]),
        (c("punto"), "4,98; 1,75", [4.98, 1.75]),
        (c("punto"), [1, 2, 2.5], [1, 2, 2.5]),
        (c("punto"), {"x": 1, "y": 2}, [1, 2]),
        (c("punti"), "1, 2\n3, 4", [[1, 2], [3, 4]]),
        (c("segmenti"), "1, 2, 3.5, 90", [{"posizione": [1, 2], "lunghezza": 3.5, "rotazione": 90}]),
        (c("segmenti"), [{"posizione": [1, 2], "lunghezza": "1,2"}], [{"posizione": [1, 2], "lunghezza": 1.2}]),
        (c("entita"), "Light.Cucina", "light.cucina"),
        (c("colore"), "#FA0", "#ffaa00"),
        (c("colore"), [255, 0, 16], "#ff0010"),
        (c("ip"), " 192.168.1.10 ", "192.168.1.10"),
        (c("ip"), "10.0.0.5/24", "10.0.0.5/24"),
        (c("ip"), "fe80::1", "fe80::1"),
        (c("mac"), "aa-bb-cc-dd-ee-ff", "AA:BB:CC:DD:EE:FF"),
        (c("mac"), "aabbccddeeff", "AA:BB:CC:DD:EE:FF"),
        (c("knx"), "1/2/3, 1/2/4 1.1.10", ["1/2/3", "1/2/4", "1.1.10"]),
        (c("knx"), "31/2047", ["31/2047"]),
        (c("url"), "https://esempio.it/manuale.pdf", "https://esempio.it/manuale.pdf"),
        (c("tag"), "cucina, led, cucina", ["cucina", "led"]),
    ],
)
def test_valori_validi(campo, valore, atteso):
    assert normalizza(campo, valore) == atteso


@pytest.mark.parametrize("valore", [None, "", "   ", [], {}])
def test_vuoto_restituisce_none(valore):
    assert normalizza(c("testo"), valore) is None


@pytest.mark.parametrize(
    ("campo", "valore", "messaggio"),
    [
        (c("numero"), "abc", "numero non valido"),
        (c("numero", min=0, max=4), 5, "maggiore del massimo"),
        (c("numero", min=0.2), 0.1, "minore del minimo"),
        (c("scelta", opzioni=["LED"]), "neon", "non è tra le opzioni"),
        (c("si_no"), "forse", "sì/no"),
        (c("data"), "31/02/2024", "data non valida"),
        (c("punto"), "1", "2 o 3 numeri"),
        (c("entita"), "cucina", "id entità"),
        (c("colore"), "rosso", "colore non valido"),
        (c("ip"), "300.1.1.1", "IP non valido"),
        (c("mac"), "AA:BB", "MAC non valido"),
        (c("knx"), "32/0/0", "KNX non valido"),
        (c("knx"), "1/8/0", "KNX non valido"),
        (c("knx"), "16.0.1", "KNX non valido"),
        (c("url"), "esempio.it", "URL non valido"),
        (c("sconosciuto"), "x", "tipo di campo sconosciuto"),
    ],
)
def test_valori_non_validi_con_messaggio_italiano(campo, valore, messaggio):
    with pytest.raises(ValoreNonValido, match=messaggio):
        normalizza(campo, valore)
