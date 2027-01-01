# 本机语音模型来源

本目录使用 k2-fsa 发布的中英双语 Zipformer Small，版本为 `sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16`。从[官方发布包](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16.tar.bz2)根目录原样选取以下四个文件，默认分块长度为 32。未重新训练或量化，未随附测试录音。发布包下载时为 458,187,351 字节，本地计算的 SHA-256 为 `2b7c63322b32e5e0f2526043a1103366119ca58dd615cd7105a37c01db9553d7`。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `encoder-epoch-99-avg-1.int8.onnx` | 42,980,793 | `db6f51551762e40e549166fe041ea3e45464370b595e9ad23f06478ec3794fbb` |
| `decoder-epoch-99-avg-1.onnx` | 13,877,276 | `89be509a83175261695bdef5fd1c7b9ab1129a663d1284e7ba9f8507b21e0906` |
| `joiner-epoch-99-avg-1.int8.onnx` | 3,228,485 | `bdda356d6f9b8c2d7cee9ee0e26075fa537490f7fd06520be408d287073667b9` |
| `tokens.txt` | 56,317 | `a8e0e4ec53810e433789b54a5c0134a7eaa2ffca595a6334d54c00da858841d3` |

## 许可和归属

- [sherpa-onnx 模型说明](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/zipformer-transducer-models.html#sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16-bilingual-chinese-english)关联 [csukuangfj 的小型模型](https://huggingface.co/csukuangfj/k2fsa-zipformer-bilingual-zh-en-t)，该模型卡标注 Apache-2.0，记录的[上游贡献者 pfluo](https://huggingface.co/pfluo/k2fsa-zipformer-chinese-english-mixed)也标注 Apache-2.0。许可全文见 [LICENSE-APACHE-2.0.txt](LICENSE-APACHE-2.0.txt)。
- 本机识别引擎由 The sherpa-onnx development team 提供。[sherpa-onnx](https://pypi.org/project/sherpa-onnx/1.12.39/) 与 [sherpa-onnx-core](https://pypi.org/project/sherpa-onnx-core/1.12.39/) 均使用 1.12.39 版。[上游 Apache-2.0 许可](https://github.com/k2-fsa/sherpa-onnx/blob/v1.12.39/LICENSE)随本目录保留。
- Windows x64 版 sherpa-onnx-core 自带 Microsoft ONNX Runtime 1.24.4。已附 [MIT 许可](ONNXRUNTIME-LICENSE.txt)及[第三方声明](ONNXRUNTIME-ThirdPartyNotices.txt)，对应 [Microsoft 上游 LICENSE](https://github.com/microsoft/onnxruntime/blob/v1.24.4/LICENSE) 和 [ThirdPartyNotices](https://github.com/microsoft/onnxruntime/blob/v1.24.4/ThirdPartyNotices.txt)。

联网链接仅用于追溯来源。已配套的启动包运行时直接读取本目录，语音识别不访问这些站点。
