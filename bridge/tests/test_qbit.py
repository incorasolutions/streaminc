import httpx
import pytest

from app.qbit import QbitClient, QbitError


def make(api_key="", user="", handler=None):
    q = QbitClient("http://qb:8080", user, "pw", api_key)
    q._client = httpx.AsyncClient(
        base_url="http://qb:8080/api/v2", headers=q._client.headers,
        transport=httpx.MockTransport(handler),
    )
    return q


async def test_api_key_sent_as_bearer_and_no_login():
    seen = []

    def handler(req):
        seen.append((req.url.path, req.headers.get("authorization")))
        if req.headers.get("authorization") != "Bearer secret":
            return httpx.Response(401)
        return httpx.Response(200, text="v5.2.0")

    q = make(api_key="secret", user="admin", handler=handler)
    assert await q.version() == "v5.2.0"
    assert seen == [("/api/v2/app/version", "Bearer secret")]  # no /auth/login call


async def test_bad_api_key_gives_clear_error():
    q = make(api_key="wrong", handler=lambda req: httpx.Response(401))
    with pytest.raises(QbitError, match="API key"):
        await q.version()


async def test_password_login_still_works():
    def handler(req):
        if req.url.path.endswith("/auth/login"):
            return httpx.Response(200, text="Ok.", headers={"set-cookie": "SID=1; path=/"})
        if req.headers.get("cookie") != "SID=1":
            return httpx.Response(403)
        return httpx.Response(200, text="v5.0.0")

    q = make(user="admin", handler=handler)
    assert await q.version() == "v5.0.0"


async def test_streaming_mode_toggles_once_even_with_stale_info():
    toggles = []

    def handler(req):
        p = req.url.path
        if p.endswith("/torrents/info"):
            # qBittorrent keeps reporting the old value for a while (stale info)
            return httpx.Response(200, json=[{"hash": "abc", "progress": 0.1, "seq_dl": False,
                                              "f_l_piece_prio": True, "state": "downloading"}])
        if "toggle" in p:
            toggles.append(p)
        return httpx.Response(200, text="")

    q = make(api_key="k", handler=handler)
    import asyncio
    await asyncio.gather(*(q.ensure_streaming_mode("ABC", 0) for _ in range(5)))
    await q.ensure_streaming_mode("abc", 0)
    assert toggles == ["/api/v2/torrents/toggleSequentialDownload"]


async def test_ready_from_start_counts_only_contiguous_pieces():
    from app import streaming

    class Q:
        async def piece_states(self, h, max_age=0):
            return [2, 2, 0, 2, 2, 2]  # piece 2 missing

    src = streaming.Source(candidates=[], size=6000, name="a.mkv",
                           torrent=streaming.TorrentPart(hash="h", file_index=0, file_offset=0, piece_size=1000))
    assert await streaming.ready_from_start(Q(), src) == 2000
    src.torrent.file_offset = 1500  # file starts in the middle of piece 1
    assert await streaming.ready_from_start(Q(), src) == 500
