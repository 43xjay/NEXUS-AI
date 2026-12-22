"""Read only chosen candle CSV members from the official Kraken quarterly archives."""

import hashlib
import io
import json
import time
from pathlib import Path
from zipfile import ZipFile

import httpx

TARGET = Path(".runtime/kraken")
BASE = "https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_2026Q{}.zip"


class Ranged(io.RawIOBase):
    def __init__(self, url, client):
        self.client = client
        self.url = url
        self.pos = 0
        self.start = 0
        self.cache = b""
        self.total = int(client.head(url).raise_for_status().headers["content-length"])

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = [0, self.pos, self.total][whence] + offset
        return self.pos

    def read(self, count=-1):
        stop = self.total if count < 0 else min(self.pos + count, self.total)
        if self.pos >= stop:
            return b""
        if not (self.start <= self.pos and stop <= self.start + len(self.cache)):
            lo = max(0, stop - 1500000) if stop == self.total else self.pos
            hi = min(self.total, max(lo + 65536, stop))
            if hi - lo > 9000000:
                raise ValueError("Oversized member")
            for attempt in range(4):
                try:
                    with self.client.stream(
                        "GET", self.url, headers={"Range": f"bytes={lo}-{hi - 1}"}
                    ) as resp:
                        resp.raise_for_status()
                        if (
                            resp.status_code != 206
                            or resp.headers["content-range"]
                            != f"bytes {lo}-{hi - 1}/{self.total}"
                        ):
                            raise ValueError("Expected a byte range")
                        self.cache = resp.read()
                        if len(self.cache) != hi - lo:
                            raise ValueError("Incomplete download")
                        self.start = lo
                    break
                except httpx.HTTPError:
                    if attempt == 3:
                        raise
                    time.sleep(2**attempt)
        buf = self.cache[self.pos - self.start : stop - self.start]
        self.pos = stop
        return buf


if __name__ == "__main__":
    TARGET.mkdir(parents=True, exist_ok=True)
    refs = []
    with httpx.Client(timeout=40) as client:
        for quarter in [1, 2, 3]:
            url = BASE.format(quarter)
            with ZipFile(Ranged(url, client)) as archive:
                for sym, alias in [
                    ("BTC", "XBT"),
                    ("ETH", "ETH"),
                    ("SOL", "SOL"),
                    ("XRP", "XRP"),
                    ("ADA", "ADA"),
                    ("DOGE", "XDG"),
                ]:
                    files = [
                        m
                        for m in archive.infolist()
                        if Path(m.filename).name
                        in {alias + "USD_1.csv", sym + "USD_1.csv"}
                    ]
                    if len(files) != 1 or files[0].file_size > 22000000:
                        raise ValueError("Unexpected archive layout")
                    data = archive.read(files[0])
                    print(quarter, sym, len(data), data[:100], data[-100:], flush=True)
                    name = f"{sym}-{quarter}.csv"
                    (TARGET / name).write_bytes(data)
                    refs.append(
                        {
                            "url": url,
                            "member": files[0].filename,
                            "file": name,
                            "sha256": hashlib.sha256(data).hexdigest(),
                        }
                    )
    (TARGET / "sources.json").write_text(json.dumps(refs, indent=2))
