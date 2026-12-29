# Chapter 092 — Bash and Python health checks

[Previous · 091](091-operational-toil-and-automation-boundaries.md) · [Master contents](MASTER-TOC.md#part-16) · Part 16 · Automation, Terraform and GitOps

**60 minutes** · Advanced · Offline lab · Bash, GNU Coreutils and Python 3.11+

## 1. Decide what a green check means · 5 minutes

The orders dashboard is late. An engineer runs a check, sees zero lag for partition 0 and closes the incident. The collector never returned partition 1. How could the check have caught that mistake?

Turn Chapter 091's decision table into a command with two outputs. A person reads one line of text. A scheduler reads the **exit status**, the number returned when the process finishes. Only a complete, valid sample below the threshold earns status 0.

This exercise reads synthetic snapshots for group `orders-dashboard` and topic `orders`. It requires no Kafka connection. It tests the reporting decision and the process that runs it. A passing sample cannot prove that downstream orders arrived.

## 2. Run the check · 10 minutes

Use Linux or a Linux shell in WSL with GNU `timeout`. Open the course's `kafka/edition-2` directory. If downloading individual files, save these four in one folder and open a terminal there.

- [Bash wrapper](lag-health.sh) controls the deadline and exit status.
- [Python evaluator](lag-health.py) reads the snapshot and applies the rules.
- [Chapter 091 dataset](lag-review-cases.csv) contains requests A through J.
- [Regression tests](test-lag-health.py) exercise both programs together.

Run the first healthy sample. Invoking Bash explicitly avoids needing an executable file permission.

```bash
python3 --version
timeout --version
bash -n lag-health.sh
bash lag-health.sh A
```

Expected final line

```text
OK p0=20 p1=5 max=20
```

The committed next position on partition 0 is 980 and the reported end is 1,000. Their difference is 20 offset positions. Partition 1 contributes a separate reading of 5. The team uses the largest individual lag to catch one slow partition.

Now run a mixed batch. Capture the status immediately because the next command replaces `$?`. The conditional keeps the loop running even when a check returns a nonzero status.

```bash
for sample in A B C D F G; do
    printf '%s ' "$sample"
    if bash lag-health.sh "$sample"; then
        rc=0
    else
        rc=$?
    fi
    printf 'exit=%s\n' "$rc"
done
```

| Case | Output | Exit | Operator decision |
|---|---|---:|---|
| A | OK p0=20 p1=5 max=20 | 0 | Record the sample. |
| B | REVIEW p0=190 p1=10 max=190 | 1 | Ask the owner to inspect progress and dashboard freshness. |
| C | UNKNOWN partitions | 2 | Obtain the missing partition. |
| D | UNKNOWN cluster | 2 | Verify the target before collecting again. |
| F | UNKNOWN deadline | 2 | Discard the sample collected too late. |
| G | BLOCKED action | 3 | Keep the offset reset outside this job. |

These four statuses are a local convention. Configure the scheduler explicitly. Any unexpected exit or missing result needs investigation.

## 3. Follow the Python decision · 15 minutes

Read `evaluate()` in [lag-health.py](lag-health.py). Trace C and D before reading the happy path.

1. Check the CSV header, select the requested rows and reject an empty selection. A missing case cannot mean zero lag.
2. Block any action outside `report`. Check every row against the expected cluster ID `lab-7`. Require the exact group and topic on every row. Mismatches return UNKNOWN resource.
3. Reject malformed rows, elapsed time of five seconds or more and age over 60 seconds. The helper accepts only unsigned decimal digits in the nonnegative signed 64-bit range. Mixed age or duration fields within one sample return UNKNOWN timing. An empty commit in I stays unknown.
4. Compare the sorted partition list with `["0", "1"]`. Two copies of partition 0 would pass a row-count test. Sorting and comparing the entire list detects duplicates, omissions and extras.
5. Require the committed position to be at or below the reported end. Compute each difference and return REVIEW when the maximum reaches 100.

**Predict the boundary.** H has lags of 100 and 1. Advancing the first committed position by one changes the maximum to 99. The sum is still 100. A check that sums the lags would incorrectly escalate under this policy. The test suite tries both versions on temporary files.

## 4. Handle a stalled process · 20 minutes

Read [lag-health.sh](lag-health.sh). The wrapper captures standard output in `result`, then saves the exit status in `rc`. It converts NUL bytes to newlines with GNU tr so Bash cannot silently discard an embedded byte. It saves both pipeline exit codes immediately and accepts only known failure reasons. It appends a marker inside the command substitution because Bash strips trailing newlines. After checking the final newline and removing the marker, it requires one line with the expected status prefix and, for OK or REVIEW, the three numeric fields. Python computes each partition gap. Before reporting success or review, Bash checks that each value is a canonical decimal integer in the signed 64-bit nonnegative range, recomputes the maximum and checks the 100-position threshold against the exit code. It cannot validate the original offsets from this line alone. A Python crash can return 1, the same number used for REVIEW. Without the matching REVIEW prefix the wrapper reports UNKNOWN runner. This is a basic consistency check for a trusted evaluator.

Two clocks matter here.

| Clock | What is measured | How to test it |
|---|---|---|
| Recorded collection time | The CSV says how long collection took. | Case F returns UNKNOWN deadline immediately. |
| Actual process runtime | GNU timeout sends TERM after five seconds and allows one more second before KILL if needed. | The final regression test starts a sleeping process. |

Run the suite. Allow several seconds for the deliberate timeout.

```bash
python3 test-lag-health.py
```

Expected output

```text
PASS 10 fixture cases and 25 additional checks
```

The suite copies the scripts and CSV into a temporary directory. It checks the exact output and exit code for every original case, then tries an unknown case, the 99 boundary, a duplicate partition, a negative offset, wrong group and topic, inconsistent timing, overflow, a bad header, an absent file, an exit mismatch, malformed output, an extra blank line, inconsistent maxima and verdicts, numeric limits and a stalled process.

In the last test a substitute evaluator prints `OK early`, flushes it and sleeps for 30 seconds. GNU timeout normally returns 124 at the deadline. The wrapper discards the buffered line and returns `UNKNOWN timeout` with status 2. Other unexpected failures, including a forced kill, fall back to UNKNOWN runner. Forwarding the first line immediately could have cleared an alert while the check was still running.

**Test the output boundary.** A valid-looking OK line with an embedded NUL byte must return `UNKNOWN runner`. A forced kill can return 137, which by itself does not identify the process that received the signal. Keep both cases out of the success path. Compare the last good observation with a fresh sample before closing an alert.

## 5. Review the production gap · 10 minutes

Before connecting a real collector, write down what a CSV cannot prove. Resolve the actual cluster ID against an independently approved target before requesting group details. Verify group and topic identity, retrieve expected partitions independently of the returned offset rows, and treat permission errors or incomplete responses as UNKNOWN. Use a read-only identity and measure time at collection. A hard-coded age does not grow as a file sits on disk.

Compare the collector with a manual group description in an isolated cluster. Keep the same measurement window and record per-partition differences. Test a denied request and an unreachable broker. Verify that the scheduler handles failures even when the wrapper itself never starts. Leave offset changes and deployment actions outside this check.

**Exit exercise.** Explain why cases B and D require different responses, why a timeout must discard early output and what else to check if A is green while the dashboard is stale.

**Answer.** B supplies valid evidence of elevated lag. D provides no evidence about the intended cluster. A process that has yet to finish may still fail. For A, inspect source event freshness and reconcile downstream writes against accepted orders. A quiet producer or a failed sink can leave a small offset difference.

**Lab observation.** The TLS lab compared the final report with a separate Kafka CLI group description. Both reported gaps of 99 and 1. A separate group without permission returned an authorization error. A closed loopback endpoint supplied no reading. Neither failure is evidence of a zero gap.

### Primary references

- [Apache Kafka 4.1 — Consumer group descriptions](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Python — CSV dictionary reader](https://docs.python.org/3/library/csv.html#csv.DictReader)
- [GNU Coreutils — timeout manual page](https://man7.org/linux/man-pages/man1/timeout.1.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 093, Terraform state and infrastructure ownership](093-terraform-state-and-infrastructure-ownership.md)
