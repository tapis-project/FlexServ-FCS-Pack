# Deploy a model with vLLM or SGLang

Load the model pack and the backend pack. Use `download-model` to obtain a
verified directory for a specific checkpoint commit. Run `deploy-vllm` or
`deploy-sglang` with that directory as `model_dir` and a route name as
`served_name`. The two workflows use the same inputs and review steps.

Use `recipes_list` to search the selected toolset. Pass the ID to
`recipe_get` as `recipe`, or use `checkpoint` for an exact variant.
If a checkpoint matches several recipes, choose one before launching.
Discovery also lists examples without launch recipes.

## Allocation and layout

Supply `allocations` only when the job owns part of a node. Give one entry
per rank, in rank order. List the GPU IDs in launch order and the remaining
host memory in bytes.

```json
[
  {"gpu_ids": ["0", "1"], "free_host_memory_bytes": 68719476736},
  {"gpu_ids": ["0", "1"], "free_host_memory_bytes": 68719476736}
]
```

Review `plan_layouts` after observation on all ranks. Every selected GPU
needs enough memory. The automatic choice uses the planner's ordering
unless you provide a list of preferred layout IDs.

## Review and start

Check the proposed commands, option sources and GPU notices in `plan_launch`.
Only a model recipe may request execution of its own Python code. Read the
warning and grant approval only for a commit you have reviewed. A layout
selection alone does not grant permission.

Once confirmed, the workflow reserves ports on the head, measures memory
again, and checks the digest against the review. A changed plan must be
reviewed again. The `start` tool runs once per chosen rank. Unused ranks
skip the launch. Keep each returned handle and wait for the head's
`wait_ready` result before publishing a route.

Use `status` and `stop` with the handle for the relevant rank. If a start
fails, the Gateway collects the latest process logs and stops all peers.
An unused reservation is released separately when there is no process.

## Measure a running engine

After a successful start, use the head process handle from rank zero with
`io.flexserv.backend.vllm.benchmark` or `io.flexserv.backend.sglang.benchmark`.
A benchmark sends real load. Check for other users first and confirm the
run explicitly. The tool accepts a handle owned by this job. It rejects
a free address.

Supply the served model name, a generation directory under the job directory,
and a sequence of concurrency levels or request rates. Choose text, a prompt
file in the job directory, or a token count with the local model directory.
Set the output token count and optional shared prefix. The deployment
workflow never starts a benchmark on its own.

Follow the returned task on rank zero. Use task cancellation to stop the load.
The tool writes a JSON report and a CSV of per-request measurements to the
generation's `benchmarks/` directory. The CSV omits prompt and response text.

The release limits are 1,024 simultaneous requests, 10,000 requests in total
and 30 minutes including warmup. Split larger experiments into separate
confirmed runs. A prompt file may use up to 50 MB in the job directory.
