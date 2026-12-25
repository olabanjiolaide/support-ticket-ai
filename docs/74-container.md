# Local container and bilingual routing check

Use Docker with Linux containers from the repository root. These commands use a
Linux shell or WSL. The demo downloads the pinned Bitext synthetic source and
checks its digest before training. Use a new demo directory for each training run.
If you already trained a trusted word model with the pinned dependencies, skip
training and point the read-only model mount to its directory.

```sh
docker build -t ticket-local .
mkdir -p artifacts
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/artifacts:/runs" ticket-local python -m support_ticket_ai.demo /runs/demo
docker run --rm --name tickets --read-only --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp:rw,nosuid,nodev,size=64m,mode=1777 -p 127.0.0.1:8000:8000 \
  -v "$PWD/artifacts/demo/model:/model:ro" ticket-local
```

Open [the workspace](http://127.0.0.1:8000/) after [model readiness](http://127.0.0.1:8000/readyz)
returns HTTP 200. The process runs as user 10001. It needs read access to the
model directory. Only mount bundles you created or trust because loading joblib
can execute code. The build excludes local model files, databases and datasets.
The example keeps saved requests in temporary memory. **Stopping the container
discards the demo workspace.** Use invented tickets only.

Keep the port bound to loopback. The workspace has no user authentication or
tenant isolation. Public hosting would require access controls, data handling
and retention policies, transport protection and operational limits. The
optional semantic model and local proposal service are outside this image's
tested configuration.

## Measure a running service

From a second terminal in the repository, use Python 3.11–3.13. The client
uses the standard library and sends only the built-in development questions.
It works with the local word-model server too. Select a new output filename.

```sh
python -m support_ticket_ai.http_benchmark --output artifacts/routing.json
docker exec tickets grep -E '^(VmRSS|VmHWM):' /proc/1/status
```

The first 44 calls score two matched English and French pairs per category
across 11 categories. Each language has 22 hand-written cases. Macro-F1
averages category F1 scores, with abstentions counted as missed true labels.
Coverage is the fraction receiving a suggestion. All suggestions still require
human review. Wording and category boundaries can be ambiguous. These probes
cannot establish multilingual readiness or replace an independent test set.

Five repeats measure 220 sequential requests over one loopback HTTP connection.
Latency includes client serialization, the HTTP round trip and response checks.
Percentiles use nearest rank. Throughput describes one client. Memory values
are the server process's current and peak resident size in KiB, including
startup. The check fails on HTTP errors, missing workspace storage, identity
changes or loss of required review. It has no accuracy or latency release gate.
The workflow uploads only aggregate measurements and memory readings.

## Recorded run

[GitHub Actions run 51823673813](https://github.com/olabanjiolaide/support-ticket-ai/actions/runs/51823673813)
used the v0.54.0 word model trained by the pinned demo on an Ubuntu 24.04 runner
at [source 9703d77](https://github.com/olabanjiolaide/support-ticket-ai/tree/9703d77c750259d4a230adb0dc6d94b740bdd787).
The default bundle had no abstention policy.

| Language | Correct | Wrong suggestions | Abstained | Macro-F1 |
| --- | ---: | ---: | ---: | ---: |
| English | 17/22 | 5 | 0 | 0.724 |
| French | 6/22 | 16 | 0 | 0.241 |

The model returned suggestions even when it misunderstood the request.
Keep French tickets under manual review. Before changing the routing policy,
test a multilingual model and an abstention rule on separate labeled examples.
Do not tune on these 44 prompts and reuse them as independent validation.

| Measurement | One local Docker run |
| --- | ---: |
| Median HTTP latency | 1.52 ms |
| 95th percentile HTTP latency | 1.65 ms |
| Sequential throughput | 667.34 requests/s |
| Resident memory after the run | 155,836 KiB |
| Peak resident memory | 155,836 KiB |

The timings cover warmed prediction calls only. They exclude training, startup,
chat, database writes and internet latency. They do not estimate concurrent capacity.
