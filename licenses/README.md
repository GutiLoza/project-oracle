# License register

| Component | License and verification |
| --- | --- |
| llama.cpp v1.1.0 | MIT at the [pinned source revision](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/LICENSE). Review the vendored dependency notices before redistributing binaries. |
| Qwen3.5 4B, 2B, and 0.8B | Apache-2.0 in the original repositories. Each [pinned GGUF revision](../configs/inference/models.json) declares Apache-2.0 and identifies the corresponding Qwen source. See the [4B source license](https://huggingface.co/Qwen/Qwen3.5-4B/blob/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a/LICENSE), [2B source license](https://huggingface.co/Qwen/Qwen3.5-2B/blob/15852e8c16360a2fea060d615a32b45270f8a8fc/LICENSE), and [0.8B source license](https://huggingface.co/Qwen/Qwen3.5-0.8B/blob/2fc06364715b967f1860aea9cf38778875588b17/LICENSE). |
| SmolLM3 3B | Apache-2.0 declared in the [original model card](https://huggingface.co/HuggingFaceTB/SmolLM3-3B/blob/a07cc9a04f16550a088caea529712d1d335b0ac1/README.md) and [pinned GGUF card](https://huggingface.co/ggml-org/SmolLM3-3B-GGUF/blob/4965cb60b150737b68a0408c36aeefb65078f894/README.md). |
| Citizens2 (Paper 26.3 build line `2.0.44`) | Open Software License 3.0 (OSL-3.0) in the [official Citizens2 repository](https://github.com/CitizensDev/Citizens2/blob/master/LICENSE). Verify the Jenkins build fingerprint (MD5/SHA-256) on download before placing the `.jar` in `plugins/`. |

The model checks used the publisher's exact-revision file and card metadata. The recorded SHA-256 values apply to the downloadable files and will be compared with the received bytes after an approved download. Before any approved redistribution, review applicable license text, upstream notices, and modification attribution for the exact versions being shipped.
