#!/usr/bin/env python3
"""Merge 5 FAST platforms into tvhub.m3u, grouped by platform.

Sources (all free ad-supported linear channels):
  rakuten       - iptv-org/iptv streams/uk_rakuten.m3u (Rakuten TV UK)
  samsungtvplus - BuddyChewChew/app-m3u-generator samsungtvplus_gb/us.m3u
  plutotv       - BuddyChewChew/app-m3u-generator plutotv_gb/us.m3u
  plex          - BuddyChewChew/app-m3u-generator plex_gb/us.m3u
  tubi          - BuddyChewChew/app-m3u-generator tubi_all.m3u

Rules (same as the zdgx merge):
  - every entry lands in its platform group (group-title replaced)
  - dedupe by URL, keep the last occurrence (newest name wins)
  - drop VOD/recordings (video/audio file extensions, ffzy hosts)
  - drop junk names (timestamp pseudo-entries, year-tagged gala recordings)
  - drop NTD channels (served separately via a function proxy, not here)
  - write tvhub.m3u plus per-group files in groups/ for small reads
"""
import os
import re
import shutil
import urllib.request
from datetime import datetime, timezone, timedelta

SOURCES = [
    ("https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk_rakuten.m3u",
     "https://cdn.jsdelivr.net/gh/iptv-org/iptv@master/streams/uk_rakuten.m3u",
     "rakuten"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/samsungtvplus_gb.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/samsungtvplus_gb.m3u",
     "samsungtvplus"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/samsungtvplus_us.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/samsungtvplus_us.m3u",
     "samsungtvplus"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/plutotv_gb.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/plutotv_gb.m3u",
     "plutotv"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/plutotv_us.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/plutotv_us.m3u",
     "plutotv"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/plex_gb.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/plex_gb.m3u",
     "plex"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/plex_us.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/plex_us.m3u",
     "plex"),
    ("https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/tubi_all.m3u",
     "https://cdn.jsdelivr.net/gh/BuddyChewChew/app-m3u-generator@main/playlists/tubi_all.m3u",
     "tubi"),
]


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "tvhub-sync/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def set_group(extinf, group):
    s = re.sub(r'\s*group-title="[^"]*"', "", extinf, count=1)
    m = re.match(r"^(#EXTINF:-?\d+)", s)
    if m:
        return m.group(1) + ' group-title="' + group + '"' + s[m.end():]
    return s


def parse(text):
    entries, cur = [], None
    for ln in text.splitlines():
        ln = ln.rstrip("\r")
        if re.match(r"#EXTINF:-1.*,", ln):
            cur = ln
        elif ln.strip() and not ln.startswith("#") and cur:
            entries.append((cur, ln.strip()))
            cur = None
    return entries


def main():
    out = []
    for primary, fallback, group in SOURCES:
        try:
            text = fetch(primary)
            if not text.lstrip().startswith("#EXTM3U"):
                raise ValueError("bad header")
        except Exception as ex:
            print(group, "primary failed:", type(ex).__name__, "-> fallback")
            try:
                text = fetch(fallback)
                if not text.lstrip().startswith("#EXTM3U"):
                    raise ValueError("bad header")
            except Exception as ex2:
                print(group, "unavailable, skipped:", type(ex2).__name__)
                continue
        entries = parse(text)
        print(group, "entries:", len(entries))
        for extinf, url in entries:
            out.append((set_group(extinf, group), url))

    # dedupe by URL, keep last occurrence
    last_idx = {}
    for i, (_, url) in enumerate(out):
        last_idx[url] = i
    deduped = [e for i, e in enumerate(out) if last_idx[e[1]] == i]
    print("deduped (same url, keep last):", len(out) - len(deduped))
    out = deduped

    # drop VOD/recordings
    VOD_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".rmvb",
                ".m4v", ".3gp", ".webm", ".mp3")
    VOD_HOSTS = ("ffzy",)
    live_only, dropped_vod = [], 0
    for extinf, url in out:
        path = url.split("?", 1)[0].split("#", 1)[0].lower()
        while path.endswith("%ef%bb%bf"):
            path = path[: -len("%ef%bb%bf")]
        host = url.split("://", 1)[-1].split("/", 1)[0].lower()
        if path.endswith(VOD_EXTS) or any(h in host for h in VOD_HOSTS):
            dropped_vod += 1
            continue
        live_only.append((extinf, url))
    print("dropped VOD/recordings:", dropped_vod)
    out = live_only

    # drop junk names
    JUNK_NAME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
    JUNK_GALA = re.compile(r"^(\d{4}年春晚|春晚(19|20)\d\d)$")
    cleaned, dropped_junk = [], 0
    for extinf, url in out:
        name = extinf.rsplit(",", 1)[-1].strip()
        if JUNK_NAME.match(name) or JUNK_GALA.match(name):
            dropped_junk += 1
            continue
        cleaned.append((extinf, url))
    print("dropped junk names:", dropped_junk)
    out = cleaned

    # drop NTD channels (served separately via a function proxy)
    NTD_HOSTS = ("live.ntdtv.com", "ntd02.akamaized.net")

    def is_ntd(extinf, url):
        name = extinf.rsplit(",", 1)[-1].strip()
        m = re.search(r'tvg-id="([^"]*)"', extinf)
        tvgid = m.group(1) if m else ""
        host = url.split("://", 1)[-1].split("/", 1)[0].lower()
        return ("ntd" in name.lower() or "ntd" in tvgid.lower()
                or host in NTD_HOSTS)

    no_ntd, dropped_ntd = [], 0
    for extinf, url in out:
        if is_ntd(extinf, url):
            dropped_ntd += 1
            continue
        no_ntd.append((extinf, url))
    print("dropped NTD channels:", dropped_ntd)
    out = no_ntd

    total = len(out)
    now = datetime.now(timezone.utc) + timedelta(hours=8)
    header = ["#EXTM3U",
              "# Generated-Time: " + now.strftime("%Y-%m-%d %H:%M:%S CST"),
              "# Channel-Count: %d" % total]
    lines = header[:]
    for extinf, url in out:
        lines.append(extinf)
        lines.append(url)
    with open("tvhub.m3u", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("merged channels:", total)

    # split into per-group files
    by_group, order = {}, []
    for extinf, url in out:
        m = re.search(r'group-title="([^"]*)"', extinf)
        g = m.group(1) if m else ""
        if g not in by_group:
            by_group[g] = []
            order.append(g)
        by_group[g].append(extinf)
        by_group[g].append(url)
    shutil.rmtree("groups", ignore_errors=True)
    os.makedirs("groups", exist_ok=True)
    counts = []
    for g in order:
        entries = by_group[g]
        n = len(entries) // 2
        with open("groups/%s.m3u" % g, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n\n" + "\n".join(entries) + "\n")
        print("group file:", "groups/%s.m3u" % g, n, "entries")
        counts.append("%s: %d" % (g, n))
    counts.append("total: %d" % total)
    with open("groups/counts.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(counts) + "\n")
    print("group files written:", len(order), "groups")


if __name__ == "__main__":
    main()
