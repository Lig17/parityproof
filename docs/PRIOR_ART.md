# Prior art

**AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information.** We call that information parity: the text answers the chosen questions the same way the chart does.

Checked by web search on 23 December 2026. This is a targeted comparison, not a systematic review.

Links were checked the same day. The ACL, arXiv, VisText, Olli and Highcharts pages opened, and their titles match. ACM pages refuse automated access, so those titles, authors and venues were checked against Crossref records. The ChartVoice page could not be opened.

| Work | What it does | How ParityProof differs |
|---|---|---|
| [ChartCheck](https://aclanthology.org/2024.findings-acl.828/) (Findings of ACL 2024) | Dataset and models for fact-checking claims against real chart images, with explanations | It asks whether a claim is true. ParityProof also asks whether true claims are enough to answer a question. |
| [VisText](https://vis.csail.mit.edu/pubs/vistext/) (ACL 2023) | 12,441 charts with captions at several semantic levels, for caption generation | It supplies descriptions. ParityProof tests a given description. |
| [VizAbility](https://arxiv.org/abs/2310.09611) (UIST 2024) | Keyboard navigation plus LLM question answering over a chart | It gives readers a new interface. ParityProof is an authoring-time check on static content. |
| [Chart4Blind](https://arxiv.org/abs/2403.06693) (IUI 2024) | Converts line-chart images to SVG, CSV and alt text with human help | It creates accessible formats. ParityProof checks whether such output keeps task-relevant information. |
| [MAIDR](https://arxiv.org/abs/2403.00717) (CHI 2024) | Lets blind users explore statistical charts through sound, braille, text and a review mode. Studied with 11 blind participants. | It is a way to read a chart. ParityProof checks whether static text is enough, and has had no study with users. |
| [Olli](https://umwelt-data.github.io/olli/) | Open-source library that turns charts into keyboard-navigable text structures at several levels of detail | It generates the structure. ParityProof tests what a given text settles. |
| [Highcharts accessibility module](https://www.highcharts.com/docs/accessibility/accessibility-module) | Adds text descriptions, ARIA roles and keyboard navigation to published charts | It exposes text that authors or the library supply. ParityProof tests that text. |
| [EmphasisChecker](https://arxiv.org/abs/2307.13858) (IEEE VIS 2023, published in TVCG, January 2024) | Shows where a caption's emphasis and a chart's visual emphasis diverge | It compares salience. ParityProof compares answers. |
| [ChartVoice](https://devpost.com/software/chartvoice) (Devpost project) | Reads any chart aloud in plain words, with a real data table and every number checked, for blind, low-vision and all readers | It gives readers a spoken version. ParityProof tests whether a description settles chosen questions. **Limited source:** the project page could not be opened automatically, so this rests on its short gallery summary. |
| [Views and queries: determinacy and rewriting](https://dl.acm.org/doi/10.1145/1806907.1806913) (Nash, Segoufin and Vianu, TODS 2010) | Studies when a set of views fixes a query's answer over all databases | The closest theoretical basis. ParityProof uses a bounded version at one dataset, with text as the view. |

Related work also includes [chart question answering for blind and low-vision users](https://doi.org/10.1145/3544548.3581532) (CHI 2023), which studies what readers ask and what alt text leaves out, and SMT-based counterexample generation in software verification.

## What is and is not new

The parts are established: SMT solving, L1-minimal counterexamples, set cover, semantic parsing and determinacy. The contribution is their application to checking and repairing accessible chart representations for chosen tasks.

One search for solver-based verification of chart descriptions found no direct match. That is weak evidence, so no claim of being first, of patentability or of beating these systems is made. None of them was run against ParityProof: they do different jobs.

An earlier version of this file said ChartVoice could not be found. That was wrong.

All code was written for this project. It does not reuse code from earlier hackathon projects.
