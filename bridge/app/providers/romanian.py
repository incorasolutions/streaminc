"""Romanian subtitle sites: RegieLive, Titrari.ro, Subtitrari-noi.ro (websites) and Subs.ro (official API).

How these sites are queried was learned from the GPL-2 Kodi add-ons by "Sarsailă"
(repository.sarsaila: service.subtitles.regielive / titrariro / subtitrarinoiro / subsro).
This is an independent implementation for the Streaminc bridge.

The website-based providers read normal search pages, exactly like a browser. They run on your
own server (home connection), which these sites accept; some of them block data-center IPs.
"""
from __future__ import annotations

import html
import re
from urllib.parse import quote_plus

from .base import Found, Provider, Query

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0"


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _imdb_num(imdb: str) -> int | None:
    m = re.search(r"(\d+)", imdb or "")
    return int(m.group(1)) if m else None


def _norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _season_ok(text: str, season: int | None) -> bool:
    """For series: keep subtitles that mention this season (or don't mention any season)."""
    if season is None:
        return True
    seasons = {int(x) for x in re.findall(r"(?:sezonul|season|sezon)\s*0*(\d{1,2})", text, re.I)}
    seasons |= {int(x) for x in re.findall(r"\bs0*(\d{1,2})(?:e\d{1,3})?\b", text, re.I)}
    return not seasons or season in seasons


# ---------------------------------------------------------------- Titrari.ro

class TitrariRo(Provider):
    name = "Titrari.ro"
    BASE = "https://www.titrari.ro"

    async def search(self, q: Query) -> list[Found]:
        if not q.title:
            return []
        url = f"{self.BASE}/index.php?page=cautare&z1=0&z2={quote_plus(q.title)}&z3=1&z4=1"
        r = await self.http.get(url, headers={"User-Agent": UA, "Referer": self.BASE + "/"})
        if r.status_code != 200:
            return []
        page = r.content.decode("utf-8", "replace")
        want = _imdb_num(q.imdb_id)
        out = []
        # Each result starts with the title link; z5 is the IMDb number.
        blocks = re.split(r"<h1><a style=color:black href=index\.php\?page=cautamainaltaparte", page)[1:]
        for b in blocks:
            m_imdb = re.search(r"z5=(\d+)>(.*?)</a>", b, re.S)
            m_id = re.search(r"get\.php\?id=(\d+)", b)
            if not (m_imdb and m_id):
                continue
            if want and int(m_imdb.group(1)) != want:
                continue
            title = _clean(m_imdb.group(2))
            tr = re.search(r"Traducator:\s*<b>(.*?)</b>", b, re.S)
            comment = re.search(r"class=comment width=100%>(.*?)</td>", b, re.S)
            text = " ".join(x for x in (title, _clean(comment.group(1)) if comment else "") if x)
            if q.kind == "series" and not _season_ok(text, q.season):
                continue
            label = text + (f" · {_clean(tr.group(1))}" if tr else "")
            out.append(Found(url=f"{self.BASE}/get.php?id={m_id.group(1)}", lang="ro", label=label,
                             extra={"referer": url}))
        return out

    async def download(self, item: Found) -> bytes:
        r = await self.http.get(item.url, headers={"User-Agent": UA, "Referer": item.extra.get("referer", self.BASE)})
        r.raise_for_status()
        return r.content


# ---------------------------------------------------------------- Subtitrari-noi.ro

class SubtitrariNoi(Provider):
    name = "Subtitrari-noi.ro"
    BASE = "https://www.subtitrari-noi.ro"

    async def search(self, q: Query) -> list[Found]:
        if not q.title:
            return []
        r = await self.http.post(
            f"{self.BASE}/paginare_filme.php",
            data={"search_q": "1", "query_q": q.title, "cautare": q.title, "tip": "2",
                  "an": "Toti anii", "gen": "Toate"},
            headers={"User-Agent": UA, "X-Requested-With": "XMLHttpRequest",
                     "Origin": self.BASE, "Referer": self.BASE + "/"},
        )
        if r.status_code != 200:
            return []
        page = r.content.decode("utf-8", "replace")
        want = _imdb_num(q.imdb_id)
        out = []
        for b in page.split('<div id="content-main">')[1:]:
            title = re.search(r"<a [^>]*href='[^']*movie_details[^']*'>(.*?)</a>", b, re.S)
            dl = re.search(r'class="buton"><a href="([^"]+)"', b)
            imdb = re.search(r"imdb\.com/title/(tt\d+)", b)
            if not (title and dl):
                continue
            if want and imdb and _imdb_num(imdb.group(1)) != want:
                continue
            if want and not imdb:
                continue
            tr = re.search(r"<p>Traducator:(.*?)</p>", b, re.S)
            release = re.search(r'font-style:italic[^>]*>(.*?)</div>', b, re.S)
            text = " ".join(x for x in (_clean(title.group(1)), _clean(release.group(1)) if release else "") if x)
            if q.kind == "series" and not _season_ok(text, q.season):
                continue
            label = text + (f" · {_clean(tr.group(1))}" if tr else "")
            out.append(Found(url=f"{self.BASE}/{dl.group(1).lstrip('/')}", lang="ro", label=label[:200]))
        return out

    async def download(self, item: Found) -> bytes:
        r = await self.http.get(item.url, headers={"User-Agent": UA, "Referer": self.BASE + "/"})
        r.raise_for_status()
        return r.content


