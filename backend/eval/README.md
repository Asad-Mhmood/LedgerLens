Evaluation benchmark set for `pipeline/eval.py`.

- `images/` — 8 invoices (1 synthetic + 7 real-layout, non-Pakistani; see
  `samples/downloaded/README.md` for their origin).
- `ground_truth/` — hand-transcribed correct values for each invoice,
  produced by independently reading each image (not by trusting the
  model's own output -- that would make the evaluation circular).

This is a small starter set to prove the harness works end-to-end and to
catch regressions. It is NOT the 50+ real Pakistani invoice benchmark the
spec's quality bar calls for -- swap in real photographed/scanned
Pakistani invoices with hand-made ground truth as they become available,
following the same `ground_truth/<name>.json` format (matching filename
stem to the image in `images/`).
