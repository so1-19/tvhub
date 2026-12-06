# tvhub

Daily-merged FAST (free ad-supported) channel playlists: Rakuten TV,
Samsung TV Plus, Pluto TV, Plex and Tubi. Every day at 03:00
(Asia/Shanghai) a scheduled workflow re-fetches the upstreams, merges
them into one playlist grouped by platform, and commits it here when
anything changed.

- Merged playlist: `tvhub.m3u`
- Per-platform files: `groups/<platform>.m3u` (`groups/counts.txt`
  lists each group's size)

## Sources

| Group | Upstream |
| --- | --- |
| `rakuten` | iptv-org/iptv `streams/uk_rakuten.m3u` (Rakuten TV UK) |
| `samsungtvplus` | BuddyChewChew/app-m3u-generator `samsungtvplus_gb/us.m3u` |
| `plutotv` | BuddyChewChew/app-m3u-generator `plutotv_gb/us.m3u` |
| `plex` | BuddyChewChew/app-m3u-generator `plex_gb/us.m3u` |
| `tubi` | BuddyChewChew/app-m3u-generator `tubi_all.m3u` |

## Merge rules

- Every entry lands in its platform group; entries are deduplicated by
  URL (same address keeps the newest name).
- VOD/recordings (video/audio file URLs), timestamp pseudo-entries and
  NTD channels are dropped; NTD is served separately via a function
  proxy and does not belong in this list.
- The merge script is `scripts/merge.py`; the schedule lives in
  `.github/workflows/sync.yml`.
