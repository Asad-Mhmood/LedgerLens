Evaluation benchmark set for `pipeline/eval.py`.

- `images/real_sample_*.jpg`, `sample_invoice_01.png` — 8 invoices (1
  synthetic + 7 real-layout, non-Pakistani; see `samples/downloaded/README.md`
  for their origin).
- `images/stress_urdu_mixed.png` / `stress_urdu_mixed_photo.png` — 2
  synthetic invoices (`samples/generate_stress_test_invoices.py`) built to
  probe specific gaps between the set above and real Pakistani invoices:
  mixed Urdu/English RTL text, lakh-style PKR digit grouping (`1,50,000`),
  17% GST + NTN/STRN fields, and (the `_photo` variant) simulated phone-photo
  capture artifacts -- skew, blur, noise, uneven lighting.
  **The Urdu text is my own best-effort generation, not verified by a
  native speaker or a real invoice.** Treat results from these two as a
  rough capability signal (can the model handle RTL mixed-script layout and
  lakh formatting at all, does image degradation break it), not a
  substitute for real Pakistani samples.
- `images/stress_handwritten.png` — one synthetic handwritten-style invoice
  (`samples/generate_handwritten_test_invoice.py`), rendered in a
  handwriting-style font (Segoe Print), English, clean digits. Handwritten
  invoices are explicitly out of scope per `PROJECT_SPEC.md` (specifically
  messy/informal Urdu shorthand) -- this exists only to answer "does clear
  legible handwriting work at all," not to validate handwriting support.
  **Font-rendered "handwriting" has none of real handwriting's stroke
  variation, pen pressure, or inconsistency -- this is a best-case
  simulation, not a real handwriting test.**
- `ground_truth/` — hand-transcribed/hand-authored correct values for each
  invoice. For the `real_sample_*`/`sample_invoice_01` set, produced by
  independently reading each image (not by trusting the model's own output
  -- that would make the evaluation circular). For the `stress_*` set,
  known exactly since I generated the invoice content myself.

This is a small starter set to prove the harness works end-to-end and to
catch regressions. It is NOT the 50+ real Pakistani invoice benchmark the
spec's quality bar calls for -- swap in real photographed/scanned
Pakistani invoices with hand-made ground truth as they become available,
following the same `ground_truth/<name>.json` format (matching filename
stem to the image in `images/`).
