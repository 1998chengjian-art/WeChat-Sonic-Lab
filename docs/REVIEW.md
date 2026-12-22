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
| 02 · Messages | Twelve distinct message types to one named peer. Sender and receiver are checked separately. | Standalone #42 stopped at the voice-note check after five passes. Its duration parser was corrected and checked against the two devices. Three consecutive standalone successes are still pending. |
| 03 · Pair check | Read-only inspection of the bound conversations. | Standalone report #41 passed. |
| 04 · Calls | Text, photo and two calls. | The voice and video cases passed in 05. No standalone 04 pass is claimed. |
| 05 · Combined demo | 12 message cases, two calls, then a read-only check on both devices. | [Report #51](report-51.md) passed 15/15 with 146 successful presence checks and zero step errors. In #50, B disconnected during the last case. |

In the TSV, report_status 1 means passed and 3 means failed. The TSV counts cases that finished, including unsuccessful cases. A completed-case count alone does not establish a pass. Earlier reports reflect the case order and scope that existed on those runs. No current case initiates a payment. No old run is counted as a new pass. A first-use permission path can only be verified on a device where that prompt is still pending. A live rating prompt was not observed.

## Reproduce or investigate

Follow the [installation and architecture notes](../README.md) and [Mac setup guide](部署到新Mac.md). The catalog targets a dedicated lab and the Chinese-language UI. Keep the app signed in, bind the two local devices and use only a consenting contact. Confirm the camera scene and audio environment before running media cases. If a delivery outcome is uncertain, check the paired conversation and report before taking any further action.

For a controlled failure, work on a separate copy of a settings assertion. Change one locator in that copy, reproduce with step debugging and compare the screenshot and hierarchy against the value passed to the Agent. Restore the original value and repeat the same check. The [IDE trace](ide-breakpoint.txt) shows the Java handler before lookup. A false initial variable at this line alone does not establish that the element is absent.

The public files include synthetic fixtures and selected diagnostic records. Device identifiers, signing data, personal contacts, raw recordings and credentials remain outside this repository.
