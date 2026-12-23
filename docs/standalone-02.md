# Sonic 02 · Independent messaging suite

**Three consecutive passes on two real iPhones**

The sender was an iPhone 15 Pro and the receiver was an iPhone 12 Pro. The app was WeChat for iOS. Each run used the same twelve cases in the order shown below. This batch ran without screen recording, calls or payments.

| Report | Elapsed | Cases | Paired receipts | Presence checks | Step errors | Both back on Me |
| --- | --- | --- | --- | --- | --- | --- |
| #56 | 13:21 | 12/12 | 12/12 | 107 | 0 | Yes |
| #57 | 13:19 | 12/12 | 12/12 | 107 | 0 | Yes |
| #58 | 13:11 | 12/12 | 12/12 | 107 | 0 | Yes |

## Message delivery by case

Each result requires the correct type of new outgoing bubble on A, a corresponding new incoming bubble on B and a successful Sonic case completion. Times are minutes and seconds.

| ID | Message | #56 | #57 | #58 |
| --- | --- | --- | --- | --- |
| M01 | Mixed text, emoji and Arabic | Pass · 01:52 | Pass · 01:49 | Pass · 01:50 |
| M02 | Sticker | Pass · 00:39 | Pass · 00:39 | Pass · 00:40 |
| M03 | Animated GIF | Pass · 00:38 | Pass · 00:38 | Pass · 00:39 |
| M05 | Gallery video | Pass · 00:55 | Pass · 00:54 | Pass · 00:54 |
| M06 | Camera photo | Pass · 00:41 | Pass · 00:39 | Pass · 00:40 |
| M07 | Voice note | Pass · 00:37 | Pass · 00:38 | Pass · 00:37 |
| M08 | Document | Pass · 01:10 | Pass · 01:11 | Pass · 01:09 |
| M09 | Public place | Pass · 00:55 | Pass · 00:55 | Pass · 00:55 |
| M10 | Test contact card | Pass · 01:16 | Pass · 01:16 | Pass · 01:14 |
| M11 | Quoted reply | Pass · 01:04 | Pass · 01:06 | Pass · 01:05 |
| M12 | Forward to the same contact | Pass · 01:32 | Pass · 01:35 | Pass · 01:31 |
| M04 | Gallery photo | Pass · 01:35 | Pass · 01:36 | Pass · 01:36 |

## Evidence

The last case in each run, M04, includes the check that both phones returned to the Me tab. The [case log](standalone-02.tsv) lists all 36 rows with one paired delivery marker per case and one cleanup marker per run. It excludes contact names, message bodies, screenshots and device identifiers. Report numbers refer to the local Sonic instance.

These results apply to the standalone message suite. They do not measure call handling or establish a new result for the combined demo.

## Diagnosis

Before the batch, the server listed both devices as online, but neither WDA session was ready. The original process start had aged out of the Agent's rotating logs. Restarting the idle demo Agent restored fresh device registration. Both phones then ran all three reports on the same [code revision](https://github.com/1998chengjian-art/WeChat-Sonic-Lab/tree/dd701de2e62f3624ffa20528a36ac8129ec49a7f).

During the final photo case in #57, a query for the foreground application timed out once. The driver repeated only that status read. The send count remained one per case. Document M08 passed in all three runs.

After the batch I updated the registration check for long-running Agents. If the startup record has expired, the check compares retained device events against the same Agent's console log. It requires the current process, matching timestamps, matching connection states and the bound devices. This fallback was tested offline against historical logs and simulated disconnects.
