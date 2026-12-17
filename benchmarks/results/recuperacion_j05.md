# J04/J05 — FTS5 contra EmbeddingGemma y BGE-M3 (2026-12-17)

`benchmarks/benchmark_recuperacion_j05.py` (datos ficticios en `corpus_recuperacion.py`): 98 recuerdos y 102 consultas etiquetadas: 30 literales, 30 paráfrasis, 10+10 español colombiano (parche, tinto, buseta, la vuelta, la pola…), 16 negaciones (pares «me gusta X» / «no me gusta Y», se mide también si sale primero el opuesto) y 6 recuerdos contradictorios (el nuevo debería ir primero). Los embeddings salen de `llama-server --embeddings` (CPU, 8 hilos), como los usaría el agente; vectores normalizados a mano; prefijos: EmbeddingGemma `task: search result | query: ` / `title: none | text: `, BGE-M3 ninguno (pooling del GGUF). Dos ejecuciones dieron los mismos aciertos.

| método | literales top1/top3 | paráfrasis top1/top3 | colombiano lit. | colombiano par. top1/top3 | negaciones top1 (opuesto primero) | contradictorios top1/top3 | caliente | RAM | frío (arranque + 1.ª consulta) | indexar |
|---|---|---|---|---|---|---|---|---|---|---|
| FTS5 (bm25) | 27/30 · 30/30 | 1/30 · 1/30 | 9/10 | 0/10 · 0/10 | 3/16 (3) | 0/6 · 2/6 | 0,7 ms | 0 | — | — |
| **EmbeddingGemma 300M Q8** | 26/30 · 30/30 | **23/30 · 29/30** | 10/10 | **6/10 · 9/10** | **14/16 (1)** | 1/6 · 5/6 | 57–61 ms | **111–115 MiB** | 0,8 s + 0,9–1,2 s | 44–62 ms por recuerdo |
| BGE-M3 Q8 | 27/30 · 30/30 | 23/30 · 28/30 | 10/10 | 7/10 · 8/10 | 14/16 (1) | 1/6 · 5/6 | 63–98 ms | 192–225 MiB | 1,2–2,3 s + 1,0–2,2 s | 55–93 ms |
| FTS5 + EmbeddingGemma (RRF 1:1) | 27/30 · 30/30 | 8/30 · 29/30 | 10/10 | 3/10 · 8/10 | 10/16 (5) | 0/6 · 5/6 | — | — | — | — |
| FTS5 + EmbeddingGemma (RRF, FTS 0,3) | 27/30 · 30/30 | 12/30 · 29/30 | 10/10 | 4/10 · 9/10 | 14/16 (1) | 1/6 · 5/6 | — | — | — | — |

Lectura:
- Las paráfrasis pasan de 1/30 a 23/30 (top1) y el español colombiano parafraseado de 0/10 a 6–7/10; las consultas literales no empeoran (26–27/30 top1, 30/30 top3). Las negaciones también mejoran porque el vector «entiende» el polo. EmbeddingGemma y BGE-M3 empatan en calidad; EmbeddingGemma usa la mitad de RAM y un tercio menos de tiempo en frío → es el candidato.
- La fusión con FTS5 (RRF) **empeora** el primer puesto en paráfrasis porque el ranking léxico mete ruido; no se justifica el híbrido. FTS5 se conserva como RETORNO cuando no hay embebedor o la similitud no supera el umbral.
- Contradicciones: ningún método pone primero el recuerdo nuevo (1/6): recuperar por significado no sabe cuál es más reciente. Ambos salen en el top3 (5/6), así que el LLM ve los dos; resolver «lo más nuevo manda» necesita fecha en el prompt (pendiente, no es un problema de embeddings).
- Umbral de similitud: la similitud coseno de los aciertos va de 0,289 (mín.) a 0,35 (p10), mediana 0,50; las consultas ajenas («qué hora es», «cuéntame un chiste»…) dan ≤ 0,30 salvo un caso de 0,50. Se fijó 0,28.
- Multilingual E5 Small sigue sin cargar: `llama_model_load: bert model needs to define token type count` (al GGUF `cstr/multilingual-e5-small-GGUF` le falta la clave `bert.token_type_count`; se arreglaría reescribiendo ese metadato con `gguf-set-metadata` o bajando otra conversión; no se descargó de nuevo porque EmbeddingGemma ya cumple).
- Frío: arranque ~1 s más la primera consulta ~1 s. Por eso la primera búsqueda tras un periodo de inactividad usa FTS5 y calienta el servidor en segundo plano.
