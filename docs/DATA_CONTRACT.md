# TargetFlow Data Contract

TargetFlow keeps public and synthetic evidence separate. A study stores its candidate values, selected model data, dataset version, and provenance at creation time. Stored records are not recalculated when a current snapshot changes.

## Public default: TCGA-LUAD expression

The public-study path uses a verified local snapshot of author-released TCGA-LUAD CN-naive PyDESeq2 RNA-seq results. The recorded contrast is tumour versus matched adjacent normal tissue; the source reports 45 tumour/normal pairs. The upstream table contains 19,830 tested genes after the author's normal-expression filter; the packaged snapshot preserves seven selected rows with published `log2FoldChange` and ordinary Benjamini-Hochberg `padj` values. It does not use `padj_stageR`, rerun the model, infer pairing in the fit, or reconstruct shrinkage settings. CN-naive means that copy-number effects are not separately adjusted.

The fixed target set is KRAS, EGFR, MET, ERBB2, ALK, TP53, and KEAP1, linked to verified Ensembl IDs. Each selected record has finite `log2_fold_change` and `padj`; a missing value is represented as `null`, never zero or negative evidence.

## Public association and dependency evidence

Open Targets evidence is a pinned direct lung-adenocarcinoma association snapshot. Scores are 0–1 provider scores, not probabilities of causality or treatment success.

DepMap evidence is a pinned 24Q4 LUAD subset. A Chronos gene effect belongs to one stored `ModelID`; only finite measured effects make a model selectable. The reference scale uses 0 for the nonessential median and −1 for the common-essential median. More-negative values indicate a stronger fitness signal. They are not drug response, efficacy, or normal-tissue selectivity, and are not constrained to −1 through 0.

Public candidate signals count two conditions: `log2_fold_change >= 1 and padj <= 0.05`, and direct association score `>= 0.5`. Dependency is shown per selected model and is never averaged into a candidate score. Selectivity is not established.

## Synthetic CSV path

The independent synthetic path accepts UTF-8 CSV with exactly:

```csv
gene_id,gene_symbol,log2_fold_change,padj
ENSG00000133703,KRAS,1.8,0.002
ENSG00000146648,EGFR,1.2,0.03
```

It accepts 1–500 rows and at most 200 KB. IDs must be unique, values finite, and `padj` in 0–1. Its fixture associations, dependencies, models, and selectivity are educational synthetic data. They are not public observations.

`gene_id` is an Ensembl gene identifier; `gene_symbol` is its matching symbol. `log2_fold_change` is the base-2 log of case/control expression: 1 means a twofold increase and −1 means half the expression. `padj` is a multiple-testing-adjusted p-value, not an efficacy probability. Supply previously calculated differential-expression results, not raw reads or a count matrix. Unknown identifiers remain without auxiliary evidence; known identifier/symbol mismatches are rejected.

The synthetic signal count adds a third fixture-only condition, `dependency_effect <= -0.5 and selective is true`, to the same expression and association conditions. These are demonstration rules, not a validated biological scoring model.

## Snapshot integrity

Public snapshots retain source identifiers, release/accession, URLs where available, retrieval time, and SHA-256 fingerprints. The project validates fixed identities, selected data, and finite numeric fields before use. Hashes detect local corruption or drift; they do not provide a cryptographic authenticity guarantee.

## Interpretation limits

Candidate signals support research review only. They do not rank therapies, establish target validity, prove tumour selectivity, replace controls, or support clinical decisions. A proposal and internal request record a local review trail; neither sends an experiment nor creates a clinical recommendation.

For source-specific scope and caveats, see [SOURCES.md](SOURCES.md). For system boundaries, see [ARCHITECTURE.md](ARCHITECTURE.md). For AI-run inputs, evaluation, and cost accounting, see [AI_LAB.md](AI_LAB.md).
