# Sources and attribution

The app packages small derived extracts and provenance, not raw patient sequencing files. The panel is fixed to KRAS, EGFR, MET, ERBB2, ALK, TP53, and KEAP1; it is not a genome-wide target ranking. Synthetic CSV exercises are labelled separately.

## TCGA-LUAD expression: current default

Source: [Davydzenka et al., PLOS Computational Biology](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1014134), [author repository at pinned commit](https://github.com/kdavydzenka/deconveilCaseStudies/tree/f0d535a81c9d8b6abcabb2b27790338ed3bbf711).

The selected file is `results_tcga/LUAD/new/res_CNnaive.csv`: author-distributed CN-naive PyDESeq2 statistics for 45 reported tumour/adjacent-normal pairs. It includes 19,830 tested genes after a normal-mean-count filter greater than 10 and before significance filtering. TargetFlow retains seven selected rows and metadata, preserving published values. The full raw CSV is not included.

`log2FoldChange` is tumour relative to normal; `padj` is the single-model Benjamini–Hochberg adjusted p-value. The app does not substitute `padj_stageR`. Copy-number effects are not adjusted in this CN-naive result. Patient pairing in the fitted model and the exact fitting/shrinkage settings were not independently reconstructed. These values do not establish drug efficacy or normal-tissue selectivity.

The upstream repository's MIT notice is retained in [third-party/deconveil-MIT.txt](third-party/deconveil-MIT.txt). The packaged snapshot stores the source commit, URL, raw size and SHA-256, selected-record hash, and interpretation notes.

## Open Targets associations

Source: [Open Targets Platform data access](https://platform-docs.opentargets.org/data-access), [association scoring](https://platform-docs.opentargets.org/associations).

The packaged query/response snapshot identifies release 26.06, disease `MONDO_0005061`, and seven genes. It requests direct associations with `enableIndirect=false`. Scores combine underlying evidence; they are not confidence probabilities or treatment-success estimates. The default public portal may use a different indirect-evidence scope or a newer release.

Attribution: Open Targets Platform and its contributing data providers. The snapshot retains its data-access link; underlying sources retain their own terms. No blanket license over all upstream contributions is asserted by this project.

## DepMap dependency

Source: Broad Institute DepMap, [DepMap 24Q4 Public, version 1](https://plus.figshare.com/articles/dataset/DepMap_24Q4_Public/27993248/1), DOI `10.25452/figshare.plus.27993248.v1`, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

TargetFlow transforms `Model.csv` and `CRISPRGeneEffect.csv` into a seven-gene LUAD extract: 91 model metadata rows, 53 models with measurements, and 38 missing measurement rows preserved as null. Records join by ModelID. Original file identifiers, sizes, checksums, selected values, and transformation metadata are retained. This selection is a modification of the full upstream dataset; it is not endorsed by the provider.

Chronos gene effect is relative to reference gene sets: 0 corresponds to the nonessential-gene median and −1 to the common-essential-gene median. Values are model-specific and are not bounded to [−1, 0]. They do not establish normal-tissue selectivity or a therapeutic window.

## Legacy expression and missing-data case

Source: [Li et al. (2015)](https://link.springer.com/article/10.1007/s13277-015-3576-y), DOI `10.1007/s13277-015-3576-y`, supplementary table `sig_non`, associated with [GSE40419](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE40419).

This published edgeR comparison uses 34 nonsmoker tumour/normal pairs. Only 2,273 significant genes out of 17,757 tested genes are reported. The seven TargetFlow targets are absent from that result table, so their expression values remain null, not zero or proven negative evidence. The packaged derived record contains reported gene identifiers and a small ten-row numerical preview, with source attribution and hashes. It is retained for legacy interpretation and evaluation; it is not the current expression default. The original supplementary workbook is not included. No Creative Commons license is asserted for this source; consult the linked publisher terms for further reuse.

## Synthetic data

`examples/synthetic-luad.csv` contains invented values for software demonstrations. The `synthetic-lung-v1` association, dependency, and model catalog is synthetic even when identifiers resemble real genes. Uploading a CSV through this path does not turn its auxiliary evidence into observed public measurements.
