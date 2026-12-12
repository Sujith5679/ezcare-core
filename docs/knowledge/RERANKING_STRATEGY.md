# Optional offline cross-encoder reranking

C reuses the existing pinned MiniLM cross-encoder and its verified local tokenizer and safetensors. There are no new artifacts or online model requirements. The service accepts a scorer interface and the CLI enables MiniLM only via `--rerank 20`, `50`, or `100`. Other rerankers can supply the same interface after approval and separate compatibility evaluation.

The tokenizer counts the complete query–child pair, including separators and special tokens, against 512 tokens. Overlength pairs keep their original fused slots. Complete scores reorder the remaining candidates within the configured prefix. Equal scores preserve original fused order. Tail order is preserved.

The local worker uses offline artifact loading and prohibits network sockets. An enforced process deadline covers waiting for model startup and scores. On timeout the worker is terminated and the request keeps its original fusion with a diagnostic. Unavailable weights or invalid scores use the same fused fallback. Score magnitudes are model ranking signals. Clinical adequacy remains unassessed.

The C fixed evaluation calculates the prefix 20, 50 and 100 rankings from the same complete depth-100 pair scores, for a paired ranking comparison. The latency benchmark separately invokes each operational depth. The earlier B1.1 analysis remains a historical benchmark. [Actual measurements](HYBRID_RETRIEVAL_RESULTS.md) · [B1.1 history](HYBRID_BENCHMARK_RESULTS.md)
