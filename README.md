<h1 align="center">RAG Description Generation Engine</h1>

<p align="center">
  <strong>Writing listing descriptions with an LLM while keeping every sentence grounded in real attributes.</strong>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white">
  <img alt="RAG" src="https://img.shields.io/badge/pattern-RAG-8957E5">
  <img alt="MySQL" src="https://img.shields.io/badge/MySQL-4479A1?logo=mysql&logoColor=white">
  <img alt="MongoDB" src="https://img.shields.io/badge/MongoDB-47A248?logo=mongodb&logoColor=white">
  <img alt="Licence: all rights reserved" src="https://img.shields.io/badge/Licence-All%20rights%20reserved-A371F7">
</p>

<p align="center">
  <img src="docs/demo.gif" alt="Attributes retrieved, context assembled, description generated and checked" width="100%">
</p>

## The problem

A large share of listings arrive with no description, a two-line
description, or one written by a supplier in another language. Descriptions
matter for both conversion and search ranking, and there are far too many
listings to write them by hand.

The obvious approach, asking an LLM to write a description, fails in a
specific and damaging way: it invents. A model asked to describe a hotel
will confidently add a rooftop pool, because hotels in its training data
have rooftop pools. For a booking site, a description promising amenities
that do not exist is worse than no description at all.

This is the retrieval-augmented pipeline built to prevent that, plus the
checking machinery that turned out to be most of the work.

## How it works

```mermaid
flowchart LR
    A[(Listing<br/>attributes)] --> B[Assemble<br/>structured facts]
    B --> C[Retrieve<br/>comparable listings]
    C --> D[Grounded prompt]
    D --> E[LLM]
    E --> F[Duplicate and<br/>quality checks]
    F --> G[(Write back)]

    style D fill:#1f3046,stroke:#58a6ff,color:#e6edf3
    style F fill:#3d2f1d,stroke:#d29922,color:#e6edf3
    style G fill:#193a26,stroke:#3fb950,color:#e6edf3
```

**The prompt carries the facts.** Room counts, amenities, location and
property type are pulled from the database and placed in the prompt as
structured data. The model's instruction is to write from those facts, not
to recall what it knows about hotels.

**Retrieval sets the register, not the content.** Comparable listings are
retrieved to show the model the house style: length, tone, how a location
is described. They are examples of *how* to write, while the facts for
*what* to write come only from the listing in hand.

**Checking is half the codebase, and that is the honest proportion.**
`src/description_generation/check_duplicate_exists.py`, `src/description_generation/check_duplicate_record.py` and
`src/description_generation/fetch_duplicate_record.py` exist because a generation pipeline run across a
catalogue will, left alone, produce near-identical prose for similar
properties, which reads as spam and is penalised in search. The statistics
jobs measure coverage and length distributions per supplier before and
after a run.

**Batch processing is resumable.** `src/description_generation/count_csv_rows.py` and
`src/description_generation/delete_processed_rows.py` are the plumbing for working through a large
backlog in chunks, so a run that stops can resume without regenerating
descriptions that have already been paid for.

## What is here

| Area | What it does |
|---|---|
| `description_generation/` | Generation, replacement, batch drivers |
| `description_generation/` | Pulls the attributes that ground the prompt |
| `description_generation/` | Writes descriptions back |
| `description_generation/` | Coverage and length stats per supplier |
| `description_generation/` | The same for the other supplier |
| `product_title_sync/` | Keeps generated listing titles in step |

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env     # MYSQL_URI, MONGO_URI, LLM API key
export PYTHONPATH=src
```

```bash
python src/description_generation/fetch_products_for_generation.py
python src/description_generation/replace_descriptions.py
python src/description_generation/check_duplicate_exists.py
```

`deploy/listing-title-sync-job.yaml` runs the title sync in cluster.

## Resuming after an interruption

None of these jobs keeps a cursor. Progress lives only in the log and in
the input file, so a run that dies partway through is resumed by hand:

1. Find the last ID the log reports as done.
2. Open the ID list passed to `--input` and delete that ID and every ID above it.
3. Restart the job. It picks up from the first remaining row.

This is the original operational procedure, and it is the honest reason
the input is a file rather than a query: a file can be trimmed between
runs. A cursor table would be the better design and is noted under
[What this does not do](#what-this-does-not-do).

## Project layout

```
src/
  description_generation/        retrieval, generation, write-back
  guest_rating_updates/         guest rating scores and adjectives
  product_title_sync/           generated title maintenance
  platform_mongo.py             pooled MongoDB gateway
deploy/                         Kubernetes Job manifest
```

The sync jobs originally imported their MongoDB gateway from a shared
internal package that is not public. `src/platform_mongo.py` reimplements
it over `pymongo` against the same call signatures, so the jobs run from a
clean checkout and the connection pooling a reader has to follow is
visible in the repository rather than hidden behind a private import.

## What this does not do

- **No automated groundedness check.** The architecture is designed to keep
  output grounded, but nothing verifies afterwards that each generated
  sentence is supported by an attribute. An entailment check against the
  source facts is the missing piece and would be the most valuable thing to
  add.
- **No vector store.** Retrieval is over database queries rather than
  embeddings, so "comparable" means comparable by attributes, not by
  semantic similarity. It works, and it is not what most people now mean
  by RAG.
- **No evaluation of output quality.** There are duplicate checks and
  length statistics, but no human rating, no A/B result, no conversion
  measurement. Whether these descriptions are *good* is not established
  here.
- **Supplier names are neutralised** as `supplier_a`, `supplier_b` and so
  on. The letters are consistent across every project here, so the same
  supplier carries the same label throughout.
- **Scripts are named for what they do, not for an environment.** Where
  two copies were the same job they were merged; where they were different
  jobs wearing environment names they were renamed for the difference --
  `update_guest_rating_score_mysql.py` against
  `update_guest_rating_score_mysql_and_mongo.py`, and
  `update_descriptions_supplier_a_from_csv.py` against
  `update_all_supplier_a_descriptions.py`.
- **Every job that writes takes `--apply`.** Without it the script reads,
  reports what it would change and writes nothing, and each log line is
  marked `[dry run]` so a message written for a real run cannot be read
  as a change that happened.

## Stack

Python, an LLM API, PyMySQL, PyMongo, pandas, `ThreadPoolExecutor`,
Kubernetes.

## Licence

All rights reserved, see [LICENSE](LICENSE). The code is published to
be read and evaluated; it is not licensed for reuse.
