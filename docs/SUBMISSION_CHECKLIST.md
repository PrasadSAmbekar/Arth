# Hackathon submission checklist

## Repository and reproducibility
- [ ] Public GitHub repository with README, architecture and setup instructions.
- [ ] Patram 1.5 integration uses the official model-card serving path.
- [ ] `.env` secrets are excluded; `.env.example` is committed.
- [ ] Exact model, inference, embedding and dependency versions are recorded.
- [ ] Synthetic smoke-test PDF and JSONL question set are included.
- [ ] Evaluation scripts and raw per-example results are committed.

## Technical behavior
- [ ] Multiple PDFs can be uploaded and queried together.
- [ ] Answers link to original document names and one-based page numbers.
- [ ] The not-found behavior is tested with genuinely absent facts.
- [ ] Tables and charts have separate test cases.
- [ ] Hindi and Marathi queries over English evidence are tested; no support is assumed without measurement.
- [ ] Chunk strategy and output representation are recorded for every experiment.

## Evaluation integrity
- [ ] At least one relevant public benchmark and its official split are evaluated.
- [ ] At least one other document-reading approach is compared fairly.
- [ ] No invented benchmark numbers or unverified performance claims are present.
- [ ] Latency, memory and ingestion cost are reported alongside quality.
- [ ] Errors and limitations are described honestly.

## Final deliverables
- [ ] Demo video is no longer than 3 minutes.
- [ ] Technical write-up is no longer than 2 pages.
- [ ] Public repository URL is submitted.
- [ ] `docs/WRITEUP_TEMPLATE.md` and `docs/DEMO_VIDEO_SCRIPT.md` are completed or adapted.
