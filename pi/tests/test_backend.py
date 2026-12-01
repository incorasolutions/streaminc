import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from streaminc_tv.backend import same_language, version_tuple  # noqa: E402


def test_languages_match_in_every_spelling():
    assert same_language("rus", "ru") and same_language("Russian", "ru") and same_language("ro", "rum")
    assert same_language("RON", "ro") and same_language("eng", "en")
    assert not same_language("eng", "ru") and not same_language("", "ru")


def test_versions():
    assert version_tuple("0.38.1") > version_tuple("0.38.0")
    assert version_tuple("0.38.0") > version_tuple("0.37.10")
    assert version_tuple("0.38.10") > version_tuple("0.38.9")


def test_home_address_gets_the_bridge_port():
    from streaminc_tv.bridge import home_url
    assert home_url("192.168.1.10") == "http://192.168.1.10:8787"
    assert home_url("http://192.168.1.10:9000/") == "http://192.168.1.10:9000"
    assert home_url("nas.local") == "http://nas.local:8787"


def test_streaminc_1_0_versions_sort_after_0_x():
    """From streamincOS 1.0 on: 1.0 plus a counter per section (v. s. t. m. b. os.); always newer than 0.x, and any
    raised counter is newer."""
    from streaminc_tv.backend import version_tuple
    a = "1.0-v0000.s0000.t0000.m0000.b0001.os0000"
    assert version_tuple(a) > version_tuple("0.50.0")
    assert version_tuple("1.0-v0001.s0000.t0000.m0000.b0001.os0000") > version_tuple(a)
    assert version_tuple("1.0-v0000.s0000.t0000.m0000.b0001.os0001") > version_tuple(a)
