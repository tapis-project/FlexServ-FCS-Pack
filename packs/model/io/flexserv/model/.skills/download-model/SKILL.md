---
name: download-model
description: Download a pinned Hugging Face model to shared storage and verify the complete repository.
metadata:
  fcs.version: "1.0.0"
  fcs.modes: "guided automated"
  fcs.workflow: "workflow.yaml"
---

Supply `repo_id` as `organization/repository`, the requested `revision` (default
`main`) and a shared `model_store` directory. A gated repository also needs a
token in the `hf_token` secret input. Rank zero resolves the revision to a commit
and checks free space for that manifest. Save `steps.capacity.out.target_dir`.

FAE calls `hf_hub.download_shard` once on rank zero. Every rank of the run takes
its share of the pinned manifest and returns a task handle in its entry of the
result’s `members`. Do not select ranks for it. FAE waits for each transfer
task’s final, successful report. Rank zero then verifies the whole
directory. Inspect `steps.verify.out.ok` even when the tool call succeeds. If
false, report its `missing` and `mismatched` paths. If true, verification has
written `.flexserv-complete`. Pass the saved directory as `model_dir` to deployment.
