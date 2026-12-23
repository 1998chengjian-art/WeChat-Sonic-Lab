# Reviewer guide

This exercise uses WeChat on two real iPhones with prior approval for the substitution. All observations concern the tested WeChat build. The two assignment suites are 01 and 02. The combined suite 05 is an additional demonstration.

## Start without a device

1. Inspect the [export](../cases/sonic.json) and [trilingual step list](三语用例步骤.md). They describe the same project. The installer resolves references between cases, reusable steps, locators and parameters.
2. Read the [report index](native-results.tsv), [failed step](debug-failure.txt), [recovery log](debug-recovery.txt) and [IDE breakpoint record](ide-breakpoint.txt). Report numbers refer to the source lab. Installing a new instance creates its own report history.
3. Run `python3 demo_bubble_sort.py` and `python3 run_sort_tests.py`. See the [worked example](BUBBLE_SORT.md) for every pass. No third-party Python package is required for this part.

## Coverage and evidence

| Scope | What the implementation checks | Last captured evidence |
| --- | --- | --- |
| 01 · Settings | Nine checks of visible content across Settings and its first-level pages. The normal exit returns to Me. | Reports #27, #28 and #29 each passed 9/9 consecutively. Report #38 also passed. |
| 02 · Messages | Twelve distinct message types to one named peer. Sender and receiver are checked separately. | [Reports #56, #57 and #58](standalone-02.md) each passed 12/12, with 36 paired receipts and three successful cleanups. Earlier run #52 stopped before the camera send when the receiver left the foreground. |
| 03 · Pair check | Read-only inspection of the bound conversations. | Standalone report #41 passed. |
| 04 · Calls | Text, photo and two calls. | The voice and video cases passed in 05. No standalone 04 pass is claimed. |
| 05 · Combined demo | 12 message cases, two calls, then a read-only check on both devices. | [Report #51](report-51.md) passed 15/15 with 146 successful presence checks and zero step errors. Subsequent runs #53–55 failed. See the investigation below. |

In the TSV, report_status 1 means passed and 3 means failed. The TSV counts cases that finished, including unsuccessful cases. A completed-case count alone does not establish a pass. Earlier reports reflect the case order and scope that existed on those runs. No current case initiates a payment. No old run is counted as a new pass. A first-use permission path can only be verified on a device where that prompt is still pending. A live rating prompt was not observed.

## Recent picker failures

In #53, the gallery check could not verify the two test thumbnails. It passed in #54 and #55. The picker now allows up to two extra reads when fewer than two test fixtures are visible on the first scan. It stops on extra matches, an existing selection or a change to the verified pair.

In #54, the file browser failed a directory or selection check. Navigation now requires two stable observations before tapping. When the displayed folder changes, the script discards the old target. It never repeats a navigation tap to the same level.

In #55, the first six cases passed. M08 stopped before sending. The screenshot showed a single 53-byte test document. Replaying it through Vision produced `wX-lab`, which the case-sensitive filter excluded. [The file picker](../tools/phone_document.py) now accepts capitalization variants of the two-letter prefix only in the fixture folder. The name and byte count must appear together in the same tile. WeChat still has to show exactly one selected file named `wx-lab.txt` with the expected size.

The original filter failed on replay. The revised filter found the same target on five replays and three live reads. A subsequent iPhone preview opened the fixture, verified the selection and send control, removed the selection and returned to the chat without sending. M08 later completed real delivery in each of the three standalone runs. The original combined reports retain their failed status.

## Reproduce or investigate

Follow the [installation and architecture notes](../README.md) and [Mac setup guide](部署到新Mac.md). The catalog targets a dedicated lab and the Chinese-language UI. Keep the app signed in, bind the two local devices and use only a consenting contact. Confirm the camera scene and audio environment before running media cases. If a delivery outcome is uncertain, check the paired conversation and report before taking any further action.

For a controlled failure, work on a separate copy of a settings assertion. Change one locator in that copy, reproduce with step debugging and compare the screenshot and hierarchy against the value passed to the Agent. Restore the original value and repeat the same check. The [IDE trace](ide-breakpoint.txt) shows the Java handler before lookup. A false initial variable at this line alone does not establish that the element is absent.

The public files include synthetic fixtures and selected diagnostic records. Device identifiers, signing data, personal contacts, raw recordings and credentials remain outside this repository.
