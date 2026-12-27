#!/usr/bin/env python3
"""Second open source: Overture Maps places (Meta, Microsoft, Foursquare), Swiss extract.

Usage: python3 overture.py 2026-12-16.0      -> data/raw/overture_ch.parquet
Only the parts of the world file that touch Switzerland are read (HTTP range requests).
Licence: CDLA-Permissive-2.0 / Apache-2.0 (Foursquare).
"""
import concurrent.futures as cf
import io
import pathlib
import re
import sys
import time

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

BASE = "https://overturemaps-us-west-2.s3.amazonaws.com/"
WEST, SOUTH, EAST, NORTH = 5.95, 45.81, 10.50, 47.82
OUT = pathlib.Path(__file__).parent / "data" / "raw" / "overture_ch.parquet"


class Remote(io.RawIOBase):
    """Read-only file over HTTP range requests, with a small read-ahead."""

    def __init__(self, url, size):
        self.url, self.size, self.pos, self.s = url, size, 0, requests.Session()

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: 0, 1: self.pos, 2: self.size}[whence] + off
        return self.pos

    def read(self, n=-1):
        end = self.size if n is None or n < 0 else min(self.pos + n, self.size)
        if end <= self.pos:
            return b""
        for attempt in range(4):
            try:
                r = self.s.get(self.url, headers={"Range": f"bytes={self.pos}-{end-1}"}, timeout=60)
                r.raise_for_status()
                if len(r.content) == end - self.pos:
                    self.pos = end
                    return r.content
            except requests.RequestException:
                pass
            time.sleep(2 * (attempt + 1))
        raise IOError(f"cannot read {self.url}")

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def groups(pf):
    md, hits = pf.metadata, []
    cols = {md.row_group(0).column(i).path_in_schema: i for i in range(md.num_columns)}
    for g in range(md.num_row_groups):
        st = {k: md.row_group(g).column(cols[f"bbox.{k}"]).statistics for k in ("xmin", "xmax", "ymin", "ymax")}
        if st["xmin"].min <= EAST and st["xmax"].max >= WEST and st["ymin"].min <= NORTH and st["ymax"].max >= SOUTH:
            hits.append(g)
    return hits


def part(key_size):
    url, size = BASE + key_size[0], key_size[1]
    pf = pq.ParquetFile(pa.PythonFile(Remote(url, size), mode="r"))
    want = [c for c in ("id", "names", "categories", "basic_category", "taxonomy", "confidence", "websites", "socials",
                        "emails", "phones", "brand", "addresses", "operating_status", "sources", "bbox")
            if c in pf.schema_arrow.names]
    out, hit = [], groups(pf)
    for g in hit:
        t = pf.read_row_group(g, columns=want)
        b = t["bbox"].combine_chunks()
        x, y = pc.struct_field(b, "xmin"), pc.struct_field(b, "ymin")
        m = pc.and_(pc.and_(pc.greater(x, WEST), pc.less(x, EAST)), pc.and_(pc.greater(y, SOUTH), pc.less(y, NORTH)))
        out.append(t.filter(m))
    n = sum(t.num_rows for t in out)
    print(f"{key_size[0][-60:-40]} groups {len(hit)}/{pf.metadata.num_row_groups}, {n} places", flush=True)
    return out


def main():
    xml = requests.get(BASE, params={"list-type": 2, "prefix": f"release/{sys.argv[1]}/theme=places/"}, timeout=30).text
    files = [(k, int(s)) for k, s in re.findall(r"<Key>([^<]+\.parquet)</Key>.*?<Size>(\d+)</Size>", xml)]
    with cf.ThreadPoolExecutor(8) as ex:
        tabs = [t for ts in ex.map(part, files) for t in ts if t.num_rows]
    t = pa.concat_tables(tabs, promote_options="default")
    pq.write_table(t, OUT, compression="zstd")
    print(t.num_rows, "places ->", OUT)


if __name__ == "__main__":
    main()