# ---------------------------------------------------------------- RegieLive (website)

class RegieLive(Provider):
    name = "RegieLive"
    BASE = "https://subtitrari.regielive.ro"

    async def _get(self, url: str, referer: str | None = None) -> str:
        r = await self.http.get(url, headers={"User-Agent": UA, "Referer": referer or self.BASE + "/"})
        r.raise_for_status()
        return r.content.decode("utf-8", "replace")

    async def search(self, q: Query) -> list[Found]:
        if not q.title:
            return []
        page = await self._get(f"{self.BASE}/cauta.html?s={quote_plus(q.title)}")
        # Results: link + poster alt text (title) + a tag with the year.
        results = re.findall(r'"imagine">.*?href="([^"]+)".*?<img[^>]*alt="([^"]*)".*?tag-[^"]*">\s*(\d{4})?', page, re.S)
        if not results:
            return []
        want = _norm_title(q.title)

        def split(alt: str) -> tuple[str, int | None]:
            # alt text looks like "The Matrix (1999)"
            m = re.match(r"(.*?)\s*\((\d{4})\)\s*$", alt)
            return (_norm_title(m.group(1)), int(m.group(2))) if m else (_norm_title(alt), None)

        def score(r):
            t, y = split(r[1])
            y = y or (int(r[2]) if r[2] else None)
            s = 3 if t == want else (1 if want and (want in t or t in want) else 0)
            if q.year and y:
                s += 2 if abs(y - q.year) <= 1 else -1
            return s

        best = max(results, key=score)
        if score(best) == 0:
            return []
        link = best[0] if best[0].startswith("http") else self.BASE + "/" + best[0].lstrip("/")
        if q.kind == "series" and q.season:
            link = link.rstrip("/") + f"/sezonul-{q.season}/"
        page = await self._get(link)
        items = re.findall(r'<li class="subtitrare.*?id="[^"]*"[^>]*>(.*?)<.*?href="([^"]*descarca[^"]*)"', page, re.S)
        out = []
        for name, href in items:
            name = _clean(name)
            if q.kind == "series" and q.episode:
                ep = re.compile(rf"s0*{q.season}\s*e0*{q.episode}(?!\d)|\b0*{q.season}x0*{q.episode}(?!\d)", re.I)
                if re.search(r"s\d{1,2}\s*e\d{1,3}|\d{1,2}x\d{2}", name, re.I) and not ep.search(name):
                    continue
            url = href if href.startswith("http") else self.BASE + "/" + href.lstrip("/")
            out.append(Found(url=url, lang="ro", label=name or best[1], extra={"referer": link}))
        return out

    async def download(self, item: Found) -> bytes:
        # The add-on downloads the zip by turning ".../descarca-123.html" into ".../descarca-123.zip".
        url = re.sub(r"\.html?$", ".zip", item.url.replace("download", "descarca"))
        r = await self.http.get(url, headers={"User-Agent": UA, "Referer": item.extra.get("referer", self.BASE)})
        r.raise_for_status()
        return r.content


# ---------------------------------------------------------------- Subs.ro (official API, needs a free key)

class SubsRo(Provider):
    name = "Subs.ro"
    API = "https://api.subs.ro/v1.0"

    def __init__(self, http, api_key: str):
        super().__init__(http)
        self.key = api_key

    def _headers(self) -> dict:
        return {"X-Subs-Api-Key": self.key, "User-Agent": "Streaminc/2"}

    async def search(self, q: Query) -> list[Found]:
        if not q.imdb_id:
            return []
        r = await self.http.get(f"{self.API}/search/imdbid/{q.imdb_id}", headers=self._headers())
        if r.status_code != 200:
            return []
        out = []
        for it in r.json().get("items") or []:
            text = " ".join(x for x in (it.get("title"), _clean(it.get("description") or "")) if x)
            if q.kind == "series" and not _season_ok(text, q.season):
                continue
            label = text + (f" · {it['translator']}" if it.get("translator") else "")
            out.append(Found(url=it.get("downloadLink") or f"{self.API}/subtitle/{it['id']}/download",
                             lang=it.get("language") or "ro", label=label[:200]))
        return out

    async def download(self, item: Found) -> bytes:
        r = await self.http.get(item.url, headers=self._headers(), follow_redirects=True)
        r.raise_for_status()
        return r.content
