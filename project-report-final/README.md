# Final Project Report

`main.tex` is the final evaluation report, typeset with the course's
[`tietreport`](https://github.com/bvraghav/tietreport) class (v1.0.4,
included unmodified as `tietreport.cls`). `main.pdf` is the compiled report.

Build (needs a TeX Live with biber; Docker shown, no local install needed):

```bash
docker run --rm -v "$PWD":/work -w /work texlive/texlive:latest \
  latexmk -pdf main.tex
```

`figures/` holds the UML diagrams carried over from the mid-semester report
(`../project-report-prototype-stage/`) and screenshots of the production
deployment.
