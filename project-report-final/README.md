# Final Project Report

`main.tex` is the final evaluation report, typeset with the course's
[`tietreport`](https://github.com/bvraghav/tietreport) class (v1.0.4,
included unmodified as `tietreport.cls`). `main.pdf` is the compiled report.

Layout:

- `main.tex`: preamble, title page and chapter order
- `chapters/`: front matter, eight chapters and the appendices
- `figures/tikz/`: diagrams drawn in TikZ from the implemented code
  (`styles.tex` holds the shared styles)
- `figures/*.jpg`: production screenshots and the design-stage UML model
- `references.bib`: bibliography (biblatex with biber)

Build (needs TeX Live with biber; Docker shown, no local install needed):

```bash
docker run --rm -v "$PWD":/work -w /work texlive/texlive:latest \
  latexmk -pdf main.tex
```

Chapters start on the next page rather than the next right-hand page; delete
the `\let\cleardoublepage\clearpage` line in `main.tex` to restore the class
default.
