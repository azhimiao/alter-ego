# 人体轮廓模型与再分发说明

本目录附 [OpenCV Zoo 的 MediaPipe Pose 转换版](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe) 的 ONNX 文件，来自 Google MediaPipe Pose。OpenCV Zoo 在该目录的 [README](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe/README.md) 将目录文件列为 Apache License 2.0。[许可全文](LICENSE) 与权重按上游字节保留。此处未量化、训练或修改模型。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| [pose_estimation_mediapipe_2023mar.onnx](https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe/pose_estimation_mediapipe_2023mar.onnx) | 5,557,238 | `9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f` |
| [LICENSE](https://raw.githubusercontent.com/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe/LICENSE) | 11,357 | `58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd` |

已与 [Git LFS 的对象指针](https://raw.githubusercontent.com/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe/pose_estimation_mediapipe_2023mar.onnx) 的长度与哈希核对。首次载入时，应用使用 ONNX Runtime 的 CPU 执行器。权重缺失或校验失败会提示修复本地包，不会尝试联网下载。本目录仅用于姿势核对和着装轮廓分割，未使用人脸身份识别、健康推断或临床测量功能。

完整用途、合成样例与复验步骤见[照片轮廓拟合](../../../docs/照片轮廓拟合.md)。
