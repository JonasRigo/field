# Device report

[Overview](../README.md) · [Reproduce the tests](../CONTRIBUTING.md) · [Package and binary versions](versions.txt)

**Test device** · Samsung Galaxy S26 running ARM64 Android, native Termux, Debian 13 under PRoot, Python 3.13 and CPU-only llama.cpp. The tested server reported an unknown build version, so the version record includes binary digests. Measurements below come from one phone.

## Field 1.1 · conversational tools

The combined run passed **50 tests in 69.37 seconds** with both hardware flags enabled. The real compass question produced at least two cited claims. This time covers the test suite, not a single response.

| Check | Observed result |
|---|---|
| Persistent memory | A second chat process recalled a saved test preference |
| Terminal interaction | Calculation, history and deletion worked in a pseudoterminal |
| Tool dispatch | Simulated model routing selected registered tools |
| Python isolation | The test interpreter rejected host file reads and socket imports and stopped an unbounded loop |
| Retrieval and inference | The installed ZIM and GGUF passed the integration tests |

The multi-claim prompt, 440-token output ceiling and 210-second synthesis deadline changed in 1.1. The earlier evaluation below has **not** been repeated in full with these settings. Device temperature, available memory and Android background restrictions can change performance.

## Field 1.0 · retrieval and answer quality

[Question set](../fixtures/evaluation.json) · [Retrieval results](retrieval.jsonl) · [Synthesis results](synthesis.jsonl)

The sample used 20 labeled questions, five unsupported queries and five adversarial inputs. Most questions were definitions. The same examples informed tuning, so treat this as a regression check.

- **Retrieval** found the expected title first for 20 of 20 labeled questions. The median time to the first excerpt was 0.260 seconds, with a maximum of 0.518 seconds.
- **Synthesis** produced 19 single-claim answers. The oxygen question reached the deadline, leaving the source text visible. The next question succeeded. Median warm completion for 18 generated warm responses was 32.07 seconds.
- **Citation review** found one atom answer that used details from an uncited passage. A later validation replay rejected it. The volcano answer omitted a qualification about past activity. The other 17 answers adequately summarized their cited text. This review checked support in the archive, not independent factual accuracy.
- **Abstention** held for all ten unsupported and adversarial inputs. One was rejected during normalization. The other nine retrieved no adequate evidence.

In the JSONL records, `phase` describes the original run. The optional `check` field records the later replay. The committed files contain evaluation metadata without raw model output or archive passages. Python peak memory excludes llama-server. One server RSS sample was about 3.2 GiB. No server peak was measured.

## Earlier thread comparison

Single trials with the intermediate 160-token prompt. All six responses abstained. Cold starts used a new server and warm runs repeated the question. Times begin at Python controller entry and exclude shell, PRoot and interpreter startup.

| CPU threads | Cold first passage | Cold final | Warm first passage | Warm final |
|---:|---:|---:|---:|---:|
| 2 | 0.232 s | 72.88 s | 0.306 s | 43.17 s |
| 4 | 0.173 s | 46.24 s | 0.172 s | 26.92 s |
| 6 | 0.205 s | 37.91 s | 0.196 s | 20.06 s |

Field defaults to six threads based on this comparison. With improved ranking and the revised single-claim prompt, a separate cold compass run showed the first passage after 0.305 seconds and returned a supported answer after 41.58 seconds.

## Checks to repeat on a new phone

1. Reboot, enable airplane mode and turn Wi-Fi off. Start a fresh Termux session. Search, reopen an ID and ask a question.
2. Interrupt generation from a second session with `field model stop`. Check the first session still shows usable sources.
3. Lock and unlock the screen. Check status and idle shutdown. Try a room switch and a multiline snippet on the phone keyboard.
4. Force-stop Termux and check that any independent reference documents are still accessible.

The automated launcher tests use a substitute login command. The physical checks above depend on the Android installation. No emergency manual or medical reliability was certified.
