# 官方 DreamShot 程式與模型部署（核對於 2026-11-07）

**官方程式**：https://github.com/LL3RD/DreamShot-Code

**官方模型權重**：https://huggingface.co/LL3RD/DreamShot/tree/main

這是研究專案，不是原生的 ChatGPT / Codex Agent Skill；本技能只提供劇情分鏡整理和部署指引。官方 README 目前示範 Linux Conda / CUDA 12.4 與 Torch 2.6.0；Windows 11 建議使用具 NVIDIA 驅動的 WSL2 Ubuntu，但這是建議，不是官方已測試保證。需可用 NVIDIA GPU；VRAM、RAM、磁碟容量要依實際 Wan2.1 14B 基礎模型和運行選項評估，無法保證一般桌機可順利推論。

## 必備條件

- `git`、Miniconda/Conda、Python 3.11、NVIDIA 驅動、CUDA 相容 GPU、可正常連接 GitHub / Hugging Face 的網路。
- WSL2 使用者先執行 `nvidia-smi`；確保 GPU 能在 Ubuntu 環境被看到。
- 模型除 LoRA 權重外可能依賴 Wan2.1 T2V 14B 基礎模型。官方 README 的 `DIFFSYNTH_MODEL_BASE_PATH=/opt/tiger/hub` 是作者環境中的路徑，**不可照抄成通用路徑**。

## 官方程式安裝（WSL2 Ubuntu / Linux Shell）

```bash
git clone https://github.com/LL3RD/DreamShot-Code.git
cd DreamShot-Code
conda create -n DreamShot python=3.11 -y
conda activate DreamShot
python -m pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
python -m pip install -e .
python -m pip install -U huggingface_hub
hf download LL3RD/DreamShot --local-dir ./checkpoints
```

下載可能涉及數 GB 的 LoRA 權重，以及另行配置大型基礎模型；下載 checkpoint 不代表完成可用的推論環境。

## 環境基本驗證

```bash
python -c 'import torch; print("Torch", torch.__version__); print("CUDA available:", torch.cuda.is_available())'
python -c 'import diffsynth; print("diffsynth import OK")'
ls -lh checkpoints/*safetensors
```

只有取得基礎模型、調整實際模型路徑且成功跑通 `model_inference/inference_dreamshot.py`，才可稱為官方 DreamShot 推論成功。請依官方 README 的新版本核對參數，並核對安全／模型授權，避免盲目執行第三方指令。
