# Document retrieval ground truth

`document-retrieval.csv` contains 110 source-reviewed judgments: 90 answerable
cases mapped to stable source/section labels and 20 deliberately unanswerable
cases. The held-out test split contains 60 cases—45 answerable and 15
unanswerable—and also supports answer evaluation. `expected_terms` contains
compact answer checks and is never used by retrieval.

Every answerable question and expected term was checked against the cached USGS
text represented by its source and section heading. Every unanswerable question
was checked to ensure its answer was absent from the three enabled sources.
IDs, tuning/test splits, labels, and expected terms were frozen before final
evaluation.

The JSON reports preserve source checksums, chunk identifiers, model revisions,
and chunking configuration. Categories include factual, procedural, comparison,
ambiguous, and unanswerable requests.
