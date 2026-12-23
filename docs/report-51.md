# Sonic report 51 · Combined suite 05

**15 of 15 cases passed on two real iPhones.** The server measured 20 min 25 s from report creation to completion. The first and last device steps were 20 min 20 s apart. The accelerated recording uses a separate playback clock.

Device A is an iPhone 15 Pro. Device B is an iPhone 12 Pro. The report contains 146 successful element-presence checks and zero failed steps. Each of the 15 cases also has exactly one expected completion record and one matching success marker in its script output. The table omits chat contents, screenshots, names and device identifiers.

| Case | Action | First step | Last step | Seconds | Presence checks | Verified outcome |
| --- | --- | --- | --- | ---: | ---: | --- |
| M01 | Mixed text | 23:36:37 | 23:38:36 | 119 | 10 | New outgoing and incoming bubbles |
| M02 | Sticker | 23:38:39 | 23:39:24 | 45 | 8 | New outgoing and incoming bubbles |
| M03 | Animated GIF | 23:39:27 | 23:40:10 | 43 | 8 | New outgoing and incoming bubbles |
| M05 | Gallery video | 23:40:13 | 23:41:25 | 72 | 11 | New outgoing and incoming bubbles |
| M06 | Camera photo | 23:41:28 | 23:42:11 | 43 | 8 | New outgoing and incoming bubbles |
| M07 | Voice note | 23:42:14 | 23:42:53 | 39 | 8 | New outgoing and incoming bubbles |
| M08 | Document | 23:42:56 | 23:44:28 | 92 | 8 | New outgoing and incoming bubbles |
| M09 | Public place | 23:44:31 | 23:45:27 | 56 | 8 | New outgoing and incoming bubbles |
| M10 | Contact card | 23:45:31 | 23:46:48 | 77 | 8 | New outgoing and incoming bubbles |
| M11 | Reply | 23:46:51 | 23:48:00 | 69 | 9 | New outgoing and incoming bubbles |
| M12 | Forward to the same contact | 23:48:03 | 23:49:38 | 95 | 9 | New outgoing and incoming bubbles |
| M04 | Gallery photo | 23:49:41 | 23:51:22 | 101 | 12 | New outgoing and incoming bubbles |
| L01 | Voice call | 23:51:25 | 23:52:44 | 79 | 11 | B answered automatically and A ended the call |
| L02 | Video call | 23:52:47 | 23:54:37 | 110 | 11 | B answered automatically and A ended the call |
| P01 | Paired review | 23:54:40 | 23:56:57 | 137 | 17 | Matching test ID and both devices back on Me |

## Investigation and rerun

In report 50 the first 14 cases passed. The receiving phone went offline during the read-only review. The Agent lost its connection to B, which prevented the final verification. The evidence already recorded for the messages and calls remained intact. The recovery path now checks registration, device identity and driver readiness for a bounded time. It stops if the binding changes. It never resends a message or redials a completed call. Report 51 is a separate successful run.

The USB preview also gained independent recovery per feed after this recording. On a brief format interruption the viewer checks the live connection before retaining a verified layer. It rechecks screen dimensions after reconnecting. These changes have offline regression coverage. Report 51 documents the phone workflow on the recorded build.

## How to interpret this report

The 12 message cases here ran inside **05**. Independent suite **02** later passed [three consecutive runs of its own](standalone-02.md). The [report index](native-results.tsv) preserves unsuccessful runs. The [review guide](REVIEW.md) describes the other suites.
