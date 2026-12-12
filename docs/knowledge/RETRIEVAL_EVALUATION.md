# V0.2.2-B1 retrieval evaluation

The fixed seed round-robins rare combinations of source, evidence type, medical domain, India-related tags, table availability and section restrictions. The sample manifest records each document version and content hash for its eligible sections. It reports publisher, audience, native format, date and section-count coverage. Limited or unavailable strata stay visible. A supplementary screen holds a record if its otherwise eligible text contains markers for an individual's narrative or an attributed participant quotation.

The local evaluation defines 272 templated synthetic queries. Patient phrasing, biomedical terminology, warnings, qualifications, target populations, research comparisons, Hindi probes and fictional negative controls have explicit categories. Eligible source sentences supply model-independent term and aspect anchors. Each judgment cites document ID, exact source version, section and character offsets, its aspect and grade. Synthetic controls have no expected support by construction. Unjudged questions do not count as known negative cases. Labeled document families are disjoint between development and held-out. The same corpus serves as the search pool in both splits. Possible same-publication and duplicate families come from the A4 review links. Development selection can be frozen before held-out runs.

Topic and aspect extraction produce heuristic, source-linked judgments. A local match to a warning or population word does not verify clinical meaning or general applicability. Generated labels contain no document prose. Metrics are estimates over limited known judgments. Use manual relevance review and independently pooled judgments before treating small differences as important. Record outcomes by category. Report document, section, passage and aspect coverage separately and account for repeated chunks. A held-section registry is enforced before retrieval. Explicit eligibility tests are distinct from the score distribution of ordinary unanswerable queries.

An inspection of 18 anchors from nine exploratory development queries found cases where a topic was mentioned without defining it and where a qualifier applied to a nearby topic. It also exposed the incidental individual narratives that motivated the stricter B1 screen. This inspection was a spot check of label and input quality. No medical relevance grades were changed or promoted to a verified set, and the exploratory results are excluded from the active benchmark.

## Supplementary data reviewed

| Dataset | Availability and use assessment |
| --- | --- |
| MIRAGE | Public benchmark methodology with five QA datasets. Its published evaluation uses answer generation and component-specific data. A future supplementary retrieval study needs rights review for each selected asset and explicit passage judgments. [Repository](https://github.com/gzxiong/MIRAGE) · [Paper](https://aclanthology.org/2024.findings-acl.372/) |
| MedQA | Published medical examination multiple-choice task. Exam and textbook rights require checking the specific release. The answers are unsuitable as automatic passage relevance labels. [Official repository](https://github.com/jind11/MedQA) |
| MedMCQA | Public medical entrance exam dataset with a repository MIT notice. Its answers and explanations require a separate rights and relevance review before use. [Official repository](https://github.com/medmcqa/medmcqa) |
| PubMedQA | The repository carries an MIT notice and provides abstract-linked questions with answer labels. Article/abstract rights remain item-specific. An abstract retrieval adaptation needs leakage and relevance review. [Official repository](https://github.com/pubmedqa/pubmedqa) |
| BEIR | TREC-COVID has published qrels under a share-alike license. NFCorpus publishes a separate academic-use condition for its underlying material. Both offer retrieval judgments and need independent item rights and corpus isolation before intake. [TREC-COVID qrels](https://huggingface.co/datasets/BeIR/trec-covid-qrels) · [NFCorpus terms](https://webserver.cl.uni-heidelberg.de/statnlpgroup/nfcorpus/) |

These external assets stayed outside the B1 corpus and query store. No answer-generation benchmark ran.

