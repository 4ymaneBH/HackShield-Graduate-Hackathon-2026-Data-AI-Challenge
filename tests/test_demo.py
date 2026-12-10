from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from vericlaim.demo import PACK, Reviewer, options, render


@contextmanager
def reviewer():
    with ThreadingHTTPServer(("127.0.0.1", 0), Reviewer) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def test_deductible_and_pdf_change_only_the_submitted_copy():
    inputs = [PACK / "claims.json", PACK / "policies.json"]
    original = [file.read_bytes() for file in inputs]
    assert "€1,550.00" in render({})
    with reviewer() as url:
        with urlopen(url + "/?deductible=725.25&pdf=1") as response:
            html = response.read().decode()
        assert "€1,124.75" in html
        assert "Open estimate · page 1" in html
        assert "725.25" in html
        with urlopen(url + "/asset?case=CLM-SYN-001&pdf=1&name=../sample-claim/repair-estimate.pdf") as response:
            assert response.read(5) == b"%PDF-"
        with pytest.raises(HTTPError) as caught:
            urlopen(url + "/asset?name=../contracts/evidence-store.schema.json")
        assert caught.value.code == 404
    assert original == [file.read_bytes() for file in inputs]


@pytest.mark.parametrize("value", ["NaN", "-4", "1000001", "4.123"])
def test_invalid_deductible(value):
    with pytest.raises(ValueError):
        options({"deductible": [value]})


def test_fraud_handoff_and_source_locations():
    html = render({"case": ["CLM-SYN-003"]})
    assert "Fraud review" in html
    assert "reconcile the declaration" in html
    assert "claims.json#/2/estimated_amount_eur" in html


def test_public_photo_pair_can_be_opened_only_for_its_own_case():
    with reviewer() as url:
        with urlopen(url + "/?case=review") as response:
            assert "Reference frame · frame-01.jpg" in response.read().decode()
        with urlopen(url + "/asset?case=review&name=frame-02.jpg") as response:
            assert response.headers["Content-Type"] == "image/jpeg"
        with pytest.raises(HTTPError) as caught:
            urlopen(url + "/asset?case=confirmed&name=frame-02.jpg")
        assert caught.value.code == 404
